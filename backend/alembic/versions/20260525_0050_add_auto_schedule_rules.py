"""add education auto schedule rules

Revision ID: 20260525_0050
Revises: 20260522_0047
Create Date: 2026-05-25
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260525_0050"
down_revision = "20260522_0047"
branch_labels = None
depends_on = None


PERMISSIONS = [
    ("education:teaching:group", "教学管理", "MENU", None, None, "education:menu", 16),
    ("education:auto-schedule:menu", "自动排课管理", "MENU", "/education/auto-schedules", "EducationAutoScheduleList", "education:teaching:group", 2),
    ("education:auto-schedule:create", "新增自动排课规则", "BUTTON", None, None, "education:auto-schedule:menu", 1),
    ("education:auto-schedule:update", "编辑自动排课规则", "BUTTON", None, None, "education:auto-schedule:menu", 2),
    ("education:auto-schedule:delete", "删除自动排课规则", "BUTTON", None, None, "education:auto-schedule:menu", 3),
    ("education:auto-schedule:generate", "生成自动排课计划", "BUTTON", None, None, "education:auto-schedule:menu", 4),
    ("education:auto-schedule:confirm", "确认排班", "BUTTON", None, None, "education:auto-schedule:menu", 5),
    ("education:auto-schedule:reset", "重置待确认排课", "BUTTON", None, None, "education:auto-schedule:menu", 6),
]


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return sa.inspect(connection).has_table(table_name, schema="public")


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists."""
    return any(index["name"] == index_name for index in sa.inspect(connection).get_indexes(table_name, schema="public"))


def _seed_permissions(connection) -> None:
    """Seed auto schedule permissions and grant them to super admin."""
    rows = connection.execute(sa.text("SELECT id, code FROM unified_permissions")).mappings().all()
    code_to_id = {row["code"]: row["id"] for row in rows}
    super_role_id = connection.execute(sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' LIMIT 1")).scalar_one_or_none()
    for code, name, type_, path, route_name, parent_code, sort in PERMISSIONS:
        parent_id = code_to_id.get(parent_code) if parent_code else None
        permission_id = code_to_id.get(code)
        if permission_id is None:
            permission_id = connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_permissions (code, name, type, path, route_name, parent_id, sort, status, is_deleted, created_by, updated_by)
                    VALUES (:code, :name, :type, :path, :route_name, :parent_id, :sort, 'ACTIVE', false, 1, 1)
                    RETURNING id
                    """
                ),
                {"code": code, "name": name, "type": type_, "path": path, "route_name": route_name, "parent_id": parent_id, "sort": sort},
            ).scalar_one()
            code_to_id[code] = permission_id
        else:
            connection.execute(
                sa.text(
                    """
                    UPDATE unified_permissions
                    SET name = :name, type = :type, path = :path, route_name = :route_name, parent_id = :parent_id, sort = :sort, updated_by = 1
                    WHERE id = :id
                    """
                ),
                {"id": permission_id, "name": name, "type": type_, "path": path, "route_name": route_name, "parent_id": parent_id, "sort": sort},
            )
        if super_role_id is not None:
            connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                    SELECT :role_id, :permission_id, 1
                    WHERE NOT EXISTS (
                        SELECT 1 FROM unified_role_permissions WHERE role_id = :role_id AND permission_id = :permission_id
                    )
                    """
                ),
                {"role_id": super_role_id, "permission_id": permission_id},
            )


