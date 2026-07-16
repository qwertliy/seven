from typing import Any

from pydantic import BaseModel, Field


class BusinessEnrollmentStatisticSyncRequest(BaseModel):
    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)
    selected_names: list[str] = Field(default_factory=list, alias="selectedNames")


class BusinessEnrollmentReportExportRequest(BaseModel):
    """Validate business enrollment export query parameters."""

    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)
    department: str | None = None
    group_name: str | None = Field(default=None, alias="groupName")
    keyword: str | None = None
    selected_names: list[str] = Field(default_factory=list, alias="selectedNames")


class BusinessReportWorkTypeSettingsUpdateRequest(BaseModel):
    selected_names: list[str] = Field(default_factory=list, alias="selectedNames")


class RecruitmentTargetItemPayload(BaseModel):
    user_id: int = Field(alias="userId")
    target_amount: float = Field(default=0, alias="targetAmount", ge=0)
    remark: str | None = None


class RecruitmentTargetSaveRequest(BaseModel):
    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)
    items: list[RecruitmentTargetItemPayload] = Field(default_factory=list)


class EnterpriseCreateRequest(BaseModel):
    enterprise_name: str = Field(alias="enterpriseName", min_length=1, max_length=128)
    unified_social_credit_code: str | None = Field(
        default=None,
        alias="unifiedSocialCreditCode",
        max_length=50,
    )
    industry: str | None = Field(default=None, max_length=100)
    company_size: str | None = Field(default=None, alias="companySize", max_length=50)
    city: list[str] | None = None
    address: str | None = Field(default=None, max_length=500)
    customer_level: str | None = Field(default=None, alias="customerLevel", max_length=20)
    contact_name: str | None = Field(default=None, alias="contactName", max_length=64)
    contact_phone: str | None = Field(default=None, alias="contactPhone", max_length=32)
    owner_id: int | None = Field(default=None, alias="ownerId")
    status: str = "ACTIVE"
    remark: str | None = None


class EnterpriseUpdateRequest(EnterpriseCreateRequest):
    pass


class EnterpriseContactCreateRequest(BaseModel):
    enterprise_id: int = Field(alias="enterpriseId")
    name: str = Field(min_length=1, max_length=100)
    position: str | None = Field(default=None, max_length=100)
    department: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=100)
    wechat: str | None = Field(default=None, max_length=100)
    communication_preference: str | None = Field(default=None, alias="communicationPreference", max_length=50)
    is_primary: bool = Field(default=False, alias="isPrimary")
    contact_frequency: int = Field(default=0, alias="contactFrequency", ge=0)
    remark: str | None = None


class EnterpriseContactUpdateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    position: str | None = Field(default=None, max_length=100)
    department: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=100)
    wechat: str | None = Field(default=None, max_length=100)
    communication_preference: str | None = Field(default=None, alias="communicationPreference", max_length=50)
    is_primary: bool = Field(default=False, alias="isPrimary")
    contact_frequency: int = Field(default=0, alias="contactFrequency", ge=0)
    remark: str | None = None


class OpportunityCreateRequest(BaseModel):
    opportunity_name: str = Field(alias="opportunityName", min_length=1, max_length=200)
    enterprise_id: int = Field(alias="enterpriseId")
    owner_id: int = Field(alias="ownerId")
    source: str | None = Field(default=None, max_length=100)
    opportunity_type: str | None = Field(default=None, alias="opportunityType", max_length=50)
    certificate_type: str | None = Field(default=None, alias="certificateType", max_length=100)
    estimated_amount: float | None = Field(default=None, alias="estimatedAmount", ge=0)
    quote_amount: float | None = Field(default=None, alias="quoteAmount", ge=0)
    estimated_people: int | None = Field(default=None, alias="estimatedPeople", ge=0)
    probability: int | None = Field(default=None, ge=0, le=100)
    expected_close_date: str | None = Field(default=None, alias="expectedCloseDate", max_length=32)
    need_bidding: bool = Field(default=False, alias="needBidding")
    bidding_status: str | None = Field(default=None, alias="biddingStatus", max_length=50)
    remark: str | None = None


class OpportunityUpdateRequest(OpportunityCreateRequest):
    pass


class OpportunityStageChangeRequest(BaseModel):
    to_stage: str = Field(alias="toStage", min_length=1, max_length=50)
    change_reason: str | None = Field(default=None, alias="changeReason")
    lost_reason: str | None = Field(default=None, alias="lostReason")
    competitor_name: str | None = Field(default=None, alias="competitorName", max_length=200)
    reactivatable: bool = Field(default=False)


