from datetime import datetime

from pydantic import BaseModel, Field


class ResetPasswordRequest(BaseModel):
    new_password: str = Field(alias="newPassword", min_length=6, max_length=128)


class OperationNotificationSaveRequest(BaseModel):
    """Validate one operation notification draft or immediate-send request."""

    title: str = Field(min_length=1, max_length=255)
    message_type: str = Field(alias="messageType", min_length=1, max_length=32)
    content: str = Field(min_length=1, max_length=5000)
    target_type: str = Field(alias="targetType", min_length=1, max_length=32)
    target_user_ids: list[int] = Field(default_factory=list, alias="targetUserIds", max_length=10000)
    link_url: str | None = Field(default=None, alias="linkUrl", max_length=500)


class OperationCouponSaveRequest(BaseModel):
    """Validate one operation coupon create or update request."""

    coupon_name: str = Field(alias="couponName", min_length=1, max_length=128)
    coupon_type: str = Field(alias="couponType", min_length=1, max_length=32)
    discount_type: str = Field(alias="discountType", min_length=1, max_length=32)
    amount_value: float = Field(alias="amountValue", gt=0)
    threshold_type: str = Field(alias="thresholdType", min_length=1, max_length=32)
    threshold_amount: float | None = Field(default=None, alias="thresholdAmount", ge=0)
    issued_quantity: int = Field(alias="issuedQuantity", ge=1, le=1_000_000)
    valid_start: datetime = Field(alias="validStart")
    valid_end: datetime = Field(alias="validEnd")
    enabled: bool = True
    rule_config: dict | None = Field(default=None, alias="ruleConfig")
    description: str | None = Field(default=None, max_length=500)


class AssignRolePermissionsRequest(BaseModel):
    permission_ids: list[int] = Field(default_factory=list, alias="permissionIds")


class SetDataPermissionRequest(BaseModel):
    module: str = Field(default="*", max_length=128)
    scope_type: str = Field(alias="scopeType")
    scope_value: str | None = Field(default=None, alias="scopeValue")


class BatchSetDataPermissionsRequest(BaseModel):
    rules: list[SetDataPermissionRequest] = Field(default_factory=list)


class SetOperationPermissionScopeRequest(BaseModel):
    permission_id: int = Field(alias="permissionId")
    scope_type: str = Field(alias="scopeType")
    scope_value: str | None = Field(default=None, alias="scopeValue")
    related_user_fields: list[str] = Field(default_factory=list, alias="relatedUserFields")
    default_user_field: str | None = Field(default=None, alias="defaultUserField")


class BatchSetOperationPermissionScopesRequest(BaseModel):
    rules: list[SetOperationPermissionScopeRequest] = Field(default_factory=list)


class FinanceReceivableConfirmIncomeRequest(BaseModel):
    fund_ledger_id: int = Field(alias="fundLedgerId")
    settled_amount: float = Field(alias="settledAmount", gt=0)
    remark: str | None = Field(default=None, max_length=1000)


class FinanceReceivableBatchConfirmOrderTailRequest(BaseModel):
    order_ids: list[int] = Field(alias="orderIds", min_length=1, max_length=100)
    fund_ledger_id: int = Field(alias="fundLedgerId")
    remark: str | None = Field(default=None, max_length=1000)


class FinanceFundLedgerIncomeCreateRequest(BaseModel):
    receipt_account_id: int = Field(alias="receiptAccountId")
    channel_id: int | None = Field(default=None, alias="channelId")
    amount: float = Field(gt=0)
    occurred_at: str = Field(alias="occurredAt", min_length=1, max_length=64)
    counterparty_name: str | None = Field(default=None, alias="counterpartyName", max_length=200)
    transaction_no: str | None = Field(default=None, alias="transactionNo", max_length=128)
    source_no: str | None = Field(default=None, alias="sourceNo", max_length=64)
    remark: str | None = Field(default=None, max_length=1000)


