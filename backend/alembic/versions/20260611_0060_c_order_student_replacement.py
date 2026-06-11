"""add C-order student replacement approvals

Revision ID: 20260611_0060
Revises: 20260610_0059
Create Date: 2026-06-11
"""

from __future__ import annotations

import json

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260611_0060"
down_revision = "20260610_0059"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return sa.inspect(connection).has_table(table_name, schema="public")


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists."""
    return index_name in {index["name"] for index in sa.inspect(connection).get_indexes(table_name, schema="public")}


def _sql_literal(value: str) -> str:
    """Return one SQL literal."""
    return "'" + value.replace("'", "''") + "'"


def _apply_comments(connection, table_names: list[str]) -> None:
    """Apply centralized SQL comments for new objects."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    preparer = connection.dialect.identifier_preparer
    inspector = sa.inspect(connection)
    for table_name in table_names:
        if not _table_exists(connection, table_name) or table_name not in Base.metadata.tables:
            continue
        table = Base.metadata.tables[table_name]
        existing_columns = {column["name"] for column in inspector.get_columns(table_name, schema="public")}
        quoted_table = preparer.quote(table_name)
        if table.comment:
            connection.exec_driver_sql(f"COMMENT ON TABLE {quoted_table} IS {_sql_literal(table.comment)}")
        for column in table.columns:
            if column.name in existing_columns and column.comment:
                connection.exec_driver_sql(f"COMMENT ON COLUMN {quoted_table}.{preparer.quote(column.name)} IS {_sql_literal(column.comment)}")


def _seed_permission(connection, code: str, name: str, sort: int) -> None:
    """Seed one CRM deal-list button permission."""
    parent_id = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = 'crm:c-deal:list' AND is_deleted = FALSE LIMIT 1")
    ).scalar()
    if parent_id is None:
        return
    existing_id = connection.execute(sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"), {"code": code}).scalar()
    if existing_id is None:
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions
                    (code, name, type, path, route_name, parent_id, sort, status, is_deleted, created_by, updated_by)
                VALUES
                    (:code, :name, 'BUTTON', NULL, NULL, :parent_id, :sort, 'ACTIVE', FALSE, 1, 1)
                """
            ),
            {"code": code, "name": name, "parent_id": parent_id, "sort": sort},
        )
        return
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET name = :name, type = 'BUTTON', parent_id = :parent_id, sort = :sort, status = 'ACTIVE', is_deleted = FALSE, updated_by = 1
            WHERE id = :id
            """
        ),
        {"id": existing_id, "name": name, "parent_id": parent_id, "sort": sort},
    )


def _default_replacement_dsl() -> dict:
    """Return default approval DSL for C-order student replacement."""
    return {
        "meta": {"definitionCode": "CRM_C_ORDER_STUDENT_REPLACEMENT_APPROVAL", "version": 1, "bizType": "crm_c_order_student_replacement"},
        "nodes": [
            {"key": "start_1", "type": "start", "name": "开始", "x": 80, "y": 120},
            {
                "key": "approve_admin",
                "type": "approval",
                "name": "管理员审批",
                "x": 300,
                "y": 120,
                "approvalMode": "ANY_ONE",
                "assigneeRule": {"type": "ROLE", "roleCodes": ["SUPER_ADMIN"]},
                "actions": {"allowTransfer": True, "allowReject": True},
            },
            {"key": "end_1", "type": "end", "name": "结束", "x": 520, "y": 120},
        ],
        "edges": [{"source": "start_1", "target": "approve_admin"}, {"source": "approve_admin", "target": "end_1"}],
        "variables": [
            {"field": "orderId", "label": "订单ID", "type": "number", "required": True},
            {"field": "sourceStudentId", "label": "原学员ID", "type": "number", "required": False},
            {"field": "channelId", "label": "渠道ID", "type": "number", "required": True},
            {"field": "ownerId", "label": "负责人ID", "type": "number", "required": False},
            {"field": "applicantDepartmentId", "label": "提交部门ID", "type": "number", "required": False},
        ],
        "settings": {"allowCancelByApplicant": True, "rejectToApplicantOnly": True},
    }


