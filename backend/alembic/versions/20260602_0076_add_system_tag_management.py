"""add system tag management

Revision ID: 20260602_0076
Revises: 20260601_0075
Create Date: 2026-06-02
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260602_0076"
down_revision = "20260601_0075"
branch_labels = None
depends_on = None


PERMISSIONS = (
    ("settings:tag", "标签管理", "MENU", "/settings?tab=tag", "SystemTagManagement", "settings:crm-lead-rule", 56),
    ("settings:tag-group:create", "新增分组", "BUTTON", None, None, "settings:tag", 1),
    ("settings:tag-group:update", "编辑分组", "BUTTON", None, None, "settings:tag", 2),
    ("settings:tag-group:status", "启停分组", "BUTTON", None, None, "settings:tag", 3),
    ("settings:tag:create", "新增标签", "BUTTON", None, None, "settings:tag", 4),
    ("settings:tag:update", "编辑标签", "BUTTON", None, None, "settings:tag", 5),
)

TAG_GROUPS = (
    (6, "ASE", "CUSTOMER", 8),
    (7, "高级意向", "CUSTOMER", 4),
    (8, "意向", "CUSTOMER", 7),
    (9, "售前话术", "SCRIPT", 2),
    (10, "售后话术", "SCRIPT", 1),
    (11, "客户标签", "CUSTOMER", 0),
    (12, "初级意向", "CUSTOMER", 6),
    (13, "中级意向", "CUSTOMER", 5),
    (14, "无效线索", "CUSTOMER", 3),
)

TAGS = (
    (1, "地推新客户", "#3D96FF", 4, 6),
    (2, "地推老客户", "#3D96FF", 5, 6),
    (3, "低意向", "#F45858", 0, 8),
    (4, "中意向", "#B769F3", 0, 8),
    (5, "高意向", "#3D96FF", 0, 8),
    (6, "已加微信", "#6ABF40", 1, 6),
    (7, "有意向", "#F45858", 0, 6),
    (8, "电销新客户", "#3D96FF", 3, 6),
    (9, "电销老客户", "#3D96FF", 2, 6),
    (10, "售前", "#3D96FF", 0, 9),
    (11, "售后", "#3D96FF", 0, 10),
    (12, "客户接待", "#3D96FF", 0, 9),
    (13, "产品介绍", "#F45858", 0, 9),
    (14, "新客户", "#3D96FF", 0, 11),
    (17, "当前费用不接受", "#3D96FF", 0, 12),
    (18, "咨询对比", "#3D96FF", 0, 12),
    (19, "先简单了解下", "#3D96FF", 0, 12),
    (20, "距离太远", "#3D96FF", 0, 12),
    (21, "不符合报考条件", "#3D96FF", 0, 12),
    (22, "加微信沟通", "#3D96FF", 0, 12),
    (23, "有意向咨询", "#3D96FF", 0, 12),
    (24, "待再次沟通", "#3D96FF", 0, 13),
    (25, "满足客户需求", "#3D96FF", 0, 13),
    (26, "已成功添加微信", "#3D96FF", 0, 13),
    (27, "已向详细沟通", "#3D96FF", 0, 13),
    (28, "近期可到访", "#3D96FF", 0, 7),
    (29, "已交报名定金", "#3D96FF", 0, 7),
    (30, "微信添加不上", "#3D96FF", 0, 14),
    (31, "多次联系不上", "#3D96FF", 0, 14),
    (32, "无意向", "#3D96FF", 0, 14),
    (33, "关机", "#3D96FF", 0, 14),
    (34, "空号", "#3D96FF", 0, 14),
    (35, "联系不上", "#3D96FF", 0, 14),
    (36, "无意愿", "#3D96FF", 0, 14),
    (37, "非本人", "#3D96FF", 0, 14),
)


def _sql_literal(value: str) -> str:
    """Return one SQL string literal."""
    return "'" + value.replace("'", "''") + "'"


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Fetch one non-deleted permission id by code."""
    if code is None:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permissions(connection) -> None:
    """Seed tag management permissions and grant them to super admin."""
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
                        updated_by = 1,
                        updated_at = NOW()
                    WHERE id = :permission_id
                    """
                ),
                {**payload, "permission_id": permission_id},
            )
        if super_admin_role_id:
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


def _apply_comments(connection) -> None:
    """Apply centralized Chinese comments for tag tables."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    preparer = connection.dialect.identifier_preparer
    for table_name in ("system_tag_groups", "system_tags"):
        if table_name not in Base.metadata.tables:
            continue
        table = Base.metadata.tables[table_name]
        quoted_table = preparer.quote(table_name)
        if table.comment:
            connection.exec_driver_sql(f"COMMENT ON TABLE {quoted_table} IS {_sql_literal(table.comment)}")
        existing_columns = {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}
        for column in table.columns:
            if column.comment and column.name in existing_columns:
                connection.exec_driver_sql(
                    f"COMMENT ON COLUMN {quoted_table}.{preparer.quote(column.name)} IS {_sql_literal(column.comment)}"
                )


