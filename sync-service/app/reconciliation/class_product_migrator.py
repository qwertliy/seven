import json
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection

from app.config import get_settings


SYNC_ROOT = Path(__file__).resolve().parents[2]
JSON_ROOT = SYNC_ROOT / "json"
PRODUCT_CODE_PREFIX = "TC"
PRODUCT_CODE_DIGITS = 6
APPRAISAL_FEE_WORK_TYPE_IDS = {29}
APPRAISAL_FEE_AMOUNT = Decimal("295.00")

WORK_TYPE_NAME_OVERRIDES = {
    41: "特种设备",
}

WORK_DIRECTION_NAME_OVERRIDES = {
    27: "监控",
    28: "维保",
    29: "监控",
    43: "监控",
    44: "维保",
    46: "监控",
    47: "维保",
    48: "监控",
    49: "监控",
    89: "维保",
    90: "监控",
}


@dataclass
class ClassProductMigrationSummary:
    """Summary counters for one class product migration run."""

    mappings: int = 0
    active_classes: int = 0
    target_work_types: int = 0
    target_work_levels: int = 0
    target_work_directions: int = 0
    work_types_upserted: int = 0
    work_levels_upserted: int = 0
    work_directions_upserted: int = 0
    certificates_upserted: int = 0
    products_upserted: int = 0
    missing_products: int = 0


def print_class_product_plan() -> None:
    """Print a source-data plan for class-to-product migration."""
    plan = build_class_product_plan()
    print("Legacy class product migration plan:")
    print(f"- mappings: {plan.mappings}")
    print(f"- active classes: {plan.active_classes}")
    print(f"- target work types: {plan.target_work_types}")
    print(f"- target work levels: {plan.target_work_levels}")
    print(f"- target work directions: {plan.target_work_directions}")


def sync_class_products() -> ClassProductMigrationSummary:
    """Sync clean dimensions, certificates and products from local JSON files."""
    data = _load_source_data()
    plan = _build_plan_from_data(data)
    settings = get_settings()
    target_engine = create_engine(settings.target_postgres_url, future=True)

    with target_engine.begin() as connection:
        _ensure_course_product_columns(connection)
        _deactivate_non_target_dimensions(connection, plan)
        work_type_map = _upsert_work_types(connection, plan)
        work_level_map = _upsert_work_levels(connection, plan, work_type_map)
        work_direction_map = _upsert_work_directions(connection, plan, work_type_map, work_level_map)
        certificate_map = _upsert_certificates(connection, plan, work_type_map, work_level_map, work_direction_map)
        _deactivate_legacy_migration_products_on_inactive_certificates(connection)
        _upsert_course_products(connection, plan, certificate_map)

    return ClassProductMigrationSummary(
        mappings=len(plan["mappings"]),
        active_classes=len(plan["classes"]),
        target_work_types=len(plan["target_type_ids"]),
        target_work_levels=len(plan["target_level_ids"]),
        target_work_directions=len(plan["target_direction_ids"]),
        work_types_upserted=len(work_type_map),
        work_levels_upserted=len(work_level_map),
        work_directions_upserted=len(work_direction_map),
        certificates_upserted=len(certificate_map),
        products_upserted=len(plan["classes"]),
    )


def build_class_product_plan() -> ClassProductMigrationSummary:
    """Build and validate the local JSON migration plan without writing data."""
    data = _load_source_data()
    plan = _build_plan_from_data(data)
    return ClassProductMigrationSummary(
        mappings=len(plan["mappings"]),
        active_classes=len(plan["classes"]),
        target_work_types=len(plan["target_type_ids"]),
        target_work_levels=len(plan["target_level_ids"]),
        target_work_directions=len(plan["target_direction_ids"]),
    )


def _load_json(filename: str) -> list[dict[str, Any]] | dict[str, Any]:
    """Load one JSON file from sync-service/json."""
    return json.loads((JSON_ROOT / filename).read_text(encoding="utf-8"))


def _load_source_data() -> dict[str, Any]:
    """Load all local JSON source data used by class product migration."""
    return {
        "work_types": _load_json("word_class.json"),
        "work_levels": _load_json("card_level_class.json"),
        "work_directions": _load_json("word_direction_class.json"),
        "classes": _load_json("class_class.json"),
        "mapping_config": _load_json("class_dimension_mapping.json"),
    }


def _is_active_source(item: dict[str, Any]) -> bool:
    """Return whether one legacy JSON row is active and not deleted."""
    return item.get("status") == 1 and item.get("deleted_at") is None


