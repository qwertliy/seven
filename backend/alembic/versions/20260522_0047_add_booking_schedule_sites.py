"""add booking schedule and sites

Revision ID: 20260522_0047b
Revises: 20260522_0047
Create Date: 2026-05-22
"""

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260522_0047b"
down_revision = "20260522_0047"
branch_labels = None
depends_on = None


PERMISSIONS = [
    ("settings:site:menu", "站点管理", "MENU", "/settings?tab=site", "EducationSiteManagement", "settings:crm-lead-rule", 54),
    ("settings:site:create", "新增站点", "BUTTON", None, None, "settings:site:menu", 1),
    ("settings:site:update", "编辑站点", "BUTTON", None, None, "settings:site:menu", 2),
    ("settings:site:delete", "删除站点", "BUTTON", None, None, "settings:site:menu", 3),
    ("education:booking:group", "约课管理", "MENU", None, None, "education:menu", 15),
    ("education:schedule:menu", "排课管理", "MENU", "/education/schedules", "EducationScheduleList", "education:booking:group", 1),
    ("education:booking-record:menu", "预约记录", "MENU", "/education/bookings", "EducationBookingList", "education:booking:group", 2),
    ("education:checkin:menu", "签到记录", "MENU", "/education/checkins", "EducationCheckinList", "education:booking:group", 3),
    ("education:schedule:create", "新增排课", "BUTTON", None, None, "education:schedule:menu", 1),
    ("education:schedule:update", "编辑排课", "BUTTON", None, None, "education:schedule:menu", 2),
    ("education:schedule:delete", "删除排课", "BUTTON", None, None, "education:schedule:menu", 3),
    ("education:teacher:group", "讲师管理", "MENU", None, None, "product:menu", 45),
    ("education:teacher:menu", "讲师列表", "MENU", "/education/teachers", "EducationTeacherList", "education:teacher:group", 1),
    ("education:teacher:create", "新增讲师", "BUTTON", None, None, "education:teacher:menu", 1),
    ("education:teacher:update", "编辑讲师", "BUTTON", None, None, "education:teacher:menu", 2),
    ("education:teacher:delete", "删除讲师", "BUTTON", None, None, "education:teacher:menu", 3),
]

TABLE_COMMENTS = {
    "education_sites": "教务站点表",
    "education_schedules": "教务排课表",
    "education_teachers": "教务讲师表",
    "education_teacher_sites": "教务讲师教学站点关联表",
}