class FollowRecordCreateRequest(BaseModel):
    follow_way: str | None = Field(default=None, alias="followWay", max_length=50)
    content: str = Field(min_length=1)
    next_action: str | None = Field(default=None, alias="nextAction")
    next_follow_time: str | None = Field(default=None, alias="nextFollowTime", max_length=64)
    attachments: list[dict] = Field(default_factory=list)


class CLeadCreateRequest(BaseModel):
    lead_name: str = Field(alias="leadName", min_length=1, max_length=128)
    phone: str | None = Field(default=None, max_length=32)
    sex: str | None = Field(default=None, max_length=16)
    age: int | None = Field(default=None, ge=0)
    education: str | None = Field(default=None, max_length=64)
    wechat: str | None = Field(default=None, max_length=100)
    customer_type: str | None = Field(default=None, alias="customerType", max_length=64)
    city: list[str] | None = None
    address: str | None = Field(default=None, max_length=500)
    source_code: str | None = Field(default=None, alias="sourceCode", max_length=64)
    channel: str | None = Field(default=None, max_length=64)
    channel_detail: str | None = Field(default=None, alias="channelDetail", max_length=128)
    stage: str | None = Field(default=None, max_length=64)
    owner_id: int | None = Field(default=None, alias="ownerId")
    clue_level: str | None = Field(default=None, alias="clueLevel", max_length=64)
    media_source: str | None = Field(default=None, alias="mediaSource", max_length=128)
    certificate_id: int | None = Field(default=None, alias="certificateId")
    certificate_ids: list[int] = Field(default_factory=list, alias="certificateIds", max_length=20)
    profession: str | None = Field(default=None, max_length=255)
    tags: list[dict] = Field(default_factory=list, max_length=50)
    remark: str | None = None


class CLeadUpdateRequest(CLeadCreateRequest):
    pass


class CLeadStageUpdateRequest(BaseModel):
    stage: str = Field(min_length=1, max_length=64)


class CLeadReminderUpdateRequest(BaseModel):
    next_follow_time: str = Field(alias="nextFollowTime", min_length=1, max_length=64)
    reminder_content: str = Field(alias="reminderContent", min_length=1, max_length=1000)


class CLeadAssignRequest(BaseModel):
    owner_id: int = Field(alias="ownerId")
    reason: str | None = None


class CLeadBatchAssignRequest(CLeadAssignRequest):
    lead_ids: list[int] = Field(alias="leadIds", min_length=1, max_length=100)


class CLeadBatchReleaseRequest(BaseModel):
    lead_ids: list[int] = Field(alias="leadIds", min_length=1, max_length=100)
    reason: str = Field(min_length=1, max_length=500)
    pool_method: str | None = Field(default=None, alias="poolMethod", max_length=64)


class CLeadBatchClaimRequest(BaseModel):
    lead_ids: list[int] = Field(alias="leadIds", min_length=1, max_length=100)


class CCrmAiPhoneSyncRequest(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=50)


class CLeadReleaseRequest(BaseModel):
    reason: str = Field(min_length=1)
    pool_method: str | None = Field(default=None, alias="poolMethod", max_length=64)


class CCustomerCreateRequest(BaseModel):
    customer_name: str = Field(alias="customerName", min_length=1, max_length=128)
    phone: str | None = Field(default=None, max_length=32)
    id_card_no: str | None = Field(default=None, alias="idCardNo", max_length=32)
    customer_type: str | None = Field(default=None, alias="customerType", max_length=64)
    owner_id: int | None = Field(default=None, alias="ownerId")
    sex: str | None = Field(default=None, max_length=16)
    age: int | None = Field(default=None, ge=0)
    wechat: str | None = Field(default=None, max_length=100)
    city: list[str] | None = None
    address: str | None = Field(default=None, max_length=500)
    email: str | None = Field(default=None, max_length=128)
    company_name: str | None = Field(default=None, alias="companyName", max_length=200)
    education: str | None = Field(default=None, max_length=64)
    lifecycle_stage: str | None = Field(default=None, alias="lifecycleStage", max_length=64)
    source_code: str | None = Field(default=None, alias="sourceCode", max_length=64)
    status: str = Field(default="ACTIVE", max_length=32)
    tags: list[dict] = Field(default_factory=list, max_length=50)
    remark: str | None = None


class CCustomerUpdateRequest(CCustomerCreateRequest):
    pass


