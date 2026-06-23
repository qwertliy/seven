"""appraisal fee payouts

Revision ID: 20260527_0069
Revises: 20260526_0068
Create Date: 2026-05-27
"""

from __future__ import annotations

import json

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260527_0069"
down_revision = "20260526_0068"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return sa.inspect(connection).has_table(table_name, schema="public")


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


def _create_index_if_missing(connection, index_name: str, table_name: str, columns: list[str]) -> None:
    """Create one index if missing."""
    if not _index_exists(connection, table_name, index_name):
        op.create_index(index_name, table_name, columns)


def _sql_literal(value: str) -> str:
    """Return one SQL literal."""
    return "'" + value.replace("'", "''") + "'"


def _apply_comments(connection) -> None:
    """Apply centralized comments for appraisal payout objects."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    preparer = connection.dialect.identifier_preparer
    for table_name in [
        "course_product_fee_components",
        "c_order_fee_items",
        "finance_appraisal_fee_applications",
        "finance_appraisal_fee_application_items",
        "finance_appraisal_fee_advance_payments",
        "c_payment_orders",
        "c_payment_records",
    ]:
        if table_name not in Base.metadata.tables or not _table_exists(connection, table_name):
            continue
        table = Base.metadata.tables[table_name]
        quoted_table = preparer.quote(table_name)
        if table.comment:
            connection.exec_driver_sql(f"COMMENT ON TABLE {quoted_table} IS {_sql_literal(table.comment)}")
        for column in table.columns:
            if not _column_exists(connection, table_name, column.name) or not column.comment:
                continue
            connection.exec_driver_sql(
                f"COMMENT ON COLUMN {quoted_table}.{preparer.quote(column.name)} IS {_sql_literal(column.comment)}"
            )


def _seed_permissions(connection) -> None:
    """Seed appraisal fee permissions."""
    lifecycle_parent = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = 'education:lifecycle:fire-operator:menu' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    finance_parent = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = 'finance:appraisal-fee-application:menu' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    permissions = [
        (
            "education:lifecycle:fire-operator:appraisal-fee:apply",
            "批量发起鉴定费支出申请",
            "BUTTON",
            None,
            None,
            lifecycle_parent,
            11,
        ),
        (
            "education:lifecycle:fire-operator:appraisal-fee:advance-payment",
            "发起代缴鉴定费",
            "BUTTON",
            None,
            None,
            lifecycle_parent,
            12,
        ),
        ("finance:appraisal-fee-application:pay", "确认鉴定费付款", "BUTTON", None, None, finance_parent, 2),
        ("finance:appraisal-fee-application:export", "导出鉴定费支出", "BUTTON", None, None, finance_parent, 3),
    ]
    for code, name, permission_type, path, route_name, parent_id, sort in permissions:
        existing_id = connection.execute(
            sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE LIMIT 1"),
            {"code": code},
        ).scalar_one_or_none()
        payload = {
            "id": existing_id,
            "parent_id": parent_id,
            "type": permission_type,
            "code": code,
            "name": name,
            "path": path,
            "route_name": route_name,
            "sort": sort,
        }
        if existing_id is None:
            connection.execute(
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
                    """
                ),
                payload,
            )
        else:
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
                        updated_by = 1
                    WHERE id = :id
                    """
                ),
                payload,
            )


def _appraisal_fee_approval_dsl() -> dict:
    """Return the default appraisal fee payout approval DSL."""
    return {
        "meta": {"definitionCode": "FINANCE_APPRAISAL_FEE_APPROVAL", "version": 1, "bizType": "finance_appraisal_fee"},
        "nodes": [
            {"key": "start_1", "type": "start", "name": "开始", "x": 80, "y": 120},
            {
                "key": "approve_finance",
                "type": "approval",
                "name": "鉴定费支出审批",
                "x": 280,
                "y": 120,
                "approvalMode": "ANY_ONE",
                "assigneeRule": {"type": "ROLE", "roleCodes": ["SUPER_ADMIN"]},
                "actions": {"allowTransfer": True, "allowReject": True},
            },
            {"key": "end_1", "type": "end", "name": "结束", "x": 520, "y": 120},
        ],
        "edges": [
            {"source": "start_1", "target": "approve_finance"},
            {"source": "approve_finance", "target": "end_1"},
        ],
        "variables": [
            {"field": "applicationNo", "label": "申请单号", "type": "string", "required": True},
            {"field": "businessSubjectId", "label": "支出主体ID", "type": "number", "required": False},
            {"field": "businessSubjectName", "label": "支出主体名称", "type": "string", "required": False},
            {"field": "amount", "label": "支出金额", "type": "number", "required": True},
            {"field": "totalAmount", "label": "鉴定费总额", "type": "number", "required": True},
            {"field": "itemCount", "label": "学员人数", "type": "number", "required": True},
            {"field": "applicantDepartmentId", "label": "提交部门ID", "type": "number", "required": False},
        ],
        "settings": {"allowCancelByApplicant": True, "rejectToApplicantOnly": True},
    }


def _seed_appraisal_fee_approval_definition(connection) -> None:
    """Insert or update the appraisal fee payout approval definition."""
    dsl_json = _appraisal_fee_approval_dsl()
    definition_id = connection.execute(
        sa.text("SELECT id FROM approval_definitions WHERE code = 'FINANCE_APPRAISAL_FEE_APPROVAL' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    if definition_id is None:
        definition_id = connection.execute(
            sa.text(
                """
                INSERT INTO approval_definitions
                    (code, name, biz_type, category, status, is_deleted, created_by, updated_by)
                VALUES
                    ('FINANCE_APPRAISAL_FEE_APPROVAL', '鉴定费支出审批', 'finance_appraisal_fee', 'finance', 'ACTIVE', FALSE, 1, 1)
                RETURNING id
                """
            )
        ).scalar_one()
    version_id = connection.execute(
        sa.text(
            """
            SELECT id
            FROM approval_definition_versions
            WHERE definition_id = :definition_id AND version_no = 1 AND is_deleted = FALSE
            LIMIT 1
            """
        ),
        {"definition_id": definition_id},
    ).scalar_one_or_none()
    payload = {
        "definition_id": definition_id,
        "dsl_json": json.dumps(dsl_json, ensure_ascii=False),
        "variables_schema": json.dumps(dsl_json["variables"], ensure_ascii=False),
    }
    if version_id is None:
        version_id = connection.execute(
            sa.text(
                """
                INSERT INTO approval_definition_versions
                    (definition_id, version_no, status, dsl_json, variables_schema, published_at, published_by, is_deleted, created_by, updated_by)
                VALUES
                    (:definition_id, 1, 'PUBLISHED', CAST(:dsl_json AS json), CAST(:variables_schema AS json), '2026-05-27T00:00:00+08:00', 1, FALSE, 1, 1)
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()
    else:
        connection.execute(
            sa.text(
                """
                UPDATE approval_definition_versions
                SET status = 'PUBLISHED',
                    dsl_json = CAST(:dsl_json AS json),
                    variables_schema = CAST(:variables_schema AS json),
                    published_at = COALESCE(published_at, '2026-05-27T00:00:00+08:00'),
                    published_by = COALESCE(published_by, 1),
                    updated_by = 1
                WHERE id = :version_id
                """
            ),
            {**payload, "version_id": version_id},
        )
    connection.execute(
        sa.text(
            """
            UPDATE approval_definitions
            SET name = '鉴定费支出审批',
                biz_type = 'finance_appraisal_fee',
                category = 'finance',
                status = 'ACTIVE',
                current_version_id = :version_id,
                updated_by = 1
            WHERE id = :definition_id
            """
        ),
        {"definition_id": definition_id, "version_id": version_id},
    )


