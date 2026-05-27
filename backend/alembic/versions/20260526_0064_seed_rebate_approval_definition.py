"""seed rebate approval definition

Revision ID: 20260526_0064
Revises: 20260526_0063
Create Date: 2026-05-26
"""

from __future__ import annotations

import json

from alembic import op
import sqlalchemy as sa


revision = "20260526_0064"
down_revision = "20260526_0063"
branch_labels = None
depends_on = None


def _rebate_approval_dsl() -> dict:
    """Return the default rebate approval DSL."""
    return {
        "meta": {"definitionCode": "FINANCE_REBATE_APPROVAL", "version": 1, "bizType": "finance_rebate"},
        "nodes": [
            {"key": "start_1", "type": "start", "name": "开始", "x": 80, "y": 120},
            {
                "key": "approve_finance",
                "type": "approval",
                "name": "返费支出审批",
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
            {"field": "sourceNo", "label": "来源单号", "type": "string", "required": False},
            {"field": "rebateAmount", "label": "返费金额", "type": "number", "required": True},
            {"field": "baseAmount", "label": "返费基数", "type": "number", "required": False},
            {"field": "rebateRate", "label": "返费比例", "type": "number", "required": False},
            {"field": "orderCount", "label": "订单数", "type": "number", "required": True},
            {"field": "periodMonth", "label": "结算月份", "type": "string", "required": False},
            {"field": "applicantDepartmentId", "label": "提交部门ID", "type": "number", "required": False},
        ],
        "settings": {"allowCancelByApplicant": True, "rejectToApplicantOnly": True},
    }


def _seed_rebate_approval_definition(connection) -> None:
    """Insert or update the rebate approval definition and published version."""
    dsl_json = _rebate_approval_dsl()
    definition_id = connection.execute(
        sa.text("SELECT id FROM approval_definitions WHERE code = 'FINANCE_REBATE_APPROVAL' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    if definition_id is None:
        definition_id = connection.execute(
            sa.text(
                """
                INSERT INTO approval_definitions
                    (code, name, biz_type, category, status, is_deleted, created_by, updated_by)
                VALUES
                    ('FINANCE_REBATE_APPROVAL', '返费支出审批', 'finance_rebate', 'finance', 'ACTIVE', FALSE, 1, 1)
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
                    (:definition_id, 1, 'PUBLISHED', CAST(:dsl_json AS json), CAST(:variables_schema AS json), '2026-05-26T00:00:00+08:00', 1, FALSE, 1, 1)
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
                    published_at = COALESCE(published_at, '2026-05-26T00:00:00+08:00'),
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
            SET name = '返费支出审批',
                biz_type = 'finance_rebate',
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
    """Seed rebate approval definition."""
    _seed_rebate_approval_definition(op.get_bind())


def downgrade() -> None:
    """Disable the seeded rebate approval definition."""
    connection = op.get_bind()
    definition_id = connection.execute(
        sa.text("SELECT id FROM approval_definitions WHERE code = 'FINANCE_REBATE_APPROVAL' LIMIT 1")
    ).scalar_one_or_none()
    if definition_id is None:
        return
    connection.execute(
        sa.text("UPDATE approval_definitions SET status = 'DISABLED', is_deleted = TRUE, updated_by = 1 WHERE id = :definition_id"),
        {"definition_id": definition_id},
    )
