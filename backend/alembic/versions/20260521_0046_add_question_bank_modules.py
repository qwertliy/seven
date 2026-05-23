"""add question bank modules

Revision ID: 20260521_0046
Revises: 20260520_0045, 20260520_0045a
Create Date: 2026-05-21
"""

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260521_0046"
down_revision = ("20260520_0045", "20260520_0045a")
branch_labels = None
depends_on = None


PERMISSIONS = [
    ("education:question-bank:menu", "题库管理", "MENU", "/education/question-banks", "QuestionBankList", "education:menu", 31),
    ("education:question-bank:create", "新增题库", "BUTTON", None, None, "education:question-bank:menu", 1),
    ("education:question-bank:update", "编辑题库", "BUTTON", None, None, "education:question-bank:menu", 2),
    ("education:question-bank:delete", "删除题库", "BUTTON", None, None, "education:question-bank:menu", 3),
    ("education:question-bank:subject:create", "新增科目", "BUTTON", None, None, "education:question-bank:menu", 4),
    ("education:question-bank:subject:update", "编辑科目", "BUTTON", None, None, "education:question-bank:menu", 5),
    ("education:question-bank:subject:delete", "删除科目", "BUTTON", None, None, "education:question-bank:menu", 6),
    ("education:question-bank:chapter:create", "新增章节", "BUTTON", None, None, "education:question-bank:menu", 7),
    ("education:question-bank:chapter:update", "编辑章节", "BUTTON", None, None, "education:question-bank:menu", 8),
    ("education:question-bank:chapter:delete", "删除章节", "BUTTON", None, None, "education:question-bank:menu", 9),
    ("education:question-bank:question:create", "新增题目", "BUTTON", None, None, "education:question-bank:menu", 1),
    ("education:question-bank:question:update", "编辑题目", "BUTTON", None, None, "education:question-bank:menu", 2),
    ("education:question-bank:question:delete", "删除题目", "BUTTON", None, None, "education:question-bank:menu", 3),
    ("education:question-bank:question:import", "批量导入题目", "BUTTON", None, None, "education:question-bank:menu", 4),
    ("education:question-bank:question:export", "导出题目", "BUTTON", None, None, "education:question-bank:menu", 5),
    ("education:question-bank:chapter:update", "管理章节", "BUTTON", None, None, "education:question-bank:menu", 6),
    ("education:exam-paper:menu", "试卷管理", "MENU", "/education/exam-papers", "ExamPaperList", "education:menu", 32),
    ("education:exam-paper:create", "新增试卷", "BUTTON", None, None, "education:exam-paper:menu", 1),
    ("education:exam-paper:update", "编辑试卷", "BUTTON", None, None, "education:exam-paper:menu", 2),
    ("education:exam-paper:delete", "删除试卷", "BUTTON", None, None, "education:exam-paper:menu", 3),
    ("education:exam-paper:rule:create", "新增组卷规则", "BUTTON", None, None, "education:exam-paper:menu", 4),
    ("education:exam-paper:rule:update", "管理组卷规则", "BUTTON", None, None, "education:exam-paper:menu", 5),
    ("education:exam-paper:rule:delete", "删除组卷规则", "BUTTON", None, None, "education:exam-paper:menu", 6),
    ("education:exam-paper:publish", "发布试卷", "BUTTON", None, None, "education:exam-paper:menu", 4),
]

TABLE_COMMENTS = {
    "question_banks": "题库表",
    "question_bank_subjects": "题库科目表",
    "question_bank_chapters": "题库章节表",
    "questions": "题目表",
    "question_options": "题目选项表",
    "exam_paper_rules": "组卷规则表",
    "exam_papers": "试卷表",
    "exam_paper_questions": "试卷题目关联表",
    "practice_sessions": "刷题会话表",
    "practice_answers": "刷题答题明细表",
    "practice_progress_stats": "刷题进度统计表",
    "student_wrong_questions": "学员错题表",
    "legacy_practice_student_map": "旧刷题学员映射表",
    "legacy_practice_migration_errors": "旧刷题迁移异常表",
}

