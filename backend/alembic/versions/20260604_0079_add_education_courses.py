"""add education course list

Revision ID: 20260604_0079
Revises: 20260602_0078
Create Date: 2026-06-04 10:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260604_0079"
down_revision = "20260602_0078"
branch_labels = None
depends_on = None


PERMISSIONS = [
    ("education:course:menu", "课程列表", "MENU", "/education/courses", "EducationCourseList", "product:menu", 40),
    ("education:course:create", "新增课程", "BUTTON", None, None, "education:course:menu", 1),
    ("education:course:update", "编辑课程", "BUTTON", None, None, "education:course:menu", 2),
    ("education:course:on-shelf", "上架课程", "BUTTON", None, None, "education:course:menu", 3),
    ("education:course:off-shelf", "下架课程", "BUTTON", None, None, "education:course:menu", 4),
    ("education:course:export", "导出课程", "BUTTON", None, None, "education:course:menu", 5),
    ("education:course-category:menu", "课程分类", "MENU", "/education/course-categories", "EducationCourseCategory", "product:menu", 41),
    ("education:course-category:create", "新增分类", "BUTTON", None, None, "education:course-category:menu", 1),
    ("education:course-category:update", "编辑分类", "BUTTON", None, None, "education:course-category:menu", 2),
    ("education:course-category:delete", "删除分类", "BUTTON", None, None, "education:course-category:menu", 3),
]


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return sa.inspect(connection).has_table(table_name, schema="public")


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists."""
    return any(index["name"] == index_name for index in sa.inspect(connection).get_indexes(table_name, schema="public"))


