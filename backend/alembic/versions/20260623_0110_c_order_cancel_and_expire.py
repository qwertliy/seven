"""add c order cancel and expire support

Revision ID: 20260623_0110
Revises: 20260617_0101
Create Date: 2026-06-23
"""

from __future__ import annotations

import contextlib
from datetime import UTC, datetime, timedelta

from alembic import op
import sqlalchemy as sa

revision = "20260623_0110"
down_revision = "20260622_0103"
branch_labels = None
depends_on = None


TABLE_COMMENT = "订单表"

COLUMN_COMMENTS = {
    "expire_at": "过期时间",
    "canceled_at": "取消时间",
    "cancel_reason": "取消原因",
    "payment_business_subject_id": "支付主体ID",
    "payment_business_subject_name": "支付主体名称",
    "payment_business_subject_snapshot": "支付主体快照",
}

PERMISSIONS = [
    ("crm:c-deal:cancel", "取消订单", "BUTTON", None, None, "crm:c-deal:list", 4),
]

DEFAULT_JOB = {
    "job_code": "C_ORDER_EXPIRE_CANCEL_DAILY",
    "job_name": "C端订单超期自动取消",
    "category": "PAYMENT",
    "handler_key": "c_order_expire_cancel",
    "interval_minutes": 1440,
    "lookback_minutes": 1440,
    "enabled": True,
    "settings": {"expireDays": 7},
}


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists."""
    if not _table_exists(connection, table_name):
        return False
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists."""
    if not _table_exists(connection, table_name):
        return False
    return index_name in {index["name"] for index in sa.inspect(connection).get_indexes(table_name, schema="public")}