class CConfirmDealRequest(BaseModel):
    source_type: str = Field(alias="sourceType", min_length=1, max_length=32)
    source_id: int | None = Field(default=None, alias="sourceId")
    student_deal_mode: str = Field(default="NEW", alias="studentDealMode", max_length=32)
    student_id: int | None = Field(default=None, alias="studentId")
    customer_name: str | None = Field(default=None, alias="customerName", max_length=128)
    phone: str | None = Field(default=None, max_length=32)
    id_card_no: str | None = Field(default=None, alias="idCardNo", max_length=32)
    sex: str | None = Field(default=None, max_length=16)
    student_region_type: str | None = Field(default=None, alias="studentRegionType", max_length=32)
    is_employed: bool | None = Field(default=None, alias="isEmployed")
    wechat: str | None = Field(default=None, max_length=100)
    education: str | None = Field(default=None, max_length=64)
    city: list[str] | None = None
    address: str | None = Field(default=None, max_length=500)
    site_id: int | None = Field(default=None, alias="siteId")
    product_id: int = Field(alias="productId")
    channel_id: int | None = Field(default=None, alias="channelId")
    supplier_product_price_id: int | None = Field(default=None, alias="supplierProductPriceId")
    deal_pay_method: str | None = Field(default=None, alias="dealPayMethod", max_length=32)
    deposit_enabled: bool = Field(default=False, alias="depositEnabled")
    deposit_amount: float | None = Field(default=None, alias="depositAmount", ge=0)
    business_subject_id: int | None = Field(default=None, alias="businessSubjectId")
    receipt_account_id: int | None = Field(default=None, alias="receiptAccountId")
    fund_ledger_id: int | None = Field(default=None, alias="fundLedgerId")
    fund_ledger_allocated_amount: float | None = Field(default=None, alias="fundLedgerAllocatedAmount", gt=0)
    service_first: bool = Field(default=False, alias="serviceFirst")
    service_first_reason: str | None = Field(default=None, alias="serviceFirstReason", max_length=1000)
    service_first_attachment_files: list[dict] = Field(default_factory=list, alias="serviceFirstAttachmentFiles", max_length=10)
    skip_fund_ledger_link: bool = Field(default=False, alias="skipFundLedgerLink")
    selected_fee_component_ids: list[int] | None = Field(default=None, alias="selectedFeeComponentIds", max_length=100)
    training_fee_amount: float | None = Field(default=None, alias="trainingFeeAmount", ge=0)
    contract_template_id: int | None = Field(default=None, alias="contractTemplateId")
    amount: float = Field(ge=0)
    special_terms: str | None = Field(default=None, alias="specialTerms")
    remark: str | None = None


class CDealImportRowPayload(BaseModel):
    """One frontend-parsed C-end deal import row."""

    row_no: int = Field(alias="rowNo", ge=1)
    customer_name: str | None = Field(default=None, alias="customerName", max_length=128)
    phone: str | None = Field(default=None, max_length=32)
    id_card_no: str | None = Field(default=None, alias="idCardNo", max_length=32)
    sex_label: str | None = Field(default=None, alias="sexLabel", max_length=16)
    education: str | None = Field(default=None, max_length=64)
    student_region_type_label: str | None = Field(default=None, alias="studentRegionTypeLabel", max_length=32)
    is_employed: bool | None = Field(default=None, alias="isEmployed")
    site_name: str | None = Field(default=None, alias="siteName", max_length=128)
    channel_name: str | None = Field(default=None, alias="channelName", max_length=128)
    training_fee_amount: float | None = Field(default=None, alias="trainingFeeAmount", ge=0)
    appraisal_fee_amount: float | None = Field(default=None, alias="appraisalFeeAmount", ge=0)
    product_name: str | None = Field(default=None, alias="productName", max_length=200)
    deal_pay_method_label: str | None = Field(default=None, alias="dealPayMethodLabel", max_length=32)
    business_subject_name: str | None = Field(default=None, alias="businessSubjectName", max_length=128)
    service_first: bool = Field(default=False, alias="serviceFirst")
    fund_ledger_no: str | None = Field(default=None, alias="fundLedgerNo", max_length=64)
    remark: str | None = None


class CDealImportRequest(BaseModel):
    """Validate a C-end deal import request."""

    rows: list[CDealImportRowPayload] = Field(min_length=1, max_length=1000)


