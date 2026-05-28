from sqlalchemy import Boolean, ForeignKey, Integer, JSON, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import AuditMixin, Base


class CourseSku(AuditMixin, Base):
    __tablename__ = "course_skus"
    __table_args__ = (UniqueConstraint("sku_code", name="uq_course_skus_code"),)

    sku_code: Mapped[str] = mapped_column(String(64), nullable=False)
    sku_name: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    delivery_template: Mapped[str] = mapped_column(String(32), nullable=False)
    activation_rule_type: Mapped[str | None] = mapped_column(String(32))
    activation_rule_config: Mapped[dict | None] = mapped_column(JSON)
    resource_refs: Mapped[list | None] = mapped_column(JSON)
    sale_mode: Mapped[str] = mapped_column(String(32), nullable=False)
    base_price: Mapped[float | None] = mapped_column(Numeric(12, 2))
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False)
    owner_id: Mapped[int | None] = mapped_column(Integer)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class CourseSkuCertificate(AuditMixin, Base):
    __tablename__ = "course_sku_certificates"
    __table_args__ = (UniqueConstraint("sku_id", "certificate_id", name="uq_course_sku_certificates_sku_certificate"),)

    sku_id: Mapped[int] = mapped_column(ForeignKey("course_skus.id"), nullable=False, index=True)
    certificate_id: Mapped[int] = mapped_column(ForeignKey("certificates.id"), nullable=False, index=True)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class CourseProduct(AuditMixin, Base):
    __tablename__ = "course_products"
    __table_args__ = (UniqueConstraint("product_code", name="uq_course_products_code"),)

    product_code: Mapped[str] = mapped_column(String(64), nullable=False)
    product_name: Mapped[str] = mapped_column(String(100), nullable=False)
    certificate_id: Mapped[int] = mapped_column(ForeignKey("certificates.id"), nullable=False, index=True)
    product_type: Mapped[str] = mapped_column(String(32), nullable=False)
    class_tag: Mapped[str | None] = mapped_column(String(32))
    class_rule_id: Mapped[int | None] = mapped_column(Integer)
    sales_channel: Mapped[str] = mapped_column(String(32), nullable=False)
    sale_price: Mapped[float | None] = mapped_column(Numeric(12, 2))
    original_price: Mapped[float | None] = mapped_column(Numeric(12, 2))
    is_agreement_price: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    validity_type: Mapped[str | None] = mapped_column(String(32))
    validity_days: Mapped[int | None] = mapped_column(Integer)
    sale_scope: Mapped[list | None] = mapped_column(JSON)
    delivery_summary: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(32), default="DRAFT", nullable=False)
    owner_id: Mapped[int | None] = mapped_column(Integer)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class CourseProductSku(AuditMixin, Base):
    __tablename__ = "course_product_skus"
    __table_args__ = (UniqueConstraint("product_id", "sku_id", name="uq_course_product_skus_product_sku"),)

    product_id: Mapped[int] = mapped_column(ForeignKey("course_products.id"), nullable=False, index=True)
    sku_id: Mapped[int] = mapped_column(ForeignKey("course_skus.id"), nullable=False, index=True)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    limit_count: Mapped[int | None] = mapped_column(Integer)
    sku_item_type: Mapped[str] = mapped_column(String(32), default="STANDARD", nullable=False)
    rule_override: Mapped[dict | None] = mapped_column(JSON)
    display_name: Mapped[str | None] = mapped_column(String(100))
    display_description: Mapped[str | None] = mapped_column(String(255))
    is_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class CourseProductFeeComponent(AuditMixin, Base):
    __tablename__ = "course_product_fee_components"
    __table_args__ = (UniqueConstraint("component_code", name="uq_course_product_fee_components_code"),)

    product_id: Mapped[int] = mapped_column(ForeignKey("course_products.id"), nullable=False, index=True)
    component_code: Mapped[str] = mapped_column(String(64), nullable=False)
    component_name: Mapped[str] = mapped_column(String(100), nullable=False)
    component_type: Mapped[str] = mapped_column(String(32), nullable=False)
    amount: Mapped[float | None] = mapped_column(Numeric(18, 2))
    pricing_mode: Mapped[str] = mapped_column(String(32), default="MANUAL", nullable=False)
    revenue_included: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    commission_included: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    refundable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    payable_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    payable_type: Mapped[str] = mapped_column(String(32), default="NONE", nullable=False)
    payout_limit: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    payee_type: Mapped[str | None] = mapped_column(String(32))
    payee_id: Mapped[int | None] = mapped_column(Integer)
    payee_name: Mapped[str | None] = mapped_column(String(200))
    payee_snapshot: Mapped[dict | None] = mapped_column(JSON)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    remark: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
