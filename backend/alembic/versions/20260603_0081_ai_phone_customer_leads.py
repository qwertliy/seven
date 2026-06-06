"""add ai phone customer lead business table

Revision ID: 20260603_0081
Revises: 20260603_0080
Create Date: 2026-06-03
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260603_0081"
down_revision = "20260603_0080"
branch_labels = None
depends_on = None


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one public table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Return one active permission id by code."""
    if not code:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _seed_permission(
    connection,
    code: str,
    name: str,
    permission_type: str,
    path: str | None,
    component: str | None,
    parent_code: str | None,
    sort: int,
) -> None:
    """Insert or update one permission and grant it to super admin."""
    parent_id = _permission_id_by_code(connection, parent_code)
    existing_id = _permission_id_by_code(connection, code)
    payload = {
        "id": existing_id,
        "parent_id": parent_id,
        "type": permission_type,
        "code": code,
        "name": name,
        "path": path,
        "component": component,
        "sort": sort,
    }
    if existing_id is None:
        permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, path, component, sort,
                    status, is_deleted, created_by, updated_by
                )
                VALUES (
                    :parent_id, :type, :code, :name, :path, :component, :sort,
                    'ACTIVE', FALSE, 1, 1
                )
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()
    else:
        permission_id = existing_id
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET parent_id = :parent_id,
                    type = :type,
                    name = :name,
                    path = :path,
                    component = :component,
                    sort = :sort,
                    status = 'ACTIVE',
                    updated_by = 1
                WHERE id = :id
                """
            ),
            payload,
        )

    role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    if role_id is not None:
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                VALUES (:role_id, :permission_id, 1)
                ON CONFLICT (role_id, permission_id) DO NOTHING
                """
            ),
            {"role_id": role_id, "permission_id": permission_id},
        )


def upgrade() -> None:
    """Create AI phone customer lead table and seed permissions."""
    connection = op.get_bind()
    if not _table_exists(connection, "ai_phone_customer_leads"):
        op.create_table(
            "ai_phone_customer_leads",
            sa.Column("ai_customer_id", sa.Integer(), nullable=False, comment="AI客户ID"),
            sa.Column("lead_no", sa.String(length=32), nullable=True, comment="AI手机客户线索编号"),
            sa.Column("lead_status", sa.String(length=32), nullable=False, server_default="UNASSIGNED", comment="线索状态"),
            sa.Column("owner_id", sa.Integer(), nullable=True, comment="负责人ID"),
            sa.Column("owner_name", sa.String(length=128), nullable=True, comment="负责人姓名快照"),
            sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True, comment="分配时间"),
            sa.Column("assigned_by", sa.Integer(), nullable=True, comment="分配人ID"),
            sa.Column("in_public_pool", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否在公海池"),
            sa.Column("recycled_at", sa.DateTime(timezone=True), nullable=True, comment="回收时间"),
            sa.Column("recycled_by", sa.Integer(), nullable=True, comment="回收人ID"),
            sa.Column("recycle_reason", sa.String(length=500), nullable=True, comment="回收原因"),
            sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True, comment="领取时间"),
            sa.Column("claimed_by", sa.Integer(), nullable=True, comment="领取人ID"),
            sa.Column("claim_count", sa.Integer(), nullable=False, server_default="0", comment="领取次数"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否删除"),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False, comment="更新时间"),
            sa.ForeignKeyConstraint(["ai_customer_id"], ["ai_phone_customers.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("ai_customer_id", name="uq_ai_phone_customer_leads_ai_customer_id"),
            sa.UniqueConstraint("lead_no", name="uq_ai_phone_customer_leads_lead_no"),
            comment="AI手机客户线索表",
        )
        for column in (
            "ai_customer_id",
            "lead_no",
            "lead_status",
            "owner_id",
            "assigned_at",
            "assigned_by",
            "in_public_pool",
            "recycled_at",
            "recycled_by",
            "claimed_at",
            "claimed_by",
            "is_deleted",
        ):
            op.create_index(op.f(f"ix_ai_phone_customer_leads_{column}"), "ai_phone_customer_leads", [column])

    permissions = [
        ("crm:ai-phone-customer-lead:menu", "客户线索", "MENU", "/crm/ai-phone/customer-leads", "CrmAiPhoneCustomerLeads", None, 12),
        ("crm:ai-phone-customer-lead:pool", "公海池", "MENU", "/crm/ai-phone/customer-lead-pool", "CrmAiPhoneCustomerLeadPool", "crm:ai-phone-customer-lead:menu", 2),
        ("crm:ai-phone-customer-lead:list", "查看客户线索", "BUTTON", None, None, "crm:ai-phone-customer-lead:menu", 1),
        ("crm:ai-phone-customer-lead:detail", "查看客户线索详情", "BUTTON", None, None, "crm:ai-phone-customer-lead:menu", 2),
        ("crm:ai-phone-customer-lead:assign", "分配AI手机客户线索", "BUTTON", None, None, "crm:ai-phone-customer-lead:menu", 3),
        ("crm:ai-phone-customer-lead:recycle", "回收AI手机客户线索", "BUTTON", None, None, "crm:ai-phone-customer-lead:menu", 4),
        ("crm:ai-phone-customer-lead:claim", "领取AI手机客户线索", "BUTTON", None, None, "crm:ai-phone-customer-lead:menu", 5),
        ("crm:ai-phone-customer-lead:sync", "同步AI手机客户", "BUTTON", None, None, "crm:ai-phone-customer-lead:menu", 6),
    ]
    for permission in permissions:
        _seed_permission(connection, *permission)
    apply_model_comments(Base.metadata)


def downgrade() -> None:
    """Drop AI phone customer lead table and seeded permissions."""
    connection = op.get_bind()
    codes = [
        "crm:ai-phone-customer-lead:claim",
        "crm:ai-phone-customer-lead:sync",
        "crm:ai-phone-customer-lead:recycle",
        "crm:ai-phone-customer-lead:assign",
        "crm:ai-phone-customer-lead:detail",
        "crm:ai-phone-customer-lead:list",
        "crm:ai-phone-customer-lead:pool",
        "crm:ai-phone-customer-lead:menu",
    ]
    connection.execute(
        sa.text("DELETE FROM unified_role_permissions WHERE permission_id IN (SELECT id FROM unified_permissions WHERE code = ANY(:codes))"),
        {"codes": codes},
    )
    connection.execute(sa.text("DELETE FROM unified_permissions WHERE code = ANY(:codes)"), {"codes": codes})
    if _table_exists(connection, "ai_phone_customer_leads"):
        op.drop_table("ai_phone_customer_leads")