class SystemReceiptAccountCreateRequest(BaseModel):
    business_subject_id: int = Field(alias="businessSubjectId")
    account_name: str = Field(alias="accountName", min_length=1, max_length=128)
    bank_name: str | None = Field(default=None, alias="bankName", max_length=128)
    account_no: str = Field(alias="accountNo", min_length=4, max_length=128)
    account_type: str = Field(default="BANK", alias="accountType", max_length=32)
    is_default: bool = Field(default=False, alias="isDefault")
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = Field(default=None, max_length=1000)


class SystemReceiptAccountUpdateRequest(BaseModel):
    business_subject_id: int = Field(alias="businessSubjectId")
    account_name: str = Field(alias="accountName", min_length=1, max_length=128)
    bank_name: str | None = Field(default=None, alias="bankName", max_length=128)
    account_no: str | None = Field(default=None, alias="accountNo", min_length=4, max_length=128)
    account_type: str = Field(default="BANK", alias="accountType", max_length=32)
    is_default: bool = Field(default=False, alias="isDefault")
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = Field(default=None, max_length=1000)


class SystemReceiptAccountStatusRequest(BaseModel):
    status: str = Field(min_length=1, max_length=32)


class SystemTagGroupCreateRequest(BaseModel):
    group_name: str = Field(alias="groupName", min_length=1, max_length=128)
    module: str | list[str] = Field(default="CUSTOMER")
    sort: int = 0
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = Field(default=None, max_length=1000)


class SystemTagGroupUpdateRequest(SystemTagGroupCreateRequest):
    pass


class SystemTagGroupStatusRequest(BaseModel):
    status: str = Field(min_length=1, max_length=32)


class SystemTagCreateRequest(BaseModel):
    tag_name: str = Field(alias="tagName", min_length=1, max_length=128)
    color: str = Field(default="#3D96FF", min_length=4, max_length=32)
    sort: int = 0
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = Field(default=None, max_length=1000)


class SystemTagUpdateRequest(SystemTagCreateRequest):
    pass


class CContractTemplateSaveRequest(BaseModel):
    template_name: str = Field(alias="templateName", min_length=1, max_length=128)
    template_code: str | None = Field(default=None, alias="templateCode", max_length=64)
    content: str = Field(min_length=1)
    variables_schema: list[dict] | None = Field(default=None, alias="variablesSchema")
    is_default: bool = Field(default=False, alias="isDefault")
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = None


class CContractTemplateVariableRequest(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=64)
    required: bool = False


class CContractPublicSignRequest(BaseModel):
    token: str = Field(min_length=16)
    signer_name: str = Field(alias="signerName", min_length=1, max_length=128)
    signature_type: str = Field(default="HANDWRITING", alias="signatureType", max_length=32)
    signature_text: str | None = Field(default=None, alias="signatureText", max_length=128)
    signature_image_url: str | None = Field(default=None, alias="signatureImageUrl", max_length=2000)
    read_confirmed: bool = Field(alias="readConfirmed")


class CPaymentRecordCreateRequest(BaseModel):
    order_id: int = Field(alias="orderId")
    amount: float = Field(gt=0)
    pay_method: str | None = Field(default=None, alias="payMethod", max_length=32)
    transaction_no: str | None = Field(default=None, alias="transactionNo", max_length=128)
    paid_at: str | None = Field(default=None, alias="paidAt", max_length=64)
    remark: str | None = None


class COrderSkuPurchaseCreateRequest(BaseModel):
    source_type: str = Field(default="manual", alias="sourceType", max_length=32)
    source_id: int | None = Field(default=None, alias="sourceId")
    source_order_id: int | None = Field(default=None, alias="sourceOrderId")
    student_id: int | None = Field(default=None, alias="studentId")
    customer_id: int | None = Field(default=None, alias="customerId")
    customer_name: str | None = Field(default=None, alias="customerName", max_length=128)
    phone: str | None = Field(default=None, max_length=32)
    id_card_no: str | None = Field(default=None, alias="idCardNo", max_length=32)
    sex: str | None = Field(default=None, max_length=16)
    wechat: str | None = Field(default=None, max_length=100)
    education: str | None = Field(default=None, max_length=64)
    city: list[str] | None = None
    address: str | None = Field(default=None, max_length=500)
    site_id: int | None = Field(default=None, alias="siteId")
    certificate_id: int | None = Field(default=None, alias="certificateId")
    sku_id: int = Field(alias="skuId")
    quantity: int = Field(default=1, ge=1, le=99)
    amount: float | None = Field(default=None, ge=0)
    deal_pay_method: str | None = Field(default=None, alias="dealPayMethod", max_length=32)
    business_subject_id: int | None = Field(default=None, alias="businessSubjectId")
    receipt_account_id: int | None = Field(default=None, alias="receiptAccountId")
    remark: str | None = Field(default=None, max_length=1000)


class COrderCancelRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


class COrderRefundApplicationCreateRequest(BaseModel):
    refund_method: str = Field(alias="refundMethod", min_length=1, max_length=32)
    refund_amount: float | None = Field(default=None, alias="refundAmount", gt=0)
    refund_sku_item_ids: list[int] = Field(default_factory=list, alias="refundSkuItemIds")
    refund_reason: str = Field(alias="refundReason", min_length=1, max_length=500)
    original_invoice_no: str | None = Field(default=None, alias="originalInvoiceNo", max_length=128)
    attachment_files: list[dict] = Field(default_factory=list, alias="attachmentFiles")
    convert_to_refund_student: bool = Field(default=True, alias="convertToRefundStudent")
    unable_recover_rebate: bool = Field(default=False, alias="unableRecoverRebate")
    unable_recover_rebate_files: list[dict] = Field(default_factory=list, alias="unableRecoverRebateFiles")
    remark: str | None = None


class COrderRefundApplicationBatchCreateItem(BaseModel):
    order_id: int = Field(alias="orderId")
    original_invoice_no: str | None = Field(default=None, alias="originalInvoiceNo", max_length=128)


class COrderRefundApplicationBatchCreateRequest(BaseModel):
    items: list[COrderRefundApplicationBatchCreateItem] = Field(min_length=1)
    refund_reason: str = Field(alias="refundReason", min_length=1, max_length=500)
    attachment_files: list[dict] = Field(default_factory=list, alias="attachmentFiles")
    convert_to_refund_student: bool = Field(default=True, alias="convertToRefundStudent")
    remark: str | None = None


class COrderProductChangePreviewRequest(BaseModel):
    target_product_id: int = Field(alias="targetProductId")


class COrderProductChangeApplicationCreateRequest(BaseModel):
    target_product_id: int = Field(alias="targetProductId")
    internal_referrer_id: int | None = Field(default=None, alias="internalReferrerId")
    deal_price: float | None = Field(default=None, alias="dealPrice", ge=0)
    discount_amount: float | None = Field(default=0, alias="discountAmount", ge=0)
    discount_reason: str | None = Field(default=None, alias="discountReason", max_length=500)
    change_reason: str = Field(alias="changeReason", min_length=1, max_length=500)
    deal_pay_method: str | None = Field(default=None, alias="dealPayMethod", max_length=32)
    business_subject_id: int | None = Field(default=None, alias="businessSubjectId")
    receipt_account_id: int | None = Field(default=None, alias="receiptAccountId")
    fund_ledger_id: int | None = Field(default=None, alias="fundLedgerId")
    source_keyword: str | None = Field(default=None, alias="sourceKeyword", max_length=64)
    remark: str | None = Field(default=None, max_length=1000)


class COrderProductChangeCandidateItem(BaseModel):
    id: int
    order_no: str = Field(alias="orderNo")
    customer_name: str = Field(alias="customerName")
    phone: str | None = None
    id_card_no: str | None = Field(default=None, alias="idCardNo")
    product_name: str = Field(alias="productName")
    amount: float
    paid_amount: float = Field(alias="paidAmount")
    owner_id: int | None = Field(default=None, alias="ownerId")
    owner_name: str | None = Field(default=None, alias="ownerName")
    payment_status: str = Field(alias="paymentStatus")
    status: str
    order_effect_status: str = Field(alias="orderEffectStatus")
    order_effect_reason: str | None = Field(default=None, alias="orderEffectReason")
    deal_pay_method: str | None = Field(default=None, alias="dealPayMethod")
    payment_business_subject_id: int | None = Field(default=None, alias="paymentBusinessSubjectId")
    payment_business_subject_name: str | None = Field(default=None, alias="paymentBusinessSubjectName")
    receipt_account_id: int | None = Field(default=None, alias="receiptAccountId")
    receipt_account_snapshot: dict | None = Field(default=None, alias="receiptAccountSnapshot")
    replaceable: bool = True
    block_reason: str | None = Field(default=None, alias="blockReason")


class COrderProductChangeCandidateResponse(BaseModel):
    keyword: str | None = None
    items: list[COrderProductChangeCandidateItem]


class COrderProductChangeFundLedgerConfirmRequest(BaseModel):
    fund_ledger_id: int = Field(alias="fundLedgerId")
    remark: str | None = Field(default=None, max_length=1000)


