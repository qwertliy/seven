"""Generate SQL files for importing historical payment ledger data.

The script reads the dry-run action plan produced by
``prepare_legacy_payment_import.py`` and writes reviewable PostgreSQL SQL files.
It never connects to the database and never executes generated SQL.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable


DEFAULT_PLAN_PATH = Path("../rb_local/tmp/legacy_payment_report/legacy_payment_import_plan.json")
DEFAULT_OUTPUT_DIR = Path("../rb_local/tmp/legacy_payment_report/sql")
DEFAULT_OPERATOR_ID = 1
CHUNK_SIZE = 500
SPECIAL_CHANNEL_ID = 1


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="生成历史缴费台账迁移 SQL")
    parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN_PATH, help="导入计划 JSON 路径")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="SQL 输出目录")
    parser.add_argument("--batch-no", default="", help="迁移批次号，不传则按当前时间生成")
    parser.add_argument("--operator-id", type=int, default=DEFAULT_OPERATOR_ID, help="迁移操作人用户 ID")
    parser.add_argument("--chunk-size", type=int, default=CHUNK_SIZE, help="VALUES 分段大小")
    parser.add_argument("--refresh-plan", action="store_true", help="生成 SQL 前先按当前规则重新生成导入计划")
    return parser.parse_args()


def load_plan(path: Path) -> dict[str, Any]:
    """Load the JSON import plan from disk."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def refresh_plan(path: Path, batch_no: str) -> None:
    """Regenerate the dry-run import plan with current preparation rules."""
    command = [
        sys.executable,
        str(Path(__file__).with_name("prepare_legacy_payment_import.py")),
        "--output",
        str(path),
        "--batch-no",
        batch_no,
    ]
    subprocess.run(command, check=True)


def sql_string(value: Any) -> str:
    """Return a SQL string literal, or NULL for empty values."""
    if value is None:
        return "NULL"
    text = str(value)
    if text == "":
        return "NULL"
    return "'" + text.replace("'", "''") + "'"


def sql_required_string(value: Any) -> str:
    """Return a SQL string literal, preserving empty strings."""
    text = "" if value is None else str(value)
    return "'" + text.replace("'", "''") + "'"


def sql_decimal(value: Any) -> str:
    """Return a numeric SQL literal with two decimal places."""
    if value is None or value == "":
        return "0.00"
    return f"{Decimal(str(value)):.2f}"


def decimal_value(value: Any) -> Decimal:
    """Return a Decimal value for plan money fields."""
    if value is None or value == "":
        return Decimal("0.00")
    return Decimal(str(value))


def sql_int(value: Any) -> str:
    """Return an integer SQL literal, or NULL."""
    if value is None or value == "":
        return "NULL"
    return str(int(value))


def sql_bool(value: Any) -> str:
    """Return a boolean SQL literal."""
    return "TRUE" if bool(value) else "FALSE"