def _seed_permissions(connection) -> None:
    """Seed course list permissions and grant them to super admin."""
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
                    SELECT :role_id, :permission_id, 1
                    WHERE NOT EXISTS (
                        SELECT 1 FROM unified_role_permissions WHERE role_id = :role_id AND permission_id = :permission_id
                    )
                    """
                ),
                {"role_id": super_role_id, "permission_id": permission_id},
            )


def _seed_sample_courses(connection) -> None:
    """Seed prototype course records when the table is empty."""
    existing = connection.execute(sa.text("SELECT COUNT(1) FROM education_courses")).scalar_one()
    if existing:
        return
    rows = [
        ("KC000001", "消防设施操作员（初级）VIP班", "消防设施操作员", "RECORDED", 2800, 86, 1256, "张老师", "ON_SHELF", False, "2026-01-15 10:00:00+08"),
        ("KC000002", "消防设施操作员（中级）精讲班", "消防设施操作员", "RECORDED", 3500, 120, 892, "李老师", "ON_SHELF", False, "2026-01-20 14:30:00+08"),
        ("KC000003", "注册安全工程师精讲班", "注册安全工程师", "LIVE", 4200, 96, 568, "王老师", "ON_SHELF", False, "2026-02-01 09:00:00+08"),
        ("KC000004", "一级消防工程师全程班", "一级消防工程师", "RECORDED", 5800, 156, 324, "张老师", "ON_SHELF", False, "2026-02-15 11:00:00+08"),
        ("KC000005", "应急救援员培训课程", "应急救援员", "OFFLINE", 3000, 48, 156, "刘老师", "OFF_SHELF", False, "2026-03-01 16:00:00+08"),
        ("KC000006", "消防基础知识入门课", "消防设施操作员", "RECORDED", 9.9, 8, 3568, "张老师", "ON_SHELF", True, "2026-03-10 09:00:00+08"),
        ("KC000007", "注安考试通关技巧", "注册安全工程师", "LIVE", 19.9, 4, 2156, "王老师", "ON_SHELF", True, "2026-03-12 14:00:00+08"),
        ("KC000008", "消操考试真题解析", "消防设施操作员", "RECORDED", 29.9, 12, 1892, "李老师", "ON_SHELF", True, "2026-03-15 10:30:00+08"),
        ("KC000009", "一消备考规划公开课", "一级消防工程师", "LIVE", 0, 2, 4256, "张老师", "ON_SHELF", True, "2026-03-18 19:00:00+08"),
        ("KC000010", "应急救援基础知识", "应急救援员", "RECORDED", 39.9, 6, 856, "刘老师", "ON_SHELF", True, "2026-03-20 11:00:00+08"),
    ]
    for row in rows:
        connection.execute(
            sa.text(
                """
                INSERT INTO education_courses (
                    course_code, course_name, category_name, course_type, price, lesson_count, student_count,
                    teacher_name, status, is_trial, created_by, updated_by, created_at, updated_at
                )
                VALUES (
                    :course_code, :course_name, :category_name, :course_type, :price, :lesson_count, :student_count,
                    :teacher_name, :status, :is_trial, 1, 1, :created_at, :created_at
                )
                """
            ),
            {
                "course_code": row[0],
                "course_name": row[1],
                "category_name": row[2],
                "course_type": row[3],
                "price": row[4],
                "lesson_count": row[5],
                "student_count": row[6],
                "teacher_name": row[7],
                "status": row[8],
                "is_trial": row[9],
                "created_at": row[10],
            },
        )


def _seed_sample_categories(connection) -> None:
    """Seed prototype course categories when the table is empty."""
    existing = connection.execute(sa.text("SELECT COUNT(1) FROM education_course_categories")).scalar_one()
    if existing:
        return
    rows = [
        ("FL000001", "消防类", None, "fire", 1, "ACTIVE"),
        ("FL000002", "消防设施操作员", "消防类", "fire", 1, "ACTIVE"),
        ("FL000003", "一级注册消防工程师", "消防类", "fire", 2, "ACTIVE"),
        ("FL000004", "应急救援员", "消防类", "fire", 3, "ACTIVE"),
        ("FL000005", "安全类", None, "shield", 2, "ACTIVE"),
        ("FL000006", "注册安全工程师", "安全类", "shield", 1, "ACTIVE"),
        ("FL000007", "安全管理人员", "安全类", "shield", 2, "ACTIVE"),
        ("FL000008", "特种作业安全", "安全类", "shield", 3, "ACTIVE"),
        ("FL000009", "建筑类", None, "building", 3, "ACTIVE"),
        ("FL000010", "职业技能类", None, "badge", 4, "ACTIVE"),
    ]
    name_to_id: dict[str, int] = {}
    for code, name, parent_name, icon_key, sort, status in rows:
        parent_id = name_to_id.get(parent_name) if parent_name else None
        category_id = connection.execute(
            sa.text(
                """
                INSERT INTO education_course_categories (
                    category_code, category_name, parent_id, icon_key, sort, status, created_by, updated_by
                )
                VALUES (:category_code, :category_name, :parent_id, :icon_key, :sort, :status, 1, 1)
                RETURNING id
                """
            ),
            {
                "category_code": code,
                "category_name": name,
                "parent_id": parent_id,
                "icon_key": icon_key,
                "sort": sort,
                "status": status,
            },
        ).scalar_one()
        name_to_id[name] = category_id


def upgrade() -> None:
    """Create education course table and permissions."""
    connection = op.get_bind()
    if not _table_exists(connection, "education_course_categories"):
        op.create_table(
            "education_course_categories",
            sa.Column("category_code", sa.String(length=64), nullable=False, comment="分类编码"),
            sa.Column("category_name", sa.String(length=100), nullable=False, comment="分类名称"),
            sa.Column("parent_id", sa.Integer(), nullable=True, comment="上级分类ID"),
            sa.Column("icon_key", sa.String(length=32), nullable=False, server_default="fire", comment="分类图标"),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0", comment="排序值"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE", comment="状态"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否删除"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="更新时间"),
            sa.ForeignKeyConstraint(["parent_id"], ["education_course_categories.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("category_code", name="uq_education_course_categories_code"),
            comment="课程中心分类表",
        )
    for index_name, columns in [
        ("ix_education_course_categories_parent_id", ["parent_id"]),
        ("ix_education_course_categories_category_name", ["category_name"]),
        ("ix_education_course_categories_status", ["status"]),
        ("ix_education_course_categories_sort", ["sort"]),
    ]:
        if not _index_exists(connection, "education_course_categories", index_name):
            op.create_index(index_name, "education_course_categories", columns)

    if not _table_exists(connection, "education_courses"):
        op.create_table(
            "education_courses",
            sa.Column("course_code", sa.String(length=64), nullable=False, comment="课程编码"),
            sa.Column("course_name", sa.String(length=200), nullable=False, comment="课程名称"),
            sa.Column("category_name", sa.String(length=100), nullable=False, comment="课程分类"),
            sa.Column("course_type", sa.String(length=32), nullable=False, comment="课程类型"),
            sa.Column("price", sa.Numeric(12, 2), nullable=True, comment="价格"),
            sa.Column("course_intro", sa.Text(), nullable=True, comment="课程简介"),
            sa.Column("validity_days", sa.Integer(), nullable=True, comment="有效期天数"),
            sa.Column("lesson_count", sa.Integer(), nullable=False, server_default="0", comment="课时数"),
            sa.Column("student_count", sa.Integer(), nullable=False, server_default="0", comment="学员数"),
            sa.Column("teacher_id", sa.Integer(), nullable=True, comment="讲师ID"),
            sa.Column("teacher_name", sa.String(length=64), nullable=True, comment="讲师姓名"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="DRAFT", comment="状态"),
            sa.Column("is_trial", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否引流课"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否删除"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="更新时间"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("course_code", name="uq_education_courses_code"),
            comment="课程中心课程表",
        )
    for index_name, columns in [
        ("ix_education_courses_course_name", ["course_name"]),
        ("ix_education_courses_category_name", ["category_name"]),
        ("ix_education_courses_course_type", ["course_type"]),
        ("ix_education_courses_status", ["status"]),
        ("ix_education_courses_created_at", ["created_at"]),
    ]:
        if not _index_exists(connection, "education_courses", index_name):
            op.create_index(index_name, "education_courses", columns)
    _seed_sample_categories(connection)
    _seed_sample_courses(connection)
    _seed_permissions(connection)


def downgrade() -> None:
    """Drop education course table and soft-delete course permissions."""
    connection = op.get_bind()
    codes = [row[0] for row in PERMISSIONS]
    connection.execute(sa.text("UPDATE unified_permissions SET is_deleted = true WHERE code = ANY(:codes)"), {"codes": codes})
    if _table_exists(connection, "education_courses"):
        op.drop_table("education_courses")
    if _table_exists(connection, "education_course_categories"):
        op.drop_table("education_course_categories")
