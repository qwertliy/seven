"""seed C-order low price approval

Revision ID: 20260702_0123
Revises: 20260701_0122
Create Date: 2026-07-02
"""

from __future__ import annotations

import json

from alembic import op
import sqlalchemy as sa


revision = "20260702_0123"
down_revision = "20260701_0122"
branch_labels = None
depends_on = None


def _default_low_price_dsl() -> dict:
    """Return default approval DSL for C-order low-price deals."""
    return {
        "meta": {"definitionCode": "CRM_C_ORDER_LOW_PRICE_APPROVAL", "version": 1, "bizType": "crm_c_order_low_price"},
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
            {"field": "amount", "label": "成交金额", "type": "number", "required": True},
            {"field": "approvalBasePrice", "label": "审批底价", "type": "number", "required": True},
            {"field": "productBasePrice", "label": "产品底价", "type": "number", "required": False},
            {"field": "productSalePrice", "label": "产品原价", "type": "number", "required": False},
            {"field": "channelBasePrice", "label": "渠道底价", "type": "number", "required": False},
            {"field": "orderId", "label": "订单ID", "type": "number", "required": True},
            {"field": "channelId", "label": "渠道ID", "type": "number", "required": False},
            {"field": "ownerId", "label": "负责人ID", "type": "number", "required": False},
            {"field": "applicantDepartmentId", "label": "提交部门ID", "type": "number", "required": False},
        ],
        "settings": {"allowCancelByApplicant": True, "rejectToApplicantOnly": True},
    }


def upgrade() -> None:
    """Seed C-order low-price approval definition."""
    connection = op.get_bind()
    definition_id = connection.execute(
        sa.text("SELECT id FROM approval_definitions WHERE code = :code AND is_deleted = FALSE LIMIT 1"),
        {"code": "CRM_C_ORDER_LOW_PRICE_APPROVAL"},
    ).scalar_one_or_none()
    if definition_id is None:
        definition_id = connection.execute(
            sa.text(
                """
                INSERT INTO approval_definitions
                    (code, name, biz_type, category, status, remark, is_deleted, created_by, updated_by)
                VALUES
                    (:code, '成交低价审批', 'crm_c_order_low_price', 'crm', 'ACTIVE', '成交金额低于产品底价或渠道底价时提交审批', FALSE, 1, 1)
                RETURNING id
                """
            ),
            {"code": "CRM_C_ORDER_LOW_PRICE_APPROVAL"},
        ).scalar_one()
    else:
        connection.execute(
            sa.text(
                """
                UPDATE approval_definitions
                SET name = '成交低价审批',
                    biz_type = 'crm_c_order_low_price',
                    category = 'crm',
                    status = 'ACTIVE',
                    remark = '成交金额低于产品底价或渠道底价时提交审批',
                    updated_by = 1
                WHERE id = :definition_id
                """
            ),
            {"definition_id": definition_id},
        )

    dsl_json = _default_low_price_dsl()
    version_id = connection.execute(
        sa.text("SELECT id FROM approval_definition_versions WHERE definition_id = :definition_id AND version_no = 1 AND is_deleted = FALSE LIMIT 1"),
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
                    (:definition_id, 1, 'PUBLISHED', CAST(:dsl_json AS json), CAST(:variables_schema AS json), '2026-07-02T00:00:00+00:00', 1, FALSE, 1, 1)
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
                    updated_by = 1
                WHERE id = :version_id
                """
            ),
            {**payload, "version_id": version_id},
        )
    connection.execute(
        sa.text("UPDATE approval_definitions SET current_version_id = :version_id, status = 'ACTIVE', updated_by = 1 WHERE id = :definition_id"),
        {"definition_id": definition_id, "version_id": version_id},
    )


def downgrade() -> None:
    """Disable C-order low-price approval definition."""
    connection = op.get_bind()
    connection.execute(
        sa.text(
            """
            UPDATE approval_definitions
            SET status = 'INACTIVE', is_deleted = TRUE, updated_by = 1
            WHERE code = 'CRM_C_ORDER_LOW_PRICE_APPROVAL'
            """
        )
    )
