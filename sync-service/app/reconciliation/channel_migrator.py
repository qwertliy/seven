from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from sqlalchemy import bindparam, create_engine, text
from sqlalchemy.engine import Connection

from app.config import get_settings
from app.reconciliation.student_migrator import _student_source_url


CHANNEL_TYPE_MAP = {
    1: "PRIVATE_ENTERPRISE",
    2: "STATE_OWNED_ENTERPRISE",
    3: "SOCIAL_ORGANIZATION",
    4: "INDIVIDUAL",
}
CHANNEL_CODE_TYPE_PREFIX = {
    "PRIVATE_ENTERPRISE": "PE",
    "STATE_OWNED_ENTERPRISE": "SOE",
    "SOCIAL_ORGANIZATION": "SO",
    "INDIVIDUAL": "IND",
    "B_CONTRACT": "BC",
}


@dataclass
class ChannelMigrationSummary:
    """Summary counters and warnings for legacy channel migration."""

    source_channels: int = 0
    source_prices: int = 0
    channels_upserted: int = 0
    prices_upserted: int = 0
    orders_linked: int = 0
    missing_products: list[dict[str, Any]] = field(default_factory=list)
    missing_channels: list[dict[str, Any]] = field(default_factory=list)
    invalid_channels: list[dict[str, Any]] = field(default_factory=list)


def _statement(query: str):
    """Build a SQL text statement with optional expanding params."""
    statement = text(query)
    for param_name in ["ids"]:
        if f":{param_name}" in query:
            statement = statement.bindparams(bindparam(param_name, expanding=True))
    return statement


def _fetchall(connection: Connection, query: str, params: dict | None = None) -> list[dict]:
    """Return query rows as dictionaries."""
    return [dict(row) for row in connection.execute(_statement(query), params or {}).mappings().all()]


def _scalar(connection: Connection, query: str, params: dict | None = None) -> int:
    """Return one integer scalar result."""
    return int(connection.execute(_statement(query), params or {}).scalar_one() or 0)


def _clean_text(value: object | None) -> str | None:
    """Trim one nullable text value."""
    if value is None:
        return None
    text_value = str(value).strip()
    return text_value or None


def _amount(value: object | None) -> Decimal:
    """Convert nullable legacy money into Decimal."""
    if value is None or value == "":
        return Decimal("0")
    return Decimal(str(value)).quantize(Decimal("0.01"))


def _legacy_channel_code(channel_type: str, legacy_id: int) -> str:
    """Build a readable channel code for one legacy ditch_class row."""
    type_prefix = CHANNEL_CODE_TYPE_PREFIX.get(channel_type, "GEN")
    return f"QD{type_prefix}L{legacy_id:06d}"


def get_channel_source_counts() -> ChannelMigrationSummary:
    """Return source summary counters for legacy channel tables."""
    settings = get_settings()
    source_engine = create_engine(_student_source_url(settings.source_mysql_url), future=True)
    with source_engine.connect() as source:
        return ChannelMigrationSummary(
            source_channels=_scalar(source, "SELECT COUNT(*) FROM ditch_class WHERE deleted_at IS NULL"),
            source_prices=_scalar(source, "SELECT COUNT(*) FROM source_details_class WHERE deleted_at IS NULL"),
        )


