"""Order-level question-bank entitlement snapshots."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import AuditMixin, Base


class COrderQuestionEntitlementSnapshot(AuditMixin, Base):
    """Freeze one product question-bank entitlement when an order is paid."""

    __tablename__ = "c_order_question_entitlement_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "order_id",
            "product_sku_id",
            name="uq_c_order_question_entitlement_order_product_sku",
        ),
        {"comment": "订单题库权益快照表"},
    )

    order_id: Mapped[int] = mapped_column(ForeignKey("c_orders.id"), nullable=False, index=True, comment="订单ID")
    product_id: Mapped[int] = mapped_column(ForeignKey("course_products.id"), nullable=False, index=True, comment="产品ID")
    product_sku_id: Mapped[int] = mapped_column(ForeignKey("course_product_skus.id"), nullable=False, index=True, comment="产品SKU关系ID")
    sku_id: Mapped[int] = mapped_column(ForeignKey("course_skus.id"), nullable=False, index=True, comment="SKU ID")
    sku_code_snapshot: Mapped[str] = mapped_column(String(64), nullable=False, comment="SKU编码快照")
    sku_name_snapshot: Mapped[str] = mapped_column(String(100), nullable=False, comment="SKU名称快照")
    question_scope_type: Mapped[str] = mapped_column(String(32), nullable=False, comment="题目范围类型快照")
    certificate_id: Mapped[int] = mapped_column(ForeignKey("certificates.id"), nullable=False, index=True, comment="证书ID")
    certificate_name_snapshot: Mapped[str | None] = mapped_column(String(200), comment="证书名称快照")
    question_bank_id: Mapped[int] = mapped_column(ForeignKey("new_question_banks.id"), nullable=False, index=True, comment="题库ID")
    question_bank_code_snapshot: Mapped[str] = mapped_column(String(64), nullable=False, comment="题库编码快照")
    question_bank_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False, comment="题库名称快照")
    subject_scope_type: Mapped[str] = mapped_column(String(16), nullable=False, comment="科目范围类型快照")
    subject_ids: Mapped[list] = mapped_column(JSON, nullable=False, comment="科目ID快照")
    chapter_scope_type: Mapped[str] = mapped_column(String(16), nullable=False, comment="章节范围类型快照")
    chapter_ids: Mapped[list] = mapped_column(JSON, nullable=False, comment="章节ID快照")
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True, comment="权益生效时间")
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True, comment="权益失效时间")
    entitlement_status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE", index=True, comment="权益状态")
    snapshot_json: Mapped[dict | None] = mapped_column(JSON, comment="订单权益完整快照")
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, comment="是否删除")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")
