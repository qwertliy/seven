"""add question bank certificate links

Revision ID: ffb4f8fd245c
Revises: 40d1275ea4c2
Create Date: 2026-07-21 09:56:57.750370
"""
from alembic import op
import sqlalchemy as sa



revision = 'ffb4f8fd245c'
down_revision = '40d1275ea4c2'
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    if "question_banks" not in inspector.get_table_names():
        return

    columns = {column["name"] for column in inspector.get_columns("question_banks")}
    if "certificate_ids" not in columns:
        op.add_column("question_banks", sa.Column("certificate_ids", sa.JSON(), nullable=True, comment="适用证书ID列表"))

    if "certificate_id" in columns:
        connection.execute(
            sa.text(
                """
                UPDATE question_banks
                SET certificate_ids = CASE
                    WHEN certificate_id IS NULL THEN COALESCE(certificate_ids, '[]'::json)
                    ELSE json_build_array(certificate_id)
                END
                WHERE certificate_ids IS NULL
                """
            )
        )


def downgrade() -> None:
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    if "question_banks" not in inspector.get_table_names():
        return

    columns = {column["name"] for column in inspector.get_columns("question_banks")}
    if "certificate_id" not in columns:
        op.add_column("question_banks", sa.Column("certificate_id", sa.Integer(), nullable=True, comment="证书ID"))
    if "certificate_ids" in columns:
        connection.execute(
            sa.text(
                """
                UPDATE question_banks
                SET certificate_id = (
                    CASE
                        WHEN certificate_ids IS NULL THEN certificate_id
                        WHEN jsonb_typeof(certificate_ids::jsonb) = 'array' AND jsonb_array_length(certificate_ids::jsonb) > 0
                            THEN (certificate_ids::jsonb ->> 0)::integer
                        ELSE certificate_id
                    END
                )
                WHERE certificate_id IS NULL
                """
            )
        )
        op.drop_column("question_banks", "certificate_ids")