COLUMN_COMMENTS = {
    "site_code": "站点编码",
    "site_name": "站点名称",
    "contact_person": "联系人",
    "contact_phone": "联系电话",
    "address": "地址",
    "capacity": "容量",
    "sort": "排序",
    "status": "状态",
    "remark": "备注",
    "course_name": "课程名称",
    "course_type": "课程类型",
    "teacher_name": "讲师姓名",
    "site_id": "站点ID",
    "start_time": "开始时间",
    "end_time": "结束时间",
    "booked_count": "已预约人数",
    "user_id": "系统用户ID",
    "teacher_type": "讲师类型",
    "phone": "手机号",
    "avatar_url": "头像地址",
    "subjects": "授课科目",
    "course_count": "课程数",
    "student_count": "学员数",
    "rating": "评分",
    "teacher_id": "讲师ID",
    "created_by": "创建人ID",
    "updated_by": "更新人ID",
    "created_at": "创建时间",
    "updated_at": "更新时间",
    "is_deleted": "是否删除",
}


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists in public schema."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists in public schema."""
    return index_name in {index["name"] for index in sa.inspect(connection).get_indexes(table_name, schema="public")}


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Fetch one non-deleted permission id by code."""
    if code is None:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permissions(connection) -> None:
    """Seed booking and site permissions and grant them to super admin."""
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


def _set_comments(connection, metadata: sa.MetaData) -> None:
    """Apply table and column comments for booking models."""
    apply_model_comments(metadata)
    if connection.dialect.name != "postgresql":
        return
    inspector = sa.inspect(connection)
    preparer = connection.dialect.identifier_preparer

    def _literal(value: str) -> str:
        return "'" + value.replace("'", "''") + "'"

    for table_name, comment in TABLE_COMMENTS.items():
        if table_name not in metadata.tables or table_name not in inspector.get_table_names(schema="public"):
            continue
        connection.exec_driver_sql(f"COMMENT ON TABLE {preparer.quote(table_name)} IS {_literal(comment)}")
        existing_columns = {column["name"] for column in inspector.get_columns(table_name, schema="public")}
        for column in metadata.tables[table_name].columns:
            column_comment = COLUMN_COMMENTS.get(column.name)
            if column_comment and column.name in existing_columns:
                connection.exec_driver_sql(
                    f"COMMENT ON COLUMN {preparer.quote(table_name)}.{preparer.quote(column.name)} IS {_literal(column_comment)}"
                )


def upgrade() -> None:
    """Create booking tables and seed related permissions."""
    connection = op.get_bind()

    if not _table_exists(connection, "education_sites"):
        op.create_table(
            "education_sites",
            sa.Column("site_code", sa.String(length=64), nullable=False),
            sa.Column("site_name", sa.String(length=128), nullable=False),
            sa.Column("contact_person", sa.String(length=64), nullable=True),
            sa.Column("contact_phone", sa.String(length=32), nullable=True),
            sa.Column("address", sa.String(length=255), nullable=True),
            sa.Column("capacity", sa.Integer(), nullable=True),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("site_code", name="uq_education_sites_code"),
        )

    if not _table_exists(connection, "education_schedules"):
        op.create_table(
            "education_schedules",
            sa.Column("course_name", sa.String(length=128), nullable=False),
            sa.Column("course_type", sa.String(length=32), nullable=False),
            sa.Column("teacher_id", sa.Integer(), nullable=True),
            sa.Column("teacher_name", sa.String(length=64), nullable=True),
            sa.Column("site_id", sa.Integer(), nullable=True),
            sa.Column("site_name", sa.String(length=128), nullable=True),
            sa.Column("start_time", sa.DateTime(timezone=True), nullable=False),
            sa.Column("end_time", sa.DateTime(timezone=True), nullable=False),
            sa.Column("capacity", sa.Integer(), nullable=True),
            sa.Column("booked_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="PENDING"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(["site_id"], ["education_sites.id"]),
            sa.ForeignKeyConstraint(["teacher_id"], ["unified_users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
    if _table_exists(connection, "education_schedules"):
        columns = {column["name"] for column in sa.inspect(connection).get_columns("education_schedules", schema="public")}
        if "teacher_id" not in columns:
            op.add_column("education_schedules", sa.Column("teacher_id", sa.Integer(), nullable=True))
            op.create_foreign_key("fk_education_schedules_teacher_id_unified_users", "education_schedules", "unified_users", ["teacher_id"], ["id"])
        if not _index_exists(connection, "education_schedules", "ix_education_schedules_teacher_id"):
            op.create_index("ix_education_schedules_teacher_id", "education_schedules", ["teacher_id"])
        if not _index_exists(connection, "education_schedules", "ix_education_schedules_site_id"):
            op.create_index("ix_education_schedules_site_id", "education_schedules", ["site_id"])
        if not _index_exists(connection, "education_schedules", "ix_education_schedules_start_time"):
            op.create_index("ix_education_schedules_start_time", "education_schedules", ["start_time"])

    if not _table_exists(connection, "education_teachers"):
        op.create_table(
            "education_teachers",
            sa.Column("teacher_name", sa.String(length=64), nullable=False),
            sa.Column("teacher_type", sa.String(length=32), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=True),
            sa.Column("phone", sa.String(length=32), nullable=True),
            sa.Column("avatar_url", sa.String(length=512), nullable=True),
            sa.Column("subjects", sa.JSON(), nullable=True),
            sa.Column("course_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("student_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("rating", sa.Numeric(precision=3, scale=1), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["unified_users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
    if _table_exists(connection, "education_teachers"):
        columns = {column["name"] for column in sa.inspect(connection).get_columns("education_teachers", schema="public")}
        if "user_id" not in columns:
            op.add_column("education_teachers", sa.Column("user_id", sa.Integer(), nullable=True))
            op.create_foreign_key("fk_education_teachers_user_id_unified_users", "education_teachers", "unified_users", ["user_id"], ["id"])
        if not _index_exists(connection, "education_teachers", "ix_education_teachers_teacher_name"):
            op.create_index("ix_education_teachers_teacher_name", "education_teachers", ["teacher_name"])
        if not _index_exists(connection, "education_teachers", "ix_education_teachers_user_id"):
            op.create_index("ix_education_teachers_user_id", "education_teachers", ["user_id"])

    if not _table_exists(connection, "education_teacher_sites"):
        op.create_table(
            "education_teacher_sites",
            sa.Column("teacher_id", sa.Integer(), nullable=False),
            sa.Column("site_id", sa.Integer(), nullable=False),
            sa.Column("site_name", sa.String(length=128), nullable=False),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(["teacher_id"], ["education_teachers.id"]),
            sa.ForeignKeyConstraint(["site_id"], ["education_sites.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("teacher_id", "site_id", name="uq_education_teacher_sites_teacher_site"),
        )
    if _table_exists(connection, "education_teacher_sites"):
        if not _index_exists(connection, "education_teacher_sites", "ix_education_teacher_sites_teacher_id"):
            op.create_index("ix_education_teacher_sites_teacher_id", "education_teacher_sites", ["teacher_id"])
        if not _index_exists(connection, "education_teacher_sites", "ix_education_teacher_sites_site_id"):
            op.create_index("ix_education_teacher_sites_site_id", "education_teacher_sites", ["site_id"])

    _set_comments(connection, Base.metadata)
    _seed_permissions(connection)


def downgrade() -> None:
    """Drop booking tables and remove seeded permissions."""
    connection = op.get_bind()
    codes = [item[0] for item in PERMISSIONS]
    connection.execute(
        sa.text(
            """
            DELETE FROM unified_role_permissions
            WHERE permission_id IN (SELECT id FROM unified_permissions WHERE code = ANY(:codes))
            """
        ),
        {"codes": codes},
    )
    connection.execute(sa.text("DELETE FROM unified_permissions WHERE code = ANY(:codes)"), {"codes": codes})
    if _table_exists(connection, "education_teacher_sites"):
        op.drop_table("education_teacher_sites")
    if _table_exists(connection, "education_teachers"):
        op.drop_table("education_teachers")
    if _table_exists(connection, "education_schedules"):
        op.drop_table("education_schedules")
    if _table_exists(connection, "education_sites"):
        op.drop_table("education_sites")
