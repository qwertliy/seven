"""simplify new question bindings

Revision ID: 25db8e55fe0f
Revises: 45bef668c726
Create Date: 2026-07-22 10:42:40.381486
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect



revision = '25db8e55fe0f'
down_revision = '45bef668c726'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Remove direct question-bank and subject links from new questions."""
    connection = op.get_bind()
    inspector = inspect(connection)
    columns = {column["name"]: column for column in inspector.get_columns("new_questions")}
    foreign_keys = inspector.get_foreign_keys("new_questions")
    for column_name in ("bank_id", "subject_id"):
        if column_name not in columns:
            continue
        foreign_key = next((item for item in foreign_keys if column_name in item.get("constrained_columns", [])), None)
        if foreign_key and foreign_key.get("name"):
            op.drop_constraint(foreign_key["name"], "new_questions", type_="foreignkey")
        indexes = {index["name"] for index in inspector.get_indexes("new_questions")}
        index_name = f"ix_new_questions_{column_name}"
        if index_name in indexes:
            op.drop_index(index_name, table_name="new_questions")
        op.drop_column("new_questions", column_name)


def downgrade() -> None:
    """Restore the legacy direct bindings for rollback only."""
    connection = op.get_bind()
    inspector = inspect(connection)
    columns = {column["name"] for column in inspector.get_columns("new_questions")}
    if "bank_id" not in columns:
        op.add_column("new_questions", sa.Column("bank_id", sa.Integer(), nullable=True, comment="题库ID"))
        op.create_index("ix_new_questions_bank_id", "new_questions", ["bank_id"])
        op.create_foreign_key("fk_new_questions_bank_id", "new_questions", "new_question_banks", ["bank_id"], ["id"])
    if "subject_id" not in columns:
        op.add_column("new_questions", sa.Column("subject_id", sa.Integer(), nullable=True, comment="科目ID"))
        op.create_index("ix_new_questions_subject_id", "new_questions", ["subject_id"])
        op.create_foreign_key("fk_new_questions_subject_id", "new_questions", "new_subjects", ["subject_id"], ["id"])