def _build_plan_from_data(data: dict[str, Any]) -> dict[str, Any]:
    """Validate source JSON data and return a normalized migration plan."""
    work_types = {item["id"]: item for item in data["work_types"] if _is_active_source(item)}
    work_levels = {item["id"]: item for item in data["work_levels"] if _is_active_source(item)}
    work_directions = {item["id"]: item for item in data["work_directions"] if _is_active_source(item)}
    classes = [item for item in data["classes"] if item.get("deleted_at") is None]
    mappings = data["mapping_config"].get("mappings", [])
    mapping_by_old = {
        (
            item["old"]["workTypeLegacyId"],
            item["old"]["levelLegacyId"],
            item["old"]["directionLegacyId"],
        ): item
        for item in mappings
    }

    missing_mapping_class_ids = [
        item["id"]
        for item in classes
        if (
            item["word_class_id"],
            item["card_level_class_id"],
            item["word_direction_class_id"],
        )
        not in mapping_by_old
    ]
    if missing_mapping_class_ids:
        raise RuntimeError(f"class_dimension_mapping missing class ids: {missing_mapping_class_ids}")

    target_tuples = {
        (
            item["target"]["workTypeLegacyId"],
            item["target"].get("levelLegacyId"),
            item["target"].get("directionLegacyId"),
        )
        for item in mappings
    }
    target_type_ids = {item[0] for item in target_tuples}
    target_level_ids = {item[1] for item in target_tuples if item[1] is not None}
    target_direction_ids = {item[2] for item in target_tuples if item[2] is not None}

    _ensure_source_ids_exist("work type", target_type_ids, work_types)
    _ensure_source_ids_exist("work level", target_level_ids, work_levels)
    _ensure_source_ids_exist("work direction", target_direction_ids, work_directions)

    return {
        "work_types": work_types,
        "work_levels": work_levels,
        "work_directions": work_directions,
        "classes": classes,
        "mappings": mappings,
        "mapping_by_old": mapping_by_old,
        "target_tuples": target_tuples,
        "target_type_ids": target_type_ids,
        "target_level_ids": target_level_ids,
        "target_direction_ids": target_direction_ids,
    }


def _ensure_source_ids_exist(label: str, ids: set[int], rows: dict[int, dict[str, Any]]) -> None:
    """Raise when a configured target id is missing from active source JSON rows."""
    missing_ids = sorted(ids - set(rows))
    if missing_ids:
        raise RuntimeError(f"target {label} ids missing in active JSON source: {missing_ids}")


def _ensure_course_product_columns(connection: Connection) -> None:
    """Ensure course_products has legacy class fields when Alembic has not run yet."""
    connection.execute(text("ALTER TABLE course_products ADD COLUMN IF NOT EXISTS class_rule_id INTEGER"))
    connection.execute(text("ALTER TABLE course_products ADD COLUMN IF NOT EXISTS legacy_class_id INTEGER"))
    connection.execute(text("COMMENT ON COLUMN course_products.legacy_class_id IS '旧系统class_class_id'"))
    connection.execute(
        text("CREATE INDEX IF NOT EXISTS ix_course_products_class_rule_id ON course_products (class_rule_id)")
    )
    connection.execute(
        text("CREATE INDEX IF NOT EXISTS ix_course_products_legacy_class_id ON course_products (legacy_class_id)")
    )


def _product_code(product_id: int) -> str:
    """Build the readable course product code from the product primary key."""
    return f"{PRODUCT_CODE_PREFIX}{int(product_id) % (10**PRODUCT_CODE_DIGITS):0{PRODUCT_CODE_DIGITS}d}"


def _business_code(prefix: str, item_id: int) -> str:
    """Build a readable fixed-width business code from one primary key."""
    return f"{prefix}{int(item_id) % (10**PRODUCT_CODE_DIGITS):0{PRODUCT_CODE_DIGITS}d}"


def _work_type_code(item_id: int) -> str:
    """Build the readable work type code."""
    return _business_code("GZ", item_id)


def _work_level_code(item_id: int) -> str:
    """Build the readable work level code."""
    return _business_code("DJ", item_id)


def _work_direction_code(item_id: int) -> str:
    """Build the readable work direction code."""
    return _business_code("FX", item_id)


def _certificate_code(certificate_id: int) -> str:
    """Build the readable certificate code."""
    return _business_code("ZS", certificate_id)


def _product_base_name(prefix: str, class_name: str) -> str:
    """Build the base migrated product name before duplicate disambiguation."""
    return _truncate(f"{prefix}-{class_name}", 100)


def _money_label(value: object | None) -> str | None:
    """Format one amount for product name duplicate suffixes."""
    money = _money_key(value)
    if money is None:
        return None
    normalized = money.normalize()
    text_value = format(normalized, "f")
    return f"{text_value}元"