class FinanceFundLedgerAllocationRequest(BaseModel):
    target_type: str = Field(alias="targetType", min_length=1, max_length=32)
    target_id: int = Field(alias="targetId")
    allocated_amount: float | None = Field(default=None, alias="allocatedAmount", gt=0)
    remark: str | None = Field(default=None, max_length=1000)


class FinanceInvoiceOrderRequestItem(BaseModel):
    order_id: int = Field(alias="orderId")
    fund_ledger_id: int | None = Field(default=None, alias="fundLedgerId")
    allocation_id: int | None = Field(default=None, alias="allocationId")
    requested_amount: float = Field(alias="requestedAmount", gt=0)
    invoice_title: str | None = Field(default=None, alias="invoiceTitle", max_length=200)
    title_type: str | None = Field(default=None, alias="titleType", max_length=32)
    tax_no: str | None = Field(default=None, alias="taxNo", max_length=64)
    person_id_no: str | None = Field(default=None, alias="personIdNo", max_length=64)
    invoice_type: str | None = Field(default=None, alias="invoiceType", max_length=32)
    buyer_address: str | None = Field(default=None, alias="buyerAddress", max_length=300)
    buyer_phone: str | None = Field(default=None, alias="buyerPhone", max_length=64)
    buyer_bank_name: str | None = Field(default=None, alias="buyerBankName", max_length=200)
    buyer_bank_account: str | None = Field(default=None, alias="buyerBankAccount", max_length=128)
    buyer_email: str | None = Field(default=None, alias="buyerEmail", max_length=200)
    buyer_mobile: str | None = Field(default=None, alias="buyerMobile", max_length=64)
    remark: str | None = Field(default=None, max_length=1000)


class FinanceInvoiceContractLedgerRequestItem(BaseModel):
    fund_ledger_id: int = Field(alias="fundLedgerId")
    allocation_id: int | None = Field(default=None, alias="allocationId")
    order_id: int | None = Field(default=None, alias="orderId")
    requested_amount: float = Field(alias="requestedAmount", gt=0)


class FinanceInvoiceApprovalSubmitBaseRequest(BaseModel):
    invoice_subject_name: str | None = Field(default=None, alias="invoiceSubjectName", max_length=200)
    invoice_title: str | None = Field(default=None, alias="invoiceTitle", max_length=200)
    title_type: str = Field(default="PERSONAL", alias="titleType", max_length=32)
    tax_no: str | None = Field(default=None, alias="taxNo", max_length=64)
    person_id_no: str | None = Field(default=None, alias="personIdNo", max_length=64)
    invoice_type: str | None = Field(default=None, alias="invoiceType", max_length=32)
    buyer_address: str | None = Field(default=None, alias="buyerAddress", max_length=300)
    buyer_phone: str | None = Field(default=None, alias="buyerPhone", max_length=64)
    buyer_bank_name: str | None = Field(default=None, alias="buyerBankName", max_length=200)
    buyer_bank_account: str | None = Field(default=None, alias="buyerBankAccount", max_length=128)
    buyer_email: str | None = Field(default=None, alias="buyerEmail", max_length=200)
    buyer_mobile: str | None = Field(default=None, alias="buyerMobile", max_length=64)
    advance_invoice: bool = Field(default=False, alias="advanceInvoice")
    advance_reason: str | None = Field(default=None, alias="advanceReason", max_length=1000)
    remark: str | None = Field(default=None, max_length=1000)


class FinanceInvoiceOrderApprovalSubmitRequest(FinanceInvoiceApprovalSubmitBaseRequest):
    application_mode: str = Field(alias="applicationMode", min_length=1, max_length=32)
    batch_invoice_mode: str | None = Field(default=None, alias="batchInvoiceMode", max_length=32)
    items: list[FinanceInvoiceOrderRequestItem] = Field(min_length=1)


class FinanceInvoiceContractApprovalSubmitRequest(FinanceInvoiceApprovalSubmitBaseRequest):
    items: list[FinanceInvoiceContractLedgerRequestItem] = Field(min_length=1)


