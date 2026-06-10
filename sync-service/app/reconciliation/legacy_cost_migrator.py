from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from sqlalchemy import bindparam, create_engine, text
from sqlalchemy.engine import Connection

from app.config import get_settings
from app.reconciliation.progress import ProgressReporter, sync_stage
from app.reconciliation.student_migrator import _student_source_url


COST_TYPE_MAP = {
    1: ("COURSE_FEE", "培训费"),
    2: ("APPRAISAL_FEE", "鉴定费"),
    3: ("EXAM_SITE_FEE", "合场费"),
    4: ("REGISTRATION_FEE", "代报名费"),
    5: ("MATERIAL_FEE", "教材费"),
    6: ("QUESTION_BANK_FEE", "题库费"),
    7: ("ONLINE_COURSE_FEE", "网课费"),
    8: ("TUTORING_FEE", "辅导费"),
}
PAY_STATUS_LABELS = {0: "未交费", 1: "已缴费", 2: "辅助数据", 3: "未收清"}
PAY_TYPE_LABELS = {0: "旧系统默认", 1: "鉴定站收费", 2: "公司代收/代缴"}
PAYOUT_STATUS_LABELS = {0: "未支出", 1: "已支出", 2: "审核中"}


@dataclass
class LegacyCostSyncSummary:
    """Counters for one legacy student cost migration run."""

    source_total: int = 0
    source_active: int = 0
    matched_orders: int = 0
    unmatched_orders: int = 0
    skipped_deleted_students: int = 0
    skipped_orphan_students: int = 0
    receipt_accounts_upserted: int = 0
    fee_items_upserted: int = 0
    payment_records_upserted: int = 0
    income_ledgers_upserted: int = 0
    refund_applications_upserted: int = 0
    refund_ledgers_upserted: int = 0
    payout_ledgers_upserted: int = 0
    legacy_default_fee_items_deleted: int = 0
    orders_recalculated: int = 0
    source_pay_amount: Decimal = Decimal("0")
    source_refund_amount: Decimal = Decimal("0")
    source_payout_amount: Decimal = Decimal("0")
    errors: list[str] = field(default_factory=list)


def _statement(query: str):
    """Build a SQL statement with optional expanding parameters."""
    statement = text(query)
    for param_name in ["ids"]:
        if f":{param_name}" in query:
            statement = statement.bindparams(bindparam(param_name, expanding=True))
    return statement