def _seed_tags(connection) -> None:
    """Seed initial tag groups and tags from the provided old-system SQL."""
    for legacy_id, group_name, module, sort in TAG_GROUPS:
        connection.execute(
            sa.text(
                """
                INSERT INTO system_tag_groups (
                    legacy_id, group_name, module, sort, status,
                    is_deleted, created_by, updated_by
                )
                VALUES (:legacy_id, :group_name, :module, :sort, 'ACTIVE', FALSE, 1, 1)
                ON CONFLICT (group_name, module) DO UPDATE
                SET legacy_id = EXCLUDED.legacy_id,
                    sort = EXCLUDED.sort,
                    status = 'ACTIVE',
                    is_deleted = FALSE,
                    updated_by = 1,
                    updated_at = NOW()
                """
            ),
            {"legacy_id": legacy_id, "group_name": group_name, "module": module, "sort": sort},
        )

    group_ids = dict(
        connection.execute(sa.text("SELECT legacy_id, id FROM system_tag_groups WHERE legacy_id IS NOT NULL")).all()
    )
    for legacy_id, tag_name, color, sort, legacy_group_id in TAGS:
        group_id = group_ids.get(legacy_group_id)
        if group_id is None:
            continue
        connection.execute(
            sa.text(
                """
                INSERT INTO system_tags (
                    legacy_id, tag_group_id, tag_name, color, sort, status,
                    is_deleted, created_by, updated_by
                )
                VALUES (
                    :legacy_id, :tag_group_id, :tag_name, :color, :sort,
                    'ACTIVE', FALSE, 1, 1
                )
                ON CONFLICT (tag_group_id, tag_name) DO UPDATE
                SET legacy_id = EXCLUDED.legacy_id,
                    color = EXCLUDED.color,
                    sort = EXCLUDED.sort,
                    status = 'ACTIVE',
                    is_deleted = FALSE,
                    updated_by = 1,
                    updated_at = NOW()
                """
            ),
            {
                "legacy_id": legacy_id,
                "tag_group_id": group_id,
                "tag_name": tag_name,
                "color": color,
                "sort": sort,
            },
        )


def upgrade() -> None:
    """Create tag management tables, comments, permissions and seed data."""
    connection = op.get_bind()
    if not _table_exists(connection, "system_tag_groups"):
        op.create_table(
            "system_tag_groups",
            sa.Column("legacy_id", sa.Integer(), nullable=True),
            sa.Column("group_name", sa.String(length=128), nullable=False),
            sa.Column("module", sa.String(length=32), nullable=False, server_default="CUSTOMER"),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("group_name", "module", name="uq_system_tag_groups_name_module"),
        )
        op.create_index(op.f("ix_system_tag_groups_legacy_id"), "system_tag_groups", ["legacy_id"], unique=False)
        op.create_index(op.f("ix_system_tag_groups_module"), "system_tag_groups", ["module"], unique=False)
    if not _table_exists(connection, "system_tags"):
        op.create_table(
            "system_tags",
            sa.Column("legacy_id", sa.Integer(), nullable=True),
            sa.Column("tag_group_id", sa.Integer(), nullable=False),
            sa.Column("tag_name", sa.String(length=128), nullable=False),
            sa.Column("color", sa.String(length=32), nullable=False, server_default="#3D96FF"),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(["tag_group_id"], ["system_tag_groups.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("tag_group_id", "tag_name", name="uq_system_tags_group_name"),
        )
        op.create_index(op.f("ix_system_tags_legacy_id"), "system_tags", ["legacy_id"], unique=False)
        op.create_index(op.f("ix_system_tags_tag_group_id"), "system_tags", ["tag_group_id"], unique=False)
    _apply_comments(connection)
    _seed_permissions(connection)
    _seed_tags(connection)


def downgrade() -> None:
    """Drop tag management tables and permissions."""
    connection = op.get_bind()
    code_params = {f"code_{index}": item[0] for index, item in enumerate(PERMISSIONS)}
    code_names = ", ".join(f":{key}" for key in code_params)
    permission_ids = [item[0] for item in connection.execute(sa.text(f"SELECT id FROM unified_permissions WHERE code IN ({code_names})"), code_params).all()]
    if permission_ids:
        id_params = {f"id_{index}": permission_id for index, permission_id in enumerate(permission_ids)}
        id_names = ", ".join(f":{key}" for key in id_params)
        connection.execute(sa.text(f"DELETE FROM unified_role_permissions WHERE permission_id IN ({id_names})"), id_params)
        connection.execute(sa.text(f"DELETE FROM unified_permissions WHERE id IN ({id_names})"), id_params)
    if _table_exists(connection, "system_tags"):
        op.drop_index(op.f("ix_system_tags_tag_group_id"), table_name="system_tags")
        op.drop_index(op.f("ix_system_tags_legacy_id"), table_name="system_tags")
        op.drop_table("system_tags")
    if _table_exists(connection, "system_tag_groups"):
        op.drop_index(op.f("ix_system_tag_groups_module"), table_name="system_tag_groups")
        op.drop_index(op.f("ix_system_tag_groups_legacy_id"), table_name="system_tag_groups")
        op.drop_table("system_tag_groups")
