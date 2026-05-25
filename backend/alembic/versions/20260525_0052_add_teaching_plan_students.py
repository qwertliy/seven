"""add teaching plan students

Revision ID: 20260525_0052
Revises: 20260525_0051
Create Date: 2026-05-25
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260525_0052"
down_revision = "20260525_0051"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return sa.inspect(connection).has_table(table_name, schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists."""
    return any(column["name"] == column_name for column in sa.inspect(connection).get_columns(table_name, schema="public"))


def upgrade() -> None:
    """Create teaching plan student table and schedule attachment column."""
    connection = op.get_bind()
    if _table_exists(connection, "education_schedules") and not _column_exists(connection, "education_schedules", "paper_sign_sheet_files"):
        op.add_column("education_schedules", sa.Column("paper_sign_sheet_files", sa.JSON(), nullable=True, comment="纸质签到表附件"))
    if not _table_exists(connection, "education_schedule_students"):
        op.create_table(
            "education_schedule_students",
            sa.Column("schedule_id", sa.Integer(), nullable=False, comment="排课ID"),
            sa.Column("student_id", sa.Integer(), nullable=False, comment="学员ID"),
            sa.Column("student_name", sa.String(length=64), nullable=False, comment="学员姓名"),
            sa.Column("phone", sa.String(length=32), nullable=True, comment="手机号"),
            sa.Column("student_no", sa.String(length=64), nullable=True, comment="学员编号"),
            sa.Column("attendance_status", sa.String(length=32), nullable=False, server_default="PENDING", comment="出勤状态"),
            sa.Column("morning_sign_time", sa.DateTime(timezone=True), nullable=True, comment="上午签到时间"),
            sa.Column("afternoon_sign_time", sa.DateTime(timezone=True), nullable=True, comment="下午签到时间"),
            sa.Column("sign_source", sa.String(length=32), nullable=True, comment="签到来源"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否删除"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="ID"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="更新时间"),
            sa.ForeignKeyConstraint(["schedule_id"], ["education_schedules.id"]),
            sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("schedule_id", "student_id", name="uq_education_schedule_students_schedule_student"),
            comment="教务排课学员表",
        )
        op.create_index("ix_education_schedule_students_schedule_id", "education_schedule_students", ["schedule_id"])
        op.create_index("ix_education_schedule_students_student_id", "education_schedule_students", ["student_id"])
        op.create_index("ix_education_schedule_students_attendance_status", "education_schedule_students", ["attendance_status"])


def downgrade() -> None:
    """Drop teaching plan student table and schedule attachment column."""
    connection = op.get_bind()
    if _table_exists(connection, "education_schedule_students"):
        op.drop_table("education_schedule_students")
    if _table_exists(connection, "education_schedules") and _column_exists(connection, "education_schedules", "paper_sign_sheet_files"):
        op.drop_column("education_schedules", "paper_sign_sheet_files")