def _product_variant_label(legacy_class: dict[str, Any]) -> str:
    """Build a compact suffix for naturally duplicated legacy class names."""
    labels: list[str] = []
    money_label = _money_label(legacy_class.get("money"))
    if money_label:
        labels.append(money_label)
    class_rule_id = legacy_class.get("class_rule_id")
    if class_rule_id not in (None, "", 0, "0"):
        labels.append(f"规则{class_rule_id}")
    if not labels:
        labels.append(f"班级{legacy_class['id']}")
    return "".join(labels)


def _append_product_variant(base_name: str, label: str) -> str:
    """Append a duplicate-disambiguation label while respecting product name length."""
    suffix = f"（{label}）"
    return f"{base_name[: 100 - len(suffix)]}{suffix}"


def _class_product_names(plan: dict[str, Any]) -> dict[int, dict[str, str]]:
    """Return base and final product names keyed by legacy class id."""
    class_by_id = {item["id"]: item for item in plan["classes"]}
    names = _load_target_dimension_names(plan)
    grouped: dict[tuple[tuple[int, int | None, int | None], str], list[dict[str, Any]]] = {}
    result: dict[int, dict[str, str]] = {}
    for mapping in plan["mappings"]:
        target_tuple = (
            mapping["target"]["workTypeLegacyId"],
            mapping["target"].get("levelLegacyId"),
            mapping["target"].get("directionLegacyId"),
        )
        prefix = _certificate_name(names[target_tuple])
        for class_id in mapping["classIds"]:
            legacy_class = class_by_id[class_id]
            base_name = _product_base_name(prefix, legacy_class["name"])
            grouped.setdefault((target_tuple, base_name), []).append(legacy_class)
            result[int(class_id)] = {"base_name": base_name, "product_name": base_name}

    for (_target_tuple, base_name), legacy_classes in grouped.items():
        if len(legacy_classes) <= 1:
            continue
        used_names: set[str] = set()
        for legacy_class in sorted(legacy_classes, key=lambda item: int(item["id"])):
            label = _product_variant_label(legacy_class)
            product_name = _append_product_variant(base_name, label)
            if product_name in used_names:
                product_name = _append_product_variant(base_name, f"{label}班级{legacy_class['id']}")
            used_names.add(product_name)
            result[int(legacy_class["id"])]["product_name"] = product_name
    return result


def _deactivate_legacy_migration_products_on_inactive_certificates(connection: Connection) -> None:
    """Soft-delete migrated products that still point to inactive or deleted certificates."""
    connection.execute(
        text(
            """
            UPDATE course_products cp
            SET status = 'OFF_SHELF',
                is_deleted = TRUE,
                updated_by = 1,
                updated_at = NOW(),
                remark = '历史迁移产品已由干净证书产品替代'
            FROM certificates c
            WHERE cp.certificate_id = c.id
              AND cp.is_deleted = FALSE
              AND cp.remark = '由老系统班级迁移生成'
              AND (c.is_deleted = TRUE OR c.status <> 'ACTIVE')
            """
        )
    )


def _deactivate_non_target_dimensions(connection: Connection, plan: dict[str, Any]) -> None:
    """Hide dimensions and certificates not used by the clean class product mapping."""
    connection.execute(
        text(
            """
            UPDATE certificates
            SET status = 'DISABLED',
                is_deleted = TRUE,
                updated_by = 1
            WHERE is_deleted = FALSE
            """
        )
    )
    _deactivate_table_by_legacy_ids(connection, "work_directions", plan["target_direction_ids"])
    _deactivate_table_by_legacy_ids(connection, "work_levels", plan["target_level_ids"])
    _deactivate_table_by_legacy_ids(connection, "work_types", plan["target_type_ids"])


def _deactivate_table_by_legacy_ids(connection: Connection, table_name: str, target_ids: set[int]) -> None:
    """Soft-delete rows not present in the target legacy id set."""
    if not target_ids:
        connection.execute(
            text(
                f"""
                UPDATE {table_name}
                SET status = 'DISABLED',
                    is_deleted = TRUE,
                    updated_by = 1
                WHERE is_deleted = FALSE
                """
            )
        )
        return
    connection.execute(
        text(
            f"""
            UPDATE {table_name}
            SET status = 'DISABLED',
                is_deleted = TRUE,
                updated_by = 1
            WHERE is_deleted = FALSE
              AND (legacy_id IS NULL OR legacy_id != ALL(:target_ids))
            """
        ),
        {"target_ids": sorted(target_ids)},
    )