def upgrade() -> None:
    """Create auto schedule rule tables and permissions."""
    connection = op.get_bind()
    if not _table_exists(connection, "education_auto_schedule_rules"):
        op.create_table(
            "education_auto_schedule_rules",
            sa.Column("rule_code", sa.String(length=64), nullable=False),
            sa.Column("rule_name", sa.String(length=128), nullable=False),
            sa.Column("course_name", sa.String(length=128), nullable=False),
            sa.Column("course_type", sa.String(length=32), nullable=False),
            sa.Column("schedule_time_slots", sa.JSON(), nullable=True),
            sa.Column("include_weekends", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("include_holidays", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("holiday_dates", sa.JSON(), nullable=True),
            sa.Column("capacity", sa.Integer(), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("rule_code", name="uq_education_auto_schedule_rules_code"),
        )
    if _table_exists(connection, "education_auto_schedule_rules") and not _index_exists(connection, "education_auto_schedule_rules", "ix_education_auto_schedule_rules_rule_name"):
        op.create_index("ix_education_auto_schedule_rules_rule_name", "education_auto_schedule_rules", ["rule_name"])

    if not _table_exists(connection, "education_auto_schedule_rule_sites"):
        op.create_table(
            "education_auto_schedule_rule_sites",
            sa.Column("rule_id", sa.Integer(), nullable=False),
            sa.Column("site_id", sa.Integer(), nullable=False),
            sa.Column("site_name", sa.String(length=128), nullable=False),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(["rule_id"], ["education_auto_schedule_rules.id"]),
            sa.ForeignKeyConstraint(["site_id"], ["education_sites.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("rule_id", "site_id", name="uq_auto_schedule_rule_sites_rule_site"),
        )
    if _table_exists(connection, "education_auto_schedule_rule_sites"):
        if not _index_exists(connection, "education_auto_schedule_rule_sites", "ix_education_auto_schedule_rule_sites_rule_id"):
            op.create_index("ix_education_auto_schedule_rule_sites_rule_id", "education_auto_schedule_rule_sites", ["rule_id"])
        if not _index_exists(connection, "education_auto_schedule_rule_sites", "ix_education_auto_schedule_rule_sites_site_id"):
            op.create_index("ix_education_auto_schedule_rule_sites_site_id", "education_auto_schedule_rule_sites", ["site_id"])

    if not _table_exists(connection, "education_auto_schedule_rule_teachers"):
        op.create_table(
            "education_auto_schedule_rule_teachers",
            sa.Column("rule_id", sa.Integer(), nullable=False),
            sa.Column("teacher_id", sa.Integer(), nullable=False),
            sa.Column("teacher_name", sa.String(length=64), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(["rule_id"], ["education_auto_schedule_rules.id"]),
            sa.ForeignKeyConstraint(["teacher_id"], ["education_teachers.id"]),
            sa.ForeignKeyConstraint(["user_id"], ["unified_users.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("rule_id", "teacher_id", name="uq_auto_schedule_rule_teachers_rule_teacher"),
        )
    if _table_exists(connection, "education_auto_schedule_rule_teachers"):
        if not _index_exists(connection, "education_auto_schedule_rule_teachers", "ix_education_auto_schedule_rule_teachers_rule_id"):
            op.create_index("ix_education_auto_schedule_rule_teachers_rule_id", "education_auto_schedule_rule_teachers", ["rule_id"])
        if not _index_exists(connection, "education_auto_schedule_rule_teachers", "ix_education_auto_schedule_rule_teachers_teacher_id"):
            op.create_index("ix_education_auto_schedule_rule_teachers_teacher_id", "education_auto_schedule_rule_teachers", ["teacher_id"])
        if not _index_exists(connection, "education_auto_schedule_rule_teachers", "ix_education_auto_schedule_rule_teachers_user_id"):
            op.create_index("ix_education_auto_schedule_rule_teachers_user_id", "education_auto_schedule_rule_teachers", ["user_id"])

    if not _table_exists(connection, "education_auto_schedule_exclude_dates"):
        op.create_table(
            "education_auto_schedule_exclude_dates",
            sa.Column("rule_id", sa.Integer(), nullable=False),
            sa.Column("exclude_date", sa.Date(), nullable=False),
            sa.Column("reason", sa.String(length=255), nullable=True),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(["rule_id"], ["education_auto_schedule_rules.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("rule_id", "exclude_date", name="uq_auto_schedule_exclude_dates_rule_date"),
        )
    if _table_exists(connection, "education_auto_schedule_exclude_dates"):
        if not _index_exists(connection, "education_auto_schedule_exclude_dates", "ix_education_auto_schedule_exclude_dates_rule_id"):
            op.create_index("ix_education_auto_schedule_exclude_dates_rule_id", "education_auto_schedule_exclude_dates", ["rule_id"])
        if not _index_exists(connection, "education_auto_schedule_exclude_dates", "ix_education_auto_schedule_exclude_dates_exclude_date"):
            op.create_index("ix_education_auto_schedule_exclude_dates_exclude_date", "education_auto_schedule_exclude_dates", ["exclude_date"])
    _seed_permissions(connection)


def downgrade() -> None:
    """Drop auto schedule rule tables and permissions."""
    connection = op.get_bind()
    codes = [row[0] for row in PERMISSIONS]
    connection.execute(
        sa.text("DELETE FROM unified_role_permissions WHERE permission_id IN (SELECT id FROM unified_permissions WHERE code = ANY(:codes))"),
        {"codes": codes},
    )
    connection.execute(sa.text("DELETE FROM unified_permissions WHERE code = ANY(:codes)"), {"codes": codes})
    for table_name in [
        "education_auto_schedule_exclude_dates",
        "education_auto_schedule_rule_teachers",
        "education_auto_schedule_rule_sites",
        "education_auto_schedule_rules",
    ]:
        if _table_exists(connection, table_name):
            op.drop_table(table_name)
