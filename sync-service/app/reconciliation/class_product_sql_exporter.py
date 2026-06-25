from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app.reconciliation.class_product_migrator import (
    APPRAISAL_FEE_AMOUNT,
    APPRAISAL_FEE_WORK_TYPE_IDS,
    _build_plan_from_data,
    _certificate_name,
    _class_product_names,
    _class_tag_for_name,
    _decimal_or_none,
    _legacy_certificate_code,
    _load_source_data,
    _load_target_dimension_names,
    _product_code,
    _work_direction_code,
    _work_level_code,
    _work_type_code,
)


@dataclass
class ClassProductSqlSummary:
    """Summary counters for one class-product SQL export."""

    mappings: int = 0
    active_classes: int = 0
    target_work_types: int = 0
    target_work_levels: int = 0
    target_work_directions: int = 0
    certificates: int = 0
    products: int = 0
    fee_components: int = 0


def export_class_products_sql(output_path: str | None = None) -> tuple[Path, ClassProductSqlSummary]:
    """Export a clean class-product rebuild SQL file."""
    data = _load_source_data()
    plan = _build_plan_from_data(data)
    output = (
        Path(output_path)
        if output_path
        else Path("rb_local") / f"class_product_migration_{datetime.now():%Y%m%d_%H%M%S}.sql"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    lines, summary = _build_sql_lines(plan)
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output, summary


def _sql_literal(value: object | None) -> str:
    """Render one Python value as a PostgreSQL SQL literal."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int):
        return str(value)
    text_value = str(value).replace("'", "''")
    return f"'{text_value}'"


def _build_sql_lines(plan: dict[str, object]) -> tuple[list[str], ClassProductSqlSummary]:
    """Build the SQL statements for a clean class-product rebuild."""
    names = _load_target_dimension_names(plan)
    product_names = _class_product_names(plan)
    classes = list(plan["classes"])  # type: ignore[assignment]
    target_tuples = sorted(plan["target_tuples"], key=lambda item: (item[0], item[1] or 0, item[2] or 0))  # type: ignore[arg-type]

    lines = [
        "-- 班级产品与证书迁移离线 SQL",
        "-- 生成方式：PYTHONPATH=sync-service python sync-service/app/main.py sync-class-products",
        f"-- 生成时间：{datetime.now():%Y-%m-%d %H:%M:%S}",
        "-- 执行方式：psql -v ON_ERROR_STOP=1 -f <file>",
        "",
        "BEGIN;",
        "SET LOCAL client_min_messages = warning;",
        "",
        "TRUNCATE TABLE course_product_skus, course_product_fee_components, course_products, course_sku_certificates, course_skus, certificates, work_directions, work_levels, work_types CASCADE;",
        "",
    ]

    active_type_ids = sorted(plan["target_type_ids"])  # type: ignore[arg-type]
    active_level_ids = sorted(plan["target_level_ids"])  # type: ignore[arg-type]
    active_direction_ids = sorted(plan["target_direction_ids"])  # type: ignore[arg-type]

    for sort, legacy_id in enumerate(active_type_ids, start=1):
        source = plan["work_types"][legacy_id]  # type: ignore[index]
        lines.append(
            "INSERT INTO work_types (id, code, name, sort, status, is_deleted, created_by, updated_by) VALUES "
            f"({_sql_literal(legacy_id)}, {_sql_literal(_work_type_code(legacy_id))}, "
            f"{_sql_literal(source['name'])}, {_sql_literal(sort)}, 'ACTIVE', FALSE, 1, 1);"
        )
    lines.append("")
    for sort, legacy_id in enumerate(active_level_ids, start=1):
        source = plan["work_levels"][legacy_id]  # type: ignore[index]
        lines.append(
            "INSERT INTO work_levels (id, work_type_id, code, name, sort, status, is_deleted, created_by, updated_by) VALUES "
            f"({_sql_literal(legacy_id)}, {_sql_literal(source['word_class_id'])}, {_sql_literal(_work_level_code(legacy_id))}, "
            f"{_sql_literal(source['name'])}, {_sql_literal(sort)}, 'ACTIVE', FALSE, 1, 1);"
        )
    lines.append("")
    for sort, legacy_id in enumerate(active_direction_ids, start=1):
        source = plan["work_directions"][legacy_id]  # type: ignore[index]
        lines.append(
            "INSERT INTO work_directions (id, work_type_id, work_level_id, code, name, short_name, sort, status, is_deleted, created_by, updated_by) VALUES "
            f"({_sql_literal(legacy_id)}, {_sql_literal(source['word_class_id'])}, {_sql_literal(source.get('card_level_class_id'))}, "
            f"{_sql_literal(_work_direction_code(legacy_id))}, {_sql_literal(source['name'])}, {_sql_literal(source.get('short_name'))}, "
            f"{_sql_literal(sort)}, 'ACTIVE', FALSE, 1, 1);"
        )
    lines.append("")

    certificate_map: dict[tuple[int, int | None, int | None], int] = {}
    for certificate_id, target_tuple in enumerate(target_tuples, start=1):
        work_type_id, level_id, direction_id = target_tuple
        certificate_map[target_tuple] = certificate_id
        certificate_name = _certificate_name(names[target_tuple])
        lines.append(
            "INSERT INTO certificates (id, certificate_name, certificate_code, certificate_category, work_type_id, work_level_id, work_direction_id, renewal_required, status, description, is_deleted, created_by, updated_by, remark) VALUES "
                f"({_sql_literal(certificate_id)}, {_sql_literal(certificate_name)}, {_sql_literal(f'ZS{certificate_id:06d}')}, NULL, "
                f"{_sql_literal(work_type_id)}, {_sql_literal(level_id)}, {_sql_literal(direction_id)}, FALSE, 'ACTIVE', NULL, FALSE, 1, 1, {_sql_literal('由老班级迁移配置自动生成')});"
        )
    lines.append("")

    class_ids: list[int] = []
    fee_component_ids: list[int] = []
    for mapping in plan["mappings"]:  # type: ignore[assignment]
        target_tuple = (
            mapping["target"]["workTypeLegacyId"],
            mapping["target"].get("levelLegacyId"),
            mapping["target"].get("directionLegacyId"),
        )
        certificate_id = certificate_map[target_tuple]
        for class_id in mapping["classIds"]:
            product_id = int(class_id)
            class_ids.append(product_id)
            legacy_class = next(item for item in classes if item["id"] == class_id)
            name_info = product_names[int(class_id)]
            lines.append(
                "INSERT INTO course_products (id, product_code, product_name, certificate_id, product_type, class_tag, class_rule_id, legacy_class_id, sales_channel, sale_price, original_price, is_agreement_price, validity_type, validity_days, sale_scope, delivery_summary, status, owner_id, is_deleted, created_by, updated_by, remark, created_at, updated_at) VALUES "
                f"({_sql_literal(product_id)}, {_sql_literal(_product_code(product_id))}, {_sql_literal(name_info['product_name'])}, "
                f"{_sql_literal(certificate_id)}, 'STANDARD_CLASS', {_sql_literal(_class_tag_for_name(name_info['base_name']))}, "
                f"{_sql_literal(legacy_class.get('class_rule_id'))}, {_sql_literal(class_id)}, 'TO_C', "
                f"{_sql_literal(_decimal_or_none(legacy_class.get('money')))}, {_sql_literal(_decimal_or_none(legacy_class.get('money')))}, FALSE, NULL, NULL, "
                f"{_sql_literal('[]')}, {_sql_literal('历史班级迁移产品')}, 'ON_SHELF', NULL, FALSE, 1, 1, {_sql_literal('由老系统班级迁移生成')}, "
                f"COALESCE({_sql_literal(legacy_class.get('created_at'))}::timestamp, NOW()), COALESCE({_sql_literal(legacy_class.get('updated_at') or legacy_class.get('created_at'))}::timestamp, NOW()));"
            )
            if int(target_tuple[0]) in APPRAISAL_FEE_WORK_TYPE_IDS:
                fee_component_id = len(fee_component_ids) + 1
                fee_component_ids.append(fee_component_id)
                lines.append(
                    "INSERT INTO course_product_fee_components (id, product_id, component_code, component_name, component_type, amount, pricing_mode, revenue_included, commission_included, refundable, payable_required, payable_type, payout_limit, sort, status, is_deleted, created_by, updated_by, remark, created_at, updated_at) VALUES "
                    f"({_sql_literal(fee_component_id)}, {_sql_literal(product_id)}, {_sql_literal(f'LEGACYAPPRAISALFEE{product_id:06d}')}, "
                    f"{_sql_literal('鉴定费')}, 'APPRAISAL_FEE', {_sql_literal(APPRAISAL_FEE_AMOUNT)}, 'MANUAL', FALSE, FALSE, TRUE, TRUE, 'APPRAISAL_FEE', 1, 2, 'ACTIVE', FALSE, 1, 1, "
                    f"{_sql_literal('消防设施操作员迁移自动补充鉴定费')}, "
                    f"COALESCE({_sql_literal(legacy_class.get('created_at'))}::timestamp, NOW()), COALESCE({_sql_literal(legacy_class.get('updated_at') or legacy_class.get('created_at'))}::timestamp, NOW()));"
                )
    max_work_type_id = max(active_type_ids, default=1)
    max_work_level_id = max(active_level_ids, default=1)
    max_work_direction_id = max(active_direction_ids, default=1)
    max_certificate_id = len(target_tuples) or 1
    max_product_id = max(class_ids, default=1)
    max_fee_component_id = max(fee_component_ids, default=1)
    lines.extend(
        [
            "",
            "SELECT setval(pg_get_serial_sequence('work_types', 'id'), GREATEST(%d, 1), true);" % max_work_type_id,
            "SELECT setval(pg_get_serial_sequence('work_levels', 'id'), GREATEST(%d, 1), true);" % max_work_level_id,
            "SELECT setval(pg_get_serial_sequence('work_directions', 'id'), GREATEST(%d, 1), true);" % max_work_direction_id,
            "SELECT setval(pg_get_serial_sequence('certificates', 'id'), GREATEST(%d, 1), true);" % max_certificate_id,
            "SELECT setval(pg_get_serial_sequence('course_products', 'id'), GREATEST(%d, 1), true);" % max_product_id,
            "SELECT setval(pg_get_serial_sequence('course_product_fee_components', 'id'), GREATEST(%d, 1), true);" % max_fee_component_id,
            "",
            "COMMIT;",
            "",
        ]
    )
    return (
        lines,
        ClassProductSqlSummary(
            mappings=len(plan["mappings"]),  # type: ignore[arg-type]
            active_classes=len(classes),
            target_work_types=len(active_type_ids),
            target_work_levels=len(active_level_ids),
            target_work_directions=len(active_direction_ids),
            certificates=len(target_tuples),
            products=len(class_ids),
            fee_components=len(fee_component_ids),
        ),
    )