class FinanceInvoiceChannelApprovalSubmitRequest(FinanceInvoiceApprovalSubmitBaseRequest):
    items: list[FinanceInvoiceContractLedgerRequestItem] = Field(min_length=1)


class FinanceInvoiceIssueRequest(BaseModel):
    invoice_no: str = Field(alias="invoiceNo", min_length=1, max_length=128)
    invoice_code: str | None = Field(default=None, alias="invoiceCode", max_length=128)
    issued_at: str = Field(alias="issuedAt", min_length=1, max_length=64)
    issued_amount: float = Field(alias="issuedAmount", gt=0)
    invoice_files: list[dict] = Field(default_factory=list, alias="invoiceFiles")
    remark: str | None = Field(default=None, max_length=1000)


class FinanceInvoiceRedFlushRequest(BaseModel):
    amount: float = Field(gt=0)
    red_flush_invoice_no: str = Field(alias="redFlushInvoiceNo", min_length=1, max_length=128)
    red_flush_files: list[dict] = Field(alias="redFlushFiles", min_length=1)
    reason: str = Field(min_length=1, max_length=1000)
    trigger_type: str = Field(default="MANUAL", alias="triggerType", max_length=32)


class FinanceInvoiceOnlineRedFlushRequest(BaseModel):
    amount: float = Field(gt=0)
    reason: str = Field(default="财务手动发起线上红冲", min_length=1, max_length=1000)


class FinanceMyInvoiceReissueRequest(FinanceInvoiceApprovalSubmitBaseRequest):
    reason: str = Field(default="用户申请发票重开", min_length=1, max_length=1000)


class FinanceInvoiceVoidRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=1000)
    files: list[dict] = Field(default_factory=list)


class SystemInvoiceSubjectItem(BaseModel):
    id: int | None = None
    subject_code: str | None = Field(default=None, alias="subjectCode", max_length=64)
    subject_name: str = Field(alias="subjectName", min_length=1, max_length=128)
    short_name: str | None = Field(default=None, alias="shortName", max_length=64)
    legal_person: str | None = Field(default=None, alias="legalPerson", max_length=64)
    business_license_no: str | None = Field(default=None, alias="businessLicenseNo", max_length=64)
    registered_address: str | None = Field(default=None, alias="registeredAddress", max_length=300)
    registered_phone: str | None = Field(default=None, alias="registeredPhone", max_length=64)
    bank_name: str | None = Field(default=None, alias="bankName", max_length=200)
    bank_account: str | None = Field(default=None, alias="bankAccount", max_length=128)
    bank_account_name: str | None = Field(default=None, alias="bankAccountName", max_length=128)
    seller_tax_no: str = Field(default="", alias="sellerTaxNo", max_length=64)
    tax_user_name: str | None = Field(default=None, alias="taxUserName", max_length=64)
    org_code: str | None = Field(default=None, alias="orgCode", max_length=64)
    business_code: str | None = Field(default=None, alias="businessCode", max_length=64)
    normal_invoice_type_code: str = Field(default="02", alias="normalInvoiceTypeCode", max_length=8)
    special_invoice_type_code: str = Field(default="01", alias="specialInvoiceTypeCode", max_length=8)
    default_tax_rate: float = Field(default=0, alias="defaultTaxRate", ge=0, le=1)
    goods_code: str = Field(default="", alias="goodsCode", max_length=64)
    invoice_terminal_code: str | None = Field(default=None, alias="invoiceTerminalCode", max_length=64)
    tax_disk_no: str | None = Field(default=None, alias="taxDiskNo", max_length=64)
    drawer: str | None = Field(default=None, max_length=128)
    checker: str | None = Field(default=None, max_length=128)
    payee: str | None = Field(default=None, max_length=128)
    seller_address: str | None = Field(default=None, alias="sellerAddress", max_length=300)
    seller_phone: str | None = Field(default=None, alias="sellerPhone", max_length=64)
    seller_bank_name: str | None = Field(default=None, alias="sellerBankName", max_length=200)
    seller_bank_account: str | None = Field(default=None, alias="sellerBankAccount", max_length=128)
    paper_invoice_flag: str = Field(default="N", alias="paperInvoiceFlag", max_length=2)
    auto_send_pdf_to_student: bool = Field(default=False, alias="autoSendPdfToStudent")
    is_default: bool = Field(default=False, alias="isDefault")
    sort_order: int = Field(default=0, alias="sortOrder", ge=0)
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = Field(default=None, max_length=1000)


