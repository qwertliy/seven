"""add ai phone call binding fields

Revision ID: 20260527_0051
Revises: 20260526_0050
Create Date: 2026-05-27 10:30:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260527_0051"
down_revision = "20260526_0050"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ai_phone_call_records", sa.Column("peer_normalized_phone", sa.String(length=32), nullable=True, comment="对方规范手机号"))
    op.add_column("ai_phone_call_records", sa.Column("bind_status", sa.String(length=32), nullable=True, comment="绑定状态"))
    op.add_column("ai_phone_call_records", sa.Column("bind_reason", sa.String(length=255), nullable=True, comment="绑定原因"))
    op.add_column("ai_phone_call_records", sa.Column("matched_customer_count", sa.Integer(), nullable=False, server_default="0", comment="匹配客户数量"))
    op.add_column("ai_phone_call_records", sa.Column("matched_lead_count", sa.Integer(), nullable=False, server_default="0", comment="匹配线索数量"))
    op.add_column("ai_phone_call_records", sa.Column("auto_created_lead_id", sa.Integer(), nullable=True, comment="自动创建线索ID"))
    op.create_index("ix_ai_phone_call_records_peer_normalized_phone", "ai_phone_call_records", ["peer_normalized_phone"])
    op.create_index("ix_ai_phone_call_records_bind_status", "ai_phone_call_records", ["bind_status"])
    op.create_index("ix_ai_phone_call_records_auto_created_lead_id", "ai_phone_call_records", ["auto_created_lead_id"])

    op.create_table(
        "ai_phone_call_record_matches",
        sa.Column("call_record_id", sa.Integer(), sa.ForeignKey("ai_phone_call_records.id"), nullable=False, comment="本地通话记录ID"),
        sa.Column("target_type", sa.String(length=32), nullable=False, comment="目标类型"),
        sa.Column("target_id", sa.Integer(), nullable=False, comment="目标ID"),
        sa.Column("target_name", sa.String(length=128), nullable=True, comment="目标名称"),
        sa.Column("target_phone", sa.String(length=32), nullable=True, comment="目标电话"),
        sa.Column("owner_id", sa.Integer(), nullable=True, comment="负责人ID"),
        sa.Column("match_type", sa.String(length=32), nullable=False, server_default="PHONE", comment="匹配方式"),
        sa.Column("is_selected", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否选中"),
        sa.Column("raw_snapshot", sa.JSON(), nullable=True, comment="原始快照"),
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("call_record_id", "target_type", "target_id", name="uq_ai_phone_call_record_matches_target"),
        comment="AI手机通话客户线索匹配表",
    )
    for column in ("call_record_id", "target_type", "target_id", "target_phone", "owner_id", "is_selected"):
        op.create_index(f"ix_ai_phone_call_record_matches_{column}", "ai_phone_call_record_matches", [column])

    op.execute(
        sa.text(
            """
            UPDATE scheduled_jobs
            SET enabled = FALSE,
                updated_at = CURRENT_TIMESTAMP,
                last_error = NULL
            WHERE job_code = 'AI_PHONE_MESSAGE_INCREMENTAL'
            """
        )
    )


def downgrade() -> None:
    for column in ("is_selected", "owner_id", "target_phone", "target_id", "target_type", "call_record_id"):
        op.drop_index(f"ix_ai_phone_call_record_matches_{column}", table_name="ai_phone_call_record_matches")
    op.drop_table("ai_phone_call_record_matches")

    op.drop_index("ix_ai_phone_call_records_auto_created_lead_id", table_name="ai_phone_call_records")
    op.drop_index("ix_ai_phone_call_records_bind_status", table_name="ai_phone_call_records")
    op.drop_index("ix_ai_phone_call_records_peer_normalized_phone", table_name="ai_phone_call_records")
    op.drop_column("ai_phone_call_records", "auto_created_lead_id")
    op.drop_column("ai_phone_call_records", "matched_lead_count")
    op.drop_column("ai_phone_call_records", "matched_customer_count")
    op.drop_column("ai_phone_call_records", "bind_reason")
    op.drop_column("ai_phone_call_records", "bind_status")
    op.drop_column("ai_phone_call_records", "peer_normalized_phone")