COLUMN_COMMENTS = {
    "bank_code": "题库编码",
    "bank_name": "题库名称",
    "bank_type": "题库类型",
    "subject_name": "科目名称",
    "chapter_name": "章节名称",
    "question_type": "题型",
    "title": "题干",
    "cover_url": "题目图片地址",
    "correct_answer": "正确答案",
    "analysis": "题目解析",
    "difficulty": "难度",
    "is_sprint": "是否冲刺题",
    "is_exam_enabled": "是否可用于组卷",
    "practice_count": "练习次数",
    "correct_rate": "正确率",
    "option_key": "选项键",
    "option_content": "选项内容",
    "is_correct": "是否正确",
    "rule_name": "规则名称",
    "judge_num": "判断题数量",
    "judge_score": "判断题分值",
    "single_num": "单选题数量",
    "single_score": "单选题分值",
    "multiple_num": "多选题数量",
    "multiple_score": "多选题分值",
    "answer_num": "解答题数量",
    "answer_score": "解答题分值",
    "pass_score": "及格分",
    "total_score": "总分",
    "exam_duration_seconds": "考试时长秒数",
    "paper_name": "试卷名称",
    "paper_type": "试卷类型",
    "scope_type": "范围类型",
    "scope_id": "范围ID",
    "round_no": "轮次",
    "question_count": "题目数",
    "answered_count": "已答题数",
    "correct_count": "正确题数",
    "wrong_count": "错误题数",
    "score": "得分",
    "accuracy": "正确率",
    "started_at": "开始时间",
    "finished_at": "结束时间",
    "session_id": "会话ID",
    "answer_sort": "答题顺序",
    "submit_answer": "提交答案",
    "last_wrong_answer": "最近错误答案",
    "last_wrong_at": "最近错误时间",
    "legacy_table": "旧表名",
    "legacy_id": "旧系统ID",
    "legacy_student_id": "旧学员ID",
    "legacy_id_card_no": "旧身份证号",
    "legacy_phone": "旧手机号",
    "legacy_student_name": "旧学员姓名",
    "student_id": "学员ID",
    "match_status": "匹配状态",
    "match_reason": "匹配原因",
    "error_code": "错误编码",
    "error_message": "错误信息",
}


