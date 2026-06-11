"""add standalone course chapters

Revision ID: 20260604_0082
Revises: 20260604_0081
Create Date: 2026-06-04 16:20:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260604_0082"
down_revision = "20260604_0081"
branch_labels = None
depends_on = None


PERMISSIONS = [
    ("education:course:chapter:create", "新增课程章节", "BUTTON", None, None, "education:course:menu", 6),
    ("education:course:chapter:update", "编辑课程章节", "BUTTON", None, None, "education:course:menu", 7),
    ("education:course:lesson:create", "新增课程课时", "BUTTON", None, None, "education:course:menu", 8),
    ("education:course:lesson:update", "编辑课程课时", "BUTTON", None, None, "education:course:menu", 9),
]


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return sa.inspect(connection).has_table(table_name, schema="public")


def _seed_permissions(connection) -> None:
    """Seed standalone course chapter permissions."""
    rows = connection.execute(sa.text("SELECT id, code FROM unified_permissions WHERE is_deleted = false")).mappings().all()
    code_to_id = {row["code"]: row["id"] for row in rows}
    super_role_id = connection.execute(sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' LIMIT 1")).scalar_one_or_none()
    for code, name, type_, path, route_name, parent_code, sort in PERMISSIONS:
        parent_id = code_to_id.get(parent_code)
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
                    SET name = :name, type = :type, parent_id = :parent_id, sort = :sort,
                        status = 'ACTIVE', is_deleted = false, updated_by = 1
                    WHERE id = :id
                    """
                ),
                {"id": permission_id, "name": name, "type": type_, "parent_id": parent_id, "sort": sort},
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
    """Create standalone course chapter and lesson tables."""
    connection = op.get_bind()
    if not _table_exists(connection, "education_course_chapters"):
        op.create_table(
            "education_course_chapters",
            sa.Column("course_id", sa.Integer(), sa.ForeignKey("education_courses.id"), nullable=False, comment="课程ID"),
            sa.Column("chapter_name", sa.String(length=200), nullable=False, comment="章节名称"),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0", comment="排序值"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE", comment="状态"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否删除"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="更新时间"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("course_id", "chapter_name", name="uq_education_course_chapters_course_name"),
            comment="课程详情章节表",
        )
        op.create_index("ix_education_course_chapters_course_id", "education_course_chapters", ["course_id"])
    if not _table_exists(connection, "education_course_lessons"):
        op.create_table(
            "education_course_lessons",
            sa.Column("course_id", sa.Integer(), sa.ForeignKey("education_courses.id"), nullable=False, comment="课程ID"),
            sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("education_course_chapters.id"), nullable=False, comment="课程章节ID"),
            sa.Column("lesson_title", sa.String(length=200), nullable=False, comment="课时标题"),
            sa.Column("duration_minutes", sa.Integer(), nullable=False, server_default="0", comment="时长分钟"),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0", comment="排序值"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE", comment="状态"),
            sa.Column("is_free", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否试听"),
            sa.Column("video_url", sa.String(length=500), nullable=True, comment="视频地址"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否删除"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="更新时间"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("chapter_id", "lesson_title", name="uq_education_course_lessons_chapter_title"),
            comment="课程详情课时表",
        )
        op.create_index("ix_education_course_lessons_course_id", "education_course_lessons", ["course_id"])
        op.create_index("ix_education_course_lessons_chapter_id", "education_course_lessons", ["chapter_id"])
    _seed_permissions(connection)


def downgrade() -> None:
    """Drop standalone course chapter and lesson tables."""
    connection = op.get_bind()
    for code, *_rest in PERMISSIONS:
        connection.execute(sa.text("UPDATE unified_permissions SET is_deleted = true WHERE code = :code"), {"code": code})
    if _table_exists(connection, "education_course_lessons"):
        op.drop_table("education_course_lessons")
    if _table_exists(connection, "education_course_chapters"):
        op.drop_table("education_course_chapters")