def _upsert_work_types(connection: Connection, plan: dict[str, Any]) -> dict[int, int]:
    """Upsert target work types and return legacy id to target id mapping."""
    result: dict[int, int] = {}
    for sort, legacy_id in enumerate(sorted(plan["target_type_ids"]), start=1):
        source = plan["work_types"][legacy_id]
        payload = {
            "legacy_id": legacy_id,
            "legacy_code": f"LEGACY_TYPE_{legacy_id}",
            "name": WORK_TYPE_NAME_OVERRIDES.get(legacy_id, source["name"]),
            "sort": sort,
        }
        row_id = _find_row_id(connection, "work_types", payload["legacy_id"], payload["name"])
        if row_id is None:
            row_id = int(connection.execute(text("SELECT nextval('work_types_id_seq')")).scalar_one())
            payload["id"] = row_id
            payload["code"] = _work_type_code(row_id)
            connection.execute(
                text(
                    """
                    INSERT INTO work_types (
                        id, legacy_id, code, name, sort, status, is_deleted, created_by, updated_by
                    )
                    VALUES (
                        :id, :legacy_id, :code, :name, :sort, 'ACTIVE', FALSE, 1, 1
                    )
                    """
                ),
                payload,
            )
        else:
            payload["id"] = int(row_id)
            payload["code"] = _work_type_code(int(row_id))
            connection.execute(
                text(
                    """
                    UPDATE work_types
                    SET legacy_id = :legacy_id,
                        code = :code,
                        name = :name,
                        sort = :sort,
                        status = 'ACTIVE',
                        is_deleted = FALSE,
                        updated_by = 1
                    WHERE id = :id
                    """
                ),
                payload,
            )
        result[legacy_id] = row_id
    return result


def _upsert_work_levels(
    connection: Connection,
    plan: dict[str, Any],
    work_type_map: dict[int, int],
) -> dict[int, int]:
    """Upsert target work levels and return legacy id to target id mapping."""
    result: dict[int, int] = {}
    for sort, legacy_id in enumerate(sorted(plan["target_level_ids"]), start=1):
        source = plan["work_levels"][legacy_id]
        work_type_id = work_type_map[source["word_class_id"]]
        payload = {
            "legacy_id": legacy_id,
            "work_type_id": work_type_id,
            "legacy_code": f"LEGACY_LEVEL_{legacy_id}",
            "name": source["name"],
            "sort": sort,
        }
        row_id = _find_work_level_id(connection, payload)
        if row_id is None:
            row_id = int(connection.execute(text("SELECT nextval('work_levels_id_seq')")).scalar_one())
            payload["id"] = row_id
            payload["code"] = _work_level_code(row_id)
            connection.execute(
                text(
                    """
                    INSERT INTO work_levels (
                        id, legacy_id, work_type_id, code, name, sort, status, is_deleted, created_by, updated_by
                    )
                    VALUES (
                        :id, :legacy_id, :work_type_id, :code, :name, :sort, 'ACTIVE', FALSE, 1, 1
                    )
                    """
                ),
                payload,
            )
        else:
            payload["id"] = int(row_id)
            payload["code"] = _work_level_code(int(row_id))
            connection.execute(
                text(
                    """
                    UPDATE work_levels
                    SET legacy_id = :legacy_id,
                        work_type_id = :work_type_id,
                        code = :code,
                        name = :name,
                        sort = :sort,
                        status = 'ACTIVE',
                        is_deleted = FALSE,
                        updated_by = 1
                    WHERE id = :id
                    """
                ),
                payload,
            )
        result[legacy_id] = row_id
    return result


def _upsert_work_directions(
    connection: Connection,
    plan: dict[str, Any],
    work_type_map: dict[int, int],
    work_level_map: dict[int, int],
) -> dict[int, int]:
    """Upsert target work directions and return legacy id to target id mapping."""
    result: dict[int, int] = {}
    for sort, legacy_id in enumerate(sorted(plan["target_direction_ids"]), start=1):
        source = plan["work_directions"][legacy_id]
        work_type_id = work_type_map[source["word_class_id"]]
        level_legacy_id = source.get("card_level_class_id")
        payload = {
            "legacy_id": legacy_id,
            "work_type_id": work_type_id,
            "work_level_id": work_level_map.get(level_legacy_id),
            "legacy_code": f"LEGACY_DIRECTION_{legacy_id}",
            "name": WORK_DIRECTION_NAME_OVERRIDES.get(legacy_id, source["name"]),
            "short_name": WORK_DIRECTION_NAME_OVERRIDES.get(legacy_id),
            "sort": sort,
        }
        row_id = _find_row_id(connection, "work_directions", payload["legacy_id"], None)
        if row_id is None:
            row_id = int(connection.execute(text("SELECT nextval('work_directions_id_seq')")).scalar_one())
            payload["id"] = row_id
            payload["code"] = _work_direction_code(row_id)
            connection.execute(
                text(
                    """
                    INSERT INTO work_directions (
                        id, legacy_id, work_type_id, work_level_id, code, name, short_name,
                        sort, status, is_deleted, created_by, updated_by
                    )
                    VALUES (
                        :id, :legacy_id, :work_type_id, :work_level_id, :code, :name, :short_name,
                        :sort, 'ACTIVE', FALSE, 1, 1
                    )
                    """
                ),
                payload,
            )
        else:
            payload["id"] = int(row_id)
            payload["code"] = _work_direction_code(int(row_id))
            connection.execute(
                text(
                    """
                    UPDATE work_directions
                    SET legacy_id = :legacy_id,
                        work_type_id = :work_type_id,
                        work_level_id = :work_level_id,
                        code = :code,
                        name = :name,
                        short_name = :short_name,
                        sort = :sort,
                        status = 'ACTIVE',
                        is_deleted = FALSE,
                        updated_by = 1
                    WHERE id = :id
                    """
                ),
                payload,
            )
        result[legacy_id] = row_id
    return result