class COrderStudentReplacementApplicationCreateRequest(BaseModel):
    source_order_id: int = Field(alias="sourceOrderId")
    target_student_name: str = Field(alias="targetStudentName", min_length=1, max_length=64)
    target_phone: str = Field(alias="targetPhone", min_length=1, max_length=32)
    target_id_card_no: str = Field(alias="targetIdCardNo", min_length=1, max_length=32)
    target_gender: str = Field(default="0", alias="targetGender", max_length=16)
    target_age: int | None = Field(default=None, alias="targetAge", ge=0, le=120)
    target_wechat: str | None = Field(default=None, alias="targetWechat", max_length=128)
    target_education_level: str | None = Field(default=None, alias="targetEducationLevel", max_length=64)
    target_region: str | None = Field(default=None, alias="targetRegion", max_length=255)
    target_is_employed: bool | None = Field(default=None, alias="targetIsEmployed")
    target_company_name: str | None = Field(default=None, alias="targetCompanyName", max_length=128)
    target_company_post: str | None = Field(default=None, alias="targetCompanyPost", max_length=128)
    target_contact_address: str | None = Field(default=None, alias="targetContactAddress", max_length=255)
    replacement_reason: str = Field(alias="replacementReason", min_length=1, max_length=1000)
    remark: str | None = Field(default=None, max_length=1000)


class FinanceRefundProcessRequest(BaseModel):
    remark: str | None = Field(default=None, max_length=1000)


class CrmLeadRuleUpdateRequest(BaseModel):
    auto_assign_enabled: bool = Field(alias="autoAssignEnabled")
    auto_assign_strategy: str = Field(alias="autoAssignStrategy", max_length=32)
    recycle_enabled: bool = Field(alias="recycleEnabled")
    no_follow_recycle_days: int = Field(alias="noFollowRecycleDays", ge=0)
    no_follow_recycle_reason: str | None = Field(default=None, alias="noFollowRecycleReason", max_length=128)
    max_claim_per_day: int = Field(alias="maxClaimPerDay", ge=0)
    max_owned_leads: int = Field(alias="maxOwnedLeads", ge=0)
    claim_cooldown_minutes: int = Field(alias="claimCooldownMinutes", ge=0)
    notify_enabled: bool = Field(alias="notifyEnabled")
    notify_before_minutes: int = Field(alias="notifyBeforeMinutes", ge=0)
    settings: dict | None = None
    remark: str | None = None


class FieldDefinitionCreateRequest(BaseModel):
    field_code: str = Field(alias="fieldCode", min_length=1, max_length=64)
    field_name: str = Field(alias="fieldName", min_length=1, max_length=128)
    biz_type: str = Field(default="crm_c", alias="bizType", max_length=64)
    source_type: str = Field(default="manual", alias="sourceType", max_length=32)
    is_system: bool = Field(default=False, alias="isSystem")
    sort: int = 0
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = None


class FieldDefinitionUpdateRequest(BaseModel):
    field_name: str = Field(alias="fieldName", min_length=1, max_length=128)
    biz_type: str = Field(default="crm_c", alias="bizType", max_length=64)
    source_type: str = Field(default="manual", alias="sourceType", max_length=32)
    is_system: bool = Field(default=False, alias="isSystem")
    sort: int = 0
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = None


class FieldOptionCreateRequest(BaseModel):
    option_value: str = Field(alias="optionValue", min_length=1, max_length=128)
    option_label: str = Field(alias="optionLabel", min_length=1, max_length=128)
    color: str | None = Field(default=None, max_length=32)
    extra: dict | None = None
    sort: int = 0
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = None


class FieldOptionUpdateRequest(FieldOptionCreateRequest):
    pass


class FieldOptionSortRequest(BaseModel):
    option_ids: list[int] = Field(alias="optionIds", min_length=1)


class OpportunityContactCreateRequest(BaseModel):
    contact_id: int = Field(alias="contactId")
    role_type: str | None = Field(default=None, alias="roleType", max_length=50)
    influence_level: str | None = Field(default=None, alias="influenceLevel", max_length=20)
    attitude: str | None = Field(default=None, max_length=20)
    relationship_level: str | None = Field(default=None, alias="relationshipLevel", max_length=20)
    is_key_person: bool = Field(default=False, alias="isKeyPerson")
    is_inside_source: bool = Field(default=False, alias="isInsideSource")


