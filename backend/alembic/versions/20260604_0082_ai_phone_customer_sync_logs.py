"""add ai phone customer sync logs

Revision ID: 20260604_0082
Revises: 20260603_0081
Create Date: 2026-06-04
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260604_0082"
down_revision = "20260603_0081"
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
    parent_code: str,
    sort: int,
) -> None:
    """Insert or update one button permission and grant it to super admin."""
    parent_id = _permission_id_by_code(connection, parent_code)
    existing_id = _permission_id_by_code(connection, code)
    payload = {"id": existing_id, "parent_id": parent_id, "type": permission_type, "code": code, "name": name, "sort": sort}
    if existing_id is None:
        permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, sort, status, is_deleted, created_by, updated_by
                )
                VALUES (:parent_id, :type, :code, :name, :sort, 'ACTIVE', FALSE, 1, 1)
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
    """Create AI phone customer sync log table and seed permissions."""
    connection = op.get_bind()
    if not _table_exists(connection, "ai_phone_customer_sync_logs"):
        op.create_table(
            "ai_phone_customer_sync_logs",
            sa.Column("sync_type", sa.String(length=32), nullable=False, comment="同步类型"),
            sa.Column("trigger_type", sa.String(length=32), nullable=False, server_default="MANUAL", comment="触发类型"),
            sa.Column("status", sa.String(length=32), nullable=False, comment="同步状态"),
            sa.Column("operator_id", sa.Integer(), nullable=True, comment="操作人ID"),
            sa.Column("operator_name", sa.String(length=128), nullable=True, comment="操作人姓名"),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=False, comment="开始时间"),
            sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True, comment="结束时间"),
            sa.Column("duration_ms", sa.Integer(), nullable=True, comment="耗时毫秒"),
            sa.Column("window_start", sa.DateTime(timezone=True), nullable=True, comment="同步窗口开始"),
            sa.Column("window_end", sa.DateTime(timezone=True), nullable=True, comment="同步窗口结束"),
            sa.Column("latest_local_created_at", sa.DateTime(timezone=True), nullable=True, comment="同步前本地最新三方创建时间"),
            sa.Column("scanned_count", sa.Integer(), nullable=False, server_default="0", comment="扫描数量"),
            sa.Column("queued_count", sa.Integer(), nullable=False, server_default="0", comment="入队数量"),
            sa.Column("success_count", sa.Integer(), nullable=False, server_default="0", comment="成功数量"),
            sa.Column("failed_count", sa.Integer(), nullable=False, server_default="0", comment="失败数量"),
            sa.Column("fetched_count", sa.Integer(), nullable=False, server_default="0", comment="拉取数量"),
            sa.Column("created_count", sa.Integer(), nullable=False, server_default="0", comment="新增数量"),
            sa.Column("updated_count", sa.Integer(), nullable=False, server_default="0", comment="更新数量"),
            sa.Column("third_party_total", sa.Integer(), nullable=False, server_default="0", comment="三方总数"),
            sa.Column("local_total_before", sa.Integer(), nullable=False, server_default="0", comment="同步前本地总数"),
            sa.Column("local_total_after", sa.Integer(), nullable=False, server_default="0", comment="同步后本地总数"),
            sa.Column("remaining_diff_count", sa.Integer(), nullable=False, server_default="0", comment="剩余差异数量"),
            sa.Column("total_check_passed", sa.Boolean(), nullable=False, server_default=sa.false(), comment="总数校验是否通过"),
            sa.Column("total_check_message", sa.String(length=500), nullable=True, comment="总数校验说明"),
            sa.Column("page_fetch_requested_count", sa.Integer(), nullable=False, server_default="0", comment="请求分页数"),
            sa.Column("page_fetch_success_count", sa.Integer(), nullable=False, server_default="0", comment="成功分页数"),
            sa.Column("page_fetch_failed_count", sa.Integer(), nullable=False, server_default="0", comment="失败分页数"),
            sa.Column("basic_detail_target_count", sa.Integer(), nullable=False, server_default="0", comment="基础详情目标数"),
            sa.Column("basic_detail_synced_count", sa.Integer(), nullable=False, server_default="0", comment="基础详情成功数"),
            sa.Column("basic_detail_failed_count", sa.Integer(), nullable=False, server_default="0", comment="基础详情失败数"),
            sa.Column("follow_detail_target_count", sa.Integer(), nullable=False, server_default="0", comment="跟进详情目标数"),
            sa.Column("follow_detail_synced_count", sa.Integer(), nullable=False, server_default="0", comment="跟进详情成功数"),
            sa.Column("follow_detail_failed_count", sa.Integer(), nullable=False, server_default="0", comment="跟进详情失败数"),
            sa.Column("has_more", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否仍有更多"),
            sa.Column("request_payload", sa.JSON(), nullable=True, comment="请求参数"),
            sa.Column("response_summary", sa.JSON(), nullable=True, comment="响应摘要"),
            sa.Column("response_snapshot", sa.JSON(), nullable=True, comment="响应快照"),
            sa.Column("error_message", sa.Text(), nullable=True, comment="错误信息"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否删除"),
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False, comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False, comment="更新时间"),
            sa.PrimaryKeyConstraint("id"),
            comment="AI客户同步记录表",
        )
        for column in (
            "sync_type",
            "trigger_type",
            "status",
            "operator_id",
            "started_at",
            "finished_at",
            "window_start",
            "window_end",
            "total_check_passed",
            "has_more",
            "is_deleted",
        ):
            op.create_index(op.f(f"ix_ai_phone_customer_sync_logs_{column}"), "ai_phone_customer_sync_logs", [column])

    _seed_permission(connection, "crm:ai-phone-customer-lead:sync-repair", "历史补齐AI手机客户", "BUTTON", "crm:ai-phone-customer-lead:menu", 7)
    _seed_permission(connection, "crm:ai-phone-customer-lead:sync-log", "查看AI手机客户同步日志", "BUTTON", "crm:ai-phone-customer-lead:menu", 8)
    apply_model_comments(Base.metadata)


def downgrade() -> None:
    """Drop AI phone customer sync log table and seeded permissions."""
    connection = op.get_bind()
    codes = ["crm:ai-phone-customer-lead:sync-log", "crm:ai-phone-customer-lead:sync-repair"]
    connection.execute(
        sa.text("DELETE FROM unified_role_permissions WHERE permission_id IN (SELECT id FROM unified_permissions WHERE code = ANY(:codes))"),
        {"codes": codes},
    )
    connection.execute(sa.text("DELETE FROM unified_permissions WHERE code = ANY(:codes)"), {"codes": codes})
    if _table_exists(connection, "ai_phone_customer_sync_logs"):
        op.drop_table("ai_phone_customer_sync_logs")
