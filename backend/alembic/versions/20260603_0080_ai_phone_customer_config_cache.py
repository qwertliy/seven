"""add ai phone customer config cache tables

Revision ID: 20260603_0080
Revises: 20260603_0079
Create Date: 2026-06-03
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260603_0080"
down_revision = "20260603_0079"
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


def _seed_permission(connection, code: str, name: str, permission_type: str, path: str | None, component: str | None, parent_code: str | None, sort: int) -> None:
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


def _create_common_columns() -> list[sa.Column]:
    """Return columns common to AI phone config cache tables."""
    return [
        sa.Column("third_created_at", sa.DateTime(timezone=True), nullable=True, comment="三方创建时间"),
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
    ]


def upgrade() -> None:
    """Create AI phone customer config cache tables and seed permissions."""
    connection = op.get_bind()
    if not _table_exists(connection, "ai_phone_customer_lifecycle_groups"):
        op.create_table(
            "ai_phone_customer_lifecycle_groups",
            sa.Column("external_id", sa.String(length=128), nullable=False, comment="三方生命周期分组ID"),
            sa.Column("group_name", sa.String(length=128), nullable=True, comment="生命周期分组名称"),
            sa.Column("is_default", sa.Boolean(), nullable=False, comment="是否默认分组"),
            sa.Column("departments", sa.JSON(), nullable=True, comment="应用部门列表"),
            sa.Column("statuses", sa.JSON(), nullable=True, comment="生命周期状态列表"),
            *_create_common_columns(),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("external_id", name="uq_ai_phone_customer_lifecycle_groups_external_id"),
            comment="AI客户生命周期分组缓存表",
        )
        for column in ("group_name", "third_updated_at", "last_synced_at", "is_deleted"):
            op.create_index(op.f(f"ix_ai_phone_customer_lifecycle_groups_{column}"), "ai_phone_customer_lifecycle_groups", [column])

    if not _table_exists(connection, "ai_phone_customer_groups"):
        op.create_table(
            "ai_phone_customer_groups",
            sa.Column("external_id", sa.String(length=128), nullable=False, comment="三方客户分组ID"),
            sa.Column("group_name", sa.String(length=128), nullable=True, comment="分组名称"),
            sa.Column("group_level", sa.Integer(), nullable=False, comment="分组级别"),
            sa.Column("group_type", sa.Integer(), nullable=False, comment="分组类型"),
            sa.Column("customer_count", sa.Integer(), nullable=False, comment="客户数量"),
            sa.Column("description", sa.String(length=500), nullable=True, comment="描述"),
            *_create_common_columns(),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("external_id", name="uq_ai_phone_customer_groups_external_id"),
            comment="AI客户分组缓存表",
        )
        for column in ("group_name", "group_level", "group_type", "third_updated_at", "last_synced_at", "is_deleted"):
            op.create_index(op.f(f"ix_ai_phone_customer_groups_{column}"), "ai_phone_customer_groups", [column])

    if not _table_exists(connection, "ai_phone_customer_channels"):
        op.create_table(
            "ai_phone_customer_channels",
            sa.Column("external_id", sa.String(length=128), nullable=False, comment="三方渠道ID"),
            sa.Column("channel_name", sa.String(length=128), nullable=True, comment="渠道名称"),
            sa.Column("channel_code", sa.String(length=64), nullable=True, comment="渠道编码"),
            sa.Column("channel_type", sa.Integer(), nullable=False, comment="渠道类型"),
            sa.Column("customer_count", sa.Integer(), nullable=False, comment="客户数量"),
            sa.Column("can_delete", sa.Boolean(), nullable=False, comment="是否可管理"),
            sa.Column("status", sa.Integer(), nullable=False, comment="状态"),
            *_create_common_columns(),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("external_id", name="uq_ai_phone_customer_channels_external_id"),
            comment="AI客户渠道缓存表",
        )
        for column in ("channel_name", "channel_code", "channel_type", "can_delete", "status", "third_updated_at", "last_synced_at", "is_deleted"):
            op.create_index(op.f(f"ix_ai_phone_customer_channels_{column}"), "ai_phone_customer_channels", [column])

    if not _table_exists(connection, "ai_phone_customer_tags"):
        op.create_table(
            "ai_phone_customer_tags",
            sa.Column("external_id", sa.String(length=128), nullable=False, comment="三方标签ID"),
            sa.Column("tag_name", sa.String(length=128), nullable=True, comment="标签名称"),
            sa.Column("tag_type", sa.Integer(), nullable=False, comment="标签类型"),
            sa.Column("tag_type_text", sa.String(length=64), nullable=True, comment="标签类型文本"),
            sa.Column("object_type", sa.Integer(), nullable=False, comment="标签对象类型"),
            sa.Column("customer_count", sa.Integer(), nullable=False, comment="客户数量"),
            sa.Column("description", sa.String(length=500), nullable=True, comment="描述"),
            sa.Column("departments", sa.JSON(), nullable=True, comment="可见部门列表"),
            sa.Column("creator_external_id", sa.String(length=128), nullable=True, comment="三方创建人ID"),
            sa.Column("creator_name", sa.String(length=128), nullable=True, comment="三方创建人名称"),
            *_create_common_columns(),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("external_id", name="uq_ai_phone_customer_tags_external_id"),
            comment="AI客户标签缓存表",
        )
        for column in ("tag_name", "tag_type", "object_type", "creator_external_id", "third_updated_at", "last_synced_at", "is_deleted"):
            op.create_index(op.f(f"ix_ai_phone_customer_tags_{column}"), "ai_phone_customer_tags", [column])

    permissions = [
        ("ai-phone:customer-lifecycle:menu", "客户生命周期管理", "MENU", "/ai-phone/customer-lifecycle", "AiPhoneCustomerLifecycle", "ai-phone:menu", 5),
        ("ai-phone:customer-lifecycle:sync", "同步客户生命周期", "BUTTON", None, None, "ai-phone:customer-lifecycle:menu", 1),
        ("ai-phone:customer-group:menu", "客户分组管理", "MENU", "/ai-phone/customer-groups", "AiPhoneCustomerGroups", "ai-phone:menu", 6),
        ("ai-phone:customer-group:sync", "同步客户分组", "BUTTON", None, None, "ai-phone:customer-group:menu", 1),
        ("ai-phone:customer-channel:menu", "渠道管理", "MENU", "/ai-phone/customer-channels", "AiPhoneCustomerChannels", "ai-phone:menu", 7),
        ("ai-phone:customer-channel:sync", "同步渠道", "BUTTON", None, None, "ai-phone:customer-channel:menu", 1),
        ("ai-phone:customer-tag:menu", "标签管理", "MENU", "/ai-phone/customer-tags", "AiPhoneCustomerTags", "ai-phone:menu", 8),
        ("ai-phone:customer-tag:sync", "同步标签", "BUTTON", None, None, "ai-phone:customer-tag:menu", 1),
    ]
    for permission in permissions:
        _seed_permission(connection, *permission)
    apply_model_comments(Base.metadata)


def downgrade() -> None:
    """Drop AI phone customer config cache tables."""
    connection = op.get_bind()
    codes = (
        "ai-phone:customer-lifecycle:sync",
        "ai-phone:customer-lifecycle:menu",
        "ai-phone:customer-group:sync",
        "ai-phone:customer-group:menu",
        "ai-phone:customer-channel:sync",
        "ai-phone:customer-channel:menu",
        "ai-phone:customer-tag:sync",
        "ai-phone:customer-tag:menu",
    )
    connection.execute(
        sa.text("DELETE FROM unified_role_permissions WHERE permission_id IN (SELECT id FROM unified_permissions WHERE code = ANY(:codes))"),
        {"codes": list(codes)},
    )
    connection.execute(sa.text("DELETE FROM unified_permissions WHERE code = ANY(:codes)"), {"codes": list(codes)})
    for table in (
        "ai_phone_customer_tags",
        "ai_phone_customer_channels",
        "ai_phone_customer_groups",
        "ai_phone_customer_lifecycle_groups",
    ):
        if _table_exists(connection, table):
            op.drop_table(table)
