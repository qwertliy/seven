"""add c order refund applications

Revision ID: 20260519_0044
Revises: 20260519_0043
Create Date: 2026-05-19
"""

from alembic import op
import sqlalchemy as sa
import json

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260519_0044"
down_revision = "20260519_0043"
branch_labels = None
depends_on = None


PERMISSIONS = [
    ("finance:menu", "财务管理", "MENU", "/finance", None, None, 32),
    ("finance:special:menu", "专项处理", "MENU", "/finance/special", None, "finance:menu", 10),
    (
        "finance:refund-application:menu",
        "退费申请",
        "MENU",
        "/finance/special/refund-applications",
        None,
        "finance:special:menu",
        1,
    ),
    ("finance:refund-application:detail", "查看退费申请详情", "BUTTON", None, None, "finance:refund-application:menu", 1),
    ("finance:refund-application:process", "处理退费申请", "BUTTON", None, None, "finance:refund-application:menu", 2),
    ("finance:refund-application:export", "导出退费申请", "BUTTON", None, None, "finance:refund-application:menu", 3),
    ("crm:c-deal:refund-apply", "申请退款", "BUTTON", None, None, "crm:c-deal:list", 5),
]


def _sql_literal(value: str | None) -> str:
    """Return one SQL literal for comment statements."""
    if value is None:
        return "NULL"
    return "'" + value.replace("'", "''") + "'"


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one column exists in public schema."""
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Fetch one non-deleted permission id by code."""
    if code is None:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permissions(connection) -> None:
    """Seed finance refund permissions and grant them to super admin."""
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
                    INSERT INTO unified_permissions (parent_id, type, code, name, path, route_name, sort, status, is_deleted, created_by, updated_by)
                    VALUES (:parent_id, :type, :code, :name, :path, :route_name, :sort, 'ACTIVE', FALSE, 1, 1)
                    RETURNING id
                    """
                ),
                payload,
            ).scalar_one()
        else:
            permission_id = existing_id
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


def _apply_comments(connection) -> None:
    """Apply centralized Chinese table and column comments."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    inspector = sa.inspect(connection)
    for table_name in ("c_orders", "c_order_refund_applications"):
        table = Base.metadata.tables[table_name]
        if table.comment:
            quoted_table = connection.dialect.identifier_preparer.quote(table_name)
            connection.exec_driver_sql(f"COMMENT ON TABLE {quoted_table} IS {_sql_literal(table.comment)}")
        existing_columns = {column["name"] for column in inspector.get_columns(table_name, schema="public")}
        for column in table.columns:
            if column.name in existing_columns and column.comment:
                quoted_table = connection.dialect.identifier_preparer.quote(table_name)
                quoted_column = connection.dialect.identifier_preparer.quote(column.name)
                connection.exec_driver_sql(f"COMMENT ON COLUMN {quoted_table}.{quoted_column} IS {_sql_literal(column.comment)}")


