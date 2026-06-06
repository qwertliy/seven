"""add ai phone customer field configuration

Revision ID: 20260603_0079
Revises: 20260602_0078
Create Date: 2026-06-03
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260603_0079"
down_revision = "20260602_0078"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one public table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Return one active permission id by code."""
    if not code:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permission(
    connection,
    code: str,
    name: str,
    permission_type: str,
    path: str | None,
    component: str | None,
    parent_code: str | None,
    sort: int,
) -> None:
    """Insert or update one permission and grant it to super admin."""
    parent_id = _permission_id_by_code(connection, parent_code)
    existing_id = _permission_id_by_code(connection, code)
    payload = {
        "id": existing_id,
        "parent_id": parent_id,
        "type": permission_type,
        "code": code,
        "name": name,
        "path": path,
        "component": component,
        "sort": sort,
    }
    if existing_id is None:
        permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, path, component, sort,
                    status, is_deleted, created_by, updated_by
                )
                VALUES (
                    :parent_id, :type, :code, :name, :path, :component, :sort,
                    'ACTIVE', FALSE, 1, 1
                )
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()
    else:
        permission_id = existing_id
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET parent_id = :parent_id,
                    type = :type,
                    name = :name,
                    path = :path,
                    component = :component,
                    sort = :sort,
                    status = 'ACTIVE',
                    updated_by = 1
                WHERE id = :id
                """
            ),
            payload,
        )
    role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    if role_id is not None:
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                VALUES (:role_id, :permission_id, 1)
                ON CONFLICT (role_id, permission_id) DO NOTHING
                """
            ),
            {"role_id": role_id, "permission_id": permission_id},
        )


def upgrade() -> None:
    """Create AI phone customer field cache and seed related permissions."""
    connection = op.get_bind()
    if not _table_exists(connection, "ai_phone_customer_fields"):
        op.create_table(
            "ai_phone_customer_fields",
            sa.Column("external_id", sa.String(length=128), nullable=False, comment="三方字段ID"),
            sa.Column("field_name", sa.String(length=128), nullable=True, comment="字段名称"),
            sa.Column("field_key", sa.String(length=128), nullable=True, comment="字段标识"),
            sa.Column("field_type", sa.String(length=64), nullable=True, comment="字段类型"),
            sa.Column("field_category", sa.String(length=64), nullable=True, comment="字段分类"),
            sa.Column("is_required", sa.Boolean(), nullable=False, comment="是否必填"),
            sa.Column("enabled", sa.Boolean(), nullable=False, comment="启用状态"),
            sa.Column("sort", sa.Integer(), nullable=False, comment="排序"),
            sa.Column("options", sa.JSON(), nullable=True, comment="字段选项"),
            sa.Column("third_updated_at", sa.DateTime(timezone=True), nullable=True, comment="三方更新时间"),
            sa.Column("raw_payload", sa.JSON(), nullable=True, comment="三方原始数据"),
            sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True, comment="最后同步时间"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.Column("is_deleted", sa.Boolean(), server_default=sa.false(), nullable=False, comment="是否删除"),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False, comment="更新时间"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("external_id", name="uq_ai_phone_customer_fields_external_id"),
            comment="AI客户参数配置字段缓存表",
        )
        for column in (
            "field_name",
            "field_key",
            "field_type",
            "field_category",
            "enabled",
            "third_updated_at",
            "last_synced_at",
            "is_deleted",
        ):
            op.create_index(op.f(f"ix_ai_phone_customer_fields_{column}"), "ai_phone_customer_fields", [column])

    _seed_permission(
        connection,
        "ai-phone:customer-field:menu",
        "AI客户参数配置",
        "MENU",
        "/ai-phone/customer-fields",
        "AiPhoneCustomerFields",
        "ai-phone:menu",
        4,
    )
    _seed_permission(
        connection,
        "ai-phone:customer-field:sync",
        "同步AI客户参数配置",
        "BUTTON",
        None,
        None,
        "ai-phone:customer-field:menu",
        1,
    )
    _seed_permission(
        connection,
        "ai-phone:customer-field:update",
        "编辑AI客户参数字段",
        "BUTTON",
        None,
        None,
        "ai-phone:customer-field:menu",
        2,
    )
    _seed_permission(
        connection,
        "ai-phone:customer-field:delete",
        "删除AI客户参数字段",
        "BUTTON",
        None,
        None,
        "ai-phone:customer-field:menu",
        3,
    )
    apply_model_comments(Base.metadata)


def downgrade() -> None:
    """Drop AI phone customer field cache."""
    connection = op.get_bind()
    connection.execute(
        sa.text(
            """
            DELETE FROM unified_role_permissions
            WHERE permission_id IN (
                SELECT id FROM unified_permissions
                WHERE code IN (
                    'ai-phone:customer-field:delete',
                    'ai-phone:customer-field:update',
                    'ai-phone:customer-field:sync',
                    'ai-phone:customer-field:menu'
                )
            )
            """
        )
    )
    connection.execute(
        sa.text(
            """
            DELETE FROM unified_permissions
            WHERE code IN (
                'ai-phone:customer-field:delete',
                'ai-phone:customer-field:update',
                'ai-phone:customer-field:sync',
                'ai-phone:customer-field:menu'
            )
            """
        )
    )
    if _table_exists(connection, "ai_phone_customer_fields"):
        op.drop_table("ai_phone_customer_fields")
