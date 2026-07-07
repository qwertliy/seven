from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from sqlalchemy import bindparam, create_engine, text
from sqlalchemy.engine import Connection

from app.config import get_settings
from app.reconciliation.class_product_migrator import legacy_class_product_map
from app.reconciliation.student_migrator import _student_source_url


CHANNEL_TYPE_MAP = {
    1: "PRIVATE_ENTERPRISE",
    2: "STATE_OWNED_ENTERPRISE",
    3: "SOCIAL_ORGANIZATION",
    4: "INDIVIDUAL",
}
ENTITY_TYPE_MAP = {
    1: "ENTERPRISE",
    2: "ENTERPRISE",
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


def _legacy_contract_no(legacy_id: int) -> str:
    """Build a stable historical channel contract number."""
    return f"HTLSQD{legacy_id:06d}"


def _legacy_entity_code(entity_type: str, legacy_id: int) -> str:
    """Build a stable signing entity code for legacy channel migration."""
    prefix_map = {
        "ENTERPRISE": "QDSJENT",
        "SOCIAL_ORGANIZATION": "QDSJSO",
        "INDIVIDUAL": "QDSJIND",
    }
    return f"{prefix_map.get(entity_type, 'QDSJGEN')}L{legacy_id:06d}"


def _entity_channel_code(entity_type: str, entity_id: int) -> str:
    """Build a stable channel code for one signing entity."""
    prefix_map = {
        "ENTERPRISE": "QDENTC",
        "SOCIAL_ORGANIZATION": "QDSOC",
        "INDIVIDUAL": "QDINDC",
    }
    return f"{prefix_map.get(entity_type, 'QDGENC')}{entity_id:06d}"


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
        "entity_id": "INTEGER",
        "legacy_id": "INTEGER",
        "source_type": "VARCHAR(32) NOT NULL DEFAULT 'MANUAL'",
        "source_id": "INTEGER",
        "approval_status": "VARCHAR(32) NOT NULL DEFAULT 'APPROVED'",
        "approval_instance_id": "INTEGER",
    }
    for column_name, definition in channel_columns.items():
        connection.execute(text(f"ALTER TABLE system_order_channels ADD COLUMN IF NOT EXISTS {column_name} {definition}"))
    price_columns = {
        "entity_id": "INTEGER",
        "contract_id": "INTEGER",
        "contract_product_id": "INTEGER",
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
    connection.execute(text("ALTER TABLE contracts ADD COLUMN IF NOT EXISTS validity_years INTEGER"))
    connection.execute(text("CREATE INDEX IF NOT EXISTS ix_system_order_channels_legacy_id ON system_order_channels (legacy_id)"))
    connection.execute(text("CREATE INDEX IF NOT EXISTS ix_system_order_channels_entity_id ON system_order_channels (entity_id)"))
    connection.execute(text("CREATE INDEX IF NOT EXISTS ix_system_order_channel_product_prices_legacy_id ON system_order_channel_product_prices (legacy_id)"))
    connection.execute(text("CREATE INDEX IF NOT EXISTS ix_system_order_channel_product_prices_entity_id ON system_order_channel_product_prices (entity_id)"))
    connection.execute(text("CREATE INDEX IF NOT EXISTS ix_system_order_channel_product_prices_contract_id ON system_order_channel_product_prices (contract_id)"))
    connection.execute(text("CREATE INDEX IF NOT EXISTS ix_system_order_channel_product_prices_contract_product_id ON system_order_channel_product_prices (contract_product_id)"))
    connection.execute(text("CREATE INDEX IF NOT EXISTS ix_c_orders_channel_id ON c_orders (channel_id)"))


def _product_map(target: Connection) -> dict[int, dict[str, Any]]:
    """Return course products keyed by old class id from the class-product migration plan."""
    return legacy_class_product_map(target)


def _channel_map(target: Connection) -> dict[int, int]:
    """Return legacy ditch id to target channel id."""
    rows = _fetchall(
        target,
        """
        SELECT c.legacy_id, ch.id
        FROM contracts c
        JOIN system_order_channels ch ON ch.entity_id = c.entity_id AND ch.is_deleted = FALSE
        WHERE c.legacy_id IS NOT NULL
          AND c.contract_no LIKE 'HTLSQD%'
          AND c.is_deleted = FALSE
        UNION
        SELECT legacy_id, id
        FROM system_order_channels
        WHERE source_type = 'LEGACY_DITCH'
          AND legacy_id IS NOT NULL
          AND is_deleted = FALSE
        """,
    )
    return {int(row["legacy_id"]): int(row["id"]) for row in rows}


def _legacy_user_real_name_map(source: Connection, target: Connection) -> dict[int, int]:
    """Return old jh-oa user id to new unified user id by matching display names."""
    old_user_names = {
        int(row["id"]): row["name"]
        for row in _fetchall(
            source,
            """
            SELECT id, name
            FROM users
            WHERE name IS NOT NULL AND name <> '' AND deleted_at IS NULL
            """,
        )
        if _clean_text(row.get("name"))
    }
    names = sorted({_clean_text(name) for name in old_user_names.values() if _clean_text(name)})
    if not names:
        return {}
    new_users = {
        row["real_name"]: row["id"]
        for row in _fetchall(
            target,
            """
            SELECT MIN(id) AS id, BTRIM(real_name) AS real_name
            FROM unified_users
            WHERE BTRIM(real_name) IN :ids AND is_deleted = FALSE
            GROUP BY BTRIM(real_name)
            """,
            {"ids": names},
        )
    }
    return {
        legacy_user_id: int(new_users[name])
        for legacy_user_id, raw_name in old_user_names.items()
        if (name := _clean_text(raw_name)) in new_users
    }


def _find_enterprise_id(target: Connection, enterprise_name: str) -> int | None:
    """Find an active enterprise customer by normalized name."""
    return target.execute(
        text(
            """
            SELECT id
            FROM enterprise_customers
            WHERE BTRIM(enterprise_name) = :enterprise_name AND is_deleted = FALSE
            ORDER BY id
            LIMIT 1
            """
        ),
        {"enterprise_name": enterprise_name},
    ).scalar_one_or_none()


def _upsert_legacy_enterprise(target: Connection, row: dict[str, Any], owner_id: int | None, channel_name: str) -> int:
    """Create or refresh an enterprise customer for one legacy enterprise channel."""
    existing_id = _find_enterprise_id(target, channel_name)
    payload = {
        "enterprise_name": channel_name,
        "owner_id": owner_id,
        "remark": _clean_text(row.get("plan")),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at") or row.get("created_at"),
    }
    if existing_id is not None:
        target.execute(
            text(
                """
                UPDATE enterprise_customers
                SET owner_id = COALESCE(owner_id, :owner_id),
                    status = 'ACTIVE',
                    is_deleted = FALSE,
                    remark = COALESCE(remark, :remark),
                    updated_by = 1,
                    updated_at = COALESCE(:updated_at, NOW())
                WHERE id = :id
                """
            ),
            {**payload, "id": int(existing_id)},
        )
        return int(existing_id)
    return int(
        target.execute(
            text(
                """
                INSERT INTO enterprise_customers (
                    enterprise_name, owner_id, status, is_deleted, created_by, updated_by,
                    remark, created_at, updated_at
                )
                VALUES (
                    :enterprise_name, :owner_id, 'ACTIVE', FALSE, 1, 1,
                    :remark, COALESCE(:created_at, NOW()), COALESCE(:updated_at, NOW())
                )
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()
    )


def _find_contract_entity_id(
    target: Connection,
    entity_type: str,
    entity_name: str,
    enterprise_id: int | None,
) -> int | None:
    """Find one active signing entity by its natural legacy migration key."""
    if entity_type == "ENTERPRISE" and enterprise_id is not None:
        return target.execute(
            text(
                """
                SELECT id
                FROM contract_entities
                WHERE entity_type = 'ENTERPRISE'
                  AND enterprise_id = :enterprise_id
                  AND is_deleted = FALSE
                ORDER BY id
                LIMIT 1
                """
            ),
            {"enterprise_id": enterprise_id},
        ).scalar_one_or_none()
    name_column = "organization_name" if entity_type == "SOCIAL_ORGANIZATION" else "person_name"
    return target.execute(
        text(
            f"""
            SELECT id
            FROM contract_entities
            WHERE entity_type = :entity_type
              AND BTRIM({name_column}) = :entity_name
              AND is_deleted = FALSE
            ORDER BY id
            LIMIT 1
            """
        ),
        {"entity_type": entity_type, "entity_name": entity_name},
    ).scalar_one_or_none()


def _upsert_contract_entity(
    target: Connection,
    row: dict[str, Any],
    entity_type: str,
    entity_name: str,
    enterprise_id: int | None,
    owner_id: int | None,
) -> int:
    """Create or refresh a signing entity for one legacy channel."""
    existing_id = _find_contract_entity_id(target, entity_type, entity_name, enterprise_id)
    payload = {
        "entity_code": _legacy_entity_code(entity_type, int(row["id"])),
        "entity_type": entity_type,
        "entity_name": entity_name,
        "enterprise_id": enterprise_id,
        "organization_name": entity_name if entity_type == "SOCIAL_ORGANIZATION" else None,
        "person_name": entity_name if entity_type == "INDIVIDUAL" else None,
        "contact_name": entity_name if entity_type == "INDIVIDUAL" else None,
        "source_id": int(row["id"]),
        "legacy_channel_id": int(row["id"]),
        "owner_id": owner_id,
        "remark": _clean_text(row.get("plan")),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at") or row.get("created_at"),
    }
    if existing_id is not None:
        target.execute(
            text(
                """
                UPDATE contract_entities
                SET entity_name = :entity_name,
                    enterprise_id = COALESCE(enterprise_id, :enterprise_id),
                    organization_name = COALESCE(:organization_name, organization_name),
                    person_name = COALESCE(:person_name, person_name),
                    contact_name = COALESCE(contact_name, :contact_name),
                    source_type = 'LEGACY_DITCH',
                    source_id = COALESCE(source_id, :source_id),
                    legacy_channel_id = COALESCE(legacy_channel_id, :legacy_channel_id),
                    status = 'ACTIVE',
                    owner_id = COALESCE(owner_id, :owner_id),
                    is_deleted = FALSE,
                    remark = COALESCE(remark, :remark),
                    updated_by = 1,
                    updated_at = COALESCE(:updated_at, NOW())
                WHERE id = :id
                """
            ),
            {**payload, "id": int(existing_id)},
        )
        return int(existing_id)
    return int(
        target.execute(
            text(
                """
                INSERT INTO contract_entities (
                    entity_code, entity_type, entity_name, enterprise_id, person_name,
                    organization_name, contact_name, source_type, source_id, legacy_channel_id,
                    status, owner_id, is_deleted, created_by, updated_by, remark, created_at, updated_at
                )
                VALUES (
                    :entity_code, :entity_type, :entity_name, :enterprise_id, :person_name,
                    :organization_name, :contact_name, 'LEGACY_DITCH', :source_id, :legacy_channel_id,
                    'ACTIVE', :owner_id, FALSE, 1, 1, :remark, COALESCE(:created_at, NOW()), COALESCE(:updated_at, NOW())
                )
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()
    )


def _upsert_legacy_contract(
    target: Connection,
    row: dict[str, Any],
    entity_id: int,
    entity_type: str,
    entity_name: str,
    enterprise_id: int | None,
    owner_id: int | None,
    amount: Decimal,
) -> int:
    """Create or refresh the historical contract generated from one legacy channel."""
    contract_no = _legacy_contract_no(int(row["id"]))
    payload = {
        "legacy_id": int(row["id"]),
        "contract_no": contract_no,
        "contract_name": f"{entity_name}历史渠道合同",
        "entity_id": entity_id,
        "contract_subject_type": entity_type,
        "entity_name_snapshot": entity_name,
        "enterprise_id": enterprise_id,
        "amount": amount,
        "status": "APPROVED",
        "validity_years": None,
        "owner_id": owner_id,
        "remark": _clean_text(row.get("plan")),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at") or row.get("created_at"),
    }
    existing_id = target.execute(
        text(
            """
            SELECT id
            FROM contracts
            WHERE contract_no = :contract_no AND is_deleted = FALSE
            ORDER BY id
            LIMIT 1
            """
        ),
        {"contract_no": contract_no},
    ).scalar_one_or_none()
    if existing_id is not None:
        target.execute(
            text(
                """
                UPDATE contracts
                SET legacy_id = :legacy_id,
                    contract_name = :contract_name,
                    contract_type = '渠道合同',
                    entity_id = :entity_id,
                    contract_subject_type = :contract_subject_type,
                    entity_name_snapshot = :entity_name_snapshot,
                    entity_contact_snapshot = CAST('{}' AS JSON),
                    enterprise_id = :enterprise_id,
                    amount = :amount,
                    currency = 'CNY',
                    sign_method = '历史迁移',
                    status = 'APPROVED',
                    validity_years = :validity_years,
                    owner_id = COALESCE(owner_id, :owner_id),
                    attachments = CAST('[]' AS JSON),
                    is_deleted = FALSE,
                    remark = :remark,
                    updated_by = 1,
                    updated_at = COALESCE(:updated_at, NOW())
                WHERE id = :id
                """
            ),
            {**payload, "id": int(existing_id)},
        )
        return int(existing_id)
    return int(
        target.execute(
            text(
                """
                INSERT INTO contracts (
                    legacy_id, contract_no, contract_name, contract_type, entity_id,
                    contract_subject_type, entity_name_snapshot, entity_contact_snapshot,
                    enterprise_id, amount, currency, sign_method, status, validity_years, owner_id,
                    attachments, is_deleted, created_by, updated_by, remark, created_at, updated_at
                )
                VALUES (
                    :legacy_id, :contract_no, :contract_name, '渠道合同', :entity_id,
                    :contract_subject_type, :entity_name_snapshot, CAST('{}' AS JSON),
                    :enterprise_id, :amount, 'CNY', '历史迁移', 'APPROVED', :validity_years, :owner_id,
                    CAST('[]' AS JSON), FALSE, 1, 1, :remark, COALESCE(:created_at, NOW()), COALESCE(:updated_at, NOW())
                )
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()
    )


def _upsert_entity_channel(
    target: Connection,
    row: dict[str, Any],
    entity_id: int,
    entity_type: str,
    channel_type: str,
    channel_name: str,
) -> int:
    """Create or refresh the channel bound to one signing entity."""
    channel_code = _entity_channel_code(entity_type, entity_id)
    legacy_channel_code = _legacy_channel_code(channel_type, int(row["id"]))
    payload = {
        "entity_id": entity_id,
        "legacy_id": int(row["id"]),
        "channel_code": channel_code,
        "legacy_channel_code": legacy_channel_code,
        "channel_name": channel_name,
        "channel_type": channel_type,
        "status": "ACTIVE" if int(row.get("status") or 1) == 1 else "DISABLED",
        "remark": _clean_text(row.get("plan")),
        "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at") or row.get("created_at"),
    }
    existing_id = target.execute(
        text(
            """
            SELECT id
            FROM system_order_channels
            WHERE is_deleted = FALSE
              AND (
                entity_id = :entity_id
                OR (source_type = 'LEGACY_DITCH' AND legacy_id = :legacy_id)
                OR channel_code IN (:channel_code, :legacy_channel_code)
              )
            ORDER BY id
            LIMIT 1
            """
        ),
        payload,
    ).scalar_one_or_none()
    if existing_id is not None:
        target.execute(
            text(
                """
                UPDATE system_order_channels
                SET entity_id = :entity_id,
                    legacy_id = COALESCE(legacy_id, :legacy_id),
                    channel_name = :channel_name,
                    channel_type = :channel_type,
                    source_type = 'CONTRACT_ENTITY',
                    source_id = :entity_id,
                    is_system = TRUE,
                    approval_status = 'APPROVED',
                    status = :status,
                    is_deleted = FALSE,
                    remark = COALESCE(remark, :remark),
                    updated_by = 1,
                    updated_at = COALESCE(:updated_at, NOW())
                WHERE id = :id
                """
            ),
            {**payload, "id": int(existing_id)},
        )
        return int(existing_id)
    return int(
        target.execute(
            text(
                """
                INSERT INTO system_order_channels (
                    entity_id, legacy_id, channel_code, channel_name, channel_type,
                    source_type, source_id, is_system, approval_status, status,
                    remark, is_deleted, created_by, updated_by, created_at, updated_at
                )
                VALUES (
                    :entity_id, :legacy_id, :channel_code, :channel_name, :channel_type,
                    'CONTRACT_ENTITY', :entity_id, TRUE, 'APPROVED', :status,
                    :remark, FALSE, 1, 1, COALESCE(:created_at, NOW()), COALESCE(:updated_at, NOW())
                )
                ON CONFLICT (channel_code)
                DO UPDATE SET
                    entity_id = EXCLUDED.entity_id,
                    legacy_id = COALESCE(system_order_channels.legacy_id, EXCLUDED.legacy_id),
                    channel_name = EXCLUDED.channel_name,
                    channel_type = EXCLUDED.channel_type,
                    source_type = 'CONTRACT_ENTITY',
                    source_id = EXCLUDED.source_id,
                    is_system = TRUE,
                    approval_status = 'APPROVED',
                    status = EXCLUDED.status,
                    is_deleted = FALSE,
                    remark = COALESCE(system_order_channels.remark, EXCLUDED.remark),
                    updated_by = 1,
                    updated_at = EXCLUDED.updated_at
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()
    )


def _upsert_contract_product(
    target: Connection,
    contract_id: int,
    row: dict[str, Any],
    product: dict[str, Any],
) -> int:
    """Create or refresh one contract product line from legacy channel price."""
    base_price = _amount(row.get("cooperation_money") if row.get("cooperation_money") is not None else row.get("money"))
    contract_price = _amount(row.get("money") if row.get("money") is not None else base_price)
    payload = {
        "contract_id": contract_id,
        "product_id": int(product["id"]),
        "product_name_snapshot": product["product_name"],
        "product_price": _amount(product.get("sale_price") if product.get("sale_price") is not None else product.get("original_price")),
        "contract_price": contract_price,
        "channel_base_price": base_price,
        "sort": int(row["id"]),
        "updated_at": row.get("updated_at") or row.get("created_at"),
    }
    return int(
        target.execute(
            text(
                """
                INSERT INTO contract_products (
                    contract_id, product_id, product_name_snapshot, product_price,
                    contract_price, channel_base_price, quantity, sort, is_deleted,
                    created_by, updated_by, created_at, updated_at
                )
                VALUES (
                    :contract_id, :product_id, :product_name_snapshot, :product_price,
                    :contract_price, :channel_base_price, 1, :sort, FALSE,
                    1, 1, NOW(), COALESCE(:updated_at, NOW())
                )
                ON CONFLICT (contract_id, product_id)
                DO UPDATE SET
                    product_name_snapshot = EXCLUDED.product_name_snapshot,
                    product_price = EXCLUDED.product_price,
                    contract_price = EXCLUDED.contract_price,
                    channel_base_price = EXCLUDED.channel_base_price,
                    quantity = 1,
                    sort = EXCLUDED.sort,
                    is_deleted = FALSE,
                    updated_by = 1,
                    updated_at = EXCLUDED.updated_at
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()
    )


def _legacy_approval_definition(target: Connection) -> dict[str, Any] | None:
    """Return the active approval definition/version used for legacy contract snapshots."""
    row = target.execute(
        text(
            """
            SELECT d.id AS definition_id, d.current_version_id AS version_id, d.feishu_approval_code
            FROM approval_definitions d
            WHERE d.biz_type = 'crm_contract'
              AND d.status = 'ACTIVE'
              AND d.current_version_id IS NOT NULL
              AND d.is_deleted = FALSE
            ORDER BY d.id ASC
            LIMIT 1
            """
        )
    ).mappings().first()
    return dict(row) if row else None


def _legacy_contract_snapshot(
    target: Connection,
    contract_id: int,
    entity_id: int,
    applicant_id: int,
) -> dict[str, Any]:
    """Build the approval snapshot for one historical migrated contract."""
    row = target.execute(
        text(
            """
            SELECT c.contract_no, c.contract_name, c.contract_type, c.contract_subject_type,
                   c.entity_name_snapshot, c.amount, c.currency, c.sign_method, c.sign_date,
                   c.start_date, c.end_date, c.validity_years, c.remark, ce.entity_type, u.real_name AS applicant_name
            FROM contracts c
            LEFT JOIN contract_entities ce ON ce.id = :entity_id
            LEFT JOIN unified_users u ON u.id = :applicant_id
            WHERE c.id = :contract_id
            """
        ),
        {"contract_id": contract_id, "entity_id": entity_id, "applicant_id": applicant_id},
    ).mappings().first()
    products = _fetchall(
        target,
        """
        SELECT product_name_snapshot, product_price, contract_price, channel_base_price, remark
        FROM contract_products
        WHERE contract_id = :contract_id AND is_deleted = FALSE
        ORDER BY sort ASC, id ASC
        """,
        {"contract_id": contract_id},
    )
    amount = row.get("amount") if row else None
    return {
        "contractNo": row.get("contract_no") if row else None,
        "contractName": row.get("contract_name") if row else None,
        "contractType": row.get("contract_type") if row else "渠道合同",
        "subjectType": row.get("contract_subject_type") if row else None,
        "entityName": row.get("entity_name_snapshot") if row else None,
        "entityType": row.get("entity_type") if row else None,
        "amount": float(amount) if amount is not None else None,
        "currency": row.get("currency") if row else "CNY",
        "signMethod": row.get("sign_method") if row else "历史迁移",
        "signDate": row.get("sign_date") if row else None,
        "startDate": row.get("start_date") if row else None,
        "endDate": row.get("end_date") if row else None,
        "validityYears": row.get("validity_years") if row else None,
        "attachmentCount": 0,
        "attachments": [],
        "products": [
            {
                "productNameSnapshot": item.get("product_name_snapshot"),
                "productPrice": float(item["product_price"]) if item.get("product_price") is not None else None,
                "contractPrice": float(item["contract_price"]) if item.get("contract_price") is not None else None,
                "channelBasePrice": float(item["channel_base_price"]) if item.get("channel_base_price") is not None else None,
                "remark": item.get("remark"),
            }
            for item in products
        ],
        "remark": row.get("remark") if row else None,
        "applicantName": row.get("applicant_name") if row and row.get("applicant_name") else "历史迁移",
    }


def _ensure_legacy_contract_approval(
    target: Connection,
    contract_id: int,
    contract_no: str,
    contract_name: str,
    entity_id: int,
    applicant_id: int | None,
    approval_definition: dict[str, Any] | None,
    finished_at: object | None,
) -> None:
    """Ensure one approved approval instance exists for a migrated historical contract."""
    if approval_definition is None:
        return
    existing_id = target.execute(
        text(
            """
            SELECT id
            FROM approval_instances
            WHERE biz_type = 'crm_contract'
              AND biz_id = :contract_id
              AND is_deleted = FALSE
            ORDER BY created_at DESC, id DESC
            LIMIT 1
            """
        ),
        {"contract_id": contract_id},
    ).scalar_one_or_none()
    if existing_id is not None:
        target.execute(
            text(
                """
                UPDATE approval_instances
                SET status = 'APPROVED',
                    current_node_key = 'legacy_approved',
                    current_node_name = '历史迁移审批通过',
                    latest_action = 'AUTO_APPROVE',
                    latest_action_at = COALESCE(latest_action_at, CAST(COALESCE(:finished_at, NOW()) AS TEXT)),
                    finished_at = COALESCE(finished_at, CAST(COALESCE(:finished_at, NOW()) AS TEXT)),
                    updated_by = 1,
                    updated_at = NOW()
                WHERE id = :id
                """
            ),
            {"id": int(existing_id), "finished_at": finished_at},
        )
        return

    applicant = applicant_id or 1
    snapshot = _legacy_contract_snapshot(target, contract_id, entity_id, applicant)
    variables = {
        "amount": snapshot.get("amount") or 0,
        "contractType": "渠道合同",
        "entityId": entity_id,
        "subjectType": snapshot.get("subjectType"),
        "applicantId": applicant,
        "validityYears": snapshot.get("validityYears"),
    }
    instance_id = int(
        target.execute(
            text(
                """
                INSERT INTO approval_instances (
                    instance_no, definition_id, version_id, biz_type, biz_id, biz_code,
                    title, status, current_node_key, current_node_name, applicant_id,
                    applicant_department_id, submit_source, snapshot_json, variables_json,
                    latest_action, latest_action_at, feishu_approval_code, submitted_at,
                    finished_at, is_deleted, created_by, updated_by, created_at, updated_at
                )
                VALUES (
                    :instance_no, :definition_id, :version_id, 'crm_contract', :contract_id, :contract_no,
                    :title, 'APPROVED', 'legacy_approved', '历史迁移审批通过', :applicant_id,
                    NULL, 'MIGRATION', CAST(:snapshot_json AS JSON), CAST(:variables_json AS JSON),
                    'AUTO_APPROVE', CAST(COALESCE(:finished_at, NOW()) AS TEXT), :feishu_approval_code, CAST(COALESCE(:finished_at, NOW()) AS TEXT),
                    CAST(COALESCE(:finished_at, NOW()) AS TEXT), FALSE, 1, 1, COALESCE(:finished_at, NOW()), COALESCE(:finished_at, NOW())
                )
                RETURNING id
                """
            ),
            {
                "instance_no": f"APLS{contract_no}",
                "definition_id": int(approval_definition["definition_id"]),
                "version_id": int(approval_definition["version_id"]),
                "contract_id": contract_id,
                "contract_no": contract_no,
                "title": f"合同审批 - {contract_no} - {contract_name or '-'}",
                "applicant_id": applicant,
                "snapshot_json": json.dumps(snapshot, ensure_ascii=False),
                "variables_json": json.dumps(variables, ensure_ascii=False),
                "feishu_approval_code": approval_definition.get("feishu_approval_code"),
                "finished_at": finished_at,
            },
        ).scalar_one()
    )
    target.execute(
        text(
            """
            INSERT INTO approval_action_logs (
                instance_id, task_id, action, operator_id, operator_name, from_status,
                to_status, comment, extra_json, is_deleted, created_by, updated_by,
                created_at, updated_at
            )
            VALUES (
                :instance_id, NULL, 'AUTO_APPROVE', :operator_id, '历史迁移', 'RUNNING',
                'APPROVED', '历史渠道合同迁移，自动标记为审批通过',
                CAST(:extra_json AS JSON), FALSE, 1, 1, COALESCE(:finished_at, NOW()), COALESCE(:finished_at, NOW())
            )
            """
        ),
        {
            "instance_id": instance_id,
            "operator_id": applicant,
            "extra_json": json.dumps({"source": "LEGACY_DITCH", "contractNo": contract_no}, ensure_ascii=False),
            "finished_at": finished_at,
        },
    )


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
        user_map = _legacy_user_real_name_map(source, target)
        approval_definition = _legacy_approval_definition(target)
        prices_by_channel: dict[int, list[dict[str, Any]]] = {}
        for price in prices:
            legacy_channel_id = price.get("ditch_class_id")
            if legacy_channel_id is None:
                continue
            prices_by_channel.setdefault(int(legacy_channel_id), []).append(price)
        channel_context: dict[int, dict[str, int]] = {}
        for row in channels:
            channel_name = _clean_text(row.get("name"))
            if not channel_name:
                summary.invalid_channels.append({"legacyId": row.get("id"), "reason": "渠道名称为空"})
                continue
            company_type = row.get("company_type")
            company_type_int = int(company_type) if company_type is not None else 4
            channel_type = CHANNEL_TYPE_MAP.get(company_type_int, "INDIVIDUAL")
            entity_type = ENTITY_TYPE_MAP.get(company_type_int, "INDIVIDUAL")
            if company_type is not None and int(company_type) not in CHANNEL_TYPE_MAP:
                summary.invalid_channels.append({"legacyId": row.get("id"), "companyType": company_type})
            owner_id = user_map.get(int(row.get("user_id") or 0))
            enterprise_id = None
            if entity_type == "ENTERPRISE":
                enterprise_id = _upsert_legacy_enterprise(target, row, owner_id, channel_name)
            entity_id = _upsert_contract_entity(target, row, entity_type, channel_name, enterprise_id, owner_id)
            channel_prices = prices_by_channel.get(int(row["id"]), [])
            amount = sum(
                (
                    _amount(price.get("money") if price.get("money") is not None else price.get("cooperation_money"))
                    for price in channel_prices
                ),
                Decimal("0.00"),
            )
            contract_id = _upsert_legacy_contract(
                target,
                row,
                entity_id,
                entity_type,
                channel_name,
                enterprise_id,
                owner_id,
                amount,
            )
            _ensure_legacy_contract_approval(
                target,
                contract_id,
                _legacy_contract_no(int(row["id"])),
                f"{channel_name}历史渠道合同",
                entity_id,
                owner_id,
                approval_definition,
                row.get("updated_at") or row.get("created_at"),
            )
            channel_id = _upsert_entity_channel(target, row, entity_id, entity_type, channel_type, channel_name)
            channel_context[int(row["id"])] = {"entity_id": entity_id, "contract_id": contract_id, "channel_id": channel_id}
            summary.channels_upserted += 1
        product_map = _product_map(target)
        for row in prices:
            legacy_channel_id = row.get("ditch_class_id")
            context = channel_context.get(int(legacy_channel_id)) if legacy_channel_id else None
            if context is None:
                summary.missing_channels.append({"legacyPriceId": row.get("id"), "ditchClassId": legacy_channel_id})
                continue
            product = product_map.get(int(row.get("class_class_id") or -1))
            if product is None:
                summary.missing_products.append({"legacyPriceId": row.get("id"), "classClassId": row.get("class_class_id")})
                continue
            contract_product_id = _upsert_contract_product(target, context["contract_id"], row, product)
            target.execute(
                text(
                    """
                    INSERT INTO system_order_channel_product_prices (
                        legacy_id, channel_id, entity_id, contract_id, contract_product_id,
                        product_id, product_name_snapshot, base_price, source_type, source_id,
                        status, is_deleted, created_by, updated_by, created_at, updated_at
                    )
                    VALUES (
                        :legacy_id, :channel_id, :entity_id, :contract_id, :contract_product_id,
                        :product_id, :product_name_snapshot, :base_price, 'B_CONTRACT_PRODUCT', :contract_product_id,
                        :status, FALSE, 1, 1, COALESCE(:created_at, NOW()), COALESCE(:updated_at, NOW())
                    )
                    ON CONFLICT (channel_id, product_id)
                    DO UPDATE SET
                        legacy_id = EXCLUDED.legacy_id,
                        entity_id = EXCLUDED.entity_id,
                        contract_id = EXCLUDED.contract_id,
                        contract_product_id = EXCLUDED.contract_product_id,
                        product_name_snapshot = EXCLUDED.product_name_snapshot,
                        base_price = EXCLUDED.base_price,
                        source_type = 'B_CONTRACT_PRODUCT',
                        source_id = EXCLUDED.source_id,
                        status = EXCLUDED.status,
                        is_deleted = FALSE,
                        updated_by = 1,
                        updated_at = EXCLUDED.updated_at
                    """
                ),
                {
                    "legacy_id": int(row["id"]),
                    "channel_id": context["channel_id"],
                    "entity_id": context["entity_id"],
                    "contract_id": context["contract_id"],
                    "contract_product_id": contract_product_id,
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
            SELECT id, source_class_id, ditch_class_id
            FROM students
            WHERE deleted_at IS NULL
            ORDER BY id
            """,
        )
        channel_map = _channel_map(target)
        for row in rows:
            source_class_id = int(row.get("source_class_id") or 0)
            if source_class_id != 3:
                target.execute(
                    text(
                        """
                        UPDATE c_orders
                        SET channel_id = NULL,
                            channel_assigned_at = NULL,
                            channel_assigned_by = NULL,
                            updated_at = NOW(),
                            updated_by = 1
                        WHERE source_type = 'legacy_student'
                          AND source_id = :legacy_student_id
                          AND is_deleted = FALSE
                          AND channel_id IS NOT NULL
                        """
                    ),
                    {"legacy_student_id": int(row["id"])},
                )
                continue
            if row.get("ditch_class_id") is None:
                continue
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
                "studentChannelRows": _scalar(source, "SELECT COUNT(*) FROM students WHERE deleted_at IS NULL"),
                "studentChannelEligibleRows": _scalar(
                    source,
                    "SELECT COUNT(*) FROM students WHERE deleted_at IS NULL AND source_class_id = 3 AND ditch_class_id IS NOT NULL",
                ),
            },
            "target": {
                "entities": _scalar(target, "SELECT COUNT(*) FROM contract_entities WHERE source_type = 'LEGACY_DITCH' AND is_deleted = FALSE"),
                "contracts": _scalar(target, "SELECT COUNT(*) FROM contracts WHERE contract_no LIKE 'HTLSQD%' AND is_deleted = FALSE"),
                "channels": _scalar(
                    target,
                    """
                    SELECT COUNT(*)
                    FROM system_order_channels
                    WHERE source_type = 'CONTRACT_ENTITY'
                      AND entity_id IS NOT NULL
                      AND is_deleted = FALSE
                    """,
                ),
                "prices": _scalar(
                    target,
                    """
                    SELECT COUNT(*)
                    FROM system_order_channel_product_prices
                    WHERE source_type = 'B_CONTRACT_PRODUCT'
                      AND contract_product_id IS NOT NULL
                      AND legacy_id IS NOT NULL
                      AND is_deleted = FALSE
                    """,
                ),
                "linkedOrders": _scalar(target, "SELECT COUNT(*) FROM c_orders WHERE source_type = 'legacy_student' AND channel_id IS NOT NULL AND is_deleted = FALSE"),
            },
        }
