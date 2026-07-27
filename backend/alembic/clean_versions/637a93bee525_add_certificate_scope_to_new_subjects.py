"""add certificate scope to new subjects

Revision ID: 637a93bee525
Revises: c674d8e7a5de
Create Date: 2026-07-27 11:04:57.045741
"""
from alembic import op
import sqlalchemy as sa



revision = '637a93bee525'
down_revision = 'c674d8e7a5de'
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    columns = {item["name"] for item in inspector.get_columns("new_subjects")}
    if "certificate_id" not in columns:
        op.add_column("new_subjects", sa.Column("certificate_id", sa.Integer(), nullable=True, comment="适用证书ID"))
    indexes = {item["name"] for item in inspector.get_indexes("new_subjects")}
    if "ix_new_subjects_certificate_id" not in indexes:
        op.create_index("ix_new_subjects_certificate_id", "new_subjects", ["certificate_id"], unique=False)
    foreign_keys = inspector.get_foreign_keys("new_subjects")
    if not any(item.get("constrained_columns") == ["certificate_id"] for item in foreign_keys):
        op.create_foreign_key("fk_new_subjects_certificate_id", "new_subjects", "certificates", ["certificate_id"], ["id"])

    # Backfill only when every active bank using a subject points to one certificate.
    connection.execute(sa.text("""
        UPDATE new_subjects subject
        SET certificate_id = scope.certificate_id
        FROM (
            SELECT binding.subject_id, MIN(bank.certificate_id) AS certificate_id
            FROM new_question_bank_subjects binding
            JOIN new_question_banks bank ON bank.id = binding.bank_id
            WHERE bank.is_deleted = false AND bank.certificate_id IS NOT NULL
            GROUP BY binding.subject_id
            HAVING COUNT(DISTINCT bank.certificate_id) = 1
        ) scope
        WHERE subject.id = scope.subject_id AND subject.certificate_id IS NULL
    """))
    constraints = {item["name"] for item in inspector.get_unique_constraints("new_subjects")}
    if "uq_new_subjects_certificate_name" not in constraints:
        op.create_unique_constraint("uq_new_subjects_certificate_name", "new_subjects", ["certificate_id", "subject_name"])


def downgrade() -> None:
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    constraints = {item["name"] for item in inspector.get_unique_constraints("new_subjects")}
    if "uq_new_subjects_certificate_name" in constraints:
        op.drop_constraint("uq_new_subjects_certificate_name", "new_subjects", type_="unique")
    foreign_keys = inspector.get_foreign_keys("new_subjects")
    foreign_key = next((item for item in foreign_keys if item.get("name") == "fk_new_subjects_certificate_id"), None)
    if foreign_key:
        op.drop_constraint("fk_new_subjects_certificate_id", "new_subjects", type_="foreignkey")
    indexes = {item["name"] for item in inspector.get_indexes("new_subjects")}
    if "ix_new_subjects_certificate_id" in indexes:
        op.drop_index("ix_new_subjects_certificate_id", table_name="new_subjects")
    if "certificate_id" in {item["name"] for item in inspector.get_columns("new_subjects")}:
        op.drop_column("new_subjects", "certificate_id")
