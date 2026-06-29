"""add operation permission scopes

Revision ID: 20260624_0112
Revises: 20260624_0111
Create Date: 2026-06-25
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20260624_0112"
down_revision = "20260624_0111"
branch_labels = None
depends_on = None


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Return one active permission id by code."""
    if code is None:
        return None
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = FALSE LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def upgrade() -> None:
    """Create operation permission scope rule table and seed admin access."""
    op.create_table(
        "operation_permission_rules",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("role_id", sa.Integer(), sa.ForeignKey("unified_roles.id"), nullable=False, comment="角色ID"),
        sa.Column("permission_id", sa.Integer(), sa.ForeignKey("unified_permissions.id"), nullable=False, comment="权限ID"),
        sa.Column("scope_type", sa.String(length=32), nullable=False, comment="权限范围类型"),
        sa.Column("scope_value", sa.String(length=255), nullable=True, comment="权限范围值"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE", comment="状态"),
        sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
        sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
        sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
        sa.UniqueConstraint("role_id", "permission_id", name="uq_operation_permission_rules_role_permission"),
        comment="操作权限范围规则表",
    )
    op.create_index(
        "ix_operation_permission_rules_role_id",
        "operation_permission_rules",
        ["role_id"],
    )
    op.create_index(
        "ix_operation_permission_rules_permission_id",
        "operation_permission_rules",
        ["permission_id"],
    )

    connection = op.get_bind()
    super_admin_role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE LIMIT 1")
    ).scalar_one_or_none()
    if super_admin_role_id is None:
        return

    button_permissions = connection.execute(
        sa.text(
            """
            SELECT id
            FROM unified_permissions
            WHERE is_deleted = FALSE AND type = 'BUTTON' AND code LIKE 'auth:role:%'
            """
        )
    ).fetchall()
    for (permission_id,) in button_permissions:
        connection.execute(
            sa.text(
                """
                INSERT INTO operation_permission_rules
                    (role_id, permission_id, scope_type, scope_value, status, created_by, updated_by)
                VALUES
                    (:role_id, :permission_id, 'ALL', NULL, 'ACTIVE', 1, 1)
                ON CONFLICT (role_id, permission_id) DO NOTHING
                """
            ),
            {"role_id": super_admin_role_id, "permission_id": permission_id},
        )


def downgrade() -> None:
    """Drop operation permission scope rule table."""
    op.drop_index("ix_operation_permission_rules_permission_id", table_name="operation_permission_rules")
    op.drop_index("ix_operation_permission_rules_role_id", table_name="operation_permission_rules")
    op.drop_table("operation_permission_rules")
