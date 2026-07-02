"""add multi teacher snapshots to education schedules

Revision ID: 20260630_0120
Revises: 20260630_0119
Create Date: 2026-06-30
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260630_0120"
down_revision = "20260630_0119"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one public table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one table column exists."""
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def upgrade() -> None:
    """Add multi-teacher snapshot columns for schedules."""
    connection = op.get_bind()
    if not _table_exists(connection, "education_schedules"):
        return
    if not _column_exists(connection, "education_schedules", "teacher_ids"):
        op.add_column("education_schedules", sa.Column("teacher_ids", sa.JSON(), nullable=True, comment="讲师系统用户ID列表"))
    if not _column_exists(connection, "education_schedules", "teacher_names"):
        op.add_column("education_schedules", sa.Column("teacher_names", sa.JSON(), nullable=True, comment="讲师姓名列表"))
    op.execute("COMMENT ON COLUMN education_schedules.course_name IS '课程名称'")
    op.execute("COMMENT ON COLUMN education_schedules.course_type IS '课程类型'")
    op.execute("COMMENT ON COLUMN education_schedules.teacher_id IS '主讲师系统用户ID'")
    op.execute("COMMENT ON COLUMN education_schedules.teacher_name IS '主讲师姓名'")
    op.execute("COMMENT ON COLUMN education_schedules.teacher_ids IS '讲师系统用户ID列表'")
    op.execute("COMMENT ON COLUMN education_schedules.teacher_names IS '讲师姓名列表'")
    op.execute("COMMENT ON COLUMN education_schedules.site_id IS '站点ID'")
    op.execute("COMMENT ON COLUMN education_schedules.site_name IS '站点名称'")
    op.execute("COMMENT ON COLUMN education_schedules.capacity IS '容量'")
    op.execute("COMMENT ON COLUMN education_schedules.booked_count IS '已预约人数'")
    op.execute("COMMENT ON COLUMN education_schedules.status IS '状态'")
    op.execute("COMMENT ON COLUMN education_schedules.paper_sign_sheet_files IS '纸质签到表文件'")
    op.execute("COMMENT ON COLUMN education_schedules.is_deleted IS '是否删除'")
    op.execute("COMMENT ON COLUMN education_schedules.created_by IS '创建人ID'")
    op.execute("COMMENT ON COLUMN education_schedules.updated_by IS '更新人ID'")
    op.execute("COMMENT ON COLUMN education_schedules.remark IS '备注'")


def downgrade() -> None:
    """Remove multi-teacher snapshot columns for schedules."""
    connection = op.get_bind()
    if not _table_exists(connection, "education_schedules"):
        return
    if _column_exists(connection, "education_schedules", "teacher_names"):
        op.drop_column("education_schedules", "teacher_names")
    if _column_exists(connection, "education_schedules", "teacher_ids"):
        op.drop_column("education_schedules", "teacher_ids")
