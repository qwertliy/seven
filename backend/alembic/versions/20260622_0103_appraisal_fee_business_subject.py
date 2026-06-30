"""appraisal fee business subject

Revision ID: 20260622_0103
Revises: 20260622_0102
Create Date: 2026-06-22
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
import json

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260622_0103"
down_revision = "20260622_0102"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists."""
    if not _table_exists(connection, table_name):
        return False
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists."""
    if not _table_exists(connection, table_name):
        return False
    return index_name in {index["name"] for index in sa.inspect(connection).get_indexes(table_name, schema="public")}


def _foreign_key_exists(connection, table_name: str, constraint_name: str) -> bool:
    """Return whether one foreign key exists."""
    if not _table_exists(connection, table_name):
        return False
    return constraint_name in {key["name"] for key in sa.inspect(connection).get_foreign_keys(table_name, schema="public")}


def _sql_literal(value: str) -> str:
    """Return one SQL literal."""
    return "'" + value.replace("'", "''") + "'"


def _apply_comments(connection) -> None:
    """Apply centralized comments for changed appraisal fee columns."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql" or not _table_exists(connection, "finance_appraisal_fee_applications"):
        return
    table = Base.metadata.tables["finance_appraisal_fee_applications"]
    preparer = connection.dialect.identifier_preparer
    quoted_table = preparer.quote("finance_appraisal_fee_applications")
    for column_name in ("business_subject_id", "business_subject_name"):
        column = table.columns[column_name]
        if column.comment:
            connection.exec_driver_sql(
                f"COMMENT ON COLUMN {quoted_table}.{preparer.quote(column.name)} IS {_sql_literal(column.comment)}"
            )


def _patch_appraisal_fee_approval_variables(connection) -> None:
    """Append business subject variables to active appraisal fee approval versions."""
    if not (_table_exists(connection, "approval_definitions") and _table_exists(connection, "approval_definition_versions")):
        return
    rows = connection.execute(
        sa.text(
            """
            SELECT v.id, v.dsl_json, v.variables_schema
            FROM approval_definition_versions v
            JOIN approval_definitions d ON d.id = v.definition_id
            WHERE d.code = 'FINANCE_APPRAISAL_FEE_APPROVAL'
              AND d.is_deleted = FALSE
              AND v.is_deleted = FALSE
            """
        )
    ).mappings().all()
    additions = [
        {"field": "businessSubjectId", "label": "支出主体ID", "type": "number", "required": False},
        {"field": "businessSubjectName", "label": "支出主体名称", "type": "string", "required": False},
    ]
    for row in rows:
        dsl_json = row["dsl_json"] if isinstance(row["dsl_json"], dict) else json.loads(row["dsl_json"] or "{}")
        variables = dsl_json.get("variables") if isinstance(dsl_json.get("variables"), list) else []
        existing_fields = {str(item.get("field")) for item in variables if isinstance(item, dict)}
        for addition in additions:
            if addition["field"] not in existing_fields:
                variables.append(addition)
        dsl_json["variables"] = variables
        schema = row["variables_schema"] if isinstance(row["variables_schema"], list) else json.loads(row["variables_schema"] or "[]")
        schema_fields = {str(item.get("field") or item.get("key") or item.get("id")) for item in schema if isinstance(item, dict)}
        for addition in additions:
            if addition["field"] not in schema_fields:
                schema.append(addition)
        connection.execute(
            sa.text(
                """
                UPDATE approval_definition_versions
                SET dsl_json = CAST(:dsl_json AS json),
                    variables_schema = CAST(:variables_schema AS json),
                    updated_by = COALESCE(updated_by, 1)
                WHERE id = :version_id
                """
            ),
            {
                "version_id": row["id"],
                "dsl_json": json.dumps(dsl_json, ensure_ascii=False),
                "variables_schema": json.dumps(schema, ensure_ascii=False),
            },
        )


def upgrade() -> None:
    """Add business subject fields to appraisal fee applications."""
    connection = op.get_bind()
    if not _table_exists(connection, "finance_appraisal_fee_applications"):
        return
    if not _column_exists(connection, "finance_appraisal_fee_applications", "business_subject_id"):
        op.add_column("finance_appraisal_fee_applications", sa.Column("business_subject_id", sa.Integer(), nullable=True))
    if not _column_exists(connection, "finance_appraisal_fee_applications", "business_subject_name"):
        op.add_column("finance_appraisal_fee_applications", sa.Column("business_subject_name", sa.String(length=128), nullable=True))
    if not _index_exists(connection, "finance_appraisal_fee_applications", "ix_finance_appraisal_fee_applications_business_subject_id"):
        op.create_index("ix_finance_appraisal_fee_applications_business_subject_id", "finance_appraisal_fee_applications", ["business_subject_id"])
    if not _foreign_key_exists(connection, "finance_appraisal_fee_applications", "finance_appraisal_fee_applications_business_subject_id_fkey"):
        op.create_foreign_key(
            "finance_appraisal_fee_applications_business_subject_id_fkey",
            "finance_appraisal_fee_applications",
            "system_business_subjects",
            ["business_subject_id"],
            ["id"],
        )
    _apply_comments(connection)
    _patch_appraisal_fee_approval_variables(connection)


def downgrade() -> None:
    """Remove appraisal fee business subject fields."""
    connection = op.get_bind()
    if not _table_exists(connection, "finance_appraisal_fee_applications"):
        return
    if _foreign_key_exists(connection, "finance_appraisal_fee_applications", "finance_appraisal_fee_applications_business_subject_id_fkey"):
        op.drop_constraint("finance_appraisal_fee_applications_business_subject_id_fkey", "finance_appraisal_fee_applications", type_="foreignkey")
    if _index_exists(connection, "finance_appraisal_fee_applications", "ix_finance_appraisal_fee_applications_business_subject_id"):
        op.drop_index("ix_finance_appraisal_fee_applications_business_subject_id", table_name="finance_appraisal_fee_applications")
    if _column_exists(connection, "finance_appraisal_fee_applications", "business_subject_name"):
        op.drop_column("finance_appraisal_fee_applications", "business_subject_name")
    if _column_exists(connection, "finance_appraisal_fee_applications", "business_subject_id"):
        op.drop_column("finance_appraisal_fee_applications", "business_subject_id")