def _permission_id_by_code(connection, code: str) -> int | None:
    """Fetch one permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permissions(connection) -> None:
    """Seed cancel-order permission."""
    super_admin_role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    for code, name, permission_type, path, route_name, parent_code, sort in PERMISSIONS:
        parent_id = _permission_id_by_code(connection, parent_code)
        existing_id = _permission_id_by_code(connection, code)
        payload = {
            "parent_id": parent_id,
            "type": permission_type,
            "code": code,
            "name": name,
            "path": path,
            "route_name": route_name,
            "sort": sort,
        }
        if existing_id is None:
            permission_id = connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_permissions (
                        parent_id, type, code, name, path, route_name, sort,
                        status, is_deleted, created_by, updated_by
                    )
                    VALUES (
                        :parent_id, :type, :code, :name, :path, :route_name, :sort,
                        'ACTIVE', FALSE, 1, 1
                    )
                    RETURNING id
                    """
                ),
                payload,
            ).scalar_one()
        else:
            permission_id = existing_id
            payload["id"] = existing_id
            connection.execute(
                sa.text(
                    """
                    UPDATE unified_permissions
                    SET parent_id = :parent_id,
                        type = :type,
                        name = :name,
                        path = :path,
                        route_name = :route_name,
                        sort = :sort,
                        status = 'ACTIVE',
                        is_deleted = FALSE,
                        updated_by = 1
                    WHERE id = :id
                    """
                ),
                payload,
            )
        if super_admin_role_id is not None:
            connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                    VALUES (:role_id, :permission_id, 1)
                    ON CONFLICT (role_id, permission_id) DO NOTHING
                    """
                ),
                {"role_id": super_admin_role_id, "permission_id": permission_id},
            )


def _seed_scheduled_jobs(connection) -> None:
    """Seed the expire-cancel scheduled job."""
    existing = connection.execute(
        sa.text("SELECT id FROM scheduled_jobs WHERE job_code = :job_code"),
        {"job_code": DEFAULT_JOB["job_code"]},
    ).scalar_one_or_none()
    if existing is None:
        connection.execute(
            sa.text(
                """
                INSERT INTO scheduled_jobs (
                    job_code, job_name, category, handler_key, schedule_type,
                    interval_minutes, lookback_minutes, enabled, running_status,
                    last_run_summary, last_run_snapshot, max_concurrency, batch_size,
                    retry_count, timeout_seconds, settings, status, created_by, updated_by
                )
                VALUES (
                    :job_code, :job_name, :category, :handler_key, 'DAILY',
                    :interval_minutes, :lookback_minutes, :enabled, 'IDLE',
                    '{}'::json, '{}'::json, 1, 100,
                    3, 120, CAST(:settings AS json), 'ACTIVE', 1, 1
                )
                """
            ),
            {**DEFAULT_JOB, "settings": '{"expireDays": 7}'},
        )
    connection.execute(
        sa.text(
            """
            UPDATE scheduled_jobs
            SET job_name = :job_name,
                category = :category,
                handler_key = :handler_key,
                schedule_type = 'DAILY',
                interval_minutes = :interval_minutes,
                lookback_minutes = :lookback_minutes,
                enabled = :enabled,
                settings = CAST(:settings AS json),
                status = 'ACTIVE',
                updated_by = 1
            WHERE job_code = :job_code
            """
        ),
        {**DEFAULT_JOB, "settings": '{"expireDays": 7}'},
    )


def _apply_comments(connection) -> None:
    """Apply column comments when supported."""
    if connection.dialect.name != "postgresql":
        return
    if _table_exists(connection, "c_orders"):
        connection.execute(sa.text("COMMENT ON TABLE c_orders IS '订单表'"))
        for column_name, comment in COLUMN_COMMENTS.items():
            if _column_exists(connection, "c_orders", column_name):
                escaped = comment.replace("'", "''")
                connection.execute(sa.text(f"COMMENT ON COLUMN c_orders.{column_name} IS '{escaped}'"))


def upgrade() -> None:
    """Add order expiry columns and related seeds."""
    connection = op.get_bind()
    if _table_exists(connection, "c_orders"):
        if not _column_exists(connection, "c_orders", "expire_at"):
            op.add_column("c_orders", sa.Column("expire_at", sa.DateTime(timezone=True), nullable=True))
        if not _column_exists(connection, "c_orders", "canceled_at"):
            op.add_column("c_orders", sa.Column("canceled_at", sa.DateTime(timezone=True), nullable=True))
        if not _column_exists(connection, "c_orders", "cancel_reason"):
            op.add_column("c_orders", sa.Column("cancel_reason", sa.Text(), nullable=True))
        if not _column_exists(connection, "c_orders", "payment_business_subject_id"):
            op.add_column("c_orders", sa.Column("payment_business_subject_id", sa.Integer(), nullable=True))
        if not _column_exists(connection, "c_orders", "payment_business_subject_name"):
            op.add_column("c_orders", sa.Column("payment_business_subject_name", sa.String(length=128), nullable=True))
        if not _column_exists(connection, "c_orders", "payment_business_subject_snapshot"):
            op.add_column("c_orders", sa.Column("payment_business_subject_snapshot", sa.JSON(), nullable=True))
        if connection.dialect.name == "postgresql":
            if not _index_exists(connection, "c_orders", "ix_c_orders_expire_at"):
                op.create_index("ix_c_orders_expire_at", "c_orders", ["expire_at"], unique=False)
            if not _index_exists(connection, "c_orders", "ix_c_orders_canceled_at"):
                op.create_index("ix_c_orders_canceled_at", "c_orders", ["canceled_at"], unique=False)
            if not _index_exists(connection, "c_orders", "ix_c_orders_payment_business_subject_id"):
                op.create_index("ix_c_orders_payment_business_subject_id", "c_orders", ["payment_business_subject_id"], unique=False)
        connection.execute(
            sa.text(
                """
                UPDATE c_orders
                SET expire_at = COALESCE(expire_at, created_at + INTERVAL '7 days')
                WHERE is_deleted = FALSE
                  AND product_id IS NOT NULL
                  AND expire_at IS NULL
                  AND payment_status = 'UNPAID'
                """
            )
        )
        connection.execute(
            sa.text(
                """
                UPDATE c_orders o
                SET payment_business_subject_id = COALESCE(payment_business_subject_id, p.business_subject_id, p.payment_config_subject_id)
                FROM (
                    SELECT DISTINCT ON (order_id)
                        order_id,
                        business_subject_id,
                        COALESCE(
                            business_subject_id,
                            CASE
                                WHEN payment_config_id IS NULL THEN NULL
                                ELSE (
                                    SELECT business_subject_id
                                    FROM system_payment_channel_configs
                                    WHERE id = c_payment_orders.payment_config_id AND is_deleted = FALSE
                                )
                            END
                        ) AS payment_config_subject_id
                    FROM c_payment_orders
                    ORDER BY order_id, paid_at DESC NULLS LAST, id DESC
                ) p
                WHERE o.id = p.order_id
                  AND (o.payment_business_subject_id IS NULL OR o.payment_business_subject_name IS NULL OR o.payment_business_subject_snapshot IS NULL)
                """
            )
        )
        _apply_comments(connection)
    _seed_permissions(connection)
    _seed_scheduled_jobs(connection)


def downgrade() -> None:
    """Keep business data; only remove added indexes and soft-delete seed permissions."""
    connection = op.get_bind()
    for code in [item[0] for item in PERMISSIONS]:
        permission_id = _permission_id_by_code(connection, code)
        if permission_id is not None:
            connection.execute(sa.text("UPDATE unified_permissions SET is_deleted = TRUE, status = 'DISABLED', updated_by = 1 WHERE id = :id"), {"id": permission_id})
    connection.execute(
        sa.text(
            "UPDATE scheduled_jobs SET is_deleted = TRUE, status = 'DISABLED', updated_by = 1 WHERE job_code = :job_code",
        ),
        {"job_code": DEFAULT_JOB["job_code"]},
    )
    if _table_exists(connection, "c_orders") and connection.dialect.name == "postgresql":
        with contextlib.suppress(Exception):
            if _index_exists(connection, "c_orders", "ix_c_orders_payment_business_subject_id"):
                op.drop_index("ix_c_orders_payment_business_subject_id", table_name="c_orders")
        with contextlib.suppress(Exception):
            if _index_exists(connection, "c_orders", "ix_c_orders_canceled_at"):
                op.drop_index("ix_c_orders_canceled_at", table_name="c_orders")
        with contextlib.suppress(Exception):
            if _index_exists(connection, "c_orders", "ix_c_orders_expire_at"):
                op.drop_index("ix_c_orders_expire_at", table_name="c_orders")