class OpportunityContactUpdateRequest(BaseModel):
    role_type: str | None = Field(default=None, alias="roleType", max_length=50)
    influence_level: str | None = Field(default=None, alias="influenceLevel", max_length=20)
    attitude: str | None = Field(default=None, max_length=20)
    relationship_level: str | None = Field(default=None, alias="relationshipLevel", max_length=20)
    is_key_person: bool = Field(default=False, alias="isKeyPerson")
    is_inside_source: bool = Field(default=False, alias="isInsideSource")


class OpportunityIntelligenceRecordCreateRequest(BaseModel):
    opportunity_contact_id: int = Field(alias="opportunityContactId")
    intelligence_time: str | None = Field(default=None, alias="intelligenceTime", max_length=64)
    intelligence_note: str = Field(alias="intelligenceNote", min_length=1)


class OpportunityIntelligenceRecordUpdateRequest(BaseModel):
    intelligence_time: str | None = Field(default=None, alias="intelligenceTime", max_length=64)
    intelligence_note: str = Field(alias="intelligenceNote", min_length=1)


class OpportunityBiddingCreateRequest(BaseModel):
    bidding_name: str = Field(alias="biddingName", min_length=1, max_length=200)
    tender_no: str | None = Field(default=None, alias="tenderNo", max_length=100)
    tender_company: str | None = Field(default=None, alias="tenderCompany", max_length=200)
    bidding_type: str | None = Field(default=None, alias="biddingType", max_length=50)
    budget_amount: float | None = Field(default=None, alias="budgetAmount", ge=0)
    bid_deadline: str | None = Field(default=None, alias="bidDeadline", max_length=32)
    bid_amount: float | None = Field(default=None, alias="bidAmount", ge=0)
    status: str = "PENDING"
    result: str | None = Field(default=None, max_length=50)
    tender_requirements: str | None = Field(default=None, alias="tenderRequirements")
    bidding_documents: list[dict] = Field(default_factory=list, alias="biddingDocuments")
    competitors: list[dict] = Field(default_factory=list)
    lost_review: dict | None = Field(default=None, alias="lostReview")
    is_periodic: bool = Field(default=False, alias="isPeriodic")
    next_expected_bidding_date: str | None = Field(
        default=None,
        alias="nextExpectedBiddingDate",
        max_length=32,
    )
    remark: str | None = None


class OpportunityBiddingUpdateRequest(OpportunityBiddingCreateRequest):
    pass


class ProjectCreateRequest(BaseModel):
    project_name: str = Field(alias="projectName", min_length=1, max_length=200)
    project_code: str | None = Field(default=None, alias="projectCode", max_length=50)
    enterprise_id: int = Field(alias="enterpriseId")
    owner_id: int = Field(alias="ownerId")
    project_type: str = Field(alias="projectType", min_length=1, max_length=50)
    estimated_amount: float | None = Field(default=None, alias="estimatedAmount", ge=0)
    actual_amount: float | None = Field(default=None, alias="actualAmount", ge=0)
    service_types: list[str] = Field(default_factory=list, alias="serviceTypes")
    estimated_people: int | None = Field(default=None, alias="estimatedPeople", ge=0)
    actual_people: int | None = Field(default=None, alias="actualPeople", ge=0)
    estimated_period: str | None = Field(default=None, alias="estimatedPeriod", max_length=100)
    start_date: str | None = Field(default=None, alias="startDate", max_length=32)
    planned_end_date: str | None = Field(default=None, alias="plannedEndDate", max_length=32)
    actual_end_date: str | None = Field(default=None, alias="actualEndDate", max_length=32)
    progress_percentage: float = Field(default=0, alias="progressPercentage", ge=0, le=100)
    budget: float | None = Field(default=None, ge=0)
    actual_cost: float | None = Field(default=None, alias="actualCost", ge=0)
    profit: float | None = Field(default=None)
    profit_rate: float | None = Field(default=None, alias="profitRate")
    team_members: list[int] = Field(default_factory=list, alias="teamMembers")
    milestones: list[dict] = Field(default_factory=list)
    deliverables: list[dict] = Field(default_factory=list)
    closure_summary: str | None = Field(default=None, alias="closureSummary")
    description: str | None = None
    opportunity_ids: list[int] = Field(default_factory=list, alias="opportunityIds")
    remark: str | None = None


class ProjectUpdateRequest(ProjectCreateRequest):
    pass


class ProjectStageChangeRequest(BaseModel):
    to_stage: str = Field(alias="toStage", min_length=1, max_length=50)
    change_reason: str | None = Field(default=None, alias="changeReason")


class ContractProductRequest(BaseModel):
    product_id: int = Field(alias="productId")
    contract_price: float = Field(alias="contractPrice", ge=0)
    channel_base_price: float | None = Field(default=None, alias="channelBasePrice", ge=0)
    remark: str | None = None