def _upsert_certificates(
    connection: Connection,
    plan: dict[str, Any],
    work_type_map: dict[int, int],
    work_level_map: dict[int, int],
    work_direction_map: dict[int, int],
) -> dict[tuple[int, int | None, int | None], int]:
    """Upsert certificates for target dimension tuples."""
    result: dict[tuple[int, int | None, int | None], int] = {}
    names = _load_target_dimension_names(plan)
    for target_tuple in sorted(plan["target_tuples"], key=lambda item: (item[0], item[1] or 0, item[2] or 0)):
        work_type_legacy_id, level_legacy_id, direction_legacy_id = target_tuple
        payload = {
            "legacy_code": _legacy_certificate_code(target_tuple),
            "name": _certificate_name(names[target_tuple]),
            "work_type_id": work_type_map[work_type_legacy_id],
            "work_level_id": work_level_map.get(level_legacy_id),
            "work_direction_id": work_direction_map.get(direction_legacy_id),
            "remark": "由老班级迁移配置自动生成",
        }
        certificate_id = _find_certificate_id(connection, payload)
        if certificate_id is None:
            certificate_id = int(connection.execute(text("SELECT nextval('certificates_id_seq')")).scalar_one())
            payload["id"] = certificate_id
            payload["code"] = _certificate_code(certificate_id)
            connection.execute(
                text(
                    """
                    INSERT INTO certificates (
                        id, certificate_name, certificate_code, certificate_category,
                        work_type_id, work_level_id, work_direction_id,
                        renewal_required, status, description, is_deleted,
                        created_by, updated_by, remark
                    )
                    VALUES (
                        :id, :name, :code, NULL,
                        :work_type_id, :work_level_id, :work_direction_id,
                        FALSE, 'ACTIVE', NULL, FALSE,
                        1, 1, :remark
                    )
                    """
                ),
                payload,
            )
        else:
            payload["id"] = int(certificate_id)
            payload["code"] = _certificate_code(int(certificate_id))
            connection.execute(
                text(
                    """
                    UPDATE certificates
                    SET certificate_name = :name,
                        certificate_code = :code,
                        work_type_id = :work_type_id,
                        work_level_id = :work_level_id,
                        work_direction_id = :work_direction_id,
                        renewal_required = FALSE,
                        status = 'ACTIVE',
                        is_deleted = FALSE,
                        updated_by = 1,
                        remark = :remark
                    WHERE id = :id
                    """
                ),
                payload,
            )
        result[target_tuple] = certificate_id
    return result


