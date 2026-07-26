from typing import Any

from pydantic import BaseModel, Field


class ProductStatusUpdateRequest(BaseModel):
    status: str = Field(min_length=1, max_length=32)


class CourseSkuBaseRequest(BaseModel):
    sku_name: str = Field(alias="skuName", min_length=1, max_length=100)
    category: str = Field(min_length=1, max_length=32)
    certificate_ids: list[int] = Field(alias="certificateIds", min_length=1)
    delivery_template: str = Field(alias="deliveryTemplate", min_length=1, max_length=32)
    activation_rule_type: str | None = Field(default=None, alias="activationRuleType", max_length=32)
    activation_rule_config: dict[str, Any] | None = Field(default=None, alias="activationRuleConfig")
    resource_refs: list[dict[str, Any]] | None = Field(default=None, alias="resourceRefs")
    question_scope_type: str | None = Field(default=None, alias="questionScopeType", max_length=32)
    sale_mode: str = Field(alias="saleMode", min_length=1, max_length=32)
    base_price: float | None = Field(default=None, alias="basePrice", ge=0)
    status: str = Field(default="DRAFT", max_length=32)
    owner_id: int | None = Field(default=None, alias="ownerId")
    remark: str | None = None


class CourseSkuCreateRequest(CourseSkuBaseRequest):
    pass


class CourseSkuUpdateRequest(CourseSkuBaseRequest):
    pass


class ProductSkuItemRequest(BaseModel):
    sku_id: int = Field(alias="skuId")
    sort: int = 0
    quantity: int = Field(default=1, ge=1)
    limit_count: int | None = Field(default=None, alias="limitCount", ge=1)
    sku_item_type: str = Field(default="STANDARD", alias="skuItemType", max_length=32)
    rule_override: dict[str, Any] | None = Field(default=None, alias="ruleOverride")
    display_name: str | None = Field(default=None, alias="displayName", max_length=100)
    display_description: str | None = Field(default=None, alias="displayDescription", max_length=255)
    is_required: bool = Field(default=True, alias="isRequired")


class CourseProductBaseRequest(BaseModel):
    product_name: str = Field(alias="productName", min_length=1, max_length=100)
    certificate_id: int = Field(alias="certificateId")
    product_type: str = Field(alias="productType", min_length=1, max_length=32)
    class_tag: str | None = Field(default=None, alias="classTag", max_length=32)
    sales_channel: str = Field(alias="salesChannel", min_length=1, max_length=32)
    sale_price: float | None = Field(default=None, alias="salePrice", ge=0)
    base_price: float | None = Field(default=None, alias="basePrice", ge=0)
    original_price: float | None = Field(default=None, alias="originalPrice", ge=0)
    is_agreement_price: bool = Field(default=False, alias="isAgreementPrice")
    validity_type: str | None = Field(default=None, alias="validityType", max_length=32)
    validity_days: int | None = Field(default=None, alias="validityDays", ge=1)
    sale_scope: list[str] | None = Field(default=None, alias="saleScope")
    delivery_summary: str | None = Field(default=None, alias="deliverySummary", max_length=255)
    status: str = Field(default="DRAFT", max_length=32)
    sort_order: int | None = Field(default=None, alias="sortOrder", ge=0, le=999999)
    owner_id: int | None = Field(default=None, alias="ownerId")
    remark: str | None = None


class CourseProductFeeComponentRequest(BaseModel):
    component_code: str | None = Field(default=None, alias="componentCode", max_length=64)
    component_name: str = Field(alias="componentName", min_length=1, max_length=100)
    component_type: str = Field(alias="componentType", min_length=1, max_length=32)
    amount: float | None = Field(default=None, ge=0)
    pricing_mode: str = Field(default="MANUAL", alias="pricingMode", max_length=32)
    revenue_included: bool = Field(default=True, alias="revenueIncluded")
    commission_included: bool = Field(default=True, alias="commissionIncluded")
    refundable: bool = Field(default=True)
    payable_required: bool = Field(default=False, alias="payableRequired")
    payable_type: str = Field(default="NONE", alias="payableType", max_length=32)
    payout_limit: int = Field(default=1, alias="payoutLimit", ge=1, le=100)
    payee_type: str | None = Field(default=None, alias="payeeType", max_length=32)
    payee_id: int | None = Field(default=None, alias="payeeId")
    payee_name: str | None = Field(default=None, alias="payeeName", max_length=200)
    payee_snapshot: dict | None = Field(default=None, alias="payeeSnapshot")
    sort: int = 0
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = None


class CourseProductFeeComponentsReplaceRequest(BaseModel):
    fee_components: list[CourseProductFeeComponentRequest] = Field(default_factory=list, alias="feeComponents")


class CourseProductCreateRequest(CourseProductBaseRequest):
    sku_items: list[ProductSkuItemRequest] = Field(default_factory=list, alias="skuItems")
    fee_components: list[CourseProductFeeComponentRequest] = Field(default_factory=list, alias="feeComponents")


class CourseProductUpdateRequest(CourseProductBaseRequest):
    pass


class CourseProductSkuReplaceRequest(BaseModel):
    sku_items: list[ProductSkuItemRequest] = Field(default_factory=list, alias="skuItems")


class CourseProductSkuScopeRequest(BaseModel):
    """Configure the dynamic question-bank scope of one product SKU."""

    product_sku_id: int = Field(alias="productSkuId")
    question_bank_id: int = Field(alias="questionBankId")
    subject_scope_type: str = Field(default="ALL", alias="subjectScopeType", max_length=16)
    subject_ids: list[int] = Field(default_factory=list, alias="subjectIds")
    chapter_scope_type: str = Field(default="ALL", alias="chapterScopeType", max_length=16)
    chapter_ids: list[int] = Field(default_factory=list, alias="chapterIds")
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = None


class CourseProductSkuScopesReplaceRequest(BaseModel):
    """Replace product question-bank scopes."""

    scopes: list[CourseProductSkuScopeRequest] = Field(default_factory=list)


class CourseProductSortUpdateRequest(BaseModel):
    sort_order: int = Field(alias="sortOrder", ge=0, le=999999)