class SystemInvoiceSubjectsUpdateRequest(BaseModel):
    subjects: list[SystemInvoiceSubjectItem] = Field(min_length=1, max_length=20)


class SystemBusinessSubjectSaveRequest(SystemInvoiceSubjectItem):
    pass


class SystemBusinessSubjectStatusRequest(BaseModel):
    status: str = Field(min_length=1, max_length=32)


class SystemPaymentChannelConfigSaveRequest(BaseModel):
    business_subject_id: int = Field(alias="businessSubjectId")
    receipt_account_id: int | None = Field(default=None, alias="receiptAccountId")
    config_code: str | None = Field(default=None, alias="configCode", max_length=64)
    config_name: str = Field(alias="configName", min_length=1, max_length=128)
    channel_type: str = Field(default="CHINAUMS_BILLS_QR", alias="channelType", max_length=32)
    merchant_no: str | None = Field(default=None, alias="merchantNo", max_length=128)
    terminal_no: str | None = Field(default=None, alias="terminalNo", max_length=128)
    msg_src_id: str | None = Field(default=None, alias="msgSrcId", max_length=128)
    notify_url: str | None = Field(default=None, alias="notifyUrl", max_length=500)
    return_url: str | None = Field(default=None, alias="returnUrl", max_length=500)
    settings: dict | None = None
    is_default: bool = Field(default=False, alias="isDefault")
    status: str = Field(default="ACTIVE", max_length=32)
    sort_order: int = Field(default=0, alias="sortOrder", ge=0)
    remark: str | None = Field(default=None, max_length=1000)


class SystemPaymentChannelConfigStatusRequest(BaseModel):
    status: str = Field(min_length=1, max_length=32)


class CompanyCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    short_name: str = Field(alias="shortName", min_length=1, max_length=64)
    credit_code: str | None = Field(default=None, alias="creditCode", max_length=32)
    legal_person: str | None = Field(default=None, alias="legalPerson", max_length=64)
    contact_phone: str | None = Field(default=None, alias="contactPhone", max_length=20)
    address: str | None = Field(default=None, max_length=255)
    logo_url: str | None = Field(default=None, alias="logoUrl", max_length=255)
    status: str = "ACTIVE"
    remark: str | None = None


class CompanyUpdateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    short_name: str = Field(alias="shortName", min_length=1, max_length=64)
    credit_code: str | None = Field(default=None, alias="creditCode", max_length=32)
    legal_person: str | None = Field(default=None, alias="legalPerson", max_length=64)
    contact_phone: str | None = Field(default=None, alias="contactPhone", max_length=20)
    address: str | None = Field(default=None, max_length=255)
    logo_url: str | None = Field(default=None, alias="logoUrl", max_length=255)
    status: str = "ACTIVE"
    remark: str | None = None


class DepartmentCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    company_id: int = Field(alias="companyId")
    site_id: int = Field(alias="siteId")
    parent_id: int | None = Field(default=None, alias="parentId")
    leader: str | None = None
    leader_id: int | None = Field(default=None, alias="leaderId")
    phone: str | None = None
    sort: int = 0
    status: str = "ACTIVE"
    remark: str | None = None


class DepartmentUpdateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    company_id: int = Field(alias="companyId")
    site_id: int = Field(alias="siteId")
    parent_id: int | None = Field(default=None, alias="parentId")
    leader: str | None = None
    leader_id: int | None = Field(default=None, alias="leaderId")
    phone: str | None = None
    sort: int = 0
    status: str = "ACTIVE"
    remark: str | None = None


class UserCreateRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=6, max_length=128)
    real_name: str = Field(alias="realName", min_length=1, max_length=64)
    avatar: str | None = None
    phone: str | None = None
    email: str | None = None
    wechat: str | None = Field(default=None, max_length=100)
    wechat_qr_code_url: str | None = Field(default=None, alias="wechatQrCodeUrl", max_length=255)
    department_id: int | None = Field(default=None, alias="departmentId")
    post_id: int | None = Field(default=None, alias="postId")
    status: str = "ACTIVE"
    role_ids: list[int] = Field(default_factory=list, alias="roleIds")


class UserUpdateRequest(BaseModel):
    real_name: str = Field(alias="realName", min_length=1, max_length=64)
    avatar: str | None = None
    phone: str | None = None
    email: str | None = None
    wechat: str | None = Field(default=None, max_length=100)
    wechat_qr_code_url: str | None = Field(default=None, alias="wechatQrCodeUrl", max_length=255)
    department_id: int | None = Field(default=None, alias="departmentId")
    post_id: int | None = Field(default=None, alias="postId")
    status: str = "ACTIVE"
    role_ids: list[int] = Field(default_factory=list, alias="roleIds")


class OrganizationSiteCreateRequest(BaseModel):
    company_id: int = Field(alias="companyId")
    site_code: str | None = Field(default=None, alias="siteCode", max_length=64)
    site_name: str = Field(alias="siteName", min_length=1, max_length=128)
    site_type: str = Field(default="BRANCH", alias="siteType", max_length=32)
    contact_person: str | None = Field(default=None, alias="contactPerson", max_length=64)
    contact_phone: str | None = Field(default=None, alias="contactPhone", max_length=32)
    address: str | None = Field(default=None, max_length=255)
    capacity: int | None = Field(default=None, ge=0, le=100000)
    sort: int = Field(default=0, ge=0, le=100000)
    status: str = Field(default="ACTIVE", max_length=32)
    is_default: bool = Field(default=False, alias="isDefault")
    remark: str | None = Field(default=None, max_length=1000)


class OrganizationSiteUpdateRequest(OrganizationSiteCreateRequest):
    pass


class RoleCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    data_scope: str = Field(default="ALL", alias="dataScope")
    status: str = "ACTIVE"
    is_system: bool = Field(default=False, alias="isSystem")
    permission_ids: list[int] = Field(default_factory=list, alias="permissionIds")
    remark: str | None = None


class RoleUpdateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    data_scope: str = Field(default="ALL", alias="dataScope")
    status: str = "ACTIVE"
    permission_ids: list[int] = Field(default_factory=list, alias="permissionIds")
    remark: str | None = None


class RolePullUsersRequest(BaseModel):
    user_ids: list[int] = Field(default_factory=list, alias="userIds")
    department_ids: list[int] = Field(default_factory=list, alias="departmentIds")
    include_children: bool = Field(default=True, alias="includeChildren")


class RoleOperationPermissionScopeItem(BaseModel):
    id: int
    role_id: int = Field(alias="roleId")
    permission_id: int = Field(alias="permissionId")
    scope_type: str = Field(alias="scopeType")
    scope_value: str | None = Field(default=None, alias="scopeValue")
    related_user_fields: list[str] = Field(default_factory=list, alias="relatedUserFields")
    default_user_field: str | None = Field(default=None, alias="defaultUserField")
    permission_code: str = Field(alias="permissionCode")
    permission_name: str = Field(alias="permissionName")
    permission_type: str = Field(alias="permissionType")
    permission_parent_id: int | None = Field(default=None, alias="permissionParentId")


class RoleOperationPermissionScopeResponse(BaseModel):
    items: list[RoleOperationPermissionScopeItem] = Field(default_factory=list)


class PostCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    sort: int = 0
    status: str = "ACTIVE"
    remark: str | None = None


class PostUpdateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    sort: int = 0
    status: str = "ACTIVE"
    remark: str | None = None


