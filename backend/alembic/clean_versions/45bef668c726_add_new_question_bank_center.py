"""add new question bank center

Revision ID: 45bef668c726
Revises: 35e7e04df390
Create Date: 2026-07-22 09:58:13.516019
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

from app.db.base import Base
from app.models import new_question_bank  # noqa: F401 - registers new table metadata



revision = '45bef668c726'
down_revision = '35e7e04df390'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create isolated new question bank tables and permissions idempotently."""
    connection = op.get_bind()
    inspector = inspect(connection)
    table_names = [
        "new_question_banks", "new_subjects", "new_chapters",
        "new_question_bank_subjects", "new_question_bank_chapters", "new_question_bank_rules",
        "new_questions", "new_question_options",
    ]
    for table_name in table_names:
        if not inspector.has_table(table_name):
            Base.metadata.tables[table_name].create(connection, checkfirst=True)

    permissions = [
        ("new-question-bank:center:menu", "题库中心", "MENU", None, None, "product:menu", 19),
        ("new-question-bank:bank:menu", "题库列表", "MENU", "/education/new-question-bank/banks", "NewQuestionBankList", "new-question-bank:center:menu", 1),
        ("new-question-bank:subject:menu", "科目与章节", "MENU", "/education/new-question-bank/subjects", "NewQuestionBankSubjects", "new-question-bank:center:menu", 2),
        ("new-question-bank:question:menu", "题目管理", "MENU", "/education/new-question-bank/questions", "NewQuestionBankQuestions", "new-question-bank:center:menu", 3),
        ("new-question-bank:rule:menu", "题库规则", "MENU", "/education/new-question-bank/rules", "NewQuestionBankRules", "new-question-bank:center:menu", 4),
    ]
    for resource, name, permission_type, path, route_name, parent_code, sort in permissions:
        connection.execute(sa.text("""
            INSERT INTO unified_permissions (code, name, type, path, route_name, parent_id, sort, status, created_by, updated_by)
            SELECT :code, :name, :permission_type, :path, :route_name, parent.id, :sort, 'ACTIVE', 1, 1
            FROM unified_permissions parent WHERE parent.code = :parent_code
            ON CONFLICT (code) DO NOTHING
        """), {"code": resource, "name": name, "permission_type": permission_type, "path": path, "route_name": route_name, "parent_code": parent_code, "sort": sort})
    for code, name, parent_code, sort in [
        ("new-question-bank:bank:view", "查看题库", "new-question-bank:bank:menu", 1), ("new-question-bank:bank:create", "新增题库", "new-question-bank:bank:menu", 2), ("new-question-bank:bank:update", "编辑题库", "new-question-bank:bank:menu", 3), ("new-question-bank:bank:delete", "删除题库", "new-question-bank:bank:menu", 4),
        ("new-question-bank:subject:view", "查看科目与章节", "new-question-bank:subject:menu", 1), ("new-question-bank:subject:create", "新增科目与章节", "new-question-bank:subject:menu", 2), ("new-question-bank:subject:update", "编辑科目与章节", "new-question-bank:subject:menu", 3), ("new-question-bank:subject:delete", "删除科目与章节", "new-question-bank:subject:menu", 4),
        ("new-question-bank:question:view", "查看题目", "new-question-bank:question:menu", 1), ("new-question-bank:question:create", "新增题目", "new-question-bank:question:menu", 2), ("new-question-bank:question:update", "编辑题目", "new-question-bank:question:menu", 3), ("new-question-bank:question:delete", "删除题目", "new-question-bank:question:menu", 4),
        ("new-question-bank:rule:view", "查看题库规则", "new-question-bank:rule:menu", 1), ("new-question-bank:rule:create", "新增题库规则", "new-question-bank:rule:menu", 2), ("new-question-bank:rule:update", "编辑题库规则", "new-question-bank:rule:menu", 3), ("new-question-bank:rule:delete", "删除题库规则", "new-question-bank:rule:menu", 4),
    ]:
        connection.execute(sa.text("""
            INSERT INTO unified_permissions (code, name, type, parent_id, sort, status, created_by, updated_by)
            SELECT :code, :name, 'BUTTON', parent.id, :sort, 'ACTIVE', 1, 1
            FROM unified_permissions parent WHERE parent.code = :parent_code
            ON CONFLICT (code) DO NOTHING
        """), {"code": code, "name": name, "parent_code": parent_code, "sort": sort})


def downgrade() -> None:
    """Remove new question bank tables and permission configuration."""
    connection = op.get_bind()
    permission_codes = ["new-question-bank:center:menu", "new-question-bank:bank:menu", "new-question-bank:subject:menu", "new-question-bank:question:menu", "new-question-bank:rule:menu"]
    op.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id IN (SELECT id FROM unified_permissions WHERE code LIKE 'new-question-bank:%')"))
    op.execute(sa.text("DELETE FROM unified_permissions WHERE code LIKE 'new-question-bank:%'"))
    inspector = inspect(connection)
    for table_name in ["new_question_options", "new_questions", "new_question_bank_rules", "new_question_bank_chapters", "new_question_bank_subjects", "new_chapters", "new_subjects", "new_question_banks"]:
        if inspector.has_table(table_name):
            Base.metadata.tables[table_name].drop(connection, checkfirst=True)
