"""course learning migration support

Revision ID: 20260609_0088
Revises: 20260608_0087
Create Date: 2026-06-09
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260609_0088"
down_revision = "20260608_0087"
branch_labels = None
depends_on = None


COURSE_COLUMNS = [
    ("certificate_id", sa.Integer(), "证书ID"),
    ("legacy_product_course_id", sa.Integer(), "老系统课程ID"),
    ("legacy_word_class_id", sa.Integer(), "老系统工种ID"),
    ("legacy_card_level_class_id", sa.Integer(), "老系统等级ID"),
    ("legacy_word_direction_class_id", sa.Integer(), "老系统方向ID"),
    ("legacy_course_kind", sa.String(length=32), "老系统课程类型"),
    ("cover_url", sa.String(length=500), "课程封面地址"),
    ("source_type", sa.String(length=32), "数据来源类型"),
    ("source_payload", sa.JSON(), "来源数据快照"),
]
CHAPTER_COLUMNS = [
    ("legacy_video_chapter_id", sa.Integer(), "老系统视频章节ID"),
    ("description", sa.Text(), "章节描述"),
    ("source_type", sa.String(length=32), "数据来源类型"),
    ("source_payload", sa.JSON(), "来源数据快照"),
]
LESSON_COLUMNS = [
    ("legacy_video_article_id", sa.Integer(), "老系统视频课时ID"),
    ("cover_url", sa.String(length=500), "课时封面地址"),
    ("content", sa.Text(), "课时正文"),
    ("duration_seconds", sa.Integer(), "时长秒数"),
    ("video_info", sa.JSON(), "视频信息"),
    ("attachments", sa.JSON(), "附件资料"),
    ("read_number", sa.Integer(), "阅读人数", "0"),
    ("play_number", sa.Integer(), "播放次数", "0"),
    ("legacy_watch_count", sa.Integer(), "老系统观看次数", "0"),
    ("source_type", sa.String(length=32), "数据来源类型"),
    ("source_payload", sa.JSON(), "来源数据快照"),
]
PERMISSIONS = [
    ("education:course-study-record:menu", "学习记录", "BUTTON", None, None, "education:student:menu", 13),
    ("education:course-study-record:export", "导出学习记录", "BUTTON", None, None, "education:student:menu", 14),
    ("education:course-study-record:update", "修正学习记录", "BUTTON", None, None, "education:student:menu", 15),
]


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return sa.inspect(connection).has_table(table_name, schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one table column exists."""
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists."""
    return any(index["name"] == index_name for index in sa.inspect(connection).get_indexes(table_name, schema="public"))


def _constraint_exists(connection, table_name: str, constraint_name: str) -> bool:
    """Return whether one unique constraint exists."""
    constraints = sa.inspect(connection).get_unique_constraints(table_name, schema="public")
    return any(constraint["name"] == constraint_name for constraint in constraints)


def _foreign_key_exists(connection, table_name: str, constraint_name: str) -> bool:
    """Return whether one foreign-key constraint exists."""
    constraints = sa.inspect(connection).get_foreign_keys(table_name, schema="public")
    return any(constraint["name"] == constraint_name for constraint in constraints)


def _add_columns(connection, table_name: str, columns: list[tuple]) -> None:
    """Add missing columns to one table."""
    for item in columns:
        column_name, column_type, comment, *default = item
        if _column_exists(connection, table_name, column_name):
            continue
        server_default = default[0] if default else None
        op.add_column(
            table_name,
            sa.Column(column_name, column_type, nullable=True, server_default=server_default, comment=comment),
        )


def _seed_permissions(connection) -> None:
    """Seed learning-record permissions and grant them to super admin."""
    rows = connection.execute(sa.text("SELECT id, code FROM unified_permissions WHERE is_deleted = FALSE")).mappings().all()
    code_to_id = {row["code"]: row["id"] for row in rows}
    super_role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    for code, name, type_, path, route_name, parent_code, sort in PERMISSIONS:
        parent_id = code_to_id.get(parent_code)
        permission_id = code_to_id.get(code)
        payload = {
            "code": code,
            "name": name,
            "type": type_,
            "path": path,
            "route_name": route_name,
            "parent_id": parent_id,
            "sort": sort,
            "id": permission_id,
        }
        if permission_id is None:
            permission_id = connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_permissions (
                        code, name, type, path, route_name, parent_id, sort, status, is_deleted, created_by, updated_by
                    )
                    VALUES (
                        :code, :name, :type, :path, :route_name, :parent_id, :sort, 'ACTIVE', FALSE, 1, 1
                    )
                    RETURNING id
                    """
                ),
                payload,
            ).scalar_one()
            code_to_id[code] = permission_id
        else:
            connection.execute(
                sa.text(
                    """
                    UPDATE unified_permissions
                    SET name = :name,
                        type = :type,
                        path = :path,
                        route_name = :route_name,
                        parent_id = :parent_id,
                        sort = :sort,
                        status = 'ACTIVE',
                        is_deleted = FALSE,
                        updated_by = 1
                    WHERE id = :id
                    """
                ),
                payload,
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
    """Add legacy course fields and course learning records."""
    connection = op.get_bind()
    _add_columns(connection, "education_courses", COURSE_COLUMNS)
    _add_columns(connection, "education_course_chapters", CHAPTER_COLUMNS)
    _add_columns(connection, "education_course_lessons", LESSON_COLUMNS)

    for index_name, table_name, columns in [
        ("ix_education_courses_certificate_id", "education_courses", ["certificate_id"]),
        ("ix_education_courses_source_type", "education_courses", ["source_type"]),
        ("ix_education_courses_legacy_certificate_dims", "education_courses", ["legacy_word_class_id", "legacy_card_level_class_id", "legacy_word_direction_class_id"]),
        ("ix_education_course_chapters_source_type", "education_course_chapters", ["source_type"]),
        ("ix_education_course_lessons_source_type", "education_course_lessons", ["source_type"]),
    ]:
        if not _index_exists(connection, table_name, index_name):
            op.create_index(index_name, table_name, columns)

    if not _foreign_key_exists(connection, "education_courses", "fk_education_courses_certificate_id"):
        op.create_foreign_key(
            "fk_education_courses_certificate_id",
            "education_courses",
            "certificates",
            ["certificate_id"],
            ["id"],
        )

    if not _table_exists(connection, "education_course_study_records"):
        op.create_table(
            "education_course_study_records",
            sa.Column("legacy_study_record_id", sa.Integer(), nullable=True, comment="老系统学习记录ID"),
            sa.Column("legacy_student_id", sa.Integer(), nullable=True, comment="老系统学员ID"),
            sa.Column("legacy_user_id", sa.Integer(), nullable=True, comment="老系统用户ID"),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=True, comment="学员ID"),
            sa.Column("course_id", sa.Integer(), sa.ForeignKey("education_courses.id"), nullable=False, comment="课程ID"),
            sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("education_course_chapters.id"), nullable=False, comment="课程章节ID"),
            sa.Column("lesson_id", sa.Integer(), sa.ForeignKey("education_course_lessons.id"), nullable=False, comment="课程课时ID"),
            sa.Column("max_progress_seconds", sa.Integer(), nullable=False, server_default="0", comment="最大观看进度秒数"),
            sa.Column("progress_seconds", sa.Integer(), nullable=False, server_default="0", comment="当前观看进度秒数"),
            sa.Column("study_time_seconds", sa.Integer(), nullable=False, server_default="0", comment="学习总时长秒数"),
            sa.Column("study_num", sa.Integer(), nullable=False, server_default="0", comment="完整复看次数"),
            sa.Column("add_study_num", sa.Integer(), nullable=False, server_default="0", comment="后台增加学习次数"),
            sa.Column("allow_num", sa.Integer(), nullable=True, comment="允许学习次数"),
            sa.Column("watch_count", sa.Integer(), nullable=False, server_default="0", comment="可观看次数"),
            sa.Column("is_complete_watch", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否完整观看"),
            sa.Column("last_studied_at", sa.DateTime(timezone=True), nullable=True, comment="最后学习时间"),
            sa.Column("source_type", sa.String(length=32), nullable=False, server_default="JHSX", comment="数据来源类型"),
            sa.Column("source_payload", sa.JSON(), nullable=True, comment="来源数据快照"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否删除"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="更新时间"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("source_type", "legacy_study_record_id", name="uq_education_course_study_records_source_legacy"),
            comment="课程学习记录表",
        )

    for index_name, columns in [
        ("ix_education_course_study_records_legacy_study_record_id", ["legacy_study_record_id"]),
        ("ix_education_course_study_records_legacy_student_id", ["legacy_student_id"]),
        ("ix_education_course_study_records_student_id", ["student_id"]),
        ("ix_education_course_study_records_course_id", ["course_id"]),
        ("ix_education_course_study_records_chapter_id", ["chapter_id"]),
        ("ix_education_course_study_records_lesson_id", ["lesson_id"]),
        ("ix_education_course_study_records_last_studied_at", ["last_studied_at"]),
        ("ix_education_course_study_records_student_course", ["student_id", "course_id"]),
    ]:
        if not _index_exists(connection, "education_course_study_records", index_name):
            op.create_index(index_name, "education_course_study_records", columns)

    if not _constraint_exists(connection, "education_course_study_records", "uq_education_course_study_records_source_legacy"):
        op.create_unique_constraint(
            "uq_education_course_study_records_source_legacy",
            "education_course_study_records",
            ["source_type", "legacy_study_record_id"],
        )
    _seed_permissions(connection)


def downgrade() -> None:
    """Drop legacy course learning migration support."""
    connection = op.get_bind()
    for code, *_rest in PERMISSIONS:
        connection.execute(sa.text("UPDATE unified_permissions SET is_deleted = TRUE WHERE code = :code"), {"code": code})
    if _table_exists(connection, "education_course_study_records"):
        op.drop_table("education_course_study_records")
    for table_name, columns in [
        ("education_course_lessons", LESSON_COLUMNS),
        ("education_course_chapters", CHAPTER_COLUMNS),
        ("education_courses", COURSE_COLUMNS),
    ]:
        for column_name, *_rest in reversed(columns):
            if _column_exists(connection, table_name, column_name):
                op.drop_column(table_name, column_name)