def _upsert_course_products(
    connection: Connection,
    plan: dict[str, Any],
    certificate_map: dict[tuple[int, int | None, int | None], int],
) -> None:
    """Upsert course products from legacy classes."""
    class_by_id = {item["id"]: item for item in plan["classes"]}
    product_names = _class_product_names(plan)
    for mapping in plan["mappings"]:
        target_tuple = (
            mapping["target"]["workTypeLegacyId"],
            mapping["target"].get("levelLegacyId"),
            mapping["target"].get("directionLegacyId"),
        )
        certificate_id = certificate_map[target_tuple]
        for class_id in mapping["classIds"]:
            product_id = int(class_id)
            legacy_class = class_by_id[class_id]
            name_info = product_names[int(class_id)]
            payload = {
                "base_product_name": name_info["base_name"],
                "product_name": name_info["product_name"],
                "certificate_id": certificate_id,
                "product_type": "STANDARD_CLASS",
                "class_tag": _class_tag_for_name(name_info["base_name"]),
                "class_rule_id": legacy_class.get("class_rule_id"),
                "legacy_class_id": int(class_id),
                "sales_channel": "TO_C",
                "sale_price": _decimal_or_none(legacy_class.get("money")),
                "original_price": _decimal_or_none(legacy_class.get("money")),
                "is_agreement_price": False,
                "validity_type": None,
                "validity_days": None,
                "sale_scope": json.dumps([]),
                "delivery_summary": "历史班级迁移产品",
                "status": "ON_SHELF",
                "created_at": legacy_class.get("created_at"),
                "updated_at": legacy_class.get("updated_at") or legacy_class.get("created_at"),
                "remark": "由老系统班级迁移生成",
            }
            existing_product_id = connection.execute(
                text(
                    """
                    SELECT id
                    FROM course_products
                    WHERE id = :id
                    LIMIT 1
                    """
                ),
                {"id": product_id},
            ).scalar_one_or_none()
            payload["id"] = product_id
            payload["product_code"] = _product_code(product_id)
            if existing_product_id is None:
                connection.execute(
                    text(
                        """
                        INSERT INTO course_products (
                            id, product_code, product_name, certificate_id, product_type, class_tag,
                            class_rule_id, legacy_class_id, sales_channel, sale_price, original_price,
                            is_agreement_price, validity_type, validity_days, sale_scope,
                            delivery_summary, status, owner_id, is_deleted, created_by,
                            updated_by, remark, created_at, updated_at
                        )
                        VALUES (
                            :id, :product_code, :product_name, :certificate_id, :product_type, :class_tag,
                            :class_rule_id, :legacy_class_id, :sales_channel, :sale_price, :original_price,
                            :is_agreement_price, :validity_type, :validity_days, CAST(:sale_scope AS JSON),
                            :delivery_summary, :status, NULL, FALSE, 1,
                            1, :remark, COALESCE(CAST(:created_at AS TIMESTAMP), now()),
                        COALESCE(CAST(:updated_at AS TIMESTAMP), now())
                        )
                        """
                    ),
                    payload,
                )
            else:
                connection.execute(
                    text(
                        """
                        UPDATE course_products
                        SET product_code = :product_code,
                            product_name = :product_name,
                            certificate_id = :certificate_id,
                            product_type = :product_type,
                            class_tag = :class_tag,
                            class_rule_id = :class_rule_id,
                            legacy_class_id = :legacy_class_id,
                            sales_channel = :sales_channel,
                            sale_price = :sale_price,
                            original_price = :original_price,
                            is_agreement_price = :is_agreement_price,
                            validity_type = :validity_type,
                            validity_days = :validity_days,
                            sale_scope = CAST(:sale_scope AS JSON),
                            delivery_summary = :delivery_summary,
                            status = :status,
                            is_deleted = FALSE,
                            updated_by = 1,
                            remark = :remark,
                            updated_at = COALESCE(CAST(:updated_at AS TIMESTAMP), now())
                        WHERE id = :id
                        """
                    ),
                    payload,
                )
            if int(target_tuple[0]) in APPRAISAL_FEE_WORK_TYPE_IDS:
                _upsert_appraisal_fee_component(connection, product_id, legacy_class)


def _upsert_appraisal_fee_component(
    connection: Connection,
    product_id: int,
    legacy_class: dict[str, Any],
) -> None:
    """Ensure one消防设施操作员 product has a 295 appraisal fee component."""
    payload = {
        "product_id": product_id,
        "component_code": f"FJ{int(product_id) % (10**PRODUCT_CODE_DIGITS):0{PRODUCT_CODE_DIGITS}d}FEE",
        "component_name": "鉴定费",
        "component_type": "APPRAISAL_FEE",
        "amount": APPRAISAL_FEE_AMOUNT,
        "pricing_mode": "MANUAL",
        "revenue_included": False,
        "commission_included": False,
        "refundable": True,
        "payable_required": True,
        "payable_type": "APPRAISAL_FEE",
        "payout_limit": 1,
        "sort": 2,
        "status": "ACTIVE",
        "remark": "消防设施操作员迁移自动补充鉴定费",
    }
    existing_id = connection.execute(
        text(
            """
            SELECT id
            FROM course_product_fee_components
            WHERE product_id = :product_id
              AND component_type = 'APPRAISAL_FEE'
              AND is_deleted = FALSE
            LIMIT 1
            """
        ),
        {"product_id": product_id},
    ).scalar_one_or_none()
    if existing_id is None:
        connection.execute(
            text(
                """
                INSERT INTO course_product_fee_components (
                    product_id, component_code, component_name, component_type, amount,
                    pricing_mode, revenue_included, commission_included, refundable,
                    payable_required, payable_type, payout_limit, sort, status, is_deleted,
                    created_by, updated_by, remark, created_at, updated_at
                )
                VALUES (
                    :product_id, :component_code, :component_name, :component_type, :amount,
                    :pricing_mode, :revenue_included, :commission_included, :refundable,
                    :payable_required, :payable_type, :payout_limit, :sort, :status, FALSE,
                    1, 1, :remark, COALESCE(CAST(:created_at AS TIMESTAMP), NOW()), COALESCE(CAST(:updated_at AS TIMESTAMP), NOW())
                )
                """
            ),
            {
                **payload,
                "created_at": legacy_class.get("created_at"),
                "updated_at": legacy_class.get("updated_at") or legacy_class.get("created_at"),
            },
        )
        return
    connection.execute(
        text(
            """
            UPDATE course_product_fee_components
            SET component_name = :component_name,
                component_type = :component_type,
                amount = :amount,
                pricing_mode = :pricing_mode,
                revenue_included = :revenue_included,
                commission_included = :commission_included,
                refundable = :refundable,
                payable_required = :payable_required,
                payable_type = :payable_type,
                payout_limit = :payout_limit,
                sort = :sort,
                status = :status,
                is_deleted = FALSE,
                updated_by = 1,
                updated_at = COALESCE(CAST(:updated_at AS TIMESTAMP), NOW()),
                remark = :remark
            WHERE id = :id
            """
        ),
        {
            **payload,
            "id": int(existing_id),
            "updated_at": legacy_class.get("updated_at") or legacy_class.get("created_at"),
        },
    )


