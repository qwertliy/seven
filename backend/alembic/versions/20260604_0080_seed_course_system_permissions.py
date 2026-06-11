"""seed course system permissions

Revision ID: 20260604_0080
Revises: 20260604_0079
Create Date: 2026-06-04 18:20:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260604_0080"
down_revision = "20260604_0079"
branch_labels = None
depends_on = None


PERMISSIONS = [
    ("education:course-system:menu", "课程体系", "MENU", "/education/course-system", "EducationCourseSystem", "product:menu", 39),
    ("education:course-system:subject:create", "新增科目", "BUTTON", None, None, "education:course-system:menu", 1),
    ("education:course-system:subject:update", "编辑科目", "BUTTON", None, None, "education:course-system:menu", 2),
    ("education:course-system:chapter:create", "新增章节", "BUTTON", None, None, "education:course-system:menu", 3),
    ("education:course-system:chapter:update", "编辑章节", "BUTTON", None, None, "education:course-system:menu", 4),
    ("education:course-system:course-bind", "关联课程", "BUTTON", None, None, "education:course-system:menu", 5),
]


def _seed_permissions(connection) -> None:
    """Seed course system permissions and grant them to super admin."""
    rows = connection.execute(sa.text("SELECT id, code FROM unified_permissions WHERE is_deleted = false")).mappings().all()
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
                    SET name = :name, type = :type, path = :path, route_name = :route_name, parent_id = :parent_id,
                        sort = :sort, status = 'ACTIVE', is_deleted = false, updated_by = 1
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
                    VALUES (:role_id, :permission_id, 1)
                    ON CONFLICT (role_id, permission_id) DO NOTHING
                    """
                ),
                {"role_id": super_role_id, "permission_id": permission_id},
            )


def upgrade() -> None:
    """Apply course system course binding table and permission seed."""
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    if not inspector.has_table("education_course_chapter_bindings", schema="public"):
        op.create_table(
            "education_course_chapter_bindings",
            sa.Column("course_id", sa.Integer(), sa.ForeignKey("education_courses.id"), nullable=False, comment="课程ID"),
            sa.Column("subject_id", sa.Integer(), sa.ForeignKey("question_bank_subjects.id"), nullable=False, comment="科目ID"),
            sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("question_bank_chapters.id"), nullable=False, comment="章节ID"),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0", comment="排序"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE", comment="状态"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否删除"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="更新时间"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("course_id", "chapter_id", name="uq_education_course_chapter_bindings_course_chapter"),
            comment="课程章节绑定表",
        )
    existing_indexes = {index["name"] for index in inspector.get_indexes("education_course_chapter_bindings", schema="public")} if inspector.has_table("education_course_chapter_bindings", schema="public") else set()
    for index_name, columns in [
        ("ix_education_course_chapter_bindings_course_id", ["course_id"]),
        ("ix_education_course_chapter_bindings_subject_id", ["subject_id"]),
        ("ix_education_course_chapter_bindings_chapter_id", ["chapter_id"]),
        ("ix_education_course_chapter_bindings_status", ["status"]),
    ]:
        if index_name not in existing_indexes:
            op.create_index(index_name, "education_course_chapter_bindings", columns)
    _seed_permissions(connection)


def downgrade() -> None:
    """Leave permission rows in place on downgrade."""
    pass
