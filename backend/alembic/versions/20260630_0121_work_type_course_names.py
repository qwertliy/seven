"""add work type course name settings

Revision ID: 20260630_0121
Revises: 20260630_0120
Create Date: 2026-06-30
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260630_0121"
down_revision = "20260630_0120"
branch_labels = None
depends_on = None


PERMISSIONS = [
    ("settings:course-name", "课程名称管理", "MENU", "/settings?tab=course-name", "SystemCourseNameManagement", "settings:crm-lead-rule", 58),
    ("settings:course-name:create", "新增课程名称", "BUTTON", None, None, "settings:course-name", 1),
    ("settings:course-name:update", "编辑课程名称", "BUTTON", None, None, "settings:course-name", 2),
    ("settings:course-name:status", "启停课程名称", "BUTTON", None, None, "settings:course-name", 3),
    ("settings:course-name:delete", "删除课程名称", "BUTTON", None, None, "settings:course-name", 4),
]


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one public table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Fetch one non-deleted permission id by code."""
    if code is None:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permissions(connection) -> None:
    """Seed course-name setting permissions and grant inherited roles."""
    super_admin_role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    parent_role_ids = [
        row[0]
        for row in connection.execute(
            sa.text(
                """
                SELECT urp.role_id
                FROM unified_role_permissions urp
                JOIN unified_permissions up ON up.id = urp.permission_id
                WHERE up.code = 'settings:crm-lead-rule' AND up.is_deleted = FALSE
                """
            )
        ).all()
    ]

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
                    INSERT INTO unified_permissions (parent_id, type, code, name, path, route_name, sort, status, is_deleted, created_by, updated_by)
                    VALUES (:parent_id, :type, :code, :name, :path, :route_name, :sort, 'ACTIVE', FALSE, 1, 1)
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
        grant_role_ids = set(parent_role_ids)
        if super_admin_role_id is not None:
            grant_role_ids.add(super_admin_role_id)
        for role_id in grant_role_ids:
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
    """Create work-type course-name settings and seed permissions."""
    connection = op.get_bind()
    if not _table_exists(connection, "work_type_course_names"):
        op.create_table(
            "work_type_course_names",
            sa.Column("work_type_id", sa.Integer(), nullable=False, comment="工种类型ID"),
            sa.Column("course_name", sa.String(length=128), nullable=False, comment="课程名称"),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0", comment="排序"),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE", comment="状态"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否删除"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["work_type_id"], ["work_types.id"]),
            sa.UniqueConstraint("work_type_id", "course_name", name="uq_work_type_course_names_type_name"),
            comment="工种课程名称配置表",
        )
        op.create_index("ix_work_type_course_names_work_type_id", "work_type_course_names", ["work_type_id"])
    op.execute("COMMENT ON TABLE work_type_course_names IS '工种课程名称配置表'")
    op.execute("COMMENT ON COLUMN work_type_course_names.work_type_id IS '工种类型ID'")
    op.execute("COMMENT ON COLUMN work_type_course_names.course_name IS '课程名称'")
    op.execute("COMMENT ON COLUMN work_type_course_names.sort IS '排序'")
    op.execute("COMMENT ON COLUMN work_type_course_names.status IS '状态'")
    op.execute("COMMENT ON COLUMN work_type_course_names.is_deleted IS '是否删除'")
    op.execute("COMMENT ON COLUMN work_type_course_names.created_by IS '创建人ID'")
    op.execute("COMMENT ON COLUMN work_type_course_names.updated_by IS '更新人ID'")
    op.execute("COMMENT ON COLUMN work_type_course_names.remark IS '备注'")
    _seed_permissions(connection)


def downgrade() -> None:
    """Drop work-type course-name settings and seeded permissions."""
    connection = op.get_bind()
    for code, *_ in reversed(PERMISSIONS):
        permission_id = _permission_id_by_code(connection, code)
        if permission_id is None:
            continue
        connection.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"), {"permission_id": permission_id})
        connection.execute(sa.text("DELETE FROM unified_permissions WHERE id = :permission_id"), {"permission_id": permission_id})
    if _table_exists(connection, "work_type_course_names"):
        op.drop_index("ix_work_type_course_names_work_type_id", table_name="work_type_course_names")
        op.drop_table("work_type_course_names")
