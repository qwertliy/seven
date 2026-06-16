"""add business enrollment statistics

Revision ID: 20260612_0093
Revises: 20260612_0092
Create Date: 2026-06-12 16:30:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260612_0093"
down_revision = "20260612_0092"
branch_labels = None
depends_on = None


SYNC_PERMISSION = {
    "code": "crm:business-report:sync",
    "name": "手动统计业务报表",
    "type": "BUTTON",
    "path": None,
    "route_name": None,
    "parent_code": "crm:business-report:menu",
    "sort": 1,
}


def _seed_sync_permission() -> None:
    """Seed business report sync permission and grant it to super admin."""
    connection = op.get_bind()
    parent_id = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = false LIMIT 1"),
        {"code": SYNC_PERMISSION["parent_code"]},
    ).scalar_one_or_none()
    permission_id = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"),
        {"code": SYNC_PERMISSION["code"]},
    ).scalar_one_or_none()
    if permission_id is None:
        permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (code, name, type, path, route_name, parent_id, sort, status, is_deleted, created_by, updated_by)
                VALUES (:code, :name, :type, :path, :route_name, :parent_id, :sort, 'ACTIVE', false, 1, 1)
                RETURNING id
                """
            ),
            {**SYNC_PERMISSION, "parent_id": parent_id},
        ).scalar_one()
    else:
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET name = :name, type = :type, path = :path, route_name = :route_name,
                    parent_id = :parent_id, sort = :sort, status = 'ACTIVE', is_deleted = false, updated_by = 1
                WHERE id = :id
                """
            ),
            {**SYNC_PERMISSION, "parent_id": parent_id, "id": permission_id},
        )

    super_role_id = connection.execute(sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' LIMIT 1")).scalar_one_or_none()
    if super_role_id is not None:
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                SELECT :role_id, :permission_id, 1
                WHERE NOT EXISTS (
                    SELECT 1 FROM unified_role_permissions WHERE role_id = :role_id AND permission_id = :permission_id
                )
                """
            ),
            {"role_id": super_role_id, "permission_id": permission_id},
        )


def upgrade() -> None:
    """Create monthly business enrollment statistics table."""
    op.create_table(
        "crm_business_enrollment_statistics",
        sa.Column("stat_year", sa.Integer(), nullable=False, comment="统计年份"),
        sa.Column("stat_month", sa.Integer(), nullable=False, comment="统计月份"),
        sa.Column("statistic_month", sa.String(length=7), nullable=False, comment="统计年月"),
        sa.Column("department_id", sa.Integer(), nullable=True, comment="团队ID"),
        sa.Column("department_name", sa.String(length=128), nullable=False, comment="团队名称"),
        sa.Column("group_id", sa.Integer(), nullable=True, comment="业务小组ID"),
        sa.Column("group_name", sa.String(length=128), nullable=False, comment="业务小组名称"),
        sa.Column("teacher_id", sa.Integer(), nullable=True, comment="招生老师ID"),
        sa.Column("teacher_name", sa.String(length=64), nullable=False, comment="招生老师姓名"),
        sa.Column("intermediate_count", sa.Integer(), nullable=False, server_default="0", comment="中消人数"),
        sa.Column("senior_count", sa.Integer(), nullable=False, server_default="0", comment="高消人数"),
        sa.Column("registered_count", sa.Integer(), nullable=False, server_default="0", comment="注消人数"),
        sa.Column("electrician_count", sa.Integer(), nullable=False, server_default="0", comment="电工人数"),
        sa.Column("venue_count", sa.Integer(), nullable=False, server_default="0", comment="合场人数"),
        sa.Column("venue_amount", sa.Numeric(18, 2), nullable=False, server_default="0", comment="合场金额"),
        sa.Column("student_count", sa.Integer(), nullable=False, server_default="0", comment="招生人数"),
        sa.Column("order_count", sa.Integer(), nullable=False, server_default="0", comment="订单数量"),
        sa.Column("performance_amount", sa.Numeric(18, 2), nullable=False, server_default="0", comment="业绩合计"),
        sa.Column("refund_amount", sa.Numeric(18, 2), nullable=False, server_default="0", comment="当月退费"),
        sa.Column("after_refund_amount", sa.Numeric(18, 2), nullable=False, server_default="0", comment="退费后业绩合计"),
        sa.Column("target_amount", sa.Numeric(18, 2), nullable=False, server_default="0", comment="招生目标金额"),
        sa.Column("source_order_ids", sa.JSON(), nullable=True, comment="来源订单ID列表"),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=True, comment="同步时间"),
        sa.Column("synced_by", sa.Integer(), nullable=True, comment="同步人ID"),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否删除"),
        sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
        sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
        sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("stat_year", "stat_month", "teacher_id", name="uq_crm_business_enrollment_statistics_month_teacher"),
        comment="CRM业务招生统计表",
    )
    op.create_index("ix_crm_business_enrollment_statistics_month", "crm_business_enrollment_statistics", ["stat_year", "stat_month"], unique=False)
    op.create_index(op.f("ix_crm_business_enrollment_statistics_department_id"), "crm_business_enrollment_statistics", ["department_id"], unique=False)
    op.create_index(op.f("ix_crm_business_enrollment_statistics_group_id"), "crm_business_enrollment_statistics", ["group_id"], unique=False)
    op.create_index(op.f("ix_crm_business_enrollment_statistics_teacher_id"), "crm_business_enrollment_statistics", ["teacher_id"], unique=False)
    _seed_sync_permission()


def downgrade() -> None:
    """Drop monthly business enrollment statistics table."""
    connection = op.get_bind()
    connection.execute(
        sa.text("UPDATE unified_permissions SET is_deleted = true, updated_by = 1 WHERE code = :code"),
        {"code": SYNC_PERMISSION["code"]},
    )
    op.drop_index(op.f("ix_crm_business_enrollment_statistics_teacher_id"), table_name="crm_business_enrollment_statistics")
    op.drop_index(op.f("ix_crm_business_enrollment_statistics_group_id"), table_name="crm_business_enrollment_statistics")
    op.drop_index(op.f("ix_crm_business_enrollment_statistics_department_id"), table_name="crm_business_enrollment_statistics")
    op.drop_index("ix_crm_business_enrollment_statistics_month", table_name="crm_business_enrollment_statistics")
    op.drop_table("crm_business_enrollment_statistics")