def _seed_refund_approval_definition(connection) -> None:
    """Seed a default published refund approval definition."""
    definition_id = connection.execute(
        sa.text("SELECT id FROM approval_definitions WHERE code = 'FINANCE_REFUND_APPROVAL' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    if definition_id is None:
        definition_id = connection.execute(
            sa.text(
                """
                INSERT INTO approval_definitions (code, name, biz_type, category, status, created_by, updated_by)
                VALUES ('FINANCE_REFUND_APPROVAL', '退费审批', 'finance_refund', 'finance', 'ACTIVE', 1, 1)
                RETURNING id
                """
            )
        ).scalar_one()

    version_id = connection.execute(
        sa.text(
            "SELECT id FROM approval_definition_versions WHERE definition_id = :definition_id AND version_no = 1 AND is_deleted = FALSE LIMIT 1"
        ),
        {"definition_id": definition_id},
    ).scalar_one_or_none()
    dsl_json = {
        "meta": {"definitionCode": "FINANCE_REFUND_APPROVAL", "version": 1, "bizType": "finance_refund"},
        "nodes": [
            {"key": "start_1", "type": "start", "name": "开始", "x": 80, "y": 120},
            {
                "key": "approve_manager",
                "type": "approval",
                "name": "退费审批",
                "x": 280,
                "y": 120,
                "approvalMode": "ANY_ONE",
                "assigneeRule": {"type": "DIRECT_MANAGER"},
                "actions": {"allowTransfer": True, "allowReject": True},
            },
            {"key": "end_1", "type": "end", "name": "结束", "x": 500, "y": 120},
        ],
        "edges": [
            {"source": "start_1", "target": "approve_manager"},
            {"source": "approve_manager", "target": "end_1"},
        ],
        "variables": [
            {"field": "refundAmount", "label": "退费金额", "type": "number", "required": True},
            {"field": "orderId", "label": "订单ID", "type": "number", "required": True},
            {"field": "applicantDepartmentId", "label": "提交部门ID", "type": "number", "required": False},
        ],
        "settings": {"allowCancelByApplicant": True, "rejectToApplicantOnly": True},
    }
    if version_id is None:
        version_id = connection.execute(
            sa.text(
                """
                INSERT INTO approval_definition_versions
                    (definition_id, version_no, status, dsl_json, variables_schema, published_at, published_by, created_by, updated_by)
                VALUES
                    (:definition_id, 1, 'PUBLISHED', CAST(:dsl_json AS json), CAST(:variables_schema AS json), '2026-05-19T00:00:00+00:00', 1, 1, 1)
                RETURNING id
                """
            ),
            {
                "definition_id": definition_id,
                "dsl_json": json.dumps(dsl_json, ensure_ascii=False),
                "variables_schema": json.dumps(dsl_json["variables"], ensure_ascii=False),
            },
        ).scalar_one()
    connection.execute(
        sa.text(
            """
            UPDATE approval_definition_versions
            SET status = 'PUBLISHED',
                dsl_json = :dsl_json,
                variables_schema = :variables_schema,
                updated_by = 1
            WHERE id = :version_id
            """
        ),
        {
            "version_id": version_id,
            "dsl_json": json.dumps(dsl_json, ensure_ascii=False),
            "variables_schema": json.dumps(dsl_json["variables"], ensure_ascii=False),
        },
    )
    connection.execute(
        sa.text(
            """
            UPDATE approval_definitions
            SET current_version_id = :version_id,
                status = 'ACTIVE',
                updated_by = 1
            WHERE id = :definition_id
            """
        ),
        {"definition_id": definition_id, "version_id": version_id},
    )


def upgrade() -> None:
    """Create refund application table, order markers, permissions, and approval definition."""
    connection = op.get_bind()

    if not _column_exists(connection, "c_orders", "refunded_amount"):
        op.add_column("c_orders", sa.Column("refunded_amount", sa.Numeric(18, 2), nullable=False, server_default="0"))
    if not _column_exists(connection, "c_orders", "order_effect_status"):
        op.add_column("c_orders", sa.Column("order_effect_status", sa.String(length=32), nullable=False, server_default="VALID"))
    if not _column_exists(connection, "c_orders", "order_effect_reason"):
        op.add_column("c_orders", sa.Column("order_effect_reason", sa.String(length=32), nullable=True))

    op.create_table(
        "c_order_refund_applications",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("application_no", sa.String(length=64), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("order_no", sa.String(length=64), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=True),
        sa.Column("customer_id", sa.Integer(), nullable=True),
        sa.Column("refund_source_type", sa.String(length=32), nullable=False),
        sa.Column("refund_method", sa.String(length=32), nullable=False),
        sa.Column("refund_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("refundable_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("paid_amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("refund_sku_items", sa.JSON(), nullable=True),
        sa.Column("refund_reason", sa.Text(), nullable=False),
        sa.Column("convert_to_refund_student", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("approval_status", sa.String(length=32), nullable=False, server_default="PENDING_APPROVAL"),
        sa.Column("refund_status", sa.String(length=32), nullable=False, server_default="PENDING_APPROVAL"),
        sa.Column("approval_instance_id", sa.Integer(), nullable=True),
        sa.Column("payment_order_id", sa.Integer(), nullable=True),
        sa.Column("payment_refund_id", sa.Integer(), nullable=True),
        sa.Column("finance_processed_at", sa.String(length=64), nullable=True),
        sa.Column("finance_processor_id", sa.Integer(), nullable=True),
        sa.Column("finance_remark", sa.Text(), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("owner_id", sa.Integer(), nullable=True),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("updated_by", sa.Integer(), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["approval_instance_id"], ["approval_instances.id"]),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"]),
        sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
        sa.ForeignKeyConstraint(["payment_order_id"], ["c_payment_orders.id"]),
        sa.ForeignKeyConstraint(["payment_refund_id"], ["c_payment_refunds.id"]),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
        sa.UniqueConstraint("application_no", name="uq_c_order_refund_applications_no"),
    )
    op.create_index("ix_c_order_refund_applications_order_id", "c_order_refund_applications", ["order_id"])
    op.create_index("ix_c_order_refund_applications_student_id", "c_order_refund_applications", ["student_id"])
    op.create_index("ix_c_order_refund_applications_customer_id", "c_order_refund_applications", ["customer_id"])
    op.create_index("ix_c_order_refund_applications_refund_source_type", "c_order_refund_applications", ["refund_source_type"])
    op.create_index("ix_c_order_refund_applications_approval_status", "c_order_refund_applications", ["approval_status"])
    op.create_index("ix_c_order_refund_applications_refund_status", "c_order_refund_applications", ["refund_status"])
    op.create_index("ix_c_order_refund_applications_approval_instance_id", "c_order_refund_applications", ["approval_instance_id"])
    op.create_index("ix_c_order_refund_applications_payment_order_id", "c_order_refund_applications", ["payment_order_id"])
    op.create_index("ix_c_order_refund_applications_payment_refund_id", "c_order_refund_applications", ["payment_refund_id"])
    op.create_index("ix_c_order_refund_applications_owner_id", "c_order_refund_applications", ["owner_id"])

    _apply_comments(connection)
    _seed_permissions(connection)
    _seed_refund_approval_definition(connection)


def downgrade() -> None:
    """Drop refund application changes."""
    op.drop_table("c_order_refund_applications")
    op.drop_column("c_orders", "order_effect_reason")
    op.drop_column("c_orders", "order_effect_status")
    op.drop_column("c_orders", "refunded_amount")