def _fetchall(connection: Connection, query: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Return query rows as dictionaries."""
    return [dict(row) for row in connection.execute(_statement(query), params or {}).mappings().all()]


def _scalar(connection: Connection, query: str, params: dict[str, Any] | None = None) -> int:
    """Return one integer scalar result."""
    return int(connection.execute(_statement(query), params or {}).scalar_one() or 0)


def _amount(value: object | None) -> Decimal:
    """Convert a nullable numeric value to Decimal."""
    if value is None or value == "":
        return Decimal("0")
    return Decimal(str(value))


def _safe_int(value: object | None, default: int = 0) -> int:
    """Convert one nullable value to int."""
    try:
        if value is None or value == "":
            return default
        return int(value)
    except (TypeError, ValueError):
        return default


def _clean_text(value: object | None) -> str | None:
    """Trim one nullable text value."""
    if value is None:
        return None
    text_value = str(value).strip()
    return text_value or None


def _dt_text(value: object | None) -> str | None:
    """Convert one datetime-like source value to text."""
    if value is None:
        return None
    return str(value)


def _json_dumps(value: Any) -> str:
    """Serialize a value into JSON text for JSONB parameters."""
    return json.dumps(value, ensure_ascii=False, default=str)


def _legacy_no(prefix: str, legacy_id: int) -> str:
    """Build a deterministic legacy migration business number."""
    return f"{prefix}{int(legacy_id):08d}"


def _component_for_cost(row: dict[str, Any]) -> tuple[str, str]:
    """Return component code and name for one legacy cost row."""
    return COST_TYPE_MAP.get(_safe_int(row.get("cost_type")), ("LEGACY_OTHER_FEE", "旧系统其他费用"))


def _pay_method(row: dict[str, Any]) -> str:
    """Derive a normalized payment method from legacy account and type."""
    account_name = _clean_text(row.get("account_name")) or ""
    if "现金" in account_name:
        return "LEGACY_CASH"
    if "扫码" in account_name or "微信" in account_name or "公众号" in account_name or "pc" in account_name.lower():
        return "LEGACY_QR"
    if _safe_int(row.get("pay_type")) == 2:
        return "LEGACY_COMPANY_COLLECTED"
    if _safe_int(row.get("pay_type")) == 1:
        return "LEGACY_APPRAISAL_STATION"
    return "LEGACY_MANUAL"


def _payment_time(row: dict[str, Any]) -> str | None:
    """Return the best available payment timestamp for one cost row."""
    return _dt_text(row.get("check_time")) or _dt_text(row.get("pay_time")) or _dt_text(row.get("created_at"))


def _refund_time(row: dict[str, Any]) -> str | None:
    """Return the best available refund timestamp for one cost row."""
    return _dt_text(row.get("refund_time")) or _payment_time(row)


def _payout_time(row: dict[str, Any]) -> str | None:
    """Return the best available payout timestamp for one cost row."""
    return _dt_text(row.get("expend_time")) or _payment_time(row)


def _paid_amount(row: dict[str, Any]) -> Decimal:
    """Return paid amount represented by one legacy cost row."""
    if _safe_int(row.get("is_cost_pay")) in {1, 3}:
        return _amount(row.get("pay_money"))
    return Decimal("0")


def _payable_status(row: dict[str, Any]) -> tuple[str, str]:
    """Return payable and payout statuses for one fee item."""
    status = _safe_int(row.get("status"))
    if status == 1:
        return "PAID", "PAID"
    if status == 2:
        return "APPROVING", "WAIT_PAYMENT"
    if _safe_int(row.get("cost_type")) == 2 and _safe_int(row.get("pay_type")) == 2:
        return "PENDING_PAYMENT", "WAIT_PAYMENT"
    return "NONE", "NONE"


def _legacy_snapshot(row: dict[str, Any]) -> dict[str, Any]:
    """Build a JSON-safe source snapshot for one legacy cost row."""
    snapshot = dict(row)
    snapshot["costTypeLabel"] = _component_for_cost(row)[1]
    snapshot["payStatusLabel"] = PAY_STATUS_LABELS.get(_safe_int(row.get("is_cost_pay")))
    snapshot["payTypeLabel"] = PAY_TYPE_LABELS.get(_safe_int(row.get("pay_type")))
    snapshot["payoutStatusLabel"] = PAYOUT_STATUS_LABELS.get(_safe_int(row.get("status")))
    return snapshot


def get_legacy_cost_source_counts() -> LegacyCostSyncSummary:
    """Return source and target counts for the legacy cost migration."""
    settings = get_settings()
    source_engine = create_engine(_student_source_url(settings.source_mysql_url), future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    summary = LegacyCostSyncSummary()
    with source_engine.connect() as source, target_engine.connect() as target:
        summary.source_total = _scalar(source, "SELECT COUNT(*) FROM costs")
        summary.source_active = _scalar(source, "SELECT COUNT(*) FROM costs WHERE deleted_at IS NULL")
        summary.skipped_orphan_students = _scalar(
            source,
            """
            SELECT COUNT(*)
            FROM costs c
            LEFT JOIN students s ON s.id = c.student_id
            WHERE c.deleted_at IS NULL AND s.id IS NULL
            """,
        )
        summary.skipped_deleted_students = _scalar(
            source,
            """
            SELECT COUNT(*)
            FROM costs c
            JOIN students s ON s.id = c.student_id
            WHERE c.deleted_at IS NULL AND s.deleted_at IS NOT NULL
            """,
        )
        summary.matched_orders = _scalar(
            target,
            "SELECT COUNT(*) FROM c_orders WHERE source_type = 'legacy_student' AND legacy_student_id IS NOT NULL AND is_deleted = FALSE",
        )
        row = _fetchall(
            source,
            """
            SELECT
                SUM(COALESCE(pay_money, 0)) AS pay_amount,
                SUM(COALESCE(refund_money, 0)) AS refund_amount,
                SUM(CASE WHEN status IN (1, 2) THEN COALESCE(pay_money, 0) ELSE 0 END) AS payout_amount
            FROM costs
            WHERE deleted_at IS NULL
            """,
        )[0]
        summary.source_pay_amount = _amount(row.get("pay_amount"))
        summary.source_refund_amount = _amount(row.get("refund_amount"))
        summary.source_payout_amount = _amount(row.get("payout_amount"))
    return summary


def sync_legacy_costs(
    *,
    dry_run: bool = False,
    sample_limit: int | None = None,
    min_legacy_cost_id: int | None = None,
) -> LegacyCostSyncSummary:
    """Sync legacy student cost rows into fee items, payment records, refunds and ledgers."""
    settings = get_settings()
    source_engine = create_engine(_student_source_url(settings.source_mysql_url), future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    summary = LegacyCostSyncSummary()
    with source_engine.connect() as source, target_engine.begin() as target:
        with sync_stage("legacy cost source fetch"):
            cost_rows = _legacy_cost_rows(
                source,
                sample_limit=sample_limit,
                min_legacy_cost_id=min_legacy_cost_id,
            )
            summary.source_total = _scalar(
                source,
                "SELECT COUNT(*) FROM costs WHERE id >= :min_id" if min_legacy_cost_id is not None else "SELECT COUNT(*) FROM costs",
                {"min_id": min_legacy_cost_id} if min_legacy_cost_id is not None else None,
            )
        summary.source_active = len(cost_rows)
        with sync_stage("legacy cost mapping preload"):
            orders = _legacy_order_map(target)
            if not dry_run:
                summary.legacy_default_fee_items_deleted = _soft_delete_legacy_default_fee_items(target)
            fee_item_ids = _legacy_fee_item_id_map(target)
            receipt_accounts = _receipt_account_map(source, target, dry_run=dry_run, summary=summary)
        affected_order_ids: set[int] = set()

        progress = ProgressReporter("legacy costs", len(cost_rows))
        for row in cost_rows:
            order = orders.get(_safe_int(row.get("student_id")))
            if order is None:
                summary.unmatched_orders += 1
                progress.advance()
                continue
            summary.matched_orders += 1
            affected_order_ids.add(int(order["id"]))
            pay_amount = _amount(row.get("pay_money"))
            refund_amount = _amount(row.get("refund_money"))
            summary.source_pay_amount += pay_amount
            summary.source_refund_amount += refund_amount
            if _safe_int(row.get("status")) in {1, 2}:
                summary.source_payout_amount += pay_amount

            if dry_run:
                _count_dry_run_targets(row, summary)
                progress.advance()
                continue

            receipt_account_id = receipt_accounts.get(_safe_int(row.get("arrive_money_class_id")))
            _upsert_fee_item(target, row, order, fee_item_ids)
            summary.fee_items_upserted += 1
            if _paid_amount(row) > 0:
                payment_no = _upsert_payment_record(target, row, order)
                summary.payment_records_upserted += 1
                _upsert_income_ledger(target, row, order, payment_no, receipt_account_id)
                summary.income_ledgers_upserted += 1
            if refund_amount > 0:
                application_no = _upsert_refund_application(target, row, order)
                summary.refund_applications_upserted += 1
                _upsert_refund_ledger(target, row, order, application_no)
                summary.refund_ledgers_upserted += 1
            if _safe_int(row.get("status")) == 1 and pay_amount > 0:
                _upsert_payout_ledger(target, row, order)
                summary.payout_ledgers_upserted += 1
            progress.advance()
        progress.finish()

        if not dry_run:
            with sync_stage("legacy cost order recalculation"):
                summary.orders_recalculated = _recalculate_orders(target, affected_order_ids)
    return summary


def _legacy_cost_rows(
    source: Connection,
    *,
    sample_limit: int | None,
    min_legacy_cost_id: int | None = None,
) -> list[dict[str, Any]]:
    """Return active legacy cost rows with old account and student state."""
    limit_clause = " LIMIT :limit" if sample_limit else ""
    id_filter = "AND c.id >= :min_id" if min_legacy_cost_id is not None else ""
    params = {}
    if sample_limit:
        params["limit"] = sample_limit
    if min_legacy_cost_id is not None:
        params["min_id"] = min_legacy_cost_id
    return _fetchall(
        source,
        f"""
        SELECT
            c.*,
            s.deleted_at AS student_deleted_at,
            a.name AS account_name
        FROM costs c
        LEFT JOIN students s ON s.id = c.student_id
        LEFT JOIN arrive_money_class a ON a.id = c.arrive_money_class_id
        WHERE c.deleted_at IS NULL
          {id_filter}
          AND s.id IS NOT NULL
          AND s.deleted_at IS NULL
        ORDER BY c.id
        {limit_clause}
        """,
        params,
    )


def _legacy_order_map(target: Connection) -> dict[int, dict[str, Any]]:
    """Return migrated legacy student orders keyed by old student id."""
    rows = _fetchall(
        target,
        """
        SELECT
            id, order_no, legacy_student_id, student_id, customer_id, customer_name, phone,
            owner_id, product_id, product_name, certificate_id, certificate_name, channel_id,
            amount, paid_amount, refunded_amount, created_by, updated_by
        FROM c_orders
        WHERE source_type = 'legacy_student'
          AND legacy_student_id IS NOT NULL
          AND is_deleted = FALSE
        """,
    )
    return {_safe_int(row.get("legacy_student_id")): row for row in rows}


def _legacy_fee_item_id_map(target: Connection) -> dict[str, int]:
    """Return existing migrated legacy fee item ids keyed by deterministic component code."""
    rows = _fetchall(
        target,
        """
        SELECT id, component_code
        FROM c_order_fee_items
        WHERE component_code LIKE 'LEGACYCOST%'
          AND is_deleted = FALSE
        """,
    )
    return {str(row["component_code"]): int(row["id"]) for row in rows}


def _soft_delete_legacy_default_fee_items(target: Connection) -> int:
    """Soft-delete old fallback fee items on legacy orders before importing real costs."""
    result = target.execute(
        text(
            """
            UPDATE c_order_fee_items fi
            SET is_deleted = TRUE,
                updated_by = 1,
                updated_at = NOW(),
                remark = COALESCE(fi.remark, '') || '；旧系统 costs 明细迁移后清理历史默认培训费'
            FROM c_orders o
            WHERE o.id = fi.order_id
              AND o.source_type = 'legacy_student'
              AND o.is_deleted = FALSE
              AND fi.is_deleted = FALSE
              AND fi.component_code LIKE 'OF%'
              AND fi.component_type = 'COURSE_FEE'
              AND fi.component_name = '培训费'
              AND fi.snapshot_json ->> 'source' = 'historicalBackfill'
              AND EXISTS (
                  SELECT 1
                  FROM c_order_fee_items migrated
                  WHERE migrated.order_id = fi.order_id
                    AND migrated.component_code LIKE 'LEGACYCOST%'
                    AND migrated.is_deleted = FALSE
              )
            """
        )
    )
    return int(result.rowcount or 0)


def _receipt_account_map(
    source: Connection,
    target: Connection,
    *,
    dry_run: bool,
    summary: LegacyCostSyncSummary,
) -> dict[int, int]:
    """Ensure legacy receipt accounts exist and return old id to target id mapping."""
    accounts = _fetchall(source, "SELECT id, name, status, deleted_at FROM arrive_money_class ORDER BY id")
    result: dict[int, int] = {}
    for account in accounts:
        old_id = _safe_int(account.get("id"))
        name = _clean_text(account.get("name")) or f"旧系统到账账户{old_id}"
        existing_id = target.execute(
            text(
                """
                SELECT id
                FROM system_receipt_accounts
                WHERE account_name = :account_name AND is_deleted = FALSE
                LIMIT 1
                """
            ),
            {"account_name": name},
        ).scalar_one_or_none()
        if existing_id is not None:
            result[old_id] = int(existing_id)
            continue
        if dry_run:
            summary.receipt_accounts_upserted += 1
            continue
        account_id = int(
            target.execute(
                text(
                    """
                    INSERT INTO system_receipt_accounts (
                        account_name, bank_name, account_no, account_no_masked, account_type,
                        is_default, status, is_deleted, created_by, updated_by, remark
                    )
                    VALUES (
                        :account_name, NULL, :account_no, :account_no, :account_type,
                        FALSE, :status, FALSE, 1, 1, :remark
                    )
                    RETURNING id
                    """
                ),
                {
                    "account_name": name,
                    "account_no": _legacy_no("LEGACYACCOUNT", old_id),
                    "account_type": "CASH" if "现金" in name else "BANK",
                    "status": "ACTIVE" if _safe_int(account.get("status"), 1) == 1 and account.get("deleted_at") is None else "DISABLED",
                    "remark": f"旧系统到账账户迁移，legacy_id={old_id}",
                },
            ).scalar_one()
        )
        result[old_id] = account_id
        summary.receipt_accounts_upserted += 1
    return result


def _count_dry_run_targets(row: dict[str, Any], summary: LegacyCostSyncSummary) -> None:
    """Increment expected target counters for dry-run mode."""
    summary.fee_items_upserted += 1
    if _paid_amount(row) > 0:
        summary.payment_records_upserted += 1
        summary.income_ledgers_upserted += 1
    if _amount(row.get("refund_money")) > 0:
        summary.refund_applications_upserted += 1
        summary.refund_ledgers_upserted += 1
    if _safe_int(row.get("status")) == 1 and _amount(row.get("pay_money")) > 0:
        summary.payout_ledgers_upserted += 1


def _upsert_fee_item(
    target: Connection,
    row: dict[str, Any],
    order: dict[str, Any],
    fee_item_ids: dict[str, int],
) -> int:
    """Create or update one order fee item from a legacy cost row."""
    component_type, component_name = _component_for_cost(row)
    legacy_id = _safe_int(row.get("id"))
    payable_status, payout_status = _payable_status(row)
    pay_amount = _amount(row.get("pay_money"))
    paid_amount = _paid_amount(row)
    payload = {
        "component_code": _legacy_no("LEGACYCOST", legacy_id),
        "order_id": order["id"],
        "product_id": order.get("product_id"),
        "component_name": component_name,
        "component_type": component_type,
        "amount": pay_amount,
        "paid_amount": paid_amount,
        "refunded_amount": _amount(row.get("refund_money")),
        "revenue_included": component_type not in {"APPRAISAL_FEE"},
        "commission_included": component_type == "COURSE_FEE",
        "refundable": True,
        "payable_required": component_type == "APPRAISAL_FEE" and _safe_int(row.get("pay_type")) == 2,
        "payable_type": "APPRAISAL_FEE" if component_type == "APPRAISAL_FEE" and _safe_int(row.get("pay_type")) == 2 else "NONE",
        "payable_status": payable_status,
        "payout_limit": 1,
        "payout_count": 1 if _safe_int(row.get("status")) == 1 else 0,
        "payout_status": payout_status,
        "last_paid_at": _payout_time(row) if _safe_int(row.get("status")) == 1 else None,
        "owner_id": order.get("owner_id"),
        "snapshot_json": _json_dumps(_legacy_snapshot(row)),
        "remark": f"旧系统 costs 费用迁移，legacy_cost_id={legacy_id}",
    }
    existing_id = fee_item_ids.get(str(payload["component_code"]))
    if existing_id is None:
        item_id = int(
            target.execute(
                text(
                    """
                    INSERT INTO c_order_fee_items (
                        order_id, product_id, source_component_id, component_code, component_name,
                        component_type, amount, paid_amount, refunded_amount, revenue_included,
                        commission_included, refundable, payable_required, payable_type, payable_status,
                        payout_limit, payout_count, payout_status, last_paid_at, owner_id,
                        snapshot_json, is_deleted, created_by, updated_by, remark
                    )
                    VALUES (
                        :order_id, :product_id, NULL, :component_code, :component_name,
                        :component_type, :amount, :paid_amount, :refunded_amount, :revenue_included,
                        :commission_included, :refundable, :payable_required, :payable_type, :payable_status,
                        :payout_limit, :payout_count, :payout_status, :last_paid_at, :owner_id,
                        CAST(:snapshot_json AS JSONB), FALSE, 1, 1, :remark
                    )
                    RETURNING id
                    """
                ),
                payload,
            ).scalar_one()
        )
        fee_item_ids[str(payload["component_code"])] = item_id
        return item_id
    payload["id"] = existing_id
    target.execute(
        text(
            """
            UPDATE c_order_fee_items
            SET order_id = :order_id,
                product_id = :product_id,
                component_name = :component_name,
                component_type = :component_type,
                amount = :amount,
                paid_amount = :paid_amount,
                refunded_amount = :refunded_amount,
                revenue_included = :revenue_included,
                commission_included = :commission_included,
                refundable = :refundable,
                payable_required = :payable_required,
                payable_type = :payable_type,
                payable_status = :payable_status,
                payout_limit = :payout_limit,
                payout_count = :payout_count,
                payout_status = :payout_status,
                last_paid_at = :last_paid_at,
                owner_id = :owner_id,
                snapshot_json = CAST(:snapshot_json AS JSONB),
                is_deleted = FALSE,
                updated_by = 1,
                updated_at = NOW(),
                remark = :remark
            WHERE id = :id
            """
        ),
        payload,
    )
    return int(existing_id)


def _upsert_payment_record(target: Connection, row: dict[str, Any], order: dict[str, Any]) -> str:
    """Create or update one payment record from a legacy cost row."""
    legacy_id = _safe_int(row.get("id"))
    payment_no = _legacy_no("CPLEG", legacy_id)
    payload = {
        "payment_no": payment_no,
        "order_id": order["id"],
        "target_id": order["id"],
        "target_no": order["order_no"],
        "customer_id": order["customer_id"],
        "owner_id": order.get("owner_id"),
        "amount": _paid_amount(row),
        "pay_method": _pay_method(row),
        "transaction_no": f"LEGACY-COST-{legacy_id}",
        "paid_at": _payment_time(row),
        "remark": f"旧系统 costs 收款迁移，legacy_cost_id={legacy_id}",
    }
    target.execute(
        text(
            """
            INSERT INTO c_payment_records (
                payment_no, order_id, target_type, target_id, target_no, customer_id,
                owner_id, amount, pay_method, transaction_no, paid_at, status,
                is_deleted, created_by, updated_by, remark
            )
            VALUES (
                :payment_no, :order_id, 'C_ORDER', :target_id, :target_no, :customer_id,
                :owner_id, :amount, :pay_method, :transaction_no, :paid_at, 'PAID',
                FALSE, 1, 1, :remark
            )
            ON CONFLICT (payment_no) DO UPDATE
            SET order_id = EXCLUDED.order_id,
                target_type = EXCLUDED.target_type,
                target_id = EXCLUDED.target_id,
                target_no = EXCLUDED.target_no,
                customer_id = EXCLUDED.customer_id,
                owner_id = EXCLUDED.owner_id,
                amount = EXCLUDED.amount,
                pay_method = EXCLUDED.pay_method,
                transaction_no = EXCLUDED.transaction_no,
                paid_at = EXCLUDED.paid_at,
                status = 'PAID',
                is_deleted = FALSE,
                updated_by = 1,
                updated_at = NOW(),
                remark = EXCLUDED.remark
            """
        ),
        payload,
    )
    return payment_no


def _upsert_income_ledger(
    target: Connection,
    row: dict[str, Any],
    order: dict[str, Any],
    payment_no: str,
    receipt_account_id: int | None,
) -> str:
    """Create or update one income ledger from a legacy cost row."""
    legacy_id = _safe_int(row.get("id"))
    amount = _paid_amount(row)
    confirmed = _safe_int(row.get("is_check")) == 1
    return _upsert_ledger(
        target,
        {
            "ledger_no": _legacy_no("FLLEGI", legacy_id),
            "direction": "INCOME",
            "amount": amount,
            "occurred_at": _payment_time(row),
            "biz_type": "LEGACY_STUDENT_COST_INCOME",
            "source_table": "legacy_costs",
            "source_id": legacy_id,
            "source_no": payment_no,
            "counterparty_type": "STUDENT",
            "counterparty_id": order.get("student_id"),
            "counterparty_name": order.get("customer_name"),
            "student_id": order.get("student_id"),
            "customer_id": order.get("customer_id"),
            "order_id": order.get("id"),
            "channel_id": order.get("channel_id"),
            "pay_method": _pay_method(row),
            "pay_channel": "LEGACY",
            "account_name": _clean_text(row.get("account_name")),
            "account_no_masked": _legacy_no("LEGACYACCOUNT", receipt_account_id) if receipt_account_id else None,
            "transaction_no": f"LEGACY-COST-{legacy_id}",
            "match_status": "CONFIRMED" if confirmed else "UNMATCHED",
            "confirm_status": "CONFIRMED" if confirmed else "PENDING",
            "settled_amount": amount if confirmed else Decimal("0"),
            "unsettled_amount": Decimal("0") if confirmed else amount,
            "raw_payload": _json_dumps(_legacy_snapshot(row)),
            "owner_id": order.get("owner_id"),
            "remark": f"旧系统费用收款流水，legacy_cost_id={legacy_id}",
        },
    )


def _upsert_refund_application(target: Connection, row: dict[str, Any], order: dict[str, Any]) -> str:
    """Create or update one completed refund application from a legacy cost row."""
    legacy_id = _safe_int(row.get("id"))
    application_no = _legacy_no("RFLEG", legacy_id)
    refund_amount = _amount(row.get("refund_money"))
    payload = {
        "application_no": application_no,
        "order_id": order["id"],
        "order_no": order["order_no"],
        "student_id": order.get("student_id"),
        "customer_id": order.get("customer_id"),
        "owner_id": order.get("owner_id"),
        "refund_amount": refund_amount,
        "paid_amount": _paid_amount(row),
        "refund_reason": f"旧系统费用退费迁移，legacy_cost_id={legacy_id}",
        "finance_processed_at": _refund_time(row),
        "source_snapshot": _json_dumps(_legacy_snapshot(row)),
    }
    target.execute(
        text(
            """
            INSERT INTO finance_refund_applications (
                application_no, refund_biz_type, order_id, order_no, student_id, customer_id,
                owner_id, refund_source_type, refund_method, refund_amount, refundable_amount,
                paid_amount, refund_reason, convert_to_refund_student, approval_status,
                refund_status, payment_status, finance_processed_at, finance_processor_id,
                source_snapshot, is_deleted, created_by, updated_by, remark
            )
            VALUES (
                :application_no, 'C_ORDER', :order_id, :order_no, :student_id, :customer_id,
                :owner_id, 'LEGACY_COST', 'LEGACY_MANUAL', :refund_amount, :refund_amount,
                :paid_amount, :refund_reason, FALSE, 'APPROVED',
                'REFUND_SUCCESS', 'PAID', :finance_processed_at, 1,
                CAST(:source_snapshot AS JSONB), FALSE, 1, 1, :refund_reason
            )
            ON CONFLICT (application_no) DO UPDATE
            SET order_id = EXCLUDED.order_id,
                order_no = EXCLUDED.order_no,
                student_id = EXCLUDED.student_id,
                customer_id = EXCLUDED.customer_id,
                owner_id = EXCLUDED.owner_id,
                refund_amount = EXCLUDED.refund_amount,
                refundable_amount = EXCLUDED.refundable_amount,
                paid_amount = EXCLUDED.paid_amount,
                refund_reason = EXCLUDED.refund_reason,
                approval_status = 'APPROVED',
                refund_status = 'REFUND_SUCCESS',
                payment_status = 'PAID',
                finance_processed_at = EXCLUDED.finance_processed_at,
                source_snapshot = EXCLUDED.source_snapshot,
                is_deleted = FALSE,
                updated_by = 1,
                updated_at = NOW(),
                remark = EXCLUDED.remark
            """
        ),
        payload,
    )
    return application_no


def _upsert_refund_ledger(target: Connection, row: dict[str, Any], order: dict[str, Any], application_no: str) -> str:
    """Create or update one refund expense ledger from a legacy cost row."""
    legacy_id = _safe_int(row.get("id"))
    amount = _amount(row.get("refund_money"))
    return _upsert_ledger(
        target,
        {
            "ledger_no": _legacy_no("FLLEGR", legacy_id),
            "direction": "EXPENSE",
            "amount": amount,
            "occurred_at": _refund_time(row),
            "biz_type": "LEGACY_STUDENT_COST_REFUND",
            "source_table": "finance_refund_applications",
            "source_id": legacy_id,
            "source_no": application_no,
            "counterparty_type": "STUDENT",
            "counterparty_id": order.get("student_id"),
            "counterparty_name": order.get("customer_name"),
            "student_id": order.get("student_id"),
            "customer_id": order.get("customer_id"),
            "order_id": order.get("id"),
            "channel_id": order.get("channel_id"),
            "pay_method": "LEGACY_MANUAL",
            "pay_channel": "LEGACY",
            "account_name": order.get("customer_name"),
            "account_no_masked": None,
            "transaction_no": f"LEGACY-COST-REFUND-{legacy_id}",
            "match_status": "CONFIRMED",
            "confirm_status": "CONFIRMED",
            "settled_amount": amount,
            "unsettled_amount": Decimal("0"),
            "raw_payload": _json_dumps(_legacy_snapshot(row)),
            "owner_id": order.get("owner_id"),
            "remark": f"旧系统费用退费流水，legacy_cost_id={legacy_id}",
        },
    )


def _upsert_payout_ledger(target: Connection, row: dict[str, Any], order: dict[str, Any]) -> str:
    """Create or update one legacy payout ledger from a paid-out cost row."""
    legacy_id = _safe_int(row.get("id"))
    amount = _amount(row.get("pay_money"))
    component_type, component_name = _component_for_cost(row)
    return _upsert_ledger(
        target,
        {
            "ledger_no": _legacy_no("FLLEGP", legacy_id),
            "direction": "EXPENSE",
            "amount": amount,
            "occurred_at": _payout_time(row),
            "biz_type": "LEGACY_APPRAISAL_FEE_PAYOUT" if component_type == "APPRAISAL_FEE" else "LEGACY_COST_PAYOUT",
            "source_table": "legacy_costs",
            "source_id": legacy_id,
            "source_no": _legacy_no("LEGACYCOST", legacy_id),
            "counterparty_type": "APPRAISAL_ORG" if component_type == "APPRAISAL_FEE" else "LEGACY_PAYEE",
            "counterparty_id": None,
            "counterparty_name": component_name,
            "student_id": order.get("student_id"),
            "customer_id": order.get("customer_id"),
            "order_id": order.get("id"),
            "channel_id": order.get("channel_id"),
            "pay_method": "LEGACY_MANUAL",
            "pay_channel": "LEGACY",
            "account_name": component_name,
            "account_no_masked": None,
            "transaction_no": f"LEGACY-COST-PAYOUT-{legacy_id}",
            "match_status": "CONFIRMED",
            "confirm_status": "CONFIRMED",
            "settled_amount": amount,
            "unsettled_amount": Decimal("0"),
            "raw_payload": _json_dumps(_legacy_snapshot(row)),
            "owner_id": order.get("owner_id"),
            "remark": f"旧系统费用支出流水，legacy_cost_id={legacy_id}",
        },
    )


def _upsert_ledger(target: Connection, payload: dict[str, Any]) -> str:
    """Create or update one finance fund ledger by deterministic ledger number."""
    target.execute(
        text(
            """
            INSERT INTO finance_fund_ledgers (
                ledger_no, direction, amount, occurred_at, biz_type, source_table,
                source_id, source_no, counterparty_type, counterparty_id, counterparty_name,
                student_id, customer_id, order_id, channel_id, pay_method, pay_channel,
                account_name, account_no_masked, transaction_no, match_status, confirm_status,
                settled_amount, unsettled_amount, raw_payload, owner_id, is_deleted,
                created_by, updated_by, remark
            )
            VALUES (
                :ledger_no, :direction, :amount, :occurred_at, :biz_type, :source_table,
                :source_id, :source_no, :counterparty_type, :counterparty_id, :counterparty_name,
                :student_id, :customer_id, :order_id, :channel_id, :pay_method, :pay_channel,
                :account_name, :account_no_masked, :transaction_no, :match_status, :confirm_status,
                :settled_amount, :unsettled_amount, CAST(:raw_payload AS JSONB), :owner_id, FALSE,
                1, 1, :remark
            )
            ON CONFLICT (ledger_no) DO UPDATE
            SET direction = EXCLUDED.direction,
                amount = EXCLUDED.amount,
                occurred_at = EXCLUDED.occurred_at,
                biz_type = EXCLUDED.biz_type,
                source_table = EXCLUDED.source_table,
                source_id = EXCLUDED.source_id,
                source_no = EXCLUDED.source_no,
                counterparty_type = EXCLUDED.counterparty_type,
                counterparty_id = EXCLUDED.counterparty_id,
                counterparty_name = EXCLUDED.counterparty_name,
                student_id = EXCLUDED.student_id,
                customer_id = EXCLUDED.customer_id,
                order_id = EXCLUDED.order_id,
                channel_id = EXCLUDED.channel_id,
                pay_method = EXCLUDED.pay_method,
                pay_channel = EXCLUDED.pay_channel,
                account_name = EXCLUDED.account_name,
                account_no_masked = EXCLUDED.account_no_masked,
                transaction_no = EXCLUDED.transaction_no,
                match_status = EXCLUDED.match_status,
                confirm_status = EXCLUDED.confirm_status,
                settled_amount = EXCLUDED.settled_amount,
                unsettled_amount = EXCLUDED.unsettled_amount,
                raw_payload = EXCLUDED.raw_payload,
                owner_id = EXCLUDED.owner_id,
                is_deleted = FALSE,
                updated_by = 1,
                updated_at = NOW(),
                remark = EXCLUDED.remark
            """
        ),
        payload,
    )
    return str(payload["ledger_no"])


def _recalculate_orders(target: Connection, order_ids: set[int]) -> int:
    """Recalculate order amount snapshots for affected orders in one batched statement."""
    if not order_ids:
        return 0
    result = target.execute(
        _statement(
            """
            WITH fee_stats AS (
                SELECT
                    order_id,
                    COALESCE(SUM(amount), 0) AS amount,
                    COALESCE(SUM(paid_amount), 0) AS paid_amount,
                    COALESCE(SUM(refunded_amount), 0) AS refunded_amount,
                    MAX(last_paid_at) AS last_paid_at,
                    COALESCE(SUM(CASE WHEN revenue_included THEN amount ELSE 0 END), 0) AS revenue_amount,
                    COALESCE(SUM(CASE WHEN commission_included THEN amount ELSE 0 END), 0) AS commission_base_amount,
                    COALESCE(SUM(CASE WHEN component_type = 'APPRAISAL_FEE' THEN amount ELSE 0 END), 0) AS appraisal_amount,
                    COALESCE(SUM(CASE WHEN component_type <> 'APPRAISAL_FEE' THEN amount ELSE 0 END), 0) AS non_appraisal_amount
                FROM c_order_fee_items
                WHERE order_id IN :ids
                  AND is_deleted = FALSE
                  AND component_code LIKE 'LEGACYCOST%'
                GROUP BY order_id
            ),
            normalized AS (
                SELECT
                    order_id,
                    CASE
                        WHEN paid_amount > 0
                         AND paid_amount < amount
                         AND appraisal_amount > 0
                         AND paid_amount >= non_appraisal_amount THEN paid_amount
                        ELSE amount
                    END AS amount,
                    paid_amount,
                    refunded_amount,
                    last_paid_at,
                    revenue_amount,
                    commission_base_amount
                FROM fee_stats
            ),
            final_stats AS (
                SELECT
                    order_id,
                    amount,
                    paid_amount,
                    refunded_amount,
                    GREATEST(amount - paid_amount, 0) AS unpaid_amount,
                    revenue_amount,
                    commission_base_amount,
                    last_paid_at,
                    CASE
                        WHEN amount <= 0 THEN 'FREE_SERVICE'
                        WHEN paid_amount <= 0 THEN 'UNPAID'
                        WHEN paid_amount >= amount THEN 'PAID'
                        ELSE 'PARTIAL_PAID'
                    END AS payment_status,
                    CASE
                        WHEN amount <= 0 THEN 'FREE_SERVICE'
                        WHEN paid_amount <= 0 THEN 'PENDING_PAY'
                        WHEN paid_amount >= amount THEN 'PAID'
                        ELSE 'PARTIAL_PAID'
                    END AS status,
                    CASE
                        WHEN refunded_amount >= paid_amount AND paid_amount > 0 THEN 'REFUNDED'
                        WHEN refunded_amount > 0 THEN 'PARTIAL_REFUNDED'
                        ELSE 'NONE'
                    END AS refund_status
                FROM normalized
            )
            UPDATE c_orders o
            SET amount = fs.amount,
                receivable_amount = fs.amount,
                paid_amount = fs.paid_amount,
                refunded_amount = fs.refunded_amount,
                unpaid_amount = fs.unpaid_amount,
                revenue_amount = fs.revenue_amount,
                commission_base_amount = fs.commission_base_amount,
                payment_status = fs.payment_status,
                status = fs.status,
                refund_status = fs.refund_status,
                paid_at = fs.last_paid_at::TEXT,
                updated_by = 1,
                updated_at = NOW()
            FROM final_stats fs
            WHERE o.id = fs.order_id
            """
        ),
        {"ids": sorted(order_ids)},
    )
    return int(result.rowcount or 0)


def _recalculate_order(target: Connection, order_id: int) -> None:
    """Recalculate one order amount snapshot from migrated legacy cost rows."""
    row = target.execute(
        text(
            """
            SELECT
                COALESCE(SUM(amount), 0) AS amount,
                COALESCE(SUM(paid_amount), 0) AS paid_amount,
                COALESCE(SUM(refunded_amount), 0) AS refunded_amount,
                MAX(last_paid_at) AS last_paid_at,
                COALESCE(SUM(CASE WHEN revenue_included THEN amount ELSE 0 END), 0) AS revenue_amount,
                COALESCE(SUM(CASE WHEN commission_included THEN amount ELSE 0 END), 0) AS commission_base_amount,
                COALESCE(SUM(CASE WHEN component_type = 'APPRAISAL_FEE' THEN amount ELSE 0 END), 0) AS appraisal_amount,
                COALESCE(SUM(CASE WHEN component_type <> 'APPRAISAL_FEE' THEN amount ELSE 0 END), 0) AS non_appraisal_amount
            FROM c_order_fee_items
            WHERE order_id = :order_id
              AND is_deleted = FALSE
              AND component_code LIKE 'LEGACYCOST%'
            """
        ),
        {"order_id": order_id},
    ).mappings().one()
    amount = _amount(row.get("amount"))
    paid_amount = _amount(row.get("paid_amount"))
    refunded_amount = _amount(row.get("refunded_amount"))
    appraisal_amount = _amount(row.get("appraisal_amount"))
    non_appraisal_amount = _amount(row.get("non_appraisal_amount"))
    if Decimal("0") < paid_amount < amount and appraisal_amount > 0 and paid_amount >= non_appraisal_amount:
        amount = paid_amount
    unpaid_amount = max(amount - paid_amount, Decimal("0"))
    if amount <= 0:
        payment_status = "FREE_SERVICE"
        status = "FREE_SERVICE"
    elif paid_amount <= 0:
        payment_status = "UNPAID"
        status = "PENDING_PAY"
    elif paid_amount >= amount:
        payment_status = "PAID"
        status = "PAID"
    else:
        payment_status = "PARTIAL_PAID"
        status = "PARTIAL_PAID"
    refund_status = "REFUNDED" if refunded_amount >= paid_amount and paid_amount > 0 else ("PARTIAL_REFUNDED" if refunded_amount > 0 else "NONE")
    target.execute(
        text(
            """
            UPDATE c_orders
            SET amount = :amount,
                receivable_amount = :amount,
                paid_amount = :paid_amount,
                refunded_amount = :refunded_amount,
                unpaid_amount = :unpaid_amount,
                revenue_amount = :revenue_amount,
                commission_base_amount = :commission_base_amount,
                payment_status = :payment_status,
                status = :status,
                refund_status = :refund_status,
                paid_at = :paid_at,
                updated_by = 1,
                updated_at = NOW()
            WHERE id = :order_id
            """
        ),
        {
            "order_id": order_id,
            "amount": amount,
            "paid_amount": paid_amount,
            "refunded_amount": refunded_amount,
            "unpaid_amount": unpaid_amount,
            "revenue_amount": _amount(row.get("revenue_amount")),
            "commission_base_amount": _amount(row.get("commission_base_amount")),
            "payment_status": payment_status,
            "status": status,
            "refund_status": refund_status,
            "paid_at": _dt_text(row.get("last_paid_at")),
        },
    )
