"""add student booking entitlements

Revision ID: 1dbce5d90e67
Revises: 20260706_0001
Create Date: 2026-07-09 09:45:22.907723
"""
from alembic import op
import sqlalchemy as sa



revision = '1dbce5d90e67'
down_revision = '20260706_0001'
branch_labels = None
depends_on = None


ENTITLEMENT_TABLE = "student_booking_entitlements"
ENTITLEMENT_LOG_TABLE = "student_booking_entitlement_logs"
BOOKING_COLUMNS = {
    "entitlement_id",
    "freeze_log_id",
    "consume_log_id",
    "release_log_id",
    "booking_cost_count",
    "cancel_deadline_at",
    "cancel_policy_snapshot",
    "approval_mode",
    "rejected_at",
    "rejected_by",
    "reject_reason",
}
BOOKING_FOREIGN_KEYS = {
    "fk_education_booking_records_entitlement_id",
    "fk_education_booking_records_freeze_log_id",
    "fk_education_booking_records_consume_log_id",
    "fk_education_booking_records_release_log_id",
    "fk_education_booking_records_rejected_by",
}


def _structure_already_installed(connection) -> bool:
    """Return whether the complete booking entitlement structure already exists."""
    inspector = sa.inspect(connection)
    table_names = set(inspector.get_table_names())
    if not {ENTITLEMENT_TABLE, ENTITLEMENT_LOG_TABLE}.issubset(table_names):
        return False
    booking_columns = {column["name"] for column in inspector.get_columns("education_booking_records")}
    booking_foreign_keys = {
        foreign_key.get("name")
        for foreign_key in inspector.get_foreign_keys("education_booking_records")
    }
    return BOOKING_COLUMNS.issubset(booking_columns) and BOOKING_FOREIGN_KEYS.issubset(booking_foreign_keys)


def _refresh_existing_comments(connection) -> None:
    """Refresh Chinese comments when the shared database already has the structure."""
    if connection.dialect.name != "postgresql":
        return
    op.execute(sa.text("COMMENT ON TABLE student_booking_entitlements IS '学员约课权益账户表'"))
    op.execute(sa.text("COMMENT ON TABLE student_booking_entitlement_logs IS '学员约课权益流水表'"))


def _ensure_booking_config() -> None:
    """Ensure the built-in free-cancellation configuration exists."""
    op.execute(
        """
        INSERT INTO system_configs (config_key, config_value, config_name, status, is_encrypted, created_by, updated_by, remark)
        VALUES ('education.booking.free_cancel_before_hours', '24', '约课免费取消提前小时数', 'ACTIVE', false, 1, 1, '学员端约课取消规则，开课前达到该小时数取消释放权益')
        ON CONFLICT (config_key) DO NOTHING
        """
    )


