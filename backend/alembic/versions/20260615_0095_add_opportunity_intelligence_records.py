"""add opportunity intelligence records table

Revision ID: 20260615_0095
Revises: 20260615_0094
Create Date: 2026-06-15 21:30:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260615_0095"
down_revision = "20260615_0094"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether the target table already exists."""
    inspector = sa.inspect(connection)
    return table_name in inspector.get_table_names(schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether the target column already exists."""
    inspector = sa.inspect(connection)
    return column_name in {
        column["name"] for column in inspector.get_columns(table_name, schema="public")
    }


def upgrade() -> None:
    """Create opportunity intelligence timeline storage and migrate old inline notes."""
    connection = op.get_bind()

    if not _table_exists(connection, "opportunity_intelligence_records"):
        op.create_table(
            "opportunity_intelligence_records",
            sa.Column("opportunity_contact_id", sa.Integer(), nullable=False, comment="商机关联联系人ID"),
            sa.Column("opportunity_id", sa.Integer(), nullable=False, comment="商机ID"),
            sa.Column("contact_id", sa.Integer(), nullable=False, comment="企业联系人ID"),
            sa.Column("intelligence_time", sa.String(length=64), nullable=True, comment="情报时间"),
            sa.Column("intelligence_note", sa.Text(), nullable=False, comment="情报内容"),
            sa.Column("source_type", sa.String(length=20), nullable=False, server_default="manual", comment="来源类型"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否删除"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, comment="主键ID"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), comment="更新时间"),
            sa.ForeignKeyConstraint(["opportunity_contact_id"], ["opportunity_contacts.id"]),
            sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"]),
            sa.ForeignKeyConstraint(["contact_id"], ["contacts.id"]),
        )
        op.create_index(
            "ix_opportunity_intelligence_records_opportunity_contact_id",
            "opportunity_intelligence_records",
            ["opportunity_contact_id"],
        )
        op.create_index(
            "ix_opportunity_intelligence_records_opportunity_id",
            "opportunity_intelligence_records",
            ["opportunity_id"],
        )
        op.create_index(
            "ix_opportunity_intelligence_records_contact_id",
            "opportunity_intelligence_records",
            ["contact_id"],
        )

    if _column_exists(connection, "opportunity_contacts", "intelligence_note"):
        connection.execute(
            sa.text(
                """
                INSERT INTO opportunity_intelligence_records (
                    opportunity_contact_id,
                    opportunity_id,
                    contact_id,
                    intelligence_time,
                    intelligence_note,
                    source_type,
                    is_deleted,
                    created_by,
                    updated_by,
                    created_at,
                    updated_at
                )
                SELECT
                    oc.id,
                    oc.opportunity_id,
                    oc.contact_id,
                    NULL,
                    oc.intelligence_note,
                    'manual',
                    FALSE,
                    oc.created_by,
                    oc.updated_by,
                    oc.created_at,
                    oc.updated_at
                FROM opportunity_contacts oc
                LEFT JOIN opportunity_intelligence_records oir
                  ON oir.opportunity_contact_id = oc.id
                WHERE oc.intelligence_note IS NOT NULL
                  AND oc.intelligence_note <> ''
                  AND oir.id IS NULL
                """
            )
        )
        op.drop_column("opportunity_contacts", "intelligence_note")


def downgrade() -> None:
    """Restore inline opportunity note storage."""
    connection = op.get_bind()

    if not _column_exists(connection, "opportunity_contacts", "intelligence_note"):
        op.add_column(
            "opportunity_contacts",
            sa.Column("intelligence_note", sa.Text(), nullable=True, comment="情报备注"),
        )

    op.execute(
        sa.text(
            """
            UPDATE opportunity_contacts oc
            SET intelligence_note = oir.intelligence_note
            FROM (
                SELECT DISTINCT ON (opportunity_contact_id)
                    opportunity_contact_id,
                    intelligence_note
                FROM opportunity_intelligence_records
                WHERE is_deleted = FALSE
                ORDER BY opportunity_contact_id, created_at DESC, id DESC
            ) oir
            WHERE oc.id = oir.opportunity_contact_id
            """
        )
    )