class ContractEntityPayload(BaseModel):
    entity_type: str | None = Field(default=None, alias="entityType", min_length=1, max_length=32)
    entity_name: str | None = Field(default=None, alias="entityName", max_length=200)
    person_name: str | None = Field(default=None, alias="personName", max_length=64)
    person_phone: str | None = Field(default=None, alias="personPhone", max_length=32)
    person_id_type: str | None = Field(default=None, alias="personIdType", max_length=32)
    person_id_no: str | None = Field(default=None, alias="personIdNo", max_length=64)
    organization_name: str | None = Field(default=None, alias="organizationName", max_length=200)
    organization_credit_code: str | None = Field(default=None, alias="organizationCreditCode", max_length=64)
    contact_name: str | None = Field(default=None, alias="contactName", max_length=64)
    contact_phone: str | None = Field(default=None, alias="contactPhone", max_length=32)
    remark: str | None = None


class ContractCreateRequest(BaseModel):
    contract_no: str | None = Field(default=None, alias="contractNo", max_length=128)
    contract_name: str = Field(alias="contractName", min_length=1, max_length=200)
    contract_type: str = Field(alias="contractType", min_length=1, max_length=50)
    subject_type: str = Field(default="ENTERPRISE", alias="subjectType", max_length=32)
    entity_id: int | None = Field(default=None, alias="entityId")
    entity_payload: ContractEntityPayload | None = Field(default=None, alias="entityPayload")
    enterprise_id: int | None = Field(default=None, alias="enterpriseId")
    opportunity_id: int | None = Field(default=None, alias="opportunityId")
    project_id: int | None = Field(default=None, alias="projectId")
    amount: float | None = Field(default=None, ge=0)
    paid_amount: float | None = Field(default=None, alias="paidAmount", ge=0)
    currency: str = Field(default="CNY", max_length=10)
    sign_method: str | None = Field(default=None, alias="signMethod", max_length=32)
    status: str = Field(default="DRAFT", max_length=32)
    sign_date: str | None = Field(default=None, alias="signDate", max_length=32)
    start_date: str | None = Field(default=None, alias="startDate", max_length=32)
    end_date: str | None = Field(default=None, alias="endDate", max_length=32)
    validity_years: int | None = Field(default=None, alias="validityYears", ge=1, le=99)
    auto_renew: bool = Field(default=False, alias="autoRenew")
    owner_id: int | None = Field(default=None, alias="ownerId")
    attachments: list[dict] = Field(default_factory=list)
    products: list[ContractProductRequest] = Field(default_factory=list)
    remark: str | None = None


class ContractUpdateRequest(ContractCreateRequest):
    pass


class BiddingLibraryCreateRequest(BaseModel):
    enterprise_id: int = Field(alias="enterpriseId")
    project_type: str = Field(alias="projectType", min_length=1, max_length=50)
    bidding_cycle: str | None = Field(default=None, alias="biddingCycle", max_length=50)
    historical_bidding_months: list[int] = Field(
        default_factory=list,
        alias="historicalBiddingMonths",
    )
    last_bidding_date: str | None = Field(default=None, alias="lastBiddingDate", max_length=32)
    last_winner: str | None = Field(default=None, alias="lastWinner", max_length=200)
    estimated_amount_range: str | None = Field(
        default=None,
        alias="estimatedAmountRange",
        max_length=100,
    )
    reminder_days_advance: int = Field(default=30, alias="reminderDaysAdvance", ge=0)
    reminder_recipients: list[int] = Field(default_factory=list, alias="reminderRecipients")
    related_bids: list[int] = Field(default_factory=list, alias="relatedBids")
    remark: str | None = None


class BiddingLibraryUpdateRequest(BiddingLibraryCreateRequest):
    pass


class BiddingLibraryFromBiddingRequest(BaseModel):
    bidding_cycle: str | None = Field(default=None, alias="biddingCycle", max_length=50)
    historical_bidding_months: list[int] = Field(
        default_factory=list,
        alias="historicalBiddingMonths",
    )
    last_winner: str | None = Field(default=None, alias="lastWinner", max_length=200)
    estimated_amount_range: str | None = Field(
        default=None,
        alias="estimatedAmountRange",
        max_length=100,
    )
    reminder_days_advance: int = Field(default=30, alias="reminderDaysAdvance", ge=0)
    reminder_recipients: list[int] = Field(default_factory=list, alias="reminderRecipients")
    remark: str | None = None