def upgrade() -> None:
    connection = op.get_bind()
    if _structure_already_installed(connection):
        _refresh_existing_comments(connection)
        _ensure_booking_config()
        return
    op.create_table(
        "student_booking_entitlements",
        sa.Column("student_id", sa.Integer(), nullable=False, comment="学员ID"),
        sa.Column("order_id", sa.Integer(), nullable=True, comment="订单ID"),
        sa.Column("product_id", sa.Integer(), nullable=True, comment="产品ID"),
        sa.Column("source_type", sa.String(length=32), nullable=False, comment="权益来源类型"),
        sa.Column("source_id", sa.Integer(), nullable=True, comment="来源记录ID"),
        sa.Column("certificate_name", sa.String(length=200), nullable=True, comment="证书名称快照"),
        sa.Column("total_count", sa.Integer(), nullable=True, comment="发放总次数"),
        sa.Column("used_count", sa.Integer(), nullable=False, server_default="0", comment="已消耗次数"),
        sa.Column("frozen_count", sa.Integer(), nullable=False, server_default="0", comment="已冻结次数"),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=True, comment="生效时间"),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True, comment="失效时间"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE", comment="状态"),
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否删除"),
        sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
        sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
        sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False, comment="创建时间"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False, comment="更新时间"),
        sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
        sa.ForeignKeyConstraint(["product_id"], ["course_products.id"]),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
        sa.PrimaryKeyConstraint("id"),
        comment="学员约课权益账户表",
    )
    op.create_index("ix_student_booking_entitlements_student_id", "student_booking_entitlements", ["student_id"])
    op.create_index("ix_student_booking_entitlements_order_id", "student_booking_entitlements", ["order_id"])
    op.create_index("ix_student_booking_entitlements_product_id", "student_booking_entitlements", ["product_id"])
    op.create_index("ix_student_booking_entitlements_source_type", "student_booking_entitlements", ["source_type"])
    op.create_index("ix_student_booking_entitlements_status", "student_booking_entitlements", ["status"])

    op.create_table(
        "student_booking_entitlement_logs",
        sa.Column("entitlement_id", sa.Integer(), nullable=False, comment="约课权益账户ID"),
        sa.Column("student_id", sa.Integer(), nullable=False, comment="学员ID"),
        sa.Column("order_id", sa.Integer(), nullable=True, comment="订单ID"),
        sa.Column("booking_id", sa.Integer(), nullable=True, comment="预约记录ID"),
        sa.Column("schedule_id", sa.Integer(), nullable=True, comment="排课ID"),
        sa.Column("change_type", sa.String(length=32), nullable=False, comment="变化类型"),
        sa.Column("change_count", sa.Integer(), nullable=False, server_default="0", comment="变化次数"),
        sa.Column("before_total", sa.Integer(), nullable=True, comment="变化前总次数"),
        sa.Column("before_used", sa.Integer(), nullable=False, server_default="0", comment="变化前已消耗次数"),
        sa.Column("before_frozen", sa.Integer(), nullable=False, server_default="0", comment="变化前冻结次数"),
        sa.Column("before_remaining", sa.Integer(), nullable=True, comment="变化前剩余次数"),
        sa.Column("after_total", sa.Integer(), nullable=True, comment="变化后总次数"),
        sa.Column("after_used", sa.Integer(), nullable=False, server_default="0", comment="变化后已消耗次数"),
        sa.Column("after_frozen", sa.Integer(), nullable=False, server_default="0", comment="变化后冻结次数"),
        sa.Column("after_remaining", sa.Integer(), nullable=True, comment="变化后剩余次数"),
        sa.Column("reason", sa.String(length=255), nullable=True, comment="变化原因"),
        sa.Column("operator_type", sa.String(length=32), nullable=False, server_default="SYSTEM", comment="操作人类型"),
        sa.Column("operator_id", sa.Integer(), nullable=True, comment="操作人ID"),
        sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False, comment="创建时间"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False, comment="更新时间"),
        sa.ForeignKeyConstraint(["booking_id"], ["education_booking_records.id"]),
        sa.ForeignKeyConstraint(["entitlement_id"], ["student_booking_entitlements.id"]),
        sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
        sa.ForeignKeyConstraint(["schedule_id"], ["education_schedules.id"]),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
        sa.PrimaryKeyConstraint("id"),
        comment="学员约课权益流水表",
    )
    op.create_index("ix_student_booking_entitlement_logs_entitlement_id", "student_booking_entitlement_logs", ["entitlement_id"])
    op.create_index("ix_student_booking_entitlement_logs_student_id", "student_booking_entitlement_logs", ["student_id"])
    op.create_index("ix_student_booking_entitlement_logs_order_id", "student_booking_entitlement_logs", ["order_id"])
    op.create_index("ix_student_booking_entitlement_logs_booking_id", "student_booking_entitlement_logs", ["booking_id"])
    op.create_index("ix_student_booking_entitlement_logs_schedule_id", "student_booking_entitlement_logs", ["schedule_id"])
    op.create_index("ix_student_booking_entitlement_logs_change_type", "student_booking_entitlement_logs", ["change_type"])

    op.add_column("education_booking_records", sa.Column("entitlement_id", sa.Integer(), nullable=True, comment="约课权益账户ID"))
    op.add_column("education_booking_records", sa.Column("freeze_log_id", sa.Integer(), nullable=True, comment="权益冻结流水ID"))
    op.add_column("education_booking_records", sa.Column("consume_log_id", sa.Integer(), nullable=True, comment="权益消耗流水ID"))
    op.add_column("education_booking_records", sa.Column("release_log_id", sa.Integer(), nullable=True, comment="权益释放流水ID"))
    op.add_column("education_booking_records", sa.Column("booking_cost_count", sa.Integer(), nullable=False, server_default="1", comment="本次预约占用次数"))
    op.add_column("education_booking_records", sa.Column("cancel_deadline_at", sa.DateTime(timezone=True), nullable=True, comment="免费取消截止时间"))
    op.add_column("education_booking_records", sa.Column("cancel_policy_snapshot", sa.JSON(), nullable=True, comment="取消规则快照"))
    op.add_column("education_booking_records", sa.Column("approval_mode", sa.String(length=32), nullable=False, server_default="MANUAL", comment="预约确认模式"))
    op.add_column("education_booking_records", sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True, comment="拒绝时间"))
    op.add_column("education_booking_records", sa.Column("rejected_by", sa.Integer(), nullable=True, comment="拒绝人ID"))
    op.add_column("education_booking_records", sa.Column("reject_reason", sa.Text(), nullable=True, comment="拒绝原因"))
    op.create_index("ix_education_booking_records_entitlement_id", "education_booking_records", ["entitlement_id"])
    op.create_foreign_key("fk_education_booking_records_entitlement_id", "education_booking_records", "student_booking_entitlements", ["entitlement_id"], ["id"])
    op.create_foreign_key("fk_education_booking_records_freeze_log_id", "education_booking_records", "student_booking_entitlement_logs", ["freeze_log_id"], ["id"])
    op.create_foreign_key("fk_education_booking_records_consume_log_id", "education_booking_records", "student_booking_entitlement_logs", ["consume_log_id"], ["id"])
    op.create_foreign_key("fk_education_booking_records_release_log_id", "education_booking_records", "student_booking_entitlement_logs", ["release_log_id"], ["id"])
    op.create_foreign_key("fk_education_booking_records_rejected_by", "education_booking_records", "unified_users", ["rejected_by"], ["id"])

    _ensure_booking_config()


