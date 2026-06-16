"""add crm recruitment targets

Revision ID: 20260615_0094
Revises: 20260612_0093
Create Date: 2026-06-15 10:30:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260615_0094"
down_revision = "20260612_0093"
branch_labels = None
depends_on = None


PERMISSIONS = [
    {
        "code": "crm:business-report:group",
        "name": "业务报表",
        "type": "MENU",
        "path": None,
        "route_name": None,
        "parent_code": None,
        "sort": 16,
    },
    {
        "code": "crm:recruitment-target:menu",
        "name": "招生指标",
        "type": "MENU",
        "path": "/crm/recruitment-targets",
        "route_name": "CrmRecruitmentTarget",
        "parent_code": "crm:business-report:group",
        "sort": 2,
    },
    {
        "code": "crm:recruitment-target:save",
        "name": "保存招生指标",
        "type": "BUTTON",
        "path": None,
        "route_name": None,
        "parent_code": "crm:recruitment-target:menu",
        "sort": 1,
    },
]


def _seed_permission(item: dict[str, object]) -> None:
    """Seed one permission and grant it to super admin."""
    connection = op.get_bind()
    parent_id = None
    if item["parent_code"]:
        parent_id = connection.execute(
            sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = false LIMIT 1"),
            {"code": item["parent_code"]},
        ).scalar_one_or_none()
    permission_id = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"),
        {"code": item["code"]},
    ).scalar_one_or_none()
    values = {**item, "parent_id": parent_id}
    if permission_id is None:
        permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (code, name, type, path, route_name, parent_id, sort, status, is_deleted, created_by, updated_by)
                VALUES (:code, :name, :type, :path, :route_name, :parent_id, :sort, 'ACTIVE', false, 1, 1)
                RETURNING id
                """
            ),
            values,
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
            {**values, "id": permission_id},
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
    """Create monthly CRM recruitment target table and permissions."""
    op.create_table(
        "crm_recruitment_targets",
        sa.Column("stat_year", sa.Integer(), nullable=False, comment="目标年份"),
        sa.Column("stat_month", sa.Integer(), nullable=False, comment="目标月份"),
        sa.Column("statistic_month", sa.String(length=7), nullable=False, comment="目标年月"),
        sa.Column("scope_type", sa.String(length=32), nullable=False, comment="目标范围类型"),
        sa.Column("target_key", sa.String(length=64), nullable=False, comment="目标唯一键"),
        sa.Column("department_id", sa.Integer(), nullable=True, comment="部门ID"),
        sa.Column("department_name", sa.String(length=128), nullable=True, comment="部门名称"),
        sa.Column("group_id", sa.Integer(), nullable=True, comment="小组ID"),
        sa.Column("group_name", sa.String(length=128), nullable=True, comment="小组名称"),
        sa.Column("user_id", sa.Integer(), nullable=True, comment="人员ID"),
        sa.Column("user_name", sa.String(length=64), nullable=True, comment="人员姓名"),
        sa.Column("target_amount", sa.Numeric(18, 2), nullable=False, server_default="0", comment="招生目标金额"),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否删除"),
        sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
        sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
        sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("stat_year", "stat_month", "target_key", name="uq_crm_recruitment_targets_month_key"),
        comment="CRM业务指标表",
    )
    op.create_index("ix_crm_recruitment_targets_month", "crm_recruitment_targets", ["stat_year", "stat_month"], unique=False)
    op.create_index(op.f("ix_crm_recruitment_targets_department_id"), "crm_recruitment_targets", ["department_id"], unique=False)
    op.create_index(op.f("ix_crm_recruitment_targets_group_id"), "crm_recruitment_targets", ["group_id"], unique=False)
    op.create_index(op.f("ix_crm_recruitment_targets_user_id"), "crm_recruitment_targets", ["user_id"], unique=False)
    for item in PERMISSIONS:
        _seed_permission(item)
    connection = op.get_bind()
    parent_id = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = 'crm:business-report:group' AND is_deleted = false LIMIT 1")
    ).scalar_one_or_none()
    if parent_id is not None:
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET name = '招生看板', parent_id = :parent_id, sort = 1, updated_by = 1
                WHERE code = 'crm:business-report:menu'
                """
            ),
            {"parent_id": parent_id},
        )


def downgrade() -> None:
    """Drop monthly CRM recruitment target table and disable permissions."""
    connection = op.get_bind()
    for item in PERMISSIONS:
        connection.execute(
            sa.text("UPDATE unified_permissions SET is_deleted = true, updated_by = 1 WHERE code = :code"),
            {"code": item["code"]},
        )
    op.drop_index(op.f("ix_crm_recruitment_targets_user_id"), table_name="crm_recruitment_targets")
    op.drop_index(op.f("ix_crm_recruitment_targets_group_id"), table_name="crm_recruitment_targets")
    op.drop_index(op.f("ix_crm_recruitment_targets_department_id"), table_name="crm_recruitment_targets")
    op.drop_index("ix_crm_recruitment_targets_month", table_name="crm_recruitment_targets")
    op.drop_table("crm_recruitment_targets")