def _seed_approval_definition(connection) -> None:
    """Seed the default approval definition for order replacement."""
    code = "CRM_C_ORDER_STUDENT_REPLACEMENT_APPROVAL"
    definition_id = connection.execute(
        sa.text("SELECT id FROM approval_definitions WHERE code = :code AND is_deleted = FALSE LIMIT 1"),
        {"code": code},
    ).scalar()
    if definition_id is None:
        definition_id = connection.execute(
            sa.text(
                """
                INSERT INTO approval_definitions (code, name, biz_type, category, status, description, is_deleted, created_by, updated_by)
                VALUES (:code, '订单换人审批', 'crm_c_order_student_replacement', 'crm', 'ACTIVE', '渠道成交订单换人申请默认提交审批', FALSE, 1, 1)
                RETURNING id
                """
            ),
            {"code": code},
        ).scalar()
    dsl_json = _default_replacement_dsl()
    version_id = connection.execute(
        sa.text(
            """
            SELECT id FROM approval_definition_versions
            WHERE definition_id = :definition_id AND version_no = 1 AND is_deleted = FALSE
            LIMIT 1
            """
        ),
        {"definition_id": definition_id},
    ).scalar()
    if version_id is None:
        version_id = connection.execute(
            sa.text(
                """
                INSERT INTO approval_definition_versions
                    (definition_id, version_no, status, dsl_json, variables_schema, published_at, published_by, is_deleted, created_by, updated_by)
                VALUES
                    (:definition_id, 1, 'PUBLISHED', CAST(:dsl_json AS JSON), CAST(:variables_schema AS JSON), '2026-06-11T00:00:00+00:00', 1, FALSE, 1, 1)
                RETURNING id
                """
            ),
            {
                "definition_id": definition_id,
                "dsl_json": json.dumps(dsl_json, ensure_ascii=False),
                "variables_schema": json.dumps(dsl_json["variables"], ensure_ascii=False),
            },
        ).scalar()
    connection.execute(
        sa.text("UPDATE approval_definitions SET current_version_id = :version_id, status = 'ACTIVE', updated_by = 1 WHERE id = :definition_id"),
        {"version_id": version_id, "definition_id": definition_id},
    )


def upgrade() -> None:
    """Create C-order student replacement approval table and seeds."""
    connection = op.get_bind()
    if not _table_exists(connection, "c_order_student_replacement_applications"):
        op.create_table(
            "c_order_student_replacement_applications",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("application_no", sa.String(length=64), nullable=False),
            sa.Column("source_order_id", sa.Integer(), nullable=False),
            sa.Column("source_order_no", sa.String(length=64), nullable=False),
            sa.Column("source_student_id", sa.Integer(), nullable=True),
            sa.Column("source_student_name_snapshot", sa.String(length=128), nullable=True),
            sa.Column("source_phone_snapshot", sa.String(length=32), nullable=True),
            sa.Column("target_order_id", sa.Integer(), nullable=True),
            sa.Column("target_student_id", sa.Integer(), nullable=True),
            sa.Column("target_student_name", sa.String(length=64), nullable=False),
            sa.Column("target_phone", sa.String(length=32), nullable=False),
            sa.Column("target_id_card_no", sa.String(length=32), nullable=False),
            sa.Column("target_gender", sa.String(length=16), nullable=False, server_default="0"),
            sa.Column("target_age", sa.Integer(), nullable=True),
            sa.Column("target_wechat", sa.String(length=128), nullable=True),
            sa.Column("target_education_level", sa.String(length=64), nullable=True),
            sa.Column("target_region", sa.String(length=255), nullable=True),
            sa.Column("target_is_employed", sa.Boolean(), nullable=True),
            sa.Column("target_company_name", sa.String(length=128), nullable=True),
            sa.Column("target_company_post", sa.String(length=128), nullable=True),
            sa.Column("target_contact_address", sa.String(length=255), nullable=True),
            sa.Column("application_status", sa.String(length=32), nullable=False, server_default="PENDING_APPROVAL"),
            sa.Column("approval_instance_id", sa.Integer(), nullable=True),
            sa.Column("before_snapshot", sa.JSON(), nullable=False),
            sa.Column("after_snapshot", sa.JSON(), nullable=False),
            sa.Column("replacement_reason", sa.Text(), nullable=False),
            sa.Column("conflict_reason", sa.Text(), nullable=True),
            sa.Column("applied_at", sa.String(length=64), nullable=True),
            sa.Column("approved_at", sa.String(length=64), nullable=True),
            sa.Column("rejected_at", sa.String(length=64), nullable=True),
            sa.Column("canceled_at", sa.String(length=64), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.ForeignKeyConstraint(["approval_instance_id"], ["approval_instances.id"]),
            sa.ForeignKeyConstraint(["source_order_id"], ["c_orders.id"]),
            sa.ForeignKeyConstraint(["source_student_id"], ["students.id"]),
            sa.ForeignKeyConstraint(["target_order_id"], ["c_orders.id"]),
            sa.ForeignKeyConstraint(["target_student_id"], ["students.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("application_no", name="uq_c_order_student_replacement_applications_no"),
        )
        for column in ("source_order_id", "source_student_id", "target_order_id", "target_student_id", "application_status", "approval_instance_id"):
            index_name = f"ix_c_order_student_replacement_applications_{column}"
            if not _index_exists(connection, "c_order_student_replacement_applications", index_name):
                op.create_index(index_name, "c_order_student_replacement_applications", [column])
    _seed_permission(connection, "crm:c-order:student-replacement-apply", "申请订单换人", 14)
    _seed_permission(connection, "crm:c-order:student-replacement:list", "查看订单换人记录", 15)
    _seed_approval_definition(connection)
    _apply_comments(connection, ["c_order_student_replacement_applications", "approval_definitions", "approval_definition_versions", "unified_permissions"])


def downgrade() -> None:
    """Drop C-order student replacement approval table."""
    connection = op.get_bind()
    if _table_exists(connection, "c_order_student_replacement_applications"):
        op.drop_table("c_order_student_replacement_applications")