def downgrade() -> None:
    op.execute("DELETE FROM system_configs WHERE config_key = 'education.booking.free_cancel_before_hours'")
    op.drop_constraint("fk_education_booking_records_rejected_by", "education_booking_records", type_="foreignkey")
    op.drop_constraint("fk_education_booking_records_release_log_id", "education_booking_records", type_="foreignkey")
    op.drop_constraint("fk_education_booking_records_consume_log_id", "education_booking_records", type_="foreignkey")
    op.drop_constraint("fk_education_booking_records_freeze_log_id", "education_booking_records", type_="foreignkey")
    op.drop_constraint("fk_education_booking_records_entitlement_id", "education_booking_records", type_="foreignkey")
    op.drop_index("ix_education_booking_records_entitlement_id", table_name="education_booking_records")
    op.drop_column("education_booking_records", "reject_reason")
    op.drop_column("education_booking_records", "rejected_by")
    op.drop_column("education_booking_records", "rejected_at")
    op.drop_column("education_booking_records", "approval_mode")
    op.drop_column("education_booking_records", "cancel_policy_snapshot")
    op.drop_column("education_booking_records", "cancel_deadline_at")
    op.drop_column("education_booking_records", "booking_cost_count")
    op.drop_column("education_booking_records", "release_log_id")
    op.drop_column("education_booking_records", "consume_log_id")
    op.drop_column("education_booking_records", "freeze_log_id")
    op.drop_column("education_booking_records", "entitlement_id")
    op.drop_index("ix_student_booking_entitlement_logs_change_type", table_name="student_booking_entitlement_logs")
    op.drop_index("ix_student_booking_entitlement_logs_schedule_id", table_name="student_booking_entitlement_logs")
    op.drop_index("ix_student_booking_entitlement_logs_booking_id", table_name="student_booking_entitlement_logs")
    op.drop_index("ix_student_booking_entitlement_logs_order_id", table_name="student_booking_entitlement_logs")
    op.drop_index("ix_student_booking_entitlement_logs_student_id", table_name="student_booking_entitlement_logs")
    op.drop_index("ix_student_booking_entitlement_logs_entitlement_id", table_name="student_booking_entitlement_logs")
    op.drop_table("student_booking_entitlement_logs")
    op.drop_index("ix_student_booking_entitlements_status", table_name="student_booking_entitlements")
    op.drop_index("ix_student_booking_entitlements_source_type", table_name="student_booking_entitlements")
    op.drop_index("ix_student_booking_entitlements_product_id", table_name="student_booking_entitlements")
    op.drop_index("ix_student_booking_entitlements_order_id", table_name="student_booking_entitlements")
    op.drop_index("ix_student_booking_entitlements_student_id", table_name="student_booking_entitlements")
    op.drop_table("student_booking_entitlements")