class PermissionCreateRequest(BaseModel):
    parent_id: int | None = Field(default=None, alias="parentId")
    type: str
    code: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=128)
    path: str | None = None
    component: str | None = None
    icon: str | None = None
    method: str | None = None
    route_name: str | None = Field(default=None, alias="routeName")
    sort: int = 0
    status: str = "ACTIVE"
    remark: str | None = None


class PermissionUpdateRequest(BaseModel):
    parent_id: int | None = Field(default=None, alias="parentId")
    type: str
    name: str = Field(min_length=1, max_length=128)
    path: str | None = None
    component: str | None = None
    icon: str | None = None
    method: str | None = None
    route_name: str | None = Field(default=None, alias="routeName")
    sort: int = 0
    status: str = "ACTIVE"
    remark: str | None = None


class SystemOrderChannelPriceRequest(BaseModel):
    product_id: int = Field(alias="productId")
    base_price: float = Field(alias="basePrice", ge=0)


class SystemOrderChannelCreateRequest(BaseModel):
    channel_name: str = Field(alias="channelName", min_length=1, max_length=128)
    channel_type: str = Field(default="PRIVATE_ENTERPRISE", alias="channelType", max_length=32)
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = None
    product_prices: list[SystemOrderChannelPriceRequest] = Field(default_factory=list, alias="productPrices")


class SystemOrderChannelUpdateRequest(BaseModel):
    channel_name: str = Field(alias="channelName", min_length=1, max_length=128)
    channel_type: str = Field(default="PRIVATE_ENTERPRISE", alias="channelType", max_length=32)
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = None
    product_prices: list[SystemOrderChannelPriceRequest] = Field(default_factory=list, alias="productPrices")


class SystemOrderChannelPriceSaveRequest(BaseModel):
    product_prices: list[SystemOrderChannelPriceRequest] = Field(default_factory=list, alias="productPrices")


class SystemSupplierProductPriceRequest(BaseModel):
    product_id: int = Field(alias="productId")
    supply_price: float = Field(alias="supplyPrice", ge=0)
    price_unit: str | None = Field(default=None, alias="priceUnit", max_length=32)
    effective_start_at: str | None = Field(default=None, alias="effectiveStartAt", max_length=64)
    effective_end_at: str | None = Field(default=None, alias="effectiveEndAt", max_length=64)
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = Field(default=None, max_length=1000)


class SystemSupplierPaymentAccountRequest(BaseModel):
    account_name: str = Field(alias="accountName", min_length=1, max_length=128)
    taxpayer_no: str = Field(alias="taxpayerNo", min_length=1, max_length=64)
    account_no: str = Field(alias="accountNo", min_length=1, max_length=128)
    bank_name: str = Field(alias="bankName", min_length=1, max_length=200)
    is_default: bool = Field(default=False, alias="isDefault")
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = Field(default=None, max_length=1000)


class SystemSupplierCreateRequest(BaseModel):
    supplier_name: str = Field(alias="supplierName", min_length=1, max_length=200)
    supplier_type: str = Field(default="OUTSOURCED_TRAINING", alias="supplierType", max_length=32)
    unified_social_credit_code: str | None = Field(default=None, alias="unifiedSocialCreditCode", max_length=64)
    contact_name: str | None = Field(default=None, alias="contactName", max_length=64)
    contact_phone: str | None = Field(default=None, alias="contactPhone", max_length=32)
    address: str | None = Field(default=None, max_length=500)
    settlement_cycle: str | None = Field(default=None, alias="settlementCycle", max_length=32)
    payment_account_snapshot: dict | None = Field(default=None, alias="paymentAccountSnapshot")
    qualification_files: list[dict] = Field(default_factory=list, alias="qualificationFiles")
    owner_id: int | None = Field(default=None, alias="ownerId")
    status: str = Field(default="ACTIVE", max_length=32)
    remark: str | None = Field(default=None, max_length=1000)
    product_prices: list[SystemSupplierProductPriceRequest] = Field(default_factory=list, alias="productPrices")


class SystemSupplierUpdateRequest(SystemSupplierCreateRequest):
    pass