def _money_key(value: object | None) -> Decimal | None:
    """Normalize nullable money values for matching old classes to products."""
    if value is None or value == "":
        return None
    return Decimal(str(value)).quantize(Decimal("0.01"))


def legacy_class_product_map(connection: Connection) -> dict[int, dict[str, Any]]:
    """Return migrated course products keyed by old class id without depending on product_code."""
    plan = _build_plan_from_data(_load_source_data())
    class_by_id = {item["id"]: item for item in plan["classes"]}
    product_names = _class_product_names(plan)
    names = _load_target_dimension_names(plan)
    expected: list[dict[str, Any]] = []
    for mapping in plan["mappings"]:
        target_tuple = (
            mapping["target"]["workTypeLegacyId"],
            mapping["target"].get("levelLegacyId"),
            mapping["target"].get("directionLegacyId"),
        )
        certificate_name = _certificate_name(names[target_tuple])
        for class_id in mapping["classIds"]:
            legacy_class = class_by_id[class_id]
            name_info = product_names[int(class_id)]
            expected.append(
                {
                    "class_id": int(class_id),
                    "product_name": name_info["product_name"],
                    "base_product_name": name_info["base_name"],
                    "certificate_name": certificate_name,
                    "class_rule_id": legacy_class.get("class_rule_id"),
                    "money": _money_key(legacy_class.get("money")),
                }
            )

    rows = connection.execute(
        text(
            """
            SELECT cp.id, cp.legacy_class_id, cp.product_code, cp.product_name, cp.certificate_id, c.certificate_name,
                   cp.class_rule_id, cp.sale_price, cp.original_price
            FROM course_products cp
            LEFT JOIN certificates c ON c.id = cp.certificate_id AND c.is_deleted = FALSE
            WHERE cp.is_deleted = FALSE
            """
        )
    ).mappings().all()
    by_legacy_id: dict[int, dict[str, Any]] = {}
    by_id: dict[int, dict[str, Any]] = {}
    candidates_by_name_and_certificate: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in rows:
        item = dict(row)
        legacy_class_id = item.get("legacy_class_id")
        if legacy_class_id is not None:
            by_legacy_id[int(legacy_class_id)] = item
        product_id = item.get("id")
        if product_id is not None:
            by_id[int(product_id)] = item
        product_name = str(item.get("product_name") or "")
        certificate_name = str(item.get("certificate_name") or "")
        candidates_by_name_and_certificate.setdefault((product_name, certificate_name), []).append(item)

    result: dict[int, dict[str, Any]] = {}
    for item in expected:
        class_id = item["class_id"]
        product_name = item["product_name"]
        base_product_name = item["base_product_name"]
        certificate_name = item["certificate_name"]
        product = None
        candidates = [
            *candidates_by_name_and_certificate.get((product_name, certificate_name), []),
            *candidates_by_name_and_certificate.get((base_product_name, certificate_name), []),
        ]
        if candidates:
            exact_candidates = [
                candidate
                for candidate in candidates
                if candidate.get("class_rule_id") == item.get("class_rule_id")
                and _money_key(candidate.get("sale_price")) == item.get("money")
                and not str(candidate.get("product_code") or "").startswith("LEGACY_CLASS_")
            ]
            if exact_candidates:
                product = sorted(exact_candidates, key=lambda candidate: int(candidate["id"]))[0]
            elif len(candidates) == 1:
                product = candidates[0]
        if product is None:
            product = by_legacy_id.get(class_id) or by_id.get(class_id)
        if product is not None:
            result[class_id] = product
    return result


