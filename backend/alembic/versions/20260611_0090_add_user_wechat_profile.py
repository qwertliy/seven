"""add user wechat profile table

Revision ID: 20260611_0090_add_user_wechat_profile
Revises: 20260609_0089
Create Date: 2026-06-11 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "20260611_0090_add_user_wechat_profile"
down_revision = "20260609_0089"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "unified_user_wechat_profiles",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False, comment="主键ID"),
        sa.Column("user_id", sa.Integer(), nullable=False, comment="系统用户ID"),
        sa.Column("wechat", sa.String(length=100), nullable=True, comment="微信号"),
        sa.Column("wechat_qr_code_url", sa.String(length=255), nullable=True, comment="微信二维码图片地址"),
        sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
        sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
        sa.Column("remark", sa.Text(), nullable=True, comment="备注内容"),
        sa.Column("created_at", sa.String(length=64), nullable=True, comment="创建时间"),
        sa.Column("updated_at", sa.String(length=64), nullable=True, comment="更新时间"),
        sa.Column("deleted_at", sa.String(length=64), nullable=True, comment="删除时间"),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false"), comment="是否删除"),
        sa.ForeignKeyConstraint(["user_id"], ["unified_users.id"]),
        sa.UniqueConstraint("user_id", name="uq_unified_user_wechat_profiles_user"),
        comment="系统用户微信信息扩展表",
    )
    op.create_index("ix_unified_user_wechat_profiles_user_id", "unified_user_wechat_profiles", ["user_id"])

    op.execute(
        """
        INSERT INTO unified_user_wechat_profiles (user_id, wechat, wechat_qr_code_url, created_by, updated_by, remark, created_at, updated_at, deleted_at, is_deleted)
        SELECT id, wechat, wechat_qr_code_url, created_by, updated_by, remark, created_at, updated_at, deleted_at, is_deleted
        FROM unified_users
        WHERE COALESCE(wechat, '') <> '' OR COALESCE(wechat_qr_code_url, '') <> ''
        """
    )
    op.drop_column("unified_users", "wechat_qr_code_url")
    op.drop_column("unified_users", "wechat")


def downgrade() -> None:
    op.add_column(
        "unified_users",
        sa.Column("wechat", sa.String(length=100), nullable=True, comment="微信号"),
    )
    op.add_column(
        "unified_users",
        sa.Column("wechat_qr_code_url", sa.String(length=255), nullable=True, comment="微信二维码图片地址"),
    )
    op.execute(
        """
        UPDATE unified_users u
        SET
            wechat = p.wechat,
            wechat_qr_code_url = p.wechat_qr_code_url
        FROM unified_user_wechat_profiles p
        WHERE p.user_id = u.id
        """
    )
    op.drop_index("ix_unified_user_wechat_profiles_user_id", table_name="unified_user_wechat_profiles")
    op.drop_table("unified_user_wechat_profiles")