def _ensure_channel_columns(connection: Connection) -> None:
    """Ensure target channel schema exists for data migration."""
    channel_columns = {
        "legacy_id": "INTEGER",
        "source_type": "VARCHAR(32) NOT NULL DEFAULT 'MANUAL'",
        "source_id": "INTEGER",
        "approval_status": "VARCHAR(32) NOT NULL DEFAULT 'APPROVED'",
        "approval_instance_id": "INTEGER",
    }
    for column_name, definition in channel_columns.items():
        connection.execute(text(f"ALTER TABLE system_order_channels ADD COLUMN IF NOT EXISTS {column_name} {definition}"))
    price_columns = {
        "legacy_id": "INTEGER",
        "source_type": "VARCHAR(32) NOT NULL DEFAULT 'MANUAL'",
        "source_id": "INTEGER",
    }
    for column_name, definition in price_columns.items():
        connection.execute(text(f"ALTER TABLE system_order_channel_product_prices ADD COLUMN IF NOT EXISTS {column_name} {definition}"))
    order_columns = {
        "channel_id": "INTEGER",
        "channel_assigned_at": "TIMESTAMPTZ",
        "channel_assigned_by": "INTEGER",
    }
    for column_name, definition in order_columns.items():
        connection.execute(text(f"ALTER TABLE c_orders ADD COLUMN IF NOT EXISTS {column_name} {definition}"))
    connection.execute(text("CREATE INDEX IF NOT EXISTS ix_system_order_channels_legacy_id ON system_order_channels (legacy_id)"))
    connection.execute(text("CREATE INDEX IF NOT EXISTS ix_system_order_channel_product_prices_legacy_id ON system_order_channel_product_prices (legacy_id)"))
    connection.execute(text("CREATE INDEX IF NOT EXISTS ix_c_orders_channel_id ON c_orders (channel_id)"))


def _product_map(target: Connection) -> dict[int, dict[str, Any]]:
    """Return course products keyed by old class id parsed from product code."""
    rows = _fetchall(
        target,
        """
        SELECT id, product_code, product_name
        FROM course_products
        WHERE product_code LIKE 'LEGACY_CLASS_%' AND is_deleted = FALSE
        """,
    )
    result: dict[int, dict[str, Any]] = {}
    for row in rows:
        class_id_text = str(row["product_code"]).removeprefix("LEGACY_CLASS_")
        if class_id_text.isdigit():
            result[int(class_id_text)] = row
    return result


def _channel_map(target: Connection) -> dict[int, int]:
    """Return legacy ditch id to target channel id."""
    rows = _fetchall(
        target,
        """
        SELECT id, legacy_id
        FROM system_order_channels
        WHERE source_type = 'LEGACY_DITCH' AND legacy_id IS NOT NULL AND is_deleted = FALSE
        """,
    )
    return {int(row["legacy_id"]): int(row["id"]) for row in rows}