def _set_comments(connection, metadata: sa.MetaData) -> None:
    """Apply table and column comments for newly added question bank models."""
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


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists."""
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
    """Seed question bank permissions and grant them to super admin."""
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
            permission_id = existing_id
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


def upgrade() -> None:
    """Create question bank tables and seed permissions."""
    connection = op.get_bind()
    if not _table_exists(connection, "question_banks"):
        op.create_table(
            "question_banks",
            sa.Column("bank_code", sa.String(length=64), nullable=False),
            sa.Column("bank_name", sa.String(length=200), nullable=False),
            sa.Column("bank_type", sa.String(length=32), nullable=False, server_default="BASIC"),
            sa.Column("certificate_id", sa.Integer(), sa.ForeignKey("certificates.id"), nullable=True),
            sa.Column("work_type_id", sa.Integer(), sa.ForeignKey("work_types.id"), nullable=True),
            sa.Column("work_level_id", sa.Integer(), sa.ForeignKey("work_levels.id"), nullable=True),
            sa.Column("work_direction_id", sa.Integer(), sa.ForeignKey("work_directions.id"), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("legacy_word_class_id", sa.Integer(), nullable=True),
            sa.Column("legacy_card_level_class_id", sa.Integer(), nullable=True),
            sa.Column("legacy_word_direction_class_id", sa.Integer(), nullable=True),
            sa.Column("legacy_payload", sa.JSON(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("bank_code", name="uq_question_banks_code"),
        )
    if not _table_exists(connection, "question_bank_subjects"):
        op.create_table(
            "question_bank_subjects",
            sa.Column("bank_id", sa.Integer(), sa.ForeignKey("question_banks.id"), nullable=False),
            sa.Column("subject_name", sa.String(length=128), nullable=False),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("legacy_id", sa.Integer(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("bank_id", "subject_name", name="uq_question_bank_subjects_bank_name"),
        )
    if not _table_exists(connection, "question_bank_chapters"):
        op.create_table(
            "question_bank_chapters",
            sa.Column("bank_id", sa.Integer(), sa.ForeignKey("question_banks.id"), nullable=False),
            sa.Column("subject_id", sa.Integer(), sa.ForeignKey("question_bank_subjects.id"), nullable=False),
            sa.Column("chapter_name", sa.String(length=200), nullable=False),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("is_try", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("is_sprint", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("legacy_id", sa.Integer(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("bank_id", "subject_id", "chapter_name", name="uq_question_bank_chapters_scope_name"),
        )
    if not _table_exists(connection, "questions"):
        op.create_table(
            "questions",
            sa.Column("bank_id", sa.Integer(), sa.ForeignKey("question_banks.id"), nullable=False),
            sa.Column("subject_id", sa.Integer(), sa.ForeignKey("question_bank_subjects.id"), nullable=False),
            sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("question_bank_chapters.id"), nullable=False),
            sa.Column("question_type", sa.String(length=32), nullable=False),
            sa.Column("title", sa.Text(), nullable=False),
            sa.Column("cover_url", sa.String(length=2048), nullable=True),
            sa.Column("score", sa.Numeric(10, 2), nullable=True),
            sa.Column("correct_answer", sa.Text(), nullable=True),
            sa.Column("analysis", sa.Text(), nullable=True),
            sa.Column("difficulty", sa.Integer(), nullable=True),
            sa.Column("is_sprint", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("is_exam_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("practice_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("correct_rate", sa.Numeric(10, 2), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("legacy_id", sa.Integer(), nullable=True),
            sa.Column("legacy_payload", sa.JSON(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
    if not _table_exists(connection, "question_options"):
        op.create_table(
            "question_options",
            sa.Column("question_id", sa.Integer(), sa.ForeignKey("questions.id"), nullable=False),
            sa.Column("option_key", sa.String(length=16), nullable=False),
            sa.Column("option_content", sa.Text(), nullable=False),
            sa.Column("cover_url", sa.String(length=2048), nullable=True),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("is_correct", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("legacy_id", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("question_id", "option_key", name="uq_question_options_question_key"),
        )
    if not _table_exists(connection, "exam_paper_rules"):
        op.create_table(
            "exam_paper_rules",
            sa.Column("rule_name", sa.String(length=200), nullable=False),
            sa.Column("bank_id", sa.Integer(), sa.ForeignKey("question_banks.id"), nullable=False),
            sa.Column("certificate_id", sa.Integer(), sa.ForeignKey("certificates.id"), nullable=True),
            sa.Column("judge_num", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("judge_score", sa.Numeric(10, 2), nullable=False, server_default="0"),
            sa.Column("single_num", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("single_score", sa.Numeric(10, 2), nullable=False, server_default="0"),
            sa.Column("multiple_num", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("multiple_score", sa.Numeric(10, 2), nullable=False, server_default="0"),
            sa.Column("answer_num", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("answer_score", sa.Numeric(10, 2), nullable=False, server_default="0"),
            sa.Column("pass_score", sa.Numeric(10, 2), nullable=False, server_default="0"),
            sa.Column("total_score", sa.Numeric(10, 2), nullable=False, server_default="0"),
            sa.Column("exam_duration_seconds", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("legacy_id", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("legacy_id", name="uq_exam_paper_rules_legacy_id"),
        )
    if not _table_exists(connection, "exam_papers"):
        op.create_table(
            "exam_papers",
            sa.Column("paper_name", sa.String(length=200), nullable=False),
            sa.Column("paper_type", sa.String(length=32), nullable=False),
            sa.Column("rule_id", sa.Integer(), sa.ForeignKey("exam_paper_rules.id"), nullable=True),
            sa.Column("bank_id", sa.Integer(), sa.ForeignKey("question_banks.id"), nullable=False),
            sa.Column("total_score", sa.Numeric(10, 2), nullable=False, server_default="0"),
            sa.Column("pass_score", sa.Numeric(10, 2), nullable=False, server_default="0"),
            sa.Column("exam_duration_seconds", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="DRAFT"),
            sa.Column("legacy_id", sa.Integer(), nullable=True),
            sa.Column("legacy_payload", sa.JSON(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("legacy_id", name="uq_exam_papers_legacy_id"),
        )
    if not _table_exists(connection, "exam_paper_questions"):
        op.create_table(
            "exam_paper_questions",
            sa.Column("paper_id", sa.Integer(), sa.ForeignKey("exam_papers.id"), nullable=False),
            sa.Column("question_id", sa.Integer(), sa.ForeignKey("questions.id"), nullable=False),
            sa.Column("question_type", sa.String(length=32), nullable=False),
            sa.Column("score", sa.Numeric(10, 2), nullable=False, server_default="0"),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("paper_id", "question_id", name="uq_exam_paper_questions_paper_question"),
        )
    if not _table_exists(connection, "practice_sessions"):
        op.create_table(
            "practice_sessions",
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
            sa.Column("practice_mode", sa.String(length=32), nullable=False),
            sa.Column("scope_type", sa.String(length=32), nullable=False),
            sa.Column("scope_id", sa.Integer(), nullable=True),
            sa.Column("round_no", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("question_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("answered_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("correct_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("wrong_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("score", sa.Numeric(10, 2), nullable=True),
            sa.Column("accuracy", sa.Numeric(10, 2), nullable=True),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="SUBMITTED"),
            sa.Column("legacy_table", sa.String(length=128), nullable=True),
            sa.Column("legacy_id", sa.Integer(), nullable=True),
            sa.Column("legacy_payload", sa.JSON(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("legacy_table", "legacy_id", name="uq_practice_sessions_legacy"),
        )
    if not _table_exists(connection, "practice_answers"):
        op.create_table(
            "practice_answers",
            sa.Column("session_id", sa.Integer(), sa.ForeignKey("practice_sessions.id"), nullable=True),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
            sa.Column("practice_mode", sa.String(length=32), nullable=False),
            sa.Column("question_id", sa.Integer(), sa.ForeignKey("questions.id"), nullable=False),
            sa.Column("question_type", sa.String(length=32), nullable=False),
            sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("question_bank_chapters.id"), nullable=True),
            sa.Column("submit_answer", sa.Text(), nullable=True),
            sa.Column("is_correct", sa.Boolean(), nullable=True),
            sa.Column("answer_sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("round_no", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("legacy_table", sa.String(length=128), nullable=True),
            sa.Column("legacy_id", sa.Integer(), nullable=True),
            sa.Column("legacy_payload", sa.JSON(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("legacy_table", "legacy_id", name="uq_practice_answers_legacy"),
        )
    if not _table_exists(connection, "practice_progress_stats"):
        op.create_table(
            "practice_progress_stats",
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
            sa.Column("practice_mode", sa.String(length=32), nullable=False),
            sa.Column("scope_type", sa.String(length=32), nullable=False),
            sa.Column("scope_id", sa.Integer(), nullable=True),
            sa.Column("question_type", sa.String(length=32), nullable=True),
            sa.Column("current_round_no", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("completed_round_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("answered_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("correct_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("wrong_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("accuracy", sa.Numeric(10, 2), nullable=True),
            sa.Column("last_finished_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("legacy_table", sa.String(length=128), nullable=True),
            sa.Column("legacy_id", sa.Integer(), nullable=True),
            sa.Column("legacy_payload", sa.JSON(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("legacy_table", "legacy_id", name="uq_practice_progress_stats_legacy"),
        )
    if not _table_exists(connection, "student_wrong_questions"):
        op.create_table(
            "student_wrong_questions",
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=False),
            sa.Column("question_id", sa.Integer(), sa.ForeignKey("questions.id"), nullable=False),
            sa.Column("chapter_id", sa.Integer(), sa.ForeignKey("question_bank_chapters.id"), nullable=True),
            sa.Column("question_type", sa.String(length=32), nullable=False),
            sa.Column("last_wrong_answer", sa.Text(), nullable=True),
            sa.Column("wrong_count", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("round_no", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("legacy_id", sa.Integer(), nullable=True),
            sa.Column("legacy_statistics_id", sa.Integer(), nullable=True),
            sa.Column("legacy_payload", sa.JSON(), nullable=True),
            sa.Column("last_wrong_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("student_id", "question_id", name="uq_student_wrong_questions_student_question"),
        )
    if not _table_exists(connection, "legacy_practice_student_map"):
        op.create_table(
            "legacy_practice_student_map",
            sa.Column("legacy_student_id", sa.Integer(), nullable=False),
            sa.Column("legacy_phone", sa.String(length=32), nullable=True),
            sa.Column("legacy_id_card_no", sa.String(length=32), nullable=True),
            sa.Column("legacy_student_name", sa.String(length=128), nullable=True),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=True),
            sa.Column("match_status", sa.String(length=32), nullable=False),
            sa.Column("match_reason", sa.Text(), nullable=True),
            sa.Column("legacy_payload", sa.JSON(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("legacy_student_id", name="uq_legacy_practice_student_map_legacy_student"),
        )
    if not _table_exists(connection, "legacy_practice_migration_errors"):
        op.create_table(
            "legacy_practice_migration_errors",
            sa.Column("legacy_table", sa.String(length=128), nullable=False),
            sa.Column("legacy_id", sa.Integer(), nullable=True),
            sa.Column("error_code", sa.String(length=64), nullable=False),
            sa.Column("error_message", sa.Text(), nullable=False),
            sa.Column("legacy_student_id", sa.Integer(), nullable=True),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=True),
            sa.Column("legacy_question_id", sa.Integer(), nullable=True),
            sa.Column("question_id", sa.Integer(), sa.ForeignKey("questions.id"), nullable=True),
            sa.Column("legacy_payload", sa.JSON(), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="PENDING"),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )

    for index_name, table_name, columns in [
        ("ix_question_banks_certificate_id", "question_banks", ["certificate_id"]),
        ("ix_question_banks_work_type_id", "question_banks", ["work_type_id"]),
        ("ix_question_banks_work_level_id", "question_banks", ["work_level_id"]),
        ("ix_question_banks_work_direction_id", "question_banks", ["work_direction_id"]),
        ("ix_question_bank_subjects_bank_id", "question_bank_subjects", ["bank_id"]),
        ("ix_question_bank_chapters_bank_id", "question_bank_chapters", ["bank_id"]),
        ("ix_question_bank_chapters_subject_id", "question_bank_chapters", ["subject_id"]),
        ("ix_questions_bank_id", "questions", ["bank_id"]),
        ("ix_questions_subject_id", "questions", ["subject_id"]),
        ("ix_questions_chapter_id", "questions", ["chapter_id"]),
        ("ix_questions_question_type", "questions", ["question_type"]),
        ("ix_question_options_question_id", "question_options", ["question_id"]),
        ("ix_exam_paper_rules_bank_id", "exam_paper_rules", ["bank_id"]),
        ("ix_exam_paper_rules_certificate_id", "exam_paper_rules", ["certificate_id"]),
        ("ix_exam_papers_bank_id", "exam_papers", ["bank_id"]),
        ("ix_exam_papers_rule_id", "exam_papers", ["rule_id"]),
        ("ix_exam_paper_questions_paper_id", "exam_paper_questions", ["paper_id"]),
        ("ix_exam_paper_questions_question_id", "exam_paper_questions", ["question_id"]),
        ("ix_practice_sessions_student_id", "practice_sessions", ["student_id"]),
        ("ix_practice_sessions_mode", "practice_sessions", ["practice_mode"]),
        ("ix_practice_sessions_scope", "practice_sessions", ["scope_type", "scope_id"]),
        ("ix_practice_answers_student_id", "practice_answers", ["student_id"]),
        ("ix_practice_answers_question_id", "practice_answers", ["question_id"]),
        ("ix_practice_answers_session_id", "practice_answers", ["session_id"]),
        ("ix_practice_progress_stats_student_id", "practice_progress_stats", ["student_id"]),
        ("ix_practice_progress_stats_scope", "practice_progress_stats", ["scope_type", "scope_id"]),
        ("ix_student_wrong_questions_student_id", "student_wrong_questions", ["student_id"]),
        ("ix_student_wrong_questions_question_id", "student_wrong_questions", ["question_id"]),
        ("ix_legacy_practice_student_map_student_id", "legacy_practice_student_map", ["student_id"]),
        ("ix_legacy_practice_migration_errors_legacy_table", "legacy_practice_migration_errors", ["legacy_table"]),
    ]:
        if _table_exists(connection, table_name) and not _index_exists(connection, table_name, index_name):
            op.create_index(index_name, table_name, columns)

    _seed_permissions(connection)
    _set_comments(connection, Base.metadata)


def downgrade() -> None:
    """Drop question bank tables and remove permissions."""
    connection = op.get_bind()
    for code, *_ in reversed(PERMISSIONS):
        permission_id = _permission_id_by_code(connection, code)
        if permission_id is None:
            continue
        connection.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"), {"permission_id": permission_id})
        connection.execute(sa.text("DELETE FROM unified_permissions WHERE id = :permission_id"), {"permission_id": permission_id})
    for table_name in [
        "exam_paper_questions",
        "exam_papers",
        "exam_paper_rules",
        "question_options",
        "questions",
        "question_bank_chapters",
        "question_bank_subjects",
        "question_banks",
    ]:
        if _table_exists(connection, table_name):
            op.drop_table(table_name)