def upgrade() -> None:
    """Add appraisal fee payout structures."""
    connection = op.get_bind()

    if not _column_exists(connection, "course_product_fee_components", "payout_limit"):
        op.add_column(
            "course_product_fee_components",
            sa.Column("payout_limit", sa.Integer(), nullable=False, server_default="1"),
        )

    for column in [
        sa.Column("payout_limit", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("payout_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("payout_status", sa.String(length=32), nullable=False, server_default="NONE"),
        sa.Column("last_appraisal_application_id", sa.Integer(), nullable=True),
        sa.Column("last_paid_at", sa.DateTime(timezone=True), nullable=True),
    ]:
        if not _column_exists(connection, "c_order_fee_items", column.name):
            op.add_column("c_order_fee_items", column)

    for column in [
        sa.Column("source_type", sa.String(length=32), nullable=True),
        sa.Column("source_batch_id", sa.Integer(), nullable=True),
        sa.Column("total_amount", sa.Numeric(18, 2), nullable=True),
        sa.Column("item_count", sa.Integer(), nullable=False, server_default="1"),
    ]:
        if not _column_exists(connection, "finance_appraisal_fee_applications", column.name):
            op.add_column("finance_appraisal_fee_applications", column)

    if not _table_exists(connection, "finance_appraisal_fee_application_items"):
        op.create_table(
            "finance_appraisal_fee_application_items",
            sa.Column("application_id", sa.Integer(), sa.ForeignKey("finance_appraisal_fee_applications.id"), nullable=False),
            sa.Column("order_id", sa.Integer(), sa.ForeignKey("c_orders.id"), nullable=False),
            sa.Column("order_no", sa.String(length=64), nullable=False),
            sa.Column("student_id", sa.Integer(), sa.ForeignKey("students.id"), nullable=True),
            sa.Column("student_name_snapshot", sa.String(length=128), nullable=True),
            sa.Column("phone_snapshot", sa.String(length=32), nullable=True),
            sa.Column("product_id", sa.Integer(), sa.ForeignKey("course_products.id"), nullable=True),
            sa.Column("product_name_snapshot", sa.String(length=200), nullable=True),
            sa.Column("order_fee_item_id", sa.Integer(), sa.ForeignKey("c_order_fee_items.id"), nullable=False),
            sa.Column("fee_component_code", sa.String(length=64), nullable=True),
            sa.Column("fee_amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("payout_round_no", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("appraisal_org_name", sa.String(length=200), nullable=True),
            sa.Column("exam_arrangement_id", sa.Integer(), sa.ForeignKey("education_exam_arrangements.id"), nullable=True),
            sa.Column("validation_status", sa.String(length=32), nullable=False, server_default="PENDING"),
            sa.Column("validation_message", sa.Text(), nullable=True),
            sa.Column("payment_status", sa.String(length=32), nullable=False, server_default="PENDING_PAYMENT"),
            sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("source_snapshot", sa.JSON(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )

    for index_name, table_name, columns in [
        ("ix_c_order_fee_items_payout_status", "c_order_fee_items", ["payout_status"]),
        ("ix_c_order_fee_items_last_appraisal_application_id", "c_order_fee_items", ["last_appraisal_application_id"]),
        ("ix_finance_appraisal_fee_applications_source_type", "finance_appraisal_fee_applications", ["source_type"]),
        ("ix_finance_appraisal_fee_applications_source_batch_id", "finance_appraisal_fee_applications", ["source_batch_id"]),
        ("ix_finance_appraisal_fee_application_items_application", "finance_appraisal_fee_application_items", ["application_id"]),
        ("ix_finance_appraisal_fee_application_items_order", "finance_appraisal_fee_application_items", ["order_id"]),
        ("ix_finance_appraisal_fee_application_items_order_fee_item", "finance_appraisal_fee_application_items", ["order_fee_item_id"]),
        ("ix_finance_appraisal_fee_application_items_exam_arrangement", "finance_appraisal_fee_application_items", ["exam_arrangement_id"]),
    ]:
        _create_index_if_missing(connection, index_name, table_name, columns)

    connection.execute(
        sa.text(
            """
            UPDATE c_order_fee_items
            SET payout_status = CASE
                    WHEN component_type = 'APPRAISAL_FEE' AND payable_required = TRUE THEN 'NONE'
                    ELSE 'NONE'
                END,
                payout_limit = COALESCE(payout_limit, 1),
                payout_count = COALESCE(payout_count, 0)
            WHERE payout_limit IS NULL OR payout_count IS NULL OR payout_status IS NULL
            """
        )
    )

    _seed_permissions(connection)
    _seed_appraisal_fee_approval_definition(connection)
    _apply_comments(connection)


def downgrade() -> None:
    """Downgrade appraisal fee payout structures."""
    op.drop_table("finance_appraisal_fee_application_items")
    for column_name in ["source_type", "source_batch_id", "total_amount", "item_count"]:
        op.drop_column("finance_appraisal_fee_applications", column_name)
    for column_name in ["last_paid_at", "last_appraisal_application_id", "payout_status", "payout_count", "payout_limit"]:
        op.drop_column("c_order_fee_items", column_name)
    op.drop_column("course_product_fee_components", "payout_limit")