def sync_order_channels() -> ChannelMigrationSummary:
    """Sync legacy ditch_class and source_details_class into order channels."""
    settings = get_settings()
    source_engine = create_engine(_student_source_url(settings.source_mysql_url), future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    summary = ChannelMigrationSummary()
    with source_engine.connect() as source, target_engine.begin() as target:
        _ensure_channel_columns(target)
        channels = _fetchall(
            source,
            """
            SELECT id, name, status, company_type, source_class_id, user_id, plan, created_at, updated_at
            FROM ditch_class
            WHERE deleted_at IS NULL
            ORDER BY id
            """,
        )
        prices = _fetchall(
            source,
            """
            SELECT id, name, status, class_class_id, source_class_id, cooperation_money, money, ditch_class_id, created_at, updated_at
            FROM source_details_class
            WHERE deleted_at IS NULL
            ORDER BY id
            """,
        )
        summary.source_channels = len(channels)
        summary.source_prices = len(prices)
        for row in channels:
            channel_name = _clean_text(row.get("name"))
            if not channel_name:
                summary.invalid_channels.append({"legacyId": row.get("id"), "reason": "渠道名称为空"})
                continue
            company_type = row.get("company_type")
            channel_type = CHANNEL_TYPE_MAP.get(int(company_type)) if company_type is not None else "INDIVIDUAL"
            if company_type is not None and channel_type is None:
                summary.invalid_channels.append({"legacyId": row.get("id"), "companyType": company_type})
                channel_type = "INDIVIDUAL"
            payload = {
                "legacy_id": int(row["id"]),
                "channel_code": _legacy_channel_code(channel_type, int(row["id"])),
                "channel_name": channel_name,
                "channel_type": channel_type,
                "status": "ACTIVE" if int(row.get("status") or 1) == 1 else "DISABLED",
                "remark": _clean_text(row.get("plan")),
                "created_at": row.get("created_at"),
                "updated_at": row.get("updated_at") or row.get("created_at"),
            }
            target.execute(
                text(
                    """
                    UPDATE system_order_channels
                    SET channel_code = :channel_code,
                        updated_by = 1,
                        updated_at = COALESCE(:updated_at, NOW())
                    WHERE source_type = 'LEGACY_DITCH'
                      AND legacy_id = :legacy_id
                      AND channel_code <> :channel_code
                      AND is_deleted = FALSE
                      AND NOT EXISTS (
                          SELECT 1
                          FROM system_order_channels existing
                          WHERE existing.channel_code = :channel_code
                            AND existing.id <> system_order_channels.id
                      )
                    """
                ),
                payload,
            )
            target.execute(
                text(
                    """
                    INSERT INTO system_order_channels (
                        legacy_id, channel_code, channel_name, channel_type, source_type, source_id,
                        is_system, approval_status,
                        status, remark, is_deleted, created_by, updated_by, created_at, updated_at
                    )
                    VALUES (
                        :legacy_id, :channel_code, :channel_name, :channel_type, 'LEGACY_DITCH', :legacy_id,
                        FALSE, 'APPROVED',
                        :status, :remark, FALSE, 1, 1, COALESCE(:created_at, NOW()), COALESCE(:updated_at, NOW())
                    )
                    ON CONFLICT (channel_code)
                    DO UPDATE SET
                        legacy_id = EXCLUDED.legacy_id,
                        channel_name = EXCLUDED.channel_name,
                        channel_type = EXCLUDED.channel_type,
                        source_type = 'LEGACY_DITCH',
                        source_id = EXCLUDED.source_id,
                        approval_status = 'APPROVED',
                        status = EXCLUDED.status,
                        remark = EXCLUDED.remark,
                        is_deleted = FALSE,
                        updated_by = 1,
                        updated_at = EXCLUDED.updated_at
                    """
                ),
                payload,
            )
            summary.channels_upserted += 1
        channel_map = _channel_map(target)
        product_map = _product_map(target)
        for row in prices:
            legacy_channel_id = row.get("ditch_class_id")
            target_channel_id = channel_map.get(int(legacy_channel_id)) if legacy_channel_id else None
            if target_channel_id is None:
                summary.missing_channels.append({"legacyPriceId": row.get("id"), "ditchClassId": legacy_channel_id})
                continue
            product = product_map.get(int(row.get("class_class_id") or -1))
            if product is None:
                summary.missing_products.append({"legacyPriceId": row.get("id"), "classClassId": row.get("class_class_id")})
                continue
            target.execute(
                text(
                    """
                    INSERT INTO system_order_channel_product_prices (
                        legacy_id, channel_id, product_id, product_name_snapshot, base_price,
                        source_type, source_id, status, is_deleted, created_by, updated_by, created_at, updated_at
                    )
                    VALUES (
                        :legacy_id, :channel_id, :product_id, :product_name_snapshot, :base_price,
                        'LEGACY_SOURCE_DETAIL', :legacy_id, :status, FALSE, 1, 1, COALESCE(:created_at, NOW()), COALESCE(:updated_at, NOW())
                    )
                    ON CONFLICT (channel_id, product_id)
                    DO UPDATE SET
                        legacy_id = EXCLUDED.legacy_id,
                        product_name_snapshot = EXCLUDED.product_name_snapshot,
                        base_price = EXCLUDED.base_price,
                        source_type = 'LEGACY_SOURCE_DETAIL',
                        source_id = EXCLUDED.source_id,
                        status = EXCLUDED.status,
                        is_deleted = FALSE,
                        updated_by = 1,
                        updated_at = EXCLUDED.updated_at
                    """
                ),
                {
                    "legacy_id": int(row["id"]),
                    "channel_id": target_channel_id,
                    "product_id": int(product["id"]),
                    "product_name_snapshot": product["product_name"],
                    "base_price": _amount(row.get("cooperation_money") if row.get("cooperation_money") is not None else row.get("money")),
                    "status": "ACTIVE" if int(row.get("status") or 1) == 1 else "DISABLED",
                    "created_at": row.get("created_at"),
                    "updated_at": row.get("updated_at") or row.get("created_at"),
                },
            )
            summary.prices_upserted += 1
    return summary


def sync_legacy_student_order_channels(force: bool = False) -> ChannelMigrationSummary:
    """Backfill migrated legacy student orders with channel ids from students.ditch_class_id."""
    settings = get_settings()
    source_engine = create_engine(_student_source_url(settings.source_mysql_url), future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    summary = ChannelMigrationSummary()
    with source_engine.connect() as source, target_engine.begin() as target:
        _ensure_channel_columns(target)
        rows = _fetchall(
            source,
            """
            SELECT id, ditch_class_id
            FROM students
            WHERE deleted_at IS NULL AND ditch_class_id IS NOT NULL
            ORDER BY id
            """,
        )
        channel_map = _channel_map(target)
        for row in rows:
            legacy_channel_id = int(row.get("ditch_class_id") or 0)
            target_channel_id = channel_map.get(legacy_channel_id)
            if target_channel_id is None:
                summary.missing_channels.append({"legacyStudentId": row.get("id"), "ditchClassId": legacy_channel_id})
                continue
            result = target.execute(
                text(
                    f"""
                    UPDATE c_orders
                    SET channel_id = :channel_id,
                        channel_assigned_at = COALESCE(channel_assigned_at, NOW()),
                        channel_assigned_by = COALESCE(channel_assigned_by, 1),
                        legacy_payload = (COALESCE(legacy_payload::jsonb, '{{}}'::jsonb) || jsonb_build_object('ditch_class_id', :ditch_class_id))::json,
                        updated_at = NOW(),
                        updated_by = 1
                    WHERE source_type = 'legacy_student'
                      AND source_id = :legacy_student_id
                      AND is_deleted = FALSE
                      {' ' if force else 'AND channel_id IS NULL'}
                    """
                ),
                {"channel_id": target_channel_id, "ditch_class_id": legacy_channel_id, "legacy_student_id": int(row["id"])},
            )
            summary.orders_linked += int(result.rowcount or 0)
    return summary


def verify_channel_migration() -> dict[str, Any]:
    """Return target counts for migrated channels, prices and order links."""
    settings = get_settings()
    source_engine = create_engine(_student_source_url(settings.source_mysql_url), future=True)
    target_engine = create_engine(settings.target_postgres_url, future=True)
    with source_engine.connect() as source, target_engine.connect() as target:
        return {
            "source": {
                "channels": _scalar(source, "SELECT COUNT(*) FROM ditch_class WHERE deleted_at IS NULL"),
                "prices": _scalar(source, "SELECT COUNT(*) FROM source_details_class WHERE deleted_at IS NULL"),
                "studentChannelRows": _scalar(source, "SELECT COUNT(*) FROM students WHERE deleted_at IS NULL AND ditch_class_id IS NOT NULL"),
            },
            "target": {
                "channels": _scalar(target, "SELECT COUNT(*) FROM system_order_channels WHERE source_type = 'LEGACY_DITCH' AND is_deleted = FALSE"),
                "prices": _scalar(target, "SELECT COUNT(*) FROM system_order_channel_product_prices WHERE source_type = 'LEGACY_SOURCE_DETAIL' AND is_deleted = FALSE"),
                "linkedOrders": _scalar(target, "SELECT COUNT(*) FROM c_orders WHERE source_type = 'legacy_student' AND channel_id IS NOT NULL AND is_deleted = FALSE"),
            },
        }