def _find_row_id(
    connection: Connection,
    table_name: str,
    legacy_id: int,
    name: str | None,
) -> int | None:
    """Find a dimension row by legacy id, or by name for work types."""
    row_id = connection.execute(
        text(f"SELECT id FROM {table_name} WHERE legacy_id = :legacy_id LIMIT 1"),
        {"legacy_id": legacy_id},
    ).scalar_one_or_none()
    if row_id is not None or name is None:
        return row_id
    return connection.execute(
        text(f"SELECT id FROM {table_name} WHERE name = :name LIMIT 1"),
        {"name": name},
    ).scalar_one_or_none()


def _find_work_level_id(connection: Connection, payload: dict[str, Any]) -> int | None:
    """Find a work level by legacy id or scoped name."""
    row_id = _find_row_id(connection, "work_levels", payload["legacy_id"], None)
    if row_id is not None:
        return row_id
    return connection.execute(
        text(
            """
            SELECT id
            FROM work_levels
            WHERE work_type_id = :work_type_id
              AND name = :name
            LIMIT 1
            """
        ),
        payload,
    ).scalar_one_or_none()


def _find_certificate_id(connection: Connection, payload: dict[str, Any]) -> int | None:
    """Find one certificate by code or by business dimension tuple."""
    certificate_id = connection.execute(
        text("SELECT id FROM certificates WHERE certificate_code = :legacy_code LIMIT 1"),
        payload,
    ).scalar_one_or_none()
    if certificate_id is not None:
        return certificate_id
    return connection.execute(
        text(
            """
            SELECT id
            FROM certificates
            WHERE work_type_id = :work_type_id
              AND (
                (:work_level_id IS NULL AND work_level_id IS NULL)
                OR work_level_id = :work_level_id
              )
              AND (
                (:work_direction_id IS NULL AND work_direction_id IS NULL)
                OR work_direction_id = :work_direction_id
              )
            LIMIT 1
            """
        ),
        payload,
    ).scalar_one_or_none()


def _load_target_dimension_names(plan: dict[str, Any]) -> dict[tuple[int, int | None, int | None], tuple[str, str | None, str | None]]:
    """Return cleaned display names for target dimension tuples."""
    result = {}
    for target_tuple in plan["target_tuples"]:
        work_type_id, level_id, direction_id = target_tuple
        work_type_name = WORK_TYPE_NAME_OVERRIDES.get(work_type_id, plan["work_types"][work_type_id]["name"])
        level_name = plan["work_levels"][level_id]["name"] if level_id is not None else None
        direction_name = (
            WORK_DIRECTION_NAME_OVERRIDES.get(direction_id, plan["work_directions"][direction_id]["name"])
            if direction_id is not None
            else None
        )
        result[target_tuple] = (work_type_name, level_name, direction_name)
    return result


def _certificate_name(parts: tuple[str, str | None, str | None]) -> str:
    """Build a certificate display name from cleaned dimension names."""
    work_type_name, level_name, direction_name = parts
    if level_name in {"特种设备安全管理（A证）", "电梯维修维保(T证)"}:
        return level_name
    if level_name == "操作证" and direction_name:
        return f"{direction_name}操作证"
    if direction_name == work_type_name:
        return f"{level_name or ''}{work_type_name}"
    if direction_name == "其他安全":
        return f"{work_type_name}{level_name or ''}"
    return "".join(part for part in parts if part)


def _legacy_certificate_code(target_tuple: tuple[int, int | None, int | None]) -> str:
    """Build the previous migration certificate code for compatibility lookups."""
    work_type_id, level_id, direction_id = target_tuple
    return f"CERT_{work_type_id}_{level_id or 0}_{direction_id or 0}"


def _class_tag_for_name(name: str) -> str | None:
    """Infer product class tag from the legacy class display name."""
    if "基础" in name:
        return "BASIC"
    if "强化" in name:
        return "INTENSIVE"
    if "冲刺" in name:
        return "SPRINT"
    if "企业" in name or "专班" in name:
        return "ENTERPRISE"
    return None


def _decimal_or_none(value: Any) -> Decimal | None:
    """Convert one legacy money value to Decimal."""
    if value is None:
        return None
    return Decimal(str(value))


def _truncate(value: str, max_length: int) -> str:
    """Trim one string to fit a database column."""
    normalized = re.sub(r"\s+", "", value.strip())
    return normalized[:max_length]