def sql_timestamp(value: Any) -> str:
    """Return a timestamptz SQL literal using the local ledger date."""
    if value is None or str(value).strip() == "":
        return "NULL::timestamptz"
    text = str(value).strip()
    match = re.search(r"(?P<year>\d{4})[-/年.](?P<month>\d{1,2})[-/月.](?P<day>\d{1,2})(?:日)?(?:\s+(?P<time>\d{1,2}:\d{1,2}(?::\d{1,2})?))?", text)
    if not match:
        return "NULL::timestamptz"
    year = int(match.group("year"))
    month = int(match.group("month"))
    day = int(match.group("day"))
    time_part = match.group("time") or "00:00:00"
    if len(time_part.split(":")) == 2:
        time_part = f"{time_part}:00"
    try:
        parsed = datetime.strptime(f"{year:04d}-{month:02d}-{day:02d} {time_part}", "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return "NULL::timestamptz"
    text = parsed.strftime("%Y-%m-%d %H:%M:%S")
    return sql_string(f"{text}+08") + "::timestamptz"


def sql_json(value: Any, *, batch_no: str, legacy_hash: str | None = None) -> str:
    """Return a JSON SQL literal with the migration batch stamped into it."""
    payload = replace_batch_no(value, batch_no)
    if isinstance(payload, dict):
        payload.setdefault("legacyImportBatchNo", batch_no)
        if legacy_hash:
            payload.setdefault("legacySourceHash", legacy_hash)
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return sql_required_string(text) + "::json"


def replace_batch_no(value: Any, batch_no: str) -> Any:
    """Recursively replace dry-run batch numbers with the SQL migration batch."""
    if isinstance(value, dict):
        return {key: (batch_no if key == "legacyImportBatchNo" else replace_batch_no(item, batch_no)) for key, item in value.items()}
    if isinstance(value, list):
        return [replace_batch_no(item, batch_no) for item in value]
    return value


def chunks(items: list[dict[str, Any]], size: int) -> Iterable[list[dict[str, Any]]]:
    """Yield list chunks with a stable maximum size."""
    for index in range(0, len(items), size):
        yield items[index : index + size]


def owner_users_cte() -> list[str]:
    """Build a CTE that resolves one unique active user by legacy business name."""
    return [
        "owner_users AS (",
        "    SELECT owner_name, MIN(id) AS id",
        "    FROM (",
        "        SELECT NULLIF(BTRIM(real_name), '') AS owner_name, id",
        "        FROM unified_users",
        "        WHERE is_deleted = FALSE AND status = 'ACTIVE'",
        "        UNION ALL",
        "        SELECT NULLIF(BTRIM(username), '') AS owner_name, id",
        "        FROM unified_users",
        "        WHERE is_deleted = FALSE AND status = 'ACTIVE'",
        "    ) user_names",
        "    WHERE owner_name IS NOT NULL",
        "    GROUP BY owner_name",
        "    HAVING COUNT(DISTINCT id) = 1",
        ")",
    ]


def receipt_accounts_cte(raw_expression: str) -> list[str]:
    """Build a CTE that resolves one unique active receipt account by legacy account text."""
    return [
        "receipt_accounts AS (",
        "    WITH raw_names AS (",
        f"        SELECT DISTINCT NULLIF(BTRIM({raw_expression}), '') AS raw_name FROM rows",
        "    ), names AS (",
        "        SELECT raw_name,",
        "               REPLACE(REPLACE(REPLACE(REPLACE(raw_name, ':', '：'), '(', '（'), ')', '）'), '私对工', '私对公') AS normalized_name",
        "        FROM raw_names",
        "    ), candidates AS (",
        "        SELECT names.raw_name, account.id, account.account_name, account.bank_name, account.account_no_masked, account.account_type",
        "        FROM names",
        "        JOIN system_receipt_accounts account ON account.is_deleted = FALSE",
        "            AND account.status = 'ACTIVE'",
        "            AND (",
        "                account.account_name = names.normalized_name",
        "                OR account.account_name = REPLACE(REPLACE(names.normalized_name, '公共消防学校', '公共学校'), '公共职校', '公共学校')",
        "                OR account.account_name = REPLACE(names.normalized_name, '公对私', '私对公')",
        "                OR account.account_name = REPLACE(REPLACE(REPLACE(names.normalized_name, '公共消防学校', '公共学校'), '公共职校', '公共学校'), '公对私', '私对公')",
        "                OR (names.normalized_name LIKE '瀚联：微信%' AND account.account_name = '瀚联：扫码（微信-涵）支付')",
        "                OR (names.normalized_name = '瀚联：公众号：扫码支付' AND account.account_name = '瀚联：公众号')",
        "                OR (names.normalized_name = '锦辉：公账户' AND account.account_name = '锦辉：公对公')",
        "                OR (names.normalized_name = '公共学校：兴业银行' AND account.account_name = '公共学校：公对公（兴业银行）')",
        "            )",
        "        WHERE names.raw_name IS NOT NULL",
        "    )",
        "    SELECT raw_name, MIN(id) AS id, MIN(account_name) AS account_name, MIN(bank_name) AS bank_name,",
        "           MIN(account_no_masked) AS account_no_masked, MIN(account_type) AS account_type",
        "    FROM candidates",
        "    GROUP BY raw_name",
        "    HAVING COUNT(DISTINCT id) = 1",
        ")",
    ]


def comma_terminated_cte(lines: list[str]) -> list[str]:
    """Return one CTE block with a trailing comma for another CTE."""
    if not lines:
        return lines
    return [*lines[:-1], f"{lines[-1]},"]


def order_payment_subjects_cte() -> list[str]:
    """Build a CTE that resolves payment business subjects from order income ledger accounts."""
    return [
        "order_payment_subjects AS (",
        "    WITH order_ids AS (",
        "        SELECT DISTINCT order_id::integer AS order_id",
        "        FROM rows",
        "        WHERE order_id IS NOT NULL",
        "    ), ledger_links AS (",
        "        SELECT order_ids.order_id, fl.id AS ledger_id, COALESCE(NULLIF(BTRIM(fl.account_name), ''), NULLIF(BTRIM(fl.pay_channel), '')) AS account_name, fl.account_no_masked, fl.occurred_at",
        "        FROM order_ids",
        "        JOIN c_orders o ON o.id = order_ids.order_id AND o.is_deleted = FALSE",
        "        JOIN finance_fund_ledgers fl ON fl.is_deleted = FALSE",
        "            AND fl.direction = 'INCOME'",
        "            AND (fl.id = o.fund_ledger_id OR fl.order_id = order_ids.order_id)",
        "        UNION",
        "        SELECT order_ids.order_id, fl.id AS ledger_id, COALESCE(NULLIF(BTRIM(fl.account_name), ''), NULLIF(BTRIM(fl.pay_channel), '')) AS account_name, fl.account_no_masked, fl.occurred_at",
        "        FROM order_ids",
        "        JOIN finance_fund_ledger_allocations allocation ON allocation.target_type = 'C_ORDER'",
        "            AND allocation.target_id = order_ids.order_id",
        "            AND allocation.is_deleted = FALSE",
        "        JOIN finance_fund_ledgers fl ON fl.id = allocation.fund_ledger_id",
        "            AND fl.is_deleted = FALSE",
        "            AND fl.direction = 'INCOME'",
        "    ), ledger_subjects AS (",
        "        SELECT links.order_id, MIN(account.business_subject_id) AS business_subject_id, MIN(account.business_subject_name) AS business_subject_name",
        "        FROM ledger_links links",
        "        JOIN system_receipt_accounts account ON account.is_deleted = FALSE",
        "            AND account.status = 'ACTIVE'",
        "            AND account.business_subject_id IS NOT NULL",
        "            AND account.account_name = links.account_name",
        "            AND (links.account_no_masked IS NULL OR account.account_no_masked = links.account_no_masked)",
        "        WHERE links.account_name IS NOT NULL",
        "        GROUP BY links.order_id",
        "        HAVING COUNT(DISTINCT account.business_subject_id) = 1",
        "    ), order_receipt_subjects AS (",
        "        SELECT order_ids.order_id, MIN(account.business_subject_id) AS business_subject_id, MIN(account.business_subject_name) AS business_subject_name",
        "        FROM order_ids",
        "        JOIN c_orders o ON o.id = order_ids.order_id AND o.is_deleted = FALSE",
        "        JOIN system_receipt_accounts account ON account.id = o.receipt_account_id",
        "            AND account.is_deleted = FALSE",
        "            AND account.status = 'ACTIVE'",
        "            AND account.business_subject_id IS NOT NULL",
        "        GROUP BY order_ids.order_id",
        "        HAVING COUNT(DISTINCT account.business_subject_id) = 1",
        "    )",
        "    SELECT order_ids.order_id,",
        "           COALESCE(ledger_subjects.business_subject_id, order_receipt_subjects.business_subject_id, o.payment_business_subject_id) AS business_subject_id,",
        "           COALESCE(ledger_subjects.business_subject_name, order_receipt_subjects.business_subject_name, o.payment_business_subject_name, subject.subject_name) AS business_subject_name",
        "    FROM order_ids",
        "    JOIN c_orders o ON o.id = order_ids.order_id AND o.is_deleted = FALSE",
        "    LEFT JOIN ledger_subjects ON ledger_subjects.order_id = order_ids.order_id",
        "    LEFT JOIN order_receipt_subjects ON order_receipt_subjects.order_id = order_ids.order_id",
        "    LEFT JOIN system_business_subjects subject ON subject.id = COALESCE(ledger_subjects.business_subject_id, order_receipt_subjects.business_subject_id, o.payment_business_subject_id)",
        "        AND subject.is_deleted = FALSE",
        ")",
    ]


def prefixed_no(prefix: str, action: dict[str, Any]) -> str:
    """Build a stable migration business number from the action hash."""
    return f"{prefix}{action['legacySourceHash']}"


def order_correction_values(action: dict[str, Any], *, batch_no: str) -> str:
    """Build one VALUES tuple for an order correction action."""
    target = action.get("target") or {}
    source_payload = {
        "legacyImportBatchNo": batch_no,
        "legacySourceHash": action.get("legacySourceHash"),
        "action": action.get("action"),
        "source": replace_batch_no(action.get("source"), batch_no),
        "sources": replace_batch_no(action.get("sources"), batch_no),
        "aggregation": action.get("aggregation"),
        "target": target,
    }
    return "(" + ", ".join(
        [
            sql_required_string(action["legacySourceHash"]),
            sql_int(action.get("orderId")),
            sql_decimal(target.get("amount")),
            sql_decimal(target.get("paidAmount")),
            sql_decimal(target.get("unpaidAmount")),
            sql_required_string(target.get("paymentStatus")),
            sql_required_string(target.get("status")),
            sql_bool(target.get("serviceFirst")),
            sql_string(target.get("serviceFirstReason")),
            sql_string(target.get("refundStatus")),
            sql_decimal(target.get("refundedAmount")),
            sql_required_string(target.get("orderEffectStatus") or "VALID"),
            sql_string(target.get("orderEffectReason")),
            sql_string(action.get("ownerName")),
            sql_string(action.get("receiptAccountName")),
            sql_json(source_payload, batch_no=batch_no, legacy_hash=action.get("legacySourceHash")),
        ]
    ) + ")"


def order_fee_rows(actions: list[dict[str, Any]], *, batch_no: str) -> list[dict[str, Any]]:
    """Build order fee item rows from order correction source rows."""
    rows: list[dict[str, Any]] = []
    for action in actions:
        if action.get("kind") != "ORDER_CORRECTION" or action.get("orderId") is None:
            continue
        source_rows = action.get("sources") or [action.get("source") or {}]
        training_amount = Decimal("0.00")
        appraisal_amount = Decimal("0.00")
        contributing_rows: list[dict[str, Any]] = []
        for source in source_rows:
            course_amount = decimal_value(source.get("courseFeeAmount"))
            other_amount = decimal_value(source.get("otherAmount"))
            appraisal = decimal_value(source.get("appraisalFeeAmount"))
            appraisal_amount += max(appraisal, Decimal("0.00"))
            contributing_rows.append(source)
            if source.get("appraisalFeeOnly") or decimal_value(source.get("orderIncomeAmount")) <= 0:
                continue
            training_amount += max(course_amount + other_amount, Decimal("0.00"))
        exam_unpaid = decimal_value((action.get("aggregation") or {}).get("examUnpaidAmount"))
        training_amount += max(exam_unpaid, Decimal("0.00"))
        target = action.get("target") or {}
        target_amount = decimal_value(target.get("amount"))
        paid_amount = decimal_value(target.get("paidAmount"))
        refunded_total = decimal_value(target.get("refundedAmount")) if target.get("paymentStatus") == "REFUNDED" else Decimal("0.00")
        if training_amount <= 0 and appraisal_amount <= 0 and target_amount > 0:
            training_amount = target_amount
        paid_remaining = max(paid_amount, Decimal("0.00"))
        refunded_remaining = max(refunded_total, Decimal("0.00"))

        def append_row(component_type: str, amount: Decimal) -> None:
            nonlocal paid_remaining, refunded_remaining
            if amount <= 0:
                return
            paid = min(amount, paid_remaining)
            paid_remaining -= paid
            refunded = min(amount, refunded_remaining)
            refunded_remaining -= refunded
            is_appraisal = component_type == "APPRAISAL_FEE"
            rows.append(
                {
                    "orderId": int(action["orderId"]),
                    "componentCode": f"LP{'APPRAISAL' if is_appraisal else 'TRAIN'}{action['orderId']}",
                    "componentName": "鉴定费" if is_appraisal else "培训费",
                    "componentType": component_type,
                    "amount": f"{amount:.2f}",
                    "paidAmount": f"{paid:.2f}",
                    "refundedAmount": f"{refunded:.2f}",
                    "revenueIncluded": not is_appraisal,
                    "commissionIncluded": not is_appraisal,
                    "refundable": True,
                    "payableRequired": is_appraisal,
                    "payableType": "APPRAISAL_FEE" if is_appraisal else "NONE",
                    "payableStatus": "PENDING" if is_appraisal else "NONE",
                    "payoutLimit": 1,
                    "payoutCount": 0,
                    "payoutStatus": "NONE",
                    "ownerName": action.get("ownerName"),
                    "snapshot": {
                        "legacyImportBatchNo": batch_no,
                        "legacySourceHash": action.get("legacySourceHash"),
                        "source": "legacy_payment_ledger",
                        "componentType": component_type,
                        "sourceRows": replace_batch_no(contributing_rows, batch_no),
                        "target": target,
                    },
                }
            )

        append_row("COURSE_FEE", training_amount)
        append_row("APPRAISAL_FEE", appraisal_amount)
    return rows


def order_fee_item_values(row: dict[str, Any], *, batch_no: str) -> str:
    """Build one VALUES tuple for an order fee item row."""
    return "(" + ", ".join(
        [
            sql_int(row.get("orderId")),
            sql_required_string(row.get("componentCode")),
            sql_required_string(row.get("componentName")),
            sql_required_string(row.get("componentType")),
            sql_decimal(row.get("amount")),
            sql_decimal(row.get("paidAmount")),
            sql_decimal(row.get("refundedAmount")),
            sql_bool(row.get("revenueIncluded")),
            sql_bool(row.get("commissionIncluded")),
            sql_bool(row.get("refundable")),
            sql_bool(row.get("payableRequired")),
            sql_required_string(row.get("payableType")),
            sql_required_string(row.get("payableStatus")),
            sql_int(row.get("payoutLimit")),
            sql_int(row.get("payoutCount")),
            sql_required_string(row.get("payoutStatus")),
            sql_string(row.get("ownerName")),
            sql_json(row.get("snapshot") or {}, batch_no=batch_no),
        ]
    ) + ")"


def order_fee_item_lines(actions: list[dict[str, Any]], *, batch_no: str, operator_id: int, chunk_size: int, plan: dict[str, Any]) -> list[str]:
    """Generate SQL for training/appraisal fee item snapshots."""
    fee_rows = order_fee_rows(actions, batch_no=batch_no)
    lines = sql_header("02 订单费用项明细补录", batch_no=batch_no, plan=plan)
    lines += [
        "BEGIN;",
        "",
        "-- 按历史台账培训费、鉴定费列补录订单费用项；鉴定费为 0 时不生成鉴定费项。",
        "-- 费用项使用 LPTRAIN/LPAPPRAISAL + 订单ID 作为稳定 component_code，重复执行会跳过。",
        "",
    ]
    for part_index, part in enumerate(chunks(fee_rows, chunk_size), start=1):
        values = ",\n        ".join(order_fee_item_values(row, batch_no=batch_no) for row in part)
        lines += [
            f"-- 分段 {part_index}，费用项 {len(part)} 条",
            "WITH rows(",
            "    order_id, component_code, component_name, component_type, amount, paid_amount, refunded_amount,",
            "    revenue_included, commission_included, refundable, payable_required, payable_type, payable_status,",
            "    payout_limit, payout_count, payout_status, owner_name, snapshot_json",
            ") AS (",
            "    VALUES",
            f"        {values}",
            "),",
            *owner_users_cte(),
            "INSERT INTO c_order_fee_items (",
            "    order_id, product_id, source_component_id, component_code, component_name, component_type, amount, paid_amount,",
            "    refunded_amount, revenue_included, commission_included, refundable, payable_required, payable_type, payable_status,",
            "    payout_limit, payout_count, payout_status, snapshot_json, owner_id, is_deleted, created_by, updated_by, remark",
            ")",
            "SELECT",
            "    o.id, o.product_id, NULL, r.component_code, r.component_name, r.component_type, r.amount::numeric(18,2),",
            "    r.paid_amount::numeric(18,2), r.refunded_amount::numeric(18,2), r.revenue_included, r.commission_included,",
            "    r.refundable, r.payable_required, r.payable_type, r.payable_status, r.payout_limit::integer,",
            "    r.payout_count::integer, r.payout_status, r.snapshot_json, COALESCE(owner_user.id, o.owner_id), FALSE,",
            f"    {operator_id}, {operator_id}, '历史台账费用项补录'",
            "FROM rows r",
            "JOIN c_orders o ON o.id = r.order_id::integer AND o.is_deleted = FALSE",
            "LEFT JOIN owner_users owner_user ON owner_user.owner_name = NULLIF(BTRIM(r.owner_name), '')",
            "WHERE NOT EXISTS (",
            "    SELECT 1 FROM c_order_fee_items item",
            "    WHERE item.order_id = o.id AND item.component_code = r.component_code AND item.is_deleted = FALSE",
            ");",
            "",
            "WITH rows(",
            "    order_id, component_code, component_name, component_type, amount, paid_amount, refunded_amount,",
            "    revenue_included, commission_included, refundable, payable_required, payable_type, payable_status,",
            "    payout_limit, payout_count, payout_status, owner_name, snapshot_json",
            ") AS (",
            "    VALUES",
            f"        {values}",
            "),",
            *owner_users_cte(),
            "UPDATE c_order_fee_items item",
            "SET component_name = r.component_name,",
            "    component_type = r.component_type,",
            "    amount = r.amount::numeric(18,2),",
            "    paid_amount = r.paid_amount::numeric(18,2),",
            "    refunded_amount = r.refunded_amount::numeric(18,2),",
            "    revenue_included = r.revenue_included,",
            "    commission_included = r.commission_included,",
            "    refundable = r.refundable,",
            "    payable_required = r.payable_required,",
            "    payable_type = r.payable_type,",
            "    payable_status = CASE WHEN item.payout_count > 0 AND r.component_type = 'APPRAISAL_FEE' THEN item.payable_status ELSE r.payable_status END,",
            "    payout_limit = r.payout_limit::integer,",
            "    payout_status = CASE WHEN item.payout_count > 0 AND r.component_type = 'APPRAISAL_FEE' THEN item.payout_status ELSE r.payout_status END,",
            "    snapshot_json = r.snapshot_json,",
            "    owner_id = COALESCE(owner_user.id, item.owner_id),",
            f"    updated_by = {operator_id},",
            "    updated_at = now()",
            "FROM rows r",
            "JOIN c_orders o ON o.id = r.order_id::integer AND o.is_deleted = FALSE",
            "LEFT JOIN owner_users owner_user ON owner_user.owner_name = NULLIF(BTRIM(r.owner_name), '')",
            "WHERE item.order_id = o.id AND item.component_code = r.component_code AND item.is_deleted = FALSE;",
            "",
        ]
    lines += [
        "-- 用费用项合计刷新订单收入金额和提成基数。",
        "WITH totals AS (",
        "    SELECT order_id,",
        "           SUM(CASE WHEN revenue_included THEN amount ELSE 0 END)::numeric(18,2) AS revenue_amount,",
        "           SUM(CASE WHEN commission_included THEN amount ELSE 0 END)::numeric(18,2) AS commission_base_amount",
        "    FROM c_order_fee_items",
        "    WHERE is_deleted = FALSE AND snapshot_json::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%'",
        "    GROUP BY order_id",
        ")",
        "UPDATE c_orders o",
        "SET revenue_amount = totals.revenue_amount,",
        "    commission_base_amount = totals.commission_base_amount,",
        f"    updated_by = {operator_id},",
        "    updated_at = now()",
        "FROM totals",
        "WHERE o.id = totals.order_id AND o.is_deleted = FALSE;",
        "",
        "COMMIT;",
        "",
    ]
    return lines


def source_no(action: dict[str, Any]) -> str:
    """Return a compact source row identifier for SQL source_no fields."""
    source = action.get("source") or {}
    sheet = source.get("sourceSheet") or "台账"
    row = source.get("row") or ""
    return f"{sheet}R{row}"[:64]


def write_sql(path: Path, lines: Iterable[str]) -> None:
    """Write one SQL file atomically enough for local generation."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def sql_header(title: str, *, batch_no: str, plan: dict[str, Any]) -> list[str]:
    """Build a standard SQL file header."""
    summary = plan.get("summary") or {}
    return [
        f"-- {title}",
        f"-- 迁移批次：{batch_no}",
        "-- 来源文件：2021-2023瀚联缴费明细表.xlsx、2024-2026瀚联缴费明细表.xlsx",
        f"-- 生成时间：{datetime.now().isoformat(timespec='seconds')}",
        f"-- 计划动作总数：{len(plan.get('actions') or [])}",
        f"-- 计划摘要：{json.dumps(summary.get('actionCounts') or {}, ensure_ascii=False)}",
        "SET TIME ZONE 'Asia/Shanghai';",
        "",
    ]


def group_actions(plan: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Group plan actions by action kind."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for action in plan.get("actions") or []:
        grouped.setdefault(action.get("kind") or "", []).append(action)
    return grouped


def order_correction_lines(actions: list[dict[str, Any]], *, batch_no: str, operator_id: int, chunk_size: int, plan: dict[str, Any]) -> list[str]:
    """Generate SQL for correcting existing orders to ledger-standard amounts."""
    lines = sql_header("01 订单金额与状态修正", batch_no=batch_no, plan=plan)
    lines += [
        "BEGIN;",
        "",
        "-- 订单修正按台账聚合结果覆盖金额、已收、未收、退费、免费服务、先服务后收费状态。",
        "-- 使用 VALUES 分段批量 UPDATE，避免逐条写入。",
        "-- 该部分是 UPDATE，回滚前请确保已完成数据库备份或自行保存 c_orders 快照。",
        "",
    ]
    for part_index, part in enumerate(chunks(actions, chunk_size), start=1):
        values = ",\n        ".join(order_correction_values(action, batch_no=batch_no) for action in part)
        lines += [
            f"-- 分段 {part_index}，订单修正 {len(part)} 条",
            "WITH rows(",
            "    legacy_hash, order_id, amount, paid_amount, unpaid_amount, payment_status, status, service_first,",
            "    service_first_reason, refund_status, refunded_amount, order_effect_status, order_effect_reason, owner_name,",
            "    receipt_account_name, legacy_payload",
            ") AS (",
            "    VALUES",
            f"        {values}",
            "),",
            *comma_terminated_cte(owner_users_cte()),
            *receipt_accounts_cte("receipt_account_name"),
            "UPDATE c_orders o",
            "SET",
            "    amount = r.amount::numeric(18,2),",
            "    paid_amount = r.paid_amount::numeric(18,2),",
            "    unpaid_amount = r.unpaid_amount::numeric(18,2),",
            "    receivable_amount = r.unpaid_amount::numeric(18,2),",
            "    payment_status = r.payment_status,",
            "    status = r.status,",
            "    service_first = r.service_first,",
            "    service_first_reason = r.service_first_reason,",
            "    service_first_approval_status = CASE WHEN r.service_first THEN 'APPROVED' ELSE o.service_first_approval_status END,",
            "    service_first_approved_at = CASE WHEN r.service_first THEN COALESCE(o.service_first_approved_at, now()) ELSE o.service_first_approved_at END,",
            "    refund_status = r.refund_status,",
            "    refunded_amount = r.refunded_amount::numeric(18,2),",
            "    order_effect_status = r.order_effect_status,",
            "    order_effect_reason = r.order_effect_reason,",
            "    owner_id = COALESCE(owner_user.id, o.owner_id),",
            "    receipt_account_id = COALESCE(receipt_account.id, o.receipt_account_id),",
            "    receipt_account_snapshot = CASE",
            "        WHEN receipt_account.id IS NULL THEN o.receipt_account_snapshot",
            "        ELSE json_build_object(",
            "            'id', receipt_account.id,",
            "            'accountName', receipt_account.account_name,",
            "            'bankName', receipt_account.bank_name,",
            "            'accountNoMasked', receipt_account.account_no_masked,",
            "            'accountType', receipt_account.account_type",
            "        )",
            "    END,",
            "    legacy_payload = COALESCE(o.legacy_payload, r.legacy_payload),",
            f"    updated_by = {operator_id},",
            "    updated_at = now()",
            "FROM rows r",
            "LEFT JOIN owner_users owner_user ON owner_user.owner_name = NULLIF(BTRIM(r.owner_name), '')",
            "LEFT JOIN receipt_accounts receipt_account ON receipt_account.raw_name = NULLIF(BTRIM(r.receipt_account_name), '')",
            "WHERE o.id = r.order_id::integer AND o.is_deleted = FALSE;",
            "",
        ]
    lines += ["COMMIT;", ""]
    return lines


def ledger_values(action: dict[str, Any], *, batch_no: str) -> str:
    """Build one VALUES tuple for a fund ledger action."""
    payload = action.get("rawPayload") or {"legacyImportBatchNo": batch_no, "legacyRow": action.get("source")}
    return "(" + ", ".join(
        [
            sql_required_string(action["legacySourceHash"]),
            sql_required_string(prefixed_no("LPFL", action)),
            sql_required_string(action.get("direction") or "INCOME"),
            sql_decimal(action.get("amount")),
            sql_timestamp(action.get("occurredAt")),
            sql_int(action.get("orderId")),
            sql_string(action.get("counterpartyName") or (action.get("source") or {}).get("studentName")),
            sql_string(action.get("payChannel")),
            sql_required_string(action.get("matchStatus") or "UNMATCHED"),
            sql_required_string(action.get("confirmStatus") or "CONFIRMED"),
            sql_decimal(action.get("allocationAmount")),
            sql_string(action.get("ownerName")),
            sql_string(action.get("reason")),
            sql_string(source_no(action)),
            sql_json(payload, batch_no=batch_no, legacy_hash=action.get("legacySourceHash")),
        ]
    ) + ")"


def legacy_fund_biz_type_expr() -> str:
    """Return the SQL expression used to classify legacy fund ledger biz type."""
    project_expr = "COALESCE(r.raw_payload #>> '{legacyRow,paymentProject}', '')"
    class_type_expr = "COALESCE(r.raw_payload #>> '{legacyRow,classType}', '')"
    refund_statuses = "'REFUNDED', 'REFUND_SUCCESS', 'PARTIAL_REFUNDED'"
    return (
        "CASE "
        f"WHEN r.direction = 'INCOME' AND ({project_expr} LIKE '%鉴定费%' OR {class_type_expr} LIKE '%鉴定费%') "
        "THEN 'APPRAISAL_ADVANCE' "
        "WHEN r.direction = 'INCOME' THEN 'C_ORDER_PAYMENT' "
        f"WHEN r.direction = 'EXPENSE' AND (o.refund_status IN ({refund_statuses}) "
        f"OR o.payment_status IN ({refund_statuses}) OR o.status IN ({refund_statuses})) "
        "THEN 'C_ORDER_REFUND' "
        "WHEN r.direction = 'EXPENSE' THEN 'MANUAL_EXPENSE' "
        "ELSE 'MANUAL_INCOME' "
        "END"
    )


def fund_ledger_lines(actions: list[dict[str, Any]], *, batch_no: str, operator_id: int, chunk_size: int, plan: dict[str, Any]) -> list[str]:
    """Generate SQL for historical fund ledgers and order allocations."""
    lines = sql_header("03 历史资金流水与核销关系", batch_no=batch_no, plan=plan)
    biz_type_expr = legacy_fund_biz_type_expr()
    lines += [
        "BEGIN;",
        "",
        "-- 收款明细和特殊流水全部落 finance_fund_ledgers；匹配订单的流水同步生成核销关系。",
        "-- 业务类型按台账内容归类：收入=订单收款，鉴定费收入=鉴定费预收，已退款订单支出=订单退费。",
        "-- ledger_no 使用 LPFL+来源hash，重复执行会按唯一约束跳过，不会合并鉴定费重复支出。",
        "",
    ]
    for part_index, part in enumerate(chunks(actions, chunk_size), start=1):
        values = ",\n        ".join(ledger_values(action, batch_no=batch_no) for action in part)
        lines += [
            f"-- 分段 {part_index}，流水 {len(part)} 条",
            "WITH rows(",
            "    legacy_hash, ledger_no, direction, amount, occurred_at, order_id, counterparty_name, pay_channel,",
            "    match_status, confirm_status, allocation_amount, owner_name, reason, source_no, raw_payload",
            ") AS (",
            "    VALUES",
            f"        {values}",
            "),",
            *comma_terminated_cte(owner_users_cte()),
            *receipt_accounts_cte("pay_channel"),
            "INSERT INTO finance_fund_ledgers (",
            "    ledger_no, direction, amount, occurred_at, biz_type, source_table, source_id, source_no,",
            "    counterparty_type, counterparty_id, counterparty_name, student_id, customer_id, order_id,",
            "    pay_method, pay_channel, account_name, account_no_masked, transaction_no, match_status, confirm_status,",
            "    settled_amount, unsettled_amount, raw_payload, owner_id, is_deleted, created_by, updated_by, remark",
            ")",
            "SELECT",
            f"    r.ledger_no, r.direction, r.amount::numeric(18,2), r.occurred_at, {biz_type_expr},",
            "    'legacy_payment_ledger', NULL, r.source_no,",
            "    CASE WHEN o.id IS NULL THEN 'LEGACY_UNMATCHED' ELSE 'STUDENT' END,",
            "    NULL, r.counterparty_name, o.student_id, o.customer_id, o.id,",
            "    'LEGACY', r.pay_channel, receipt_account.account_name, receipt_account.account_no_masked,",
            "    'LEGACY' || r.legacy_hash, CASE WHEN o.id IS NULL THEN 'UNMATCHED' ELSE r.match_status END, r.confirm_status,",
            "    CASE WHEN r.confirm_status = 'CONFIRMED' THEN r.amount::numeric(18,2) ELSE 0 END,",
            "    CASE WHEN r.confirm_status = 'CONFIRMED' THEN 0 ELSE r.amount::numeric(18,2) END,",
            f"    r.raw_payload, COALESCE(owner_user.id, o.owner_id), FALSE, {operator_id}, {operator_id},",
            "    COALESCE('历史台账资金流水：' || r.reason, '历史台账资金流水')",
            "FROM rows r",
            "LEFT JOIN c_orders o ON o.id = r.order_id::integer AND o.is_deleted = FALSE",
            "LEFT JOIN owner_users owner_user ON owner_user.owner_name = NULLIF(BTRIM(r.owner_name), '')",
            "LEFT JOIN receipt_accounts receipt_account ON receipt_account.raw_name = NULLIF(BTRIM(r.pay_channel), '')",
            "ON CONFLICT (ledger_no) DO NOTHING;",
            "",
            "WITH rows(",
            "    legacy_hash, ledger_no, direction, amount, occurred_at, order_id, counterparty_name, pay_channel,",
            "    match_status, confirm_status, allocation_amount, owner_name, reason, source_no, raw_payload",
            ") AS (",
            "    VALUES",
            f"        {values}",
            "),",
            *comma_terminated_cte(owner_users_cte()),
            *receipt_accounts_cte("pay_channel"),
            "UPDATE finance_fund_ledgers fl",
            "SET owner_id = COALESCE(owner_user.id, fl.owner_id),",
            "    account_name = COALESCE(receipt_account.account_name, fl.account_name),",
            "    account_no_masked = COALESCE(receipt_account.account_no_masked, fl.account_no_masked),",
            f"    updated_by = {operator_id},",
            "    updated_at = now()",
            "FROM rows r",
            "LEFT JOIN owner_users owner_user ON owner_user.owner_name = NULLIF(BTRIM(r.owner_name), '')",
            "LEFT JOIN receipt_accounts receipt_account ON receipt_account.raw_name = NULLIF(BTRIM(r.pay_channel), '')",
            "WHERE fl.ledger_no = r.ledger_no",
            "  AND fl.is_deleted = FALSE",
            "  AND (",
            "      (owner_user.id IS NOT NULL AND fl.owner_id IS DISTINCT FROM owner_user.id)",
            "      OR (receipt_account.id IS NOT NULL AND (fl.account_name IS DISTINCT FROM receipt_account.account_name OR fl.account_no_masked IS DISTINCT FROM receipt_account.account_no_masked))",
            "  );",
            "",
            "WITH rows(",
            "    legacy_hash, ledger_no, direction, amount, occurred_at, order_id, counterparty_name, pay_channel,",
            "    match_status, confirm_status, allocation_amount, owner_name, reason, source_no, raw_payload",
            ") AS (",
            "    VALUES",
            f"        {values}",
            "),",
            *owner_users_cte(),
            "INSERT INTO finance_fund_ledger_allocations (",
            "    fund_ledger_id, target_type, target_id, target_no, allocated_amount, allocated_at, allocated_by,",
            "    allocation_source_type, allocation_source_id, ledger_amount_snapshot, ledger_unsettled_before,",
            "    ledger_unsettled_after, target_outstanding_before, target_outstanding_after, source_snapshot,",
            "    owner_id, is_deleted, created_by, updated_by, remark",
            ")",
            "SELECT",
            "    fl.id, 'C_ORDER', o.id, o.order_no, r.allocation_amount::numeric(18,2),",
            "    COALESCE(r.occurred_at, now()),",
            f"    {operator_id}, 'LEGACY_PAYMENT_IMPORT', fl.id, fl.amount, fl.amount, 0,",
            "    COALESCE(o.unpaid_amount, 0), GREATEST(COALESCE(o.unpaid_amount, 0) - r.allocation_amount::numeric(18,2), 0),",
            "    r.raw_payload, COALESCE(owner_user.id, o.owner_id), FALSE,",
            f"    {operator_id}, {operator_id}, '历史台账流水自动核销'",
            "FROM rows r",
            "JOIN finance_fund_ledgers fl ON fl.ledger_no = r.ledger_no AND fl.is_deleted = FALSE",
            "JOIN c_orders o ON o.id = r.order_id::integer AND o.is_deleted = FALSE",
            "LEFT JOIN owner_users owner_user ON owner_user.owner_name = NULLIF(BTRIM(r.owner_name), '')",
            "WHERE r.order_id IS NOT NULL AND r.allocation_amount::numeric(18,2) > 0",
            "ON CONFLICT (fund_ledger_id, target_type, target_id, allocation_source_type, allocation_source_id) DO NOTHING;",
            "",
            "WITH rows(",
            "    legacy_hash, ledger_no, direction, amount, occurred_at, order_id, counterparty_name, pay_channel,",
            "    match_status, confirm_status, allocation_amount, owner_name, reason, source_no, raw_payload",
            ") AS (",
            "    VALUES",
            f"        {values}",
            "),",
            *owner_users_cte(),
            "UPDATE finance_fund_ledger_allocations allocation",
            "SET owner_id = owner_user.id,",
            f"    updated_by = {operator_id},",
            "    updated_at = now()",
            "FROM rows r",
            "JOIN finance_fund_ledgers fl ON fl.ledger_no = r.ledger_no AND fl.is_deleted = FALSE",
            "JOIN owner_users owner_user ON owner_user.owner_name = NULLIF(BTRIM(r.owner_name), '')",
            "WHERE allocation.fund_ledger_id = fl.id",
            "  AND allocation.is_deleted = FALSE",
            "  AND allocation.owner_id IS DISTINCT FROM owner_user.id;",
            "",
        ]
    lines += ["COMMIT;", ""]
    return lines


def receivable_values(action: dict[str, Any], *, batch_no: str) -> str:
    """Build one VALUES tuple for a receivable action."""
    return "(" + ", ".join(
        [
            sql_required_string(action["legacySourceHash"]),
            sql_required_string(prefixed_no("LPYS", action)),
            sql_int(action.get("orderId")),
            sql_decimal(action.get("totalAmount")),
            sql_decimal(action.get("receivedAmount")),
            sql_decimal(action.get("outstandingAmount")),
            sql_required_string(action.get("status") or "PENDING"),
            sql_string(action.get("ownerName")),
            sql_json(action.get("sourceSnapshot") or {}, batch_no=batch_no, legacy_hash=action.get("legacySourceHash")),
        ]
    ) + ")"


def receivable_lines(actions: list[dict[str, Any]], *, batch_no: str, operator_id: int, chunk_size: int, plan: dict[str, Any]) -> list[str]:
    """Generate SQL for service-first receivables."""
    lines = sql_header("04 已考未收应收账款", batch_no=batch_no, plan=plan)
    lines += ["BEGIN;", ""]
    for part_index, part in enumerate(chunks(actions, chunk_size), start=1):
        values = ",\n        ".join(receivable_values(action, batch_no=batch_no) for action in part)
        lines += [
            f"-- 分段 {part_index}，应收 {len(part)} 条",
            "WITH rows(legacy_hash, receivable_no, order_id, total_amount, received_amount, outstanding_amount, status, owner_name, source_snapshot) AS (",
            "    VALUES",
            f"        {values}",
            "),",
            *owner_users_cte(),
            "INSERT INTO finance_receivables (",
            "    receivable_no, receivable_type, source_table, source_id, source_no, payer_type, payer_id, payer_name,",
            "    student_id, customer_id, order_id, total_amount, received_amount, outstanding_amount, status,",
            "    owner_id, source_snapshot, is_deleted, created_by, updated_by, remark",
            ")",
            "SELECT",
            "    r.receivable_no, 'C_ORDER', 'c_orders', o.id, o.order_no, 'STUDENT', o.student_id, o.customer_name,",
            "    o.student_id, o.customer_id, o.id, r.total_amount::numeric(18,2), r.received_amount::numeric(18,2),",
            "    r.outstanding_amount::numeric(18,2), r.status, COALESCE(owner_user.id, o.owner_id), r.source_snapshot, FALSE,",
            f"    {operator_id}, {operator_id}, '历史台账已考未收应收账款'",
            "FROM rows r",
            "JOIN c_orders o ON o.id = r.order_id::integer AND o.is_deleted = FALSE",
            "LEFT JOIN owner_users owner_user ON owner_user.owner_name = NULLIF(BTRIM(r.owner_name), '')",
            "ON CONFLICT (receivable_no) DO NOTHING;",
            "",
            "WITH rows(legacy_hash, receivable_no, order_id, total_amount, received_amount, outstanding_amount, status, owner_name, source_snapshot) AS (",
            "    VALUES",
            f"        {values}",
            "),",
            *owner_users_cte(),
            "UPDATE finance_receivables receivable",
            "SET owner_id = owner_user.id,",
            f"    updated_by = {operator_id},",
            "    updated_at = now()",
            "FROM rows r",
            "JOIN owner_users owner_user ON owner_user.owner_name = NULLIF(BTRIM(r.owner_name), '')",
            "WHERE receivable.receivable_no = r.receivable_no",
            "  AND receivable.is_deleted = FALSE",
            "  AND receivable.owner_id IS DISTINCT FROM owner_user.id;",
            "",
        ]
    lines += ["COMMIT;", ""]
    return lines


def invoice_values(action: dict[str, Any], *, batch_no: str) -> str:
    """Build one VALUES tuple for an invoice action."""
    return "(" + ", ".join(
        [
            sql_required_string(action["legacySourceHash"]),
            sql_required_string(prefixed_no("LPKPSQ", action)),
            sql_required_string(prefixed_no("LPKP", action)),
            sql_int(action.get("orderId")),
            sql_decimal(action.get("invoiceAmount")),
            sql_timestamp(action.get("issuedAt")),
            sql_string(action.get("ownerName")),
            sql_json(action.get("sourceSnapshot") or {}, batch_no=batch_no, legacy_hash=action.get("legacySourceHash")),
        ]
    ) + ")"


def invoice_lines(actions: list[dict[str, Any]], *, batch_no: str, operator_id: int, chunk_size: int, plan: dict[str, Any]) -> list[str]:
    """Generate SQL for historical issued invoices."""
    lines = sql_header("05 历史开票记录", batch_no=batch_no, plan=plan)
    lines += [
        "BEGIN;",
        "",
        "-- 退学/退费订单的开票记录已在计划阶段跳过；开票日期多值时已取最新日期。",
        "",
    ]
    for part_index, part in enumerate(chunks(actions, chunk_size), start=1):
        values = ",\n        ".join(invoice_values(action, batch_no=batch_no) for action in part)
        common_cte = [
            "WITH rows(legacy_hash, request_no, application_no, order_id, invoice_amount, issued_at, owner_name, source_snapshot) AS (",
            "    VALUES",
            f"        {values}",
            "),",
            *owner_users_cte(),
        ]
        lines += [
            f"-- 分段 {part_index}，开票 {len(part)} 条",
            *common_cte,
            "INSERT INTO finance_invoice_approval_requests (",
            "    request_no, application_mode, source_type, source_table, source_id, source_no, order_id, customer_id, student_id,",
            "    invoice_title, title_type, invoice_type, received_amount, issued_amount, approving_amount, available_amount,",
            "    requested_amount, advance_invoice, advance_amount, approval_status, applicant_id, applied_at, approved_at,",
            "    converted_at, owner_id, source_snapshot, is_deleted, created_by, updated_by, remark",
            ")",
            "SELECT",
            "    r.request_no, 'SINGLE', 'ORDER', 'c_orders', o.id, o.order_no, o.id, o.customer_id, o.student_id,",
            "    o.customer_name, 'PERSONAL', 'NORMAL', r.invoice_amount::numeric(18,2), r.invoice_amount::numeric(18,2),",
            "    0, 0, r.invoice_amount::numeric(18,2), FALSE, 0, 'CONVERTED',",
            f"    {operator_id}, COALESCE(r.issued_at, now()), COALESCE(r.issued_at, now()), COALESCE(r.issued_at, now()),",
            f"    COALESCE(owner_user.id, o.owner_id), r.source_snapshot, FALSE, {operator_id}, {operator_id}, '历史台账开票补录'",
            "FROM rows r",
            "JOIN c_orders o ON o.id = r.order_id::integer AND o.is_deleted = FALSE",
            "LEFT JOIN owner_users owner_user ON owner_user.owner_name = NULLIF(BTRIM(r.owner_name), '')",
            "ON CONFLICT (request_no) DO NOTHING;",
            "",
            *common_cte,
            "UPDATE finance_invoice_approval_requests req",
            "SET owner_id = owner_user.id,",
            f"    updated_by = {operator_id},",
            "    updated_at = now()",
            "FROM rows r",
            "JOIN owner_users owner_user ON owner_user.owner_name = NULLIF(BTRIM(r.owner_name), '')",
            "WHERE req.request_no = r.request_no",
            "  AND req.is_deleted = FALSE",
            "  AND req.owner_id IS DISTINCT FROM owner_user.id;",
            "",
            *common_cte,
            "INSERT INTO finance_invoice_approval_request_items (",
            "    request_id, item_type, source_table, source_id, source_no, order_id, order_no, student_id, student_name_snapshot,",
            "    phone_snapshot, customer_id, customer_name_snapshot, product_id, product_name_snapshot, received_amount,",
            "    issued_amount, approving_amount, available_amount, requested_amount, source_snapshot, is_deleted, created_by, updated_by, remark",
            ")",
            "SELECT",
            "    req.id, 'ORDER', 'c_orders', o.id, o.order_no, o.id, o.order_no, o.student_id, o.customer_name,",
            "    o.phone, o.customer_id, o.customer_name, o.product_id, o.product_name, r.invoice_amount::numeric(18,2),",
            "    r.invoice_amount::numeric(18,2), 0, 0, r.invoice_amount::numeric(18,2), r.source_snapshot, FALSE,",
            f"    {operator_id}, {operator_id}, '历史台账开票申请明细'",
            "FROM rows r",
            "JOIN finance_invoice_approval_requests req ON req.request_no = r.request_no AND req.is_deleted = FALSE",
            "JOIN c_orders o ON o.id = r.order_id::integer AND o.is_deleted = FALSE",
            "WHERE NOT EXISTS (",
            "    SELECT 1 FROM finance_invoice_approval_request_items item",
            "    WHERE item.request_id = req.id AND item.is_deleted = FALSE",
            ");",
            "",
            *common_cte,
            "INSERT INTO finance_invoice_applications (",
            "    application_no, request_id, application_mode, source_type, source_table, source_id, source_no, order_id, customer_id, student_id,",
            "    invoice_title, title_type, invoice_type, invoice_amount, issued_amount, status, invoice_no, issued_at, issuer_id,",
            "    external_platform, external_request_id, external_status, pdf_status, student_mobile_snapshot, owner_id,",
            "    red_flushed_amount, source_snapshot, is_deleted, created_by, updated_by, remark",
            ")",
            "SELECT",
            "    r.application_no, req.id, 'SINGLE', 'ORDER', 'c_orders', o.id, o.order_no, o.id, o.customer_id, o.student_id,",
            "    o.customer_name, 'PERSONAL', 'NORMAL', r.invoice_amount::numeric(18,2), r.invoice_amount::numeric(18,2),",
            "    'ISSUED', '历史台账' || r.legacy_hash, COALESCE(r.issued_at, now()),",
            f"    {operator_id}, 'LEGACY', 'LEGACY' || r.legacy_hash, 'LEGACY_IMPORTED', 'NOT_REQUESTED', o.phone, COALESCE(owner_user.id, o.owner_id),",
            f"    0, r.source_snapshot, FALSE, {operator_id}, {operator_id}, '历史台账开票补录'",
            "FROM rows r",
            "JOIN finance_invoice_approval_requests req ON req.request_no = r.request_no AND req.is_deleted = FALSE",
            "JOIN c_orders o ON o.id = r.order_id::integer AND o.is_deleted = FALSE",
            "LEFT JOIN owner_users owner_user ON owner_user.owner_name = NULLIF(BTRIM(r.owner_name), '')",
            "ON CONFLICT (application_no) DO NOTHING;",
            "",
            *common_cte,
            "UPDATE finance_rebate_applications app",
            "SET owner_id = owner_user.id,",
            f"    updated_by = {operator_id},",
            "    updated_at = now()",
            "FROM rows r",
            "JOIN owner_users owner_user ON owner_user.owner_name = NULLIF(BTRIM(r.owner_name), '')",
            "WHERE app.application_no = r.application_no",
            "  AND app.is_deleted = FALSE",
            "  AND app.owner_id IS DISTINCT FROM owner_user.id;",
            "",
            *common_cte,
            "UPDATE finance_invoice_applications app",
            "SET owner_id = owner_user.id,",
            f"    updated_by = {operator_id},",
            "    updated_at = now()",
            "FROM rows r",
            "JOIN owner_users owner_user ON owner_user.owner_name = NULLIF(BTRIM(r.owner_name), '')",
            "WHERE app.application_no = r.application_no",
            "  AND app.is_deleted = FALSE",
            "  AND app.owner_id IS DISTINCT FROM owner_user.id;",
            "",
            *common_cte,
            "INSERT INTO finance_invoice_application_items (",
            "    application_id, request_item_id, item_type, source_table, source_id, source_no, order_id, order_no, student_id,",
            "    student_name_snapshot, phone_snapshot, customer_id, customer_name_snapshot, product_id, product_name_snapshot,",
            "    invoice_amount, issued_amount, red_flushed_amount, source_snapshot, is_deleted, created_by, updated_by, remark",
            ")",
            "SELECT",
            "    app.id, req_item.id, 'ORDER', 'c_orders', o.id, o.order_no, o.id, o.order_no, o.student_id,",
            "    o.customer_name, o.phone, o.customer_id, o.customer_name, o.product_id, o.product_name,",
            "    r.invoice_amount::numeric(18,2), r.invoice_amount::numeric(18,2), 0, r.source_snapshot, FALSE,",
            f"    {operator_id}, {operator_id}, '历史台账开票明细'",
            "FROM rows r",
            "JOIN finance_invoice_applications app ON app.application_no = r.application_no AND app.is_deleted = FALSE",
            "JOIN finance_invoice_approval_requests req ON req.request_no = r.request_no AND req.is_deleted = FALSE",
            "LEFT JOIN finance_invoice_approval_request_items req_item ON req_item.request_id = req.id AND req_item.is_deleted = FALSE",
            "JOIN c_orders o ON o.id = r.order_id::integer AND o.is_deleted = FALSE",
            "WHERE NOT EXISTS (",
            "    SELECT 1 FROM finance_invoice_application_items item",
            "    WHERE item.application_id = app.id AND item.is_deleted = FALSE",
            ");",
            "",
            *common_cte,
            "UPDATE finance_invoice_approval_requests req",
            "SET application_id = app.id, updated_by = " + str(operator_id) + ", updated_at = now()",
            "FROM rows r",
            "JOIN finance_invoice_applications app ON app.application_no = r.application_no AND app.is_deleted = FALSE",
            "WHERE req.request_no = r.request_no AND req.is_deleted = FALSE AND req.application_id IS DISTINCT FROM app.id;",
            "",
        ]
    lines += [
        "-- 历史台账开票已经转为正式开票记录，不能继续占用“审批中”金额。",
        "UPDATE finance_invoice_approval_requests req",
        "SET approval_status = 'CONVERTED',",
        "    approving_amount = 0,",
        "    available_amount = 0,",
        "    converted_at = COALESCE(req.converted_at, req.approved_at, now()),",
        f"    updated_by = {operator_id},",
        "    updated_at = now()",
        "WHERE req.request_no LIKE 'LPKPSQ%'",
        "  AND req.is_deleted = FALSE",
        "  AND req.source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%'",
        "  AND (req.approval_status IS DISTINCT FROM 'CONVERTED' OR req.approving_amount <> 0 OR req.available_amount <> 0);",
        "",
        "UPDATE finance_invoice_approval_request_items item",
        "SET approving_amount = 0,",
        "    available_amount = 0,",
        f"    updated_by = {operator_id},",
        "    updated_at = now()",
        "FROM finance_invoice_approval_requests req",
        "WHERE item.request_id = req.id",
        "  AND item.is_deleted = FALSE",
        "  AND req.is_deleted = FALSE",
        "  AND req.request_no LIKE 'LPKPSQ%'",
        "  AND req.source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%'",
        "  AND (item.approving_amount <> 0 OR item.available_amount <> 0);",
        "",
        "-- 根据当前有效开票记录和有效审批申请刷新订单开票状态。",
        "WITH affected AS (",
        "    SELECT DISTINCT item.order_id",
        "    FROM finance_invoice_application_items item",
        "    JOIN finance_invoice_applications app ON app.id = item.application_id AND app.is_deleted = FALSE",
        "    WHERE item.is_deleted = FALSE",
        "      AND item.order_id IS NOT NULL",
        "      AND app.source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%'",
        "    UNION",
        "    SELECT DISTINCT item.order_id",
        "    FROM finance_invoice_approval_request_items item",
        "    JOIN finance_invoice_approval_requests req ON req.id = item.request_id AND req.is_deleted = FALSE",
        "    WHERE item.is_deleted = FALSE",
        "      AND item.order_id IS NOT NULL",
        "      AND req.source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%'",
        "), issued AS (",
        "    SELECT item.order_id, SUM(item.invoice_amount - item.red_flushed_amount)::numeric(18,2) AS issued_amount",
        "    FROM finance_invoice_application_items item",
        "    JOIN finance_invoice_applications app ON app.id = item.application_id AND app.is_deleted = FALSE",
        "    JOIN affected a ON a.order_id = item.order_id",
        "    WHERE item.is_deleted = FALSE",
        "      AND app.status IN ('PENDING_ISSUE', 'ISSUED', 'PENDING_RED_FLUSH', 'PARTIAL_RED_FLUSHED', 'EXCEPTION')",
        "    GROUP BY item.order_id",
        "), approving AS (",
        "    SELECT item.order_id, SUM(item.requested_amount)::numeric(18,2) AS approving_amount",
        "    FROM finance_invoice_approval_request_items item",
        "    JOIN finance_invoice_approval_requests req ON req.id = item.request_id AND req.is_deleted = FALSE",
        "    JOIN affected a ON a.order_id = item.order_id",
        "    WHERE item.is_deleted = FALSE",
        "      AND req.approval_status IN ('PENDING_APPROVAL', 'APPROVING', 'APPROVED')",
        "    GROUP BY item.order_id",
        "), amounts AS (",
        "    SELECT a.order_id, COALESCE(issued.issued_amount, 0)::numeric(18,2) AS issued_amount,",
        "           COALESCE(approving.approving_amount, 0)::numeric(18,2) AS approving_amount",
        "    FROM affected a",
        "    LEFT JOIN issued ON issued.order_id = a.order_id",
        "    LEFT JOIN approving ON approving.order_id = a.order_id",
        ")",
        "UPDATE c_orders o",
        "SET invoice_status = CASE",
        "        WHEN amounts.approving_amount > 0 THEN 'INVOICE_APPROVING'",
        "        WHEN amounts.issued_amount <= 0 THEN 'NOT_INVOICED'",
        "        WHEN amounts.issued_amount >= COALESCE(o.paid_amount, 0) AND COALESCE(o.paid_amount, 0) > 0 THEN 'INVOICED'",
        "        ELSE 'PARTIAL_INVOICED'",
        "    END,",
        f"    updated_by = {operator_id},",
        "    updated_at = now()",
        "FROM amounts",
        "WHERE o.id = amounts.order_id AND o.is_deleted = FALSE;",
        "",
        "COMMIT;",
        "",
    ]
    return lines


def rebate_values(action: dict[str, Any], *, batch_no: str) -> str:
    """Build one VALUES tuple for a rebate action."""
    legacy_row = (action.get("sourceSnapshot") or {}).get("legacyRow") or {}
    legacy_channel = legacy_row.get("channel") or (legacy_row.get("originalRow") or {}).get("渠道")
    return "(" + ", ".join(
        [
            sql_required_string(action["legacySourceHash"]),
            sql_required_string(prefixed_no("LPRB", action)),
            sql_required_string(prefixed_no("LPFLRB", action)),
            sql_int(action.get("orderId")),
            sql_decimal(action.get("rebateAmount")),
            sql_timestamp(action.get("paidAt")),
            sql_string(action.get("ownerName")),
            sql_string(legacy_channel),
            sql_json(action.get("sourceSnapshot") or {}, batch_no=batch_no, legacy_hash=action.get("legacySourceHash")),
        ]
    ) + ")"


def appraisal_values(action: dict[str, Any], *, batch_no: str) -> str:
    """Build one VALUES tuple for an appraisal-fee payout action."""
    return "(" + ", ".join(
        [
            sql_required_string(action["legacySourceHash"]),
            sql_required_string(prefixed_no("LPAF", action)),
            sql_required_string(prefixed_no("LPFLAF", action)),
            sql_int(action.get("orderId")),
            sql_decimal(action.get("amount")),
            sql_timestamp(action.get("paidAt")),
            sql_string(action.get("ownerName")),
            sql_json(action.get("sourceSnapshot") or {}, batch_no=batch_no, legacy_hash=action.get("legacySourceHash")),
        ]
    ) + ")"


def rebate_and_appraisal_lines(
    rebate_actions: list[dict[str, Any]],
    appraisal_actions: list[dict[str, Any]],
    *,
    batch_no: str,
    operator_id: int,
    chunk_size: int,
    plan: dict[str, Any],
) -> list[str]:
    """Generate SQL for historical rebate and appraisal-fee paid applications."""
    lines = sql_header("06 历史返费与鉴定费支出", batch_no=batch_no, plan=plan)
    lines += [
        "BEGIN;",
        "",
        "-- 返费和鉴定费按历史已审批、已付款状态补录，并同步生成支出流水。",
        "-- 鉴定费支出不按人员、金额、日期去重；每条台账动作生成一张支出申请和一条支出流水。",
        "",
    ]
    for part_index, part in enumerate(chunks(rebate_actions, chunk_size), start=1):
        values = ",\n        ".join(rebate_values(action, batch_no=batch_no) for action in part)
        rebate_channel_id_expr = "COALESCE(o.channel_id, 1)"
        rebate_payee_name_expr = (
            "CASE WHEN o.channel_id IS NULL OR o.channel_id = 1 "
            "THEN COALESCE(NULLIF(BTRIM(r.legacy_channel_name), ''), ch.channel_name, '特殊渠道') "
            "ELSE COALESCE(ch.channel_name, NULLIF(BTRIM(r.legacy_channel_name), ''), '历史台账返费') END"
        )
        common_cte = [
            "WITH rows(legacy_hash, application_no, ledger_no, order_id, rebate_amount, paid_at, owner_name, legacy_channel_name, source_snapshot) AS (",
            "    VALUES",
            f"        {values}",
            "),",
            *owner_users_cte(),
        ]
        lines += [
            f"-- 返费分段 {part_index}，{len(part)} 条",
            *common_cte,
            "UPDATE c_orders o",
            f"SET channel_id = {SPECIAL_CHANNEL_ID},",
            f"    updated_by = {operator_id},",
            "    updated_at = now()",
            "FROM rows r",
            "WHERE o.id = r.order_id::integer",
            "  AND o.is_deleted = FALSE",
            "  AND o.channel_id IS NULL",
            "  AND EXISTS (",
            "      SELECT 1 FROM system_order_channels special_channel",
            f"      WHERE special_channel.id = {SPECIAL_CHANNEL_ID}",
            "        AND special_channel.is_deleted = FALSE",
            "        AND special_channel.status = 'ACTIVE'",
            "  );",
            "",
            f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM system_order_channels WHERE id = {SPECIAL_CHANNEL_ID} AND is_deleted = FALSE AND status = 'ACTIVE') THEN RAISE EXCEPTION '特殊渠道不存在或未启用，无法迁移历史返费'; END IF; END $$;",
            "",
            *common_cte,
            "INSERT INTO finance_rebate_applications (",
            "    application_no, rebate_type, source_biz_type, source_table, source_id, source_no, student_id, customer_id, order_id,",
            "    payee_type, payee_id, payee_name, base_amount, rebate_amount, rebate_reason, approval_status, payment_status,",
            "    paid_amount, paid_at, processor_id, finance_processed_at, finance_processor_id, owner_id, source_snapshot,",
            "    is_deleted, created_by, updated_by, remark, created_at, updated_at",
            ")",
            "SELECT",
            "    r.application_no, 'LEGACY', 'CHANNEL', 'c_orders', o.id, o.order_no, o.student_id, o.customer_id, o.id,",
            f"    'CHANNEL', {rebate_channel_id_expr},",
            f"    {rebate_payee_name_expr},",
            "    o.amount, r.rebate_amount::numeric(18,2),",
            "    '历史台账返费补录', 'APPROVED', 'PAID', r.rebate_amount::numeric(18,2), COALESCE(r.paid_at, now()),",
            f"    {operator_id}, COALESCE(r.paid_at, now()), {operator_id}, COALESCE(owner_user.id, o.owner_id), r.source_snapshot, FALSE,",
            f"    {operator_id}, {operator_id}, '历史台账返费补录', COALESCE(r.paid_at, now()), COALESCE(r.paid_at, now())",
            "FROM rows r",
            "JOIN c_orders o ON o.id = r.order_id::integer AND o.is_deleted = FALSE",
            "LEFT JOIN system_order_channels ch ON ch.id = COALESCE(o.channel_id, " + str(SPECIAL_CHANNEL_ID) + ")",
            "LEFT JOIN owner_users owner_user ON owner_user.owner_name = NULLIF(BTRIM(r.owner_name), '')",
            "ON CONFLICT (application_no) DO NOTHING;",
            "",
            *common_cte,
            "UPDATE finance_rebate_applications app",
            "SET source_biz_type = 'CHANNEL',",
            "    payee_type = 'CHANNEL',",
            f"    payee_id = {rebate_channel_id_expr},",
            f"    payee_name = {rebate_payee_name_expr},",
            "    paid_at = COALESCE(r.paid_at, app.paid_at),",
            "    finance_processed_at = COALESCE(r.paid_at, app.finance_processed_at),",
            "    created_at = COALESCE(r.paid_at, app.created_at),",
            f"    updated_by = {operator_id},",
            "    updated_at = now()",
            "FROM rows r",
            "JOIN c_orders o ON o.id = r.order_id::integer AND o.is_deleted = FALSE",
            "LEFT JOIN system_order_channels ch ON ch.id = COALESCE(o.channel_id, " + str(SPECIAL_CHANNEL_ID) + ")",
            "WHERE app.application_no = r.application_no",
            "  AND app.is_deleted = FALSE",
            "  AND (",
            "      app.source_biz_type IS DISTINCT FROM 'CHANNEL'",
            "      OR app.payee_type IS DISTINCT FROM 'CHANNEL'",
            f"      OR app.payee_id IS DISTINCT FROM {rebate_channel_id_expr}",
            f"      OR app.payee_name IS DISTINCT FROM {rebate_payee_name_expr}",
            "      OR app.paid_at IS DISTINCT FROM COALESCE(r.paid_at, app.paid_at)",
            "      OR app.finance_processed_at IS DISTINCT FROM COALESCE(r.paid_at, app.finance_processed_at)",
            "      OR app.created_at IS DISTINCT FROM COALESCE(r.paid_at, app.created_at)",
            "  );",
            "",
            *common_cte,
            "INSERT INTO finance_rebate_application_items (",
            "    application_id, order_id, order_no, student_id, customer_id, student_name_snapshot, phone_snapshot, product_id,",
            "    product_name_snapshot, order_amount, channel_id, default_rebate_amount, rebate_amount, amount_modified,",
            "    amount_remark, validation_status, source_snapshot, is_deleted, created_by, updated_by, remark, created_at, updated_at",
            ")",
            "SELECT",
            "    app.id, o.id, o.order_no, o.student_id, o.customer_id, o.customer_name, o.phone, o.product_id, o.product_name,",
            f"    o.amount, {rebate_channel_id_expr}, r.rebate_amount::numeric(18,2), r.rebate_amount::numeric(18,2), TRUE,",
            "    '历史台账返费金额', 'PASSED', r.source_snapshot, FALSE,",
            f"    {operator_id}, {operator_id}, '历史台账返费明细', COALESCE(r.paid_at, now()), COALESCE(r.paid_at, now())",
            "FROM rows r",
            "JOIN finance_rebate_applications app ON app.application_no = r.application_no AND app.is_deleted = FALSE",
            "JOIN c_orders o ON o.id = r.order_id::integer AND o.is_deleted = FALSE",
            "WHERE NOT EXISTS (SELECT 1 FROM finance_rebate_application_items item WHERE item.application_id = app.id AND item.is_deleted = FALSE);",
            "",
            *common_cte,
            "UPDATE finance_rebate_application_items item",
            f"SET channel_id = {rebate_channel_id_expr},",
            "    created_at = COALESCE(r.paid_at, item.created_at),",
            f"    updated_by = {operator_id},",
            "    updated_at = now()",
            "FROM rows r",
            "JOIN finance_rebate_applications app ON app.application_no = r.application_no AND app.is_deleted = FALSE",
            "JOIN c_orders o ON o.id = r.order_id::integer AND o.is_deleted = FALSE",
            "WHERE item.application_id = app.id",
            "  AND item.is_deleted = FALSE",
            f"  AND (item.channel_id IS DISTINCT FROM {rebate_channel_id_expr} OR item.created_at IS DISTINCT FROM COALESCE(r.paid_at, item.created_at));",
            "",
            *common_cte,
            "INSERT INTO finance_fund_ledgers (",
            "    ledger_no, direction, amount, occurred_at, biz_type, source_table, source_id, source_no, counterparty_type,",
            "    counterparty_id, counterparty_name, student_id, customer_id, order_id, channel_id, pay_method, pay_channel,",
            "    transaction_no, match_status, confirm_status, settled_amount, unsettled_amount, raw_payload, owner_id,",
            "    is_deleted, created_by, updated_by, remark",
            ")",
            "SELECT",
            "    r.ledger_no, 'EXPENSE', r.rebate_amount::numeric(18,2), COALESCE(r.paid_at, now()), 'REBATE_PAYMENT',",
            "    'finance_rebate_applications', app.id, app.application_no, app.payee_type, app.payee_id, app.payee_name,",
            f"    o.student_id, o.customer_id, o.id, {rebate_channel_id_expr}, 'LEGACY', 'LEGACY', 'LEGACY' || r.legacy_hash,",
            "    'MATCHED', 'CONFIRMED', r.rebate_amount::numeric(18,2), 0, r.source_snapshot, COALESCE(owner_user.id, o.owner_id), FALSE,",
            f"    {operator_id}, {operator_id}, '历史台账返费付款'",
            "FROM rows r",
            "JOIN finance_rebate_applications app ON app.application_no = r.application_no AND app.is_deleted = FALSE",
            "JOIN c_orders o ON o.id = r.order_id::integer AND o.is_deleted = FALSE",
            "LEFT JOIN owner_users owner_user ON owner_user.owner_name = NULLIF(BTRIM(r.owner_name), '')",
            "ON CONFLICT (ledger_no) DO NOTHING;",
            "",
            *common_cte,
            "UPDATE finance_fund_ledgers fl",
            "SET counterparty_type = app.payee_type,",
            "    counterparty_id = app.payee_id,",
            "    counterparty_name = app.payee_name,",
            f"    channel_id = {rebate_channel_id_expr},",
            "    occurred_at = COALESCE(r.paid_at, fl.occurred_at),",
            "    owner_id = COALESCE(owner_user.id, fl.owner_id),",
            f"    updated_by = {operator_id},",
            "    updated_at = now()",
            "FROM rows r",
            "JOIN finance_rebate_applications app ON app.application_no = r.application_no AND app.is_deleted = FALSE",
            "JOIN c_orders o ON o.id = r.order_id::integer AND o.is_deleted = FALSE",
            "LEFT JOIN owner_users owner_user ON owner_user.owner_name = NULLIF(BTRIM(r.owner_name), '')",
            "WHERE fl.ledger_no = r.ledger_no",
            "  AND fl.is_deleted = FALSE",
            "  AND (",
            "      fl.counterparty_type IS DISTINCT FROM app.payee_type",
            "      OR fl.counterparty_id IS DISTINCT FROM app.payee_id",
            "      OR fl.counterparty_name IS DISTINCT FROM app.payee_name",
            f"      OR fl.channel_id IS DISTINCT FROM {rebate_channel_id_expr}",
            "      OR fl.occurred_at IS DISTINCT FROM COALESCE(r.paid_at, fl.occurred_at)",
            "      OR (owner_user.id IS NOT NULL AND fl.owner_id IS DISTINCT FROM owner_user.id)",
            "  );",
            "",
            *common_cte,
            "UPDATE finance_rebate_applications app",
            "SET fund_ledger_id = fl.id, updated_by = " + str(operator_id) + ", updated_at = now()",
            "FROM rows r",
            "JOIN finance_fund_ledgers fl ON fl.ledger_no = r.ledger_no AND fl.is_deleted = FALSE",
            "WHERE app.application_no = r.application_no AND app.is_deleted = FALSE AND app.fund_ledger_id IS DISTINCT FROM fl.id;",
            "",
        ]
    for part_index, part in enumerate(chunks(appraisal_actions, chunk_size), start=1):
        values = ",\n        ".join(appraisal_values(action, batch_no=batch_no) for action in part)
        common_cte = [
            "WITH rows(legacy_hash, application_no, ledger_no, order_id, fee_amount, paid_at, owner_name, source_snapshot) AS (",
            "    VALUES",
            f"        {values}",
            "),",
            *comma_terminated_cte(owner_users_cte()),
            *order_payment_subjects_cte(),
        ]
        lines += [
            f"-- 鉴定费分段 {part_index}，{len(part)} 条",
            *common_cte,
            "INSERT INTO finance_appraisal_fee_applications (",
            "    application_no, source_type, fee_type, student_id, student_name, student_phone, order_id, order_no, certificate_id,",
            "    certificate_name, appraisal_org_name, business_subject_id, business_subject_name, payee_type, payee_name, fee_amount, total_amount, item_count, apply_reason,",
            "    approval_status, payment_status, paid_amount, paid_at, processor_id, owner_id, source_snapshot,",
            "    is_deleted, created_by, updated_by, remark",
            ")",
            "SELECT",
            "    r.application_no, 'LEGACY_PAYMENT_IMPORT', 'APPRAISAL_FEE', o.student_id, o.customer_name, o.phone, o.id, o.order_no,",
            "    o.certificate_id, o.certificate_name, '历史台账鉴定费', subject.business_subject_id, subject.business_subject_name, 'APPRAISAL_ORG', '历史台账鉴定费',",
            "    r.fee_amount::numeric(18,2), r.fee_amount::numeric(18,2), 1, '历史台账鉴定费代缴支出补录',",
            "    'APPROVED', 'PAID', r.fee_amount::numeric(18,2), COALESCE(r.paid_at, now()),",
            f"    {operator_id}, COALESCE(owner_user.id, o.owner_id), r.source_snapshot, FALSE, {operator_id}, {operator_id}, '历史台账鉴定费支出补录'",
            "FROM rows r",
            "JOIN c_orders o ON o.id = r.order_id::integer AND o.is_deleted = FALSE",
            "LEFT JOIN owner_users owner_user ON owner_user.owner_name = NULLIF(BTRIM(r.owner_name), '')",
            "LEFT JOIN order_payment_subjects subject ON subject.order_id = o.id",
            "ON CONFLICT (application_no) DO NOTHING;",
            "",
            *common_cte,
            "UPDATE finance_appraisal_fee_applications app",
            "SET owner_id = COALESCE(owner_user.id, app.owner_id),",
            "    business_subject_id = COALESCE(subject.business_subject_id, app.business_subject_id),",
            "    business_subject_name = COALESCE(subject.business_subject_name, app.business_subject_name),",
            f"    updated_by = {operator_id},",
            "    updated_at = now()",
            "FROM rows r",
            "JOIN c_orders o ON o.id = r.order_id::integer AND o.is_deleted = FALSE",
            "LEFT JOIN owner_users owner_user ON owner_user.owner_name = NULLIF(BTRIM(r.owner_name), '')",
            "LEFT JOIN order_payment_subjects subject ON subject.order_id = o.id",
            "WHERE app.application_no = r.application_no",
            "  AND app.is_deleted = FALSE",
            "  AND (",
            "      (owner_user.id IS NOT NULL AND app.owner_id IS DISTINCT FROM owner_user.id)",
            "      OR (subject.business_subject_id IS NOT NULL AND app.business_subject_id IS DISTINCT FROM subject.business_subject_id)",
            "      OR (subject.business_subject_name IS NOT NULL AND app.business_subject_name IS DISTINCT FROM subject.business_subject_name)",
            "  );",
            "",
            *common_cte,
            "INSERT INTO finance_appraisal_fee_application_items (",
            "    application_id, source_type, order_id, order_no, student_id, student_name_snapshot, phone_snapshot, product_id,",
            "    product_name_snapshot, order_fee_item_id, fee_component_code, fee_amount, payout_round_no, appraisal_org_name,",
            "    validation_status, payment_status, paid_at, source_snapshot, is_deleted, created_by, updated_by, remark",
            ")",
            "SELECT",
            "    app.id, CASE WHEN fee.id IS NULL THEN 'LEGACY_PAYMENT_IMPORT' ELSE 'ORDER_FEE_ITEM' END,",
            "    o.id, o.order_no, o.student_id, o.customer_name, o.phone, o.product_id,",
            "    o.product_name, fee.id, COALESCE(fee.component_code, 'APPRAISAL_FEE'), r.fee_amount::numeric(18,2),",
            "    COALESCE(fee.payout_count, 0) + 1, '历史台账鉴定费', 'PASSED',",
            "    'PAID', COALESCE(r.paid_at, now()), r.source_snapshot, FALSE,",
            f"    {operator_id}, {operator_id}, '历史台账鉴定费支出明细'",
            "FROM rows r",
            "JOIN finance_appraisal_fee_applications app ON app.application_no = r.application_no AND app.is_deleted = FALSE",
            "JOIN c_orders o ON o.id = r.order_id::integer AND o.is_deleted = FALSE",
            "LEFT JOIN c_order_fee_items fee ON fee.order_id = o.id",
            "    AND fee.component_type = 'APPRAISAL_FEE'",
            "    AND fee.component_code = 'LPAPPRAISAL' || o.id::text",
            "    AND fee.is_deleted = FALSE",
            "WHERE NOT EXISTS (SELECT 1 FROM finance_appraisal_fee_application_items item WHERE item.application_id = app.id AND item.is_deleted = FALSE);",
            "",
            *common_cte,
            "UPDATE finance_appraisal_fee_application_items item",
            "SET order_fee_item_id = fee.id,",
            "    source_type = 'ORDER_FEE_ITEM',",
            "    fee_component_code = fee.component_code,",
            "    payout_round_no = GREATEST(item.payout_round_no, COALESCE(fee.payout_count, 0) + 1),",
            f"    updated_by = {operator_id},",
            "    updated_at = now()",
            "FROM rows r",
            "JOIN finance_appraisal_fee_applications app ON app.application_no = r.application_no AND app.is_deleted = FALSE",
            "JOIN c_orders o ON o.id = r.order_id::integer AND o.is_deleted = FALSE",
            "JOIN c_order_fee_items fee ON fee.order_id = o.id",
            "    AND fee.component_type = 'APPRAISAL_FEE'",
            "    AND fee.component_code = 'LPAPPRAISAL' || o.id::text",
            "    AND fee.is_deleted = FALSE",
            "WHERE item.application_id = app.id",
            "  AND item.is_deleted = FALSE",
            "  AND item.order_fee_item_id IS DISTINCT FROM fee.id;",
            "",
            *common_cte,
            "INSERT INTO finance_fund_ledgers (",
            "    ledger_no, direction, amount, occurred_at, biz_type, source_table, source_id, source_no, counterparty_type,",
            "    counterparty_name, student_id, customer_id, order_id, pay_method, pay_channel, transaction_no, match_status,",
            "    confirm_status, settled_amount, unsettled_amount, raw_payload, owner_id, is_deleted, created_by, updated_by, remark",
            ")",
            "SELECT",
            "    r.ledger_no, 'EXPENSE', r.fee_amount::numeric(18,2), COALESCE(r.paid_at, now()), 'APPRAISAL_FEE_PAYMENT',",
            "    'finance_appraisal_fee_applications', app.id, app.application_no, 'APPRAISAL_ORG', app.payee_name,",
            "    o.student_id, o.customer_id, o.id, 'LEGACY', 'LEGACY', 'LEGACY' || r.legacy_hash,",
            "    'MATCHED', 'CONFIRMED', r.fee_amount::numeric(18,2), 0, r.source_snapshot, COALESCE(owner_user.id, o.owner_id), FALSE,",
            f"    {operator_id}, {operator_id}, '历史台账鉴定费付款'",
            "FROM rows r",
            "JOIN finance_appraisal_fee_applications app ON app.application_no = r.application_no AND app.is_deleted = FALSE",
            "JOIN c_orders o ON o.id = r.order_id::integer AND o.is_deleted = FALSE",
            "LEFT JOIN owner_users owner_user ON owner_user.owner_name = NULLIF(BTRIM(r.owner_name), '')",
            "ON CONFLICT (ledger_no) DO NOTHING;",
            "",
            *common_cte,
            "UPDATE finance_fund_ledgers fl",
            "SET owner_id = owner_user.id,",
            f"    updated_by = {operator_id},",
            "    updated_at = now()",
            "FROM rows r",
            "JOIN owner_users owner_user ON owner_user.owner_name = NULLIF(BTRIM(r.owner_name), '')",
            "WHERE fl.ledger_no = r.ledger_no",
            "  AND fl.is_deleted = FALSE",
            "  AND fl.owner_id IS DISTINCT FROM owner_user.id;",
            "",
            *common_cte,
            "UPDATE finance_appraisal_fee_applications app",
            "SET fund_ledger_id = fl.id, updated_by = " + str(operator_id) + ", updated_at = now()",
            "FROM rows r",
            "JOIN finance_fund_ledgers fl ON fl.ledger_no = r.ledger_no AND fl.is_deleted = FALSE",
            "WHERE app.application_no = r.application_no AND app.is_deleted = FALSE AND app.fund_ledger_id IS DISTINCT FROM fl.id;",
            "",
        ]
    lines += [
        "-- 用已付款的历史鉴定费申请回写订单费用项支出状态。",
        "WITH paid_items AS (",
        "    SELECT item.order_fee_item_id, app.id AS application_id, COALESCE(app.paid_at, item.paid_at, now()) AS paid_at",
        "    FROM finance_appraisal_fee_application_items item",
        "    JOIN finance_appraisal_fee_applications app ON app.id = item.application_id AND app.is_deleted = FALSE",
        "    WHERE item.is_deleted = FALSE",
        "      AND item.order_fee_item_id IS NOT NULL",
        "      AND app.payment_status = 'PAID'",
        "      AND item.source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%'",
        "), counts AS (",
        "    SELECT order_fee_item_id, COUNT(*)::integer AS payout_count",
        "    FROM paid_items",
        "    GROUP BY order_fee_item_id",
        "), latest AS (",
        "    SELECT DISTINCT ON (order_fee_item_id) order_fee_item_id, application_id, paid_at",
        "    FROM paid_items",
        "    ORDER BY order_fee_item_id, paid_at DESC, application_id DESC",
        ")",
        "UPDATE c_order_fee_items fee",
        "SET payout_count = counts.payout_count,",
        "    payout_status = CASE WHEN counts.payout_count >= fee.payout_limit THEN 'PAID' ELSE 'PARTIAL' END,",
        "    payable_status = CASE WHEN counts.payout_count >= fee.payout_limit THEN 'PAID' ELSE 'PENDING' END,",
        "    payable_biz_type = NULL,",
        "    payable_biz_id = NULL,",
        "    last_appraisal_application_id = latest.application_id,",
        "    last_paid_at = latest.paid_at,",
        f"    updated_by = {operator_id},",
        "    updated_at = now()",
        "FROM counts",
        "JOIN latest ON latest.order_fee_item_id = counts.order_fee_item_id",
        "WHERE fee.id = counts.order_fee_item_id AND fee.is_deleted = FALSE;",
        "",
        "COMMIT;",
        "",
    ]
    return lines


def operation_log_lines(*, batch_no: str, operator_id: int, plan: dict[str, Any]) -> list[str]:
    """Generate a single operation-log SQL file for the historical migration."""
    summary = plan.get("summary") or {}
    action_counts = summary.get("actionCounts") or {}
    diff_data = {
        "batchNo": batch_no,
        "summaryRows": summary.get("summaryRows"),
        "detailRows": summary.get("detailRows"),
        "actionCounts": action_counts,
        "fundLedgerRows": summary.get("fundLedgerRows"),
        "specialFundLedgerRows": summary.get("specialFundLedgerRows"),
        "skippedZeroFundRows": summary.get("skippedZeroFundRows"),
        "orderCorrectionConflictOrders": summary.get("orderCorrectionConflictOrders"),
    }
    lines = sql_header("90 迁移操作日志", batch_no=batch_no, plan=plan)
    lines += [
        "BEGIN;",
        "INSERT INTO system_logs (",
        "    request_id, module, module_name, action, operation_type, content, operator_id, operator_name,",
        "    target_type, target_id, target_name, request_method, request_path, diff_data, success, status_code,",
        "    result_code, result_message, is_sensitive, source",
        ")",
        "SELECT",
        f"    'LEGACY_PAYMENT_IMPORT_{batch_no}', 'finance', '财务管理', 'legacy_payment_import_sql', 'IMPORT',",
        f"    '执行历史缴费台账迁移 SQL，批次 {batch_no}', {operator_id}, '历史数据迁移',",
        f"    'legacy_payment_import', {sql_string(batch_no)}, '历史缴费台账迁移', 'SQL',",
        "    '/migration/legacy-payment-ledger',",
        f"    {sql_required_string(json.dumps(diff_data, ensure_ascii=False))}, TRUE, 200, 'SUCCESS',",
        "    '历史缴费台账迁移 SQL 已执行', FALSE, 'SQL_MIGRATION'",
        "WHERE NOT EXISTS (",
        f"    SELECT 1 FROM system_logs WHERE request_id = 'LEGACY_PAYMENT_IMPORT_{batch_no}' AND action = 'legacy_payment_import_sql'",
        ");",
        "COMMIT;",
        "",
    ]
    return lines


def cleanup_lines(*, batch_no: str, plan: dict[str, Any]) -> list[str]:
    """Generate SQL that clears previous records for this legacy import batch."""
    lines = sql_header("00 迁移前清理本批次历史台账数据", batch_no=batch_no, plan=plan)
    lines += [
        "BEGIN;",
        "",
        "-- 每次重新迁移前先删除本批次历史台账导入产生的财务记录和费用项。",
        "-- 后续 01-06 会按最新规则重新修正订单并重建流水、开票、返费、鉴定费、应收和费用项。",
        "-- 注意：订单 c_orders 的金额/状态属于标准化修正，本清理脚本不尝试还原旧订单字段。",
        "",
        *legacy_import_delete_statements(batch_no),
        "COMMIT;",
        "",
    ]
    return lines


def rollback_lines(*, batch_no: str, plan: dict[str, Any]) -> list[str]:
    """Generate best-effort rollback SQL for inserted finance records."""
    lines = sql_header("99 已插入财务记录回滚", batch_no=batch_no, plan=plan)
    lines += [
        "BEGIN;",
        "",
        "-- 注意：本回滚只删除本批次新增的财务记录；订单 c_orders 的 UPDATE 不在此处自动恢复。",
        "-- 如需恢复订单金额/状态，请使用执行前数据库备份或单独的订单快照。",
        "",
        *legacy_import_delete_statements(batch_no),
        "COMMIT;",
        "",
    ]
    return lines


def legacy_import_delete_statements(batch_no: str) -> list[str]:
    """Return ordered DELETE/UPDATE statements for clearing one legacy import batch."""
    return [
        "DELETE FROM finance_fund_ledger_allocations a",
        "USING finance_fund_ledgers fl",
        "WHERE a.fund_ledger_id = fl.id",
        "  AND (fl.ledger_no LIKE 'LPFL%' OR fl.ledger_no LIKE 'LPFLRB%' OR fl.ledger_no LIKE 'LPFLAF%')",
        "  AND fl.raw_payload::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "",
        "UPDATE c_orders SET fund_ledger_id = NULL WHERE fund_ledger_id IS NOT NULL AND source_type = 'LEGACY_PAYMENT_IMPORT' AND source_id IS NOT NULL;",
        "UPDATE finance_rebate_applications SET fund_ledger_id = NULL WHERE application_no LIKE 'LPRB%' AND source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "UPDATE finance_appraisal_fee_applications SET fund_ledger_id = NULL WHERE application_no LIKE 'LPAF%' AND source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "UPDATE finance_refund_applications SET fund_ledger_id = NULL WHERE application_no LIKE 'LPRF%' AND source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "UPDATE finance_supplier_expenses SET fund_ledger_id = NULL WHERE expense_no LIKE 'LPSE%' AND source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "UPDATE finance_appraisal_fee_advance_payments SET fund_ledger_id = NULL WHERE advance_no LIKE 'LPAFADV%' AND source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "UPDATE finance_invoice_approval_requests SET fund_ledger_id = NULL WHERE request_no LIKE 'LPKPSQ%' AND source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "UPDATE finance_invoice_approval_request_items SET fund_ledger_id = NULL WHERE source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "UPDATE finance_invoice_applications SET fund_ledger_id = NULL WHERE application_no LIKE 'LPKP%' AND source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "UPDATE finance_invoice_application_items SET fund_ledger_id = NULL WHERE source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "UPDATE finance_rebate_applications SET fund_ledger_id = NULL WHERE application_no LIKE 'LPRB%' AND source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "UPDATE finance_appraisal_fee_applications SET fund_ledger_id = NULL WHERE application_no LIKE 'LPAF%' AND source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "",
        "DELETE FROM finance_invoice_application_items WHERE source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "DELETE FROM finance_invoice_applications WHERE application_no LIKE 'LPKP%' AND source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "UPDATE finance_invoice_approval_requests SET application_id = NULL WHERE request_no LIKE 'LPKPSQ%' AND source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "DELETE FROM finance_invoice_approval_request_items WHERE source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "DELETE FROM finance_invoice_approval_requests WHERE request_no LIKE 'LPKPSQ%' AND source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "",
        "DELETE FROM finance_rebate_application_items WHERE source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "DELETE FROM finance_appraisal_fee_application_items WHERE source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "",
        "DELETE FROM finance_fund_ledgers WHERE ledger_no LIKE 'LPFLRB%' AND raw_payload::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "DELETE FROM finance_fund_ledgers WHERE ledger_no LIKE 'LPFLAF%' AND raw_payload::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "DELETE FROM finance_rebate_applications WHERE application_no LIKE 'LPRB%' AND source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "DELETE FROM finance_appraisal_fee_applications WHERE application_no LIKE 'LPAF%' AND source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "DELETE FROM finance_receivables WHERE receivable_no LIKE 'LPYS%' AND source_snapshot::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "DELETE FROM finance_fund_ledgers WHERE ledger_no LIKE 'LPFL%' AND raw_payload::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "DELETE FROM c_order_fee_items WHERE component_code LIKE 'LPTRAIN%' AND snapshot_json::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "DELETE FROM c_order_fee_items WHERE component_code LIKE 'LPAPPRAISAL%' AND snapshot_json::text LIKE '%\"legacyImportBatchNo\":\"" + batch_no + "\"%';",
        "DELETE FROM system_logs WHERE request_id = 'LEGACY_PAYMENT_IMPORT_" + batch_no + "' AND action = 'legacy_payment_import_sql';",
        "",
    ]


def manifest_lines(*, batch_no: str, plan: dict[str, Any], output_files: list[str]) -> list[str]:
    """Build a small Markdown manifest for the generated SQL package."""
    summary = plan.get("summary") or {}
    counts = summary.get("actionCounts") or {}
    lines = [
        "# 历史缴费台账迁移 SQL 清单",
        "",
        f"- 批次号：`{batch_no}`",
        f"- 生成时间：`{datetime.now().isoformat(timespec='seconds')}`",
        f"- 汇总表行数：`{summary.get('summaryRows')}`",
        f"- 收款明细行数：`{summary.get('detailRows')}`",
        f"- 动作总数：`{sum(counts.values()) if counts else 0}`",
        "",
        "## 动作统计",
        "",
    ]
    for key, value in sorted(counts.items()):
        lines.append(f"- `{key}`：`{value}`")
    lines += [
        "",
        "## 执行顺序",
        "",
    ]
    for name in output_files:
        lines.append(f"1. `{name}`")
    lines += [
        "",
        "## 注意事项",
        "",
        "- 当前 SQL 只生成，不自动执行。",
        "- 正常执行脚本会先执行 `00_cleanup_legacy_import.sql`，清理本批次旧迁移数据后再按最新规则重建。",
        "- 订单费用项、资金流水、开票、返费、鉴定费、应收账款使用稳定单号或稳定 component_code 幂等写入。",
        "- 订单及财务记录负责人优先按台账业务员匹配系统启用用户；到账账户优先按台账到账账户唯一匹配系统启用收款账户。",
        "- 鉴定费支出不做去重，相同人员/金额/日期的多条动作会按多次支出导入。",
        "- 历史开票申请使用 CONVERTED 状态，避免补录后订单仍显示开票审批中。",
        "- 回滚 SQL 只删除本批次新增财务记录，订单修正需依赖执行前数据库备份恢复。",
    ]
    return lines


def generate_sql_files(plan: dict[str, Any], *, output_dir: Path, batch_no: str, operator_id: int, chunk_size: int) -> list[Path]:
    """Generate all migration SQL files and return their paths."""
    grouped = group_actions(plan)
    outputs: list[tuple[str, list[str]]] = [
        ("00_cleanup_legacy_import.sql", cleanup_lines(batch_no=batch_no, plan=plan)),
        (
            "01_order_corrections.sql",
            order_correction_lines(
                grouped.get("ORDER_CORRECTION", []),
                batch_no=batch_no,
                operator_id=operator_id,
                chunk_size=chunk_size,
                plan=plan,
            ),
        ),
        (
            "02_order_fee_items.sql",
            order_fee_item_lines(
                grouped.get("ORDER_CORRECTION", []),
                batch_no=batch_no,
                operator_id=operator_id,
                chunk_size=chunk_size,
                plan=plan,
            ),
        ),
        (
            "03_fund_ledgers.sql",
            fund_ledger_lines(
                grouped.get("FUND_LEDGER", []) + grouped.get("SPECIAL_LEDGER", []),
                batch_no=batch_no,
                operator_id=operator_id,
                chunk_size=chunk_size,
                plan=plan,
            ),
        ),
        (
            "04_receivables.sql",
            receivable_lines(grouped.get("RECEIVABLE", []), batch_no=batch_no, operator_id=operator_id, chunk_size=chunk_size, plan=plan),
        ),
        (
            "05_invoices.sql",
            invoice_lines(grouped.get("INVOICE", []), batch_no=batch_no, operator_id=operator_id, chunk_size=chunk_size, plan=plan),
        ),
        (
            "06_rebate_appraisal_payments.sql",
            rebate_and_appraisal_lines(
                grouped.get("REBATE_PAYABLE", []),
                grouped.get("APPRAISAL_FEE_PAYMENT", []),
                batch_no=batch_no,
                operator_id=operator_id,
                chunk_size=chunk_size,
                plan=plan,
            ),
        ),
        ("90_operation_log.sql", operation_log_lines(batch_no=batch_no, operator_id=operator_id, plan=plan)),
        ("99_rollback_inserted_finance_records.sql", rollback_lines(batch_no=batch_no, plan=plan)),
    ]
    output_paths: list[Path] = []
    for filename, lines in outputs:
        path = output_dir / filename
        write_sql(path, lines)
        output_paths.append(path)
    manifest = output_dir / "README.md"
    write_sql(manifest, manifest_lines(batch_no=batch_no, plan=plan, output_files=[path.name for path in output_paths]))
    output_paths.append(manifest)
    return output_paths


def main() -> None:
    """Run the SQL generation command."""
    args = parse_args()
    batch_no = args.batch_no.strip() or f"LEGACYPAY{datetime.now().strftime('%Y%m%d%H%M%S')}"
    if args.refresh_plan:
        refresh_plan(args.plan, batch_no)
    plan = load_plan(args.plan)
    if (plan.get("summary") or {}).get("executeBlocked"):
        raise SystemExit("导入计划仍有阻断项，已拒绝生成迁移 SQL")
    output_paths = generate_sql_files(
        plan,
        output_dir=args.output_dir,
        batch_no=batch_no,
        operator_id=args.operator_id,
        chunk_size=max(1, args.chunk_size),
    )
    counts = Counter(action.get("kind") for action in plan.get("actions") or [])
    print(json.dumps({"batchNo": batch_no, "outputFiles": [str(path) for path in output_paths], "actionCounts": counts}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