class SystemSupplierProductPriceSaveRequest(BaseModel):
    product_prices: list[SystemSupplierProductPriceRequest] = Field(default_factory=list, alias="productPrices")


class FinanceSupplierExpensePayRequest(BaseModel):
    actual_payable_amount: float | None = Field(default=None, alias="actualPayableAmount", ge=0)
    paid_at: str | None = Field(default=None, alias="paidAt", max_length=64)
    payment_method: str | None = Field(default=None, alias="paymentMethod", max_length=32)
    remark: str | None = Field(default=None, max_length=1000)


class FinanceSupplierExpenseApplicationSubmitRequest(BaseModel):
    order_ids: list[int] = Field(alias="orderIds", min_length=1)
    payee_account_id: int | None = Field(default=None, alias="payeeAccountId")
    payee_account_ids: dict[int, int] | None = Field(default=None, alias="payeeAccountIds")
    remark: str | None = Field(default=None, max_length=1000)


class FinanceSupplierRefundConfirmRequest(BaseModel):
    actual_refund_amount: float = Field(alias="actualRefundAmount", ge=0)
    received_at: str | None = Field(default=None, alias="receivedAt", max_length=64)
    payment_method: str | None = Field(default=None, alias="paymentMethod", max_length=32)
    remark: str | None = Field(default=None, max_length=1000)


class COrderFundLedgerApprovalSubmitRequest(BaseModel):
    """Validate C-end order fund-ledger approval submission."""

    fund_ledger_id: int | None = Field(default=None, alias="fundLedgerId")
    remark: str | None = Field(default=None, max_length=1000)


class COrderFundLedgerBatchApprovalSubmitRequest(BaseModel):
    """Validate batch C-end order fund-ledger approval submission."""

    order_ids: list[int] = Field(alias="orderIds", min_length=1, max_length=100)
    fund_ledger_id: int = Field(alias="fundLedgerId")
    remark: str | None = Field(default=None, max_length=1000)


class FinanceRebateApplicationItemCreateRequest(BaseModel):
    order_id: int = Field(alias="orderId")
    channel_id: int | None = Field(default=None, alias="channelId")
    rebate_amount: float | None = Field(default=None, alias="rebateAmount", ge=0)
    amount_modified: bool = Field(default=False, alias="amountModified")
    amount_remark: str | None = Field(default=None, alias="amountRemark")
    invoice_files: list[dict] = Field(default_factory=list, alias="invoiceFiles")
    transfer_screenshot_files: list[dict] = Field(default_factory=list, alias="transferScreenshotFiles")


class FinanceRebateApplicationCreateRequest(BaseModel):
    rebate_type: str = Field(default="CHANNEL", alias="rebateType", max_length=32)
    source_no: str | None = Field(default=None, alias="sourceNo", max_length=64)
    rebate_reason: str = Field(alias="rebateReason", min_length=1, max_length=1000)
    invoice_files: list[dict] = Field(default_factory=list, alias="invoiceFiles")
    remark: str | None = None
    items: list[FinanceRebateApplicationItemCreateRequest] = Field(default_factory=list)


class FinanceProcessRequest(BaseModel):
    remark: str | None = Field(default=None, max_length=1000)


class FinanceRebateApplicationQueryRequest(BaseModel):
    keyword: str | None = None
    month: str | None = None
    missing_channel: bool | None = Field(default=None, alias="missingChannel")
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=10, ge=1, le=100, alias="pageSize")


class FinanceRebateApplicationSubmitRequest(BaseModel):
    rebate_type: str = Field(default="CHANNEL", alias="rebateType", max_length=32)
    source_no: str | None = Field(default=None, alias="sourceNo", max_length=64)
    rebate_reason: str = Field(alias="rebateReason", min_length=1, max_length=1000)
    invoice_files: list[dict] = Field(default_factory=list, alias="invoiceFiles")
    remark: str | None = None
    submit: bool = Field(default=True)
    items: list[FinanceRebateApplicationItemCreateRequest] = Field(default_factory=list)
