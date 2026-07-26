from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any
from html.parser import HTMLParser
import hashlib
import json
import re
import secrets
import time
from urllib.parse import urlencode
from html import escape
from pathlib import Path

from sqlalchemy import DateTime, String, and_, case, cast, exists, func, inspect, not_, or_, text, tuple_
from sqlalchemy.orm import Session, load_only

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.ai_phone import AiPhoneEmployee
from app.models.auth import OperationPermissionRule, UnifiedPermission, UnifiedUser, UnifiedUserRole, UnifiedUserWechatProfile
from app.models.booking import EducationClass
from app.models.business import (
    CContract,
    CContractAccessLog,
    CContractFile,
    CContractSignature,
    CContractTemplate,
    CContractTemplateVersion,
    COrder,
    COrderFeeItem,
    COrderProductChangeApplication,
    COrderRefundApplication,
    COrderSkuItem,
    COrderStudentReplacementApplication,
    CPaymentOrder,
    CPaymentRecord,
    CPaymentRefund,
    CrmLeadRule,
    Customer,
    FieldDefinition,
    FieldOption,
    FollowRecord,
    FinanceAppraisalFeeApplication,
    FinanceAppraisalFeeAdvancePayment,
    FinanceAppraisalFeeApplicationItem,
    FinanceFundLedger,
    FinanceFundLedgerAllocation,
    FinanceInvoiceApplication,
    FinanceInvoiceApplicationItem,
    FinanceInvoiceApprovalRequest,
    FinanceInvoiceApprovalRequestItem,
    FinanceRebateApplication,
    FinanceRebateApplicationItem,
    FinanceReceivable,
    FinanceSupplierExpense,
    Lead,
    LeadAssignmentRecord,
    Student,
    SystemInvoiceSubject,
    SystemPaymentChannelConfig,
    SystemReceiptAccount,
    SystemTag,
    SystemTagGroup,
    SystemOrderChannel,
    SystemOrderChannelProductPrice,
    SystemSupplier,
    SystemSupplierProductPrice,
    HanlianAcademyStudentSyncRecord,
)
from app.models.order_question_entitlement import COrderQuestionEntitlementSnapshot
from app.models.certificate import Certificate, WorkDirection, WorkLevel, WorkType
from app.models.product import CourseProduct, CourseProductFeeComponent, CourseSku, CourseSkuCertificate
from app.services.order_question_entitlements import serialize_question_entitlement_snapshot
from app.services.ai_phone_openapi import AiPhoneOpenApiClient
from app.services.course_products import (
    ensure_product_fee_snapshot,
    fee_component_map,
    order_fee_item_map,
    product_sku_map,
    serialize_product,
)
from app.services.booking import resolve_order_site
from app.services.data_scope import get_dept_and_children, resolve_data_scope, resolve_operation_data_scope
from app.schemas.crm import (
    CCrmAiPhoneSyncRequest,
    CCustomerCreateRequest,
    CCustomerUpdateRequest,
    CConfirmDealRequest,
    CContractPublicSignRequest,
    CContractTemplateSaveRequest,
    CContractTemplateVariableRequest,
    CLeadAssignRequest,
    CLeadBatchAssignRequest,
    CLeadBatchClaimRequest,
    CLeadBatchReleaseRequest,
    CLeadCreateRequest,
    CLeadReleaseRequest,
    CLeadReminderUpdateRequest,
    CLeadStageUpdateRequest,
    CLeadUpdateRequest,
    COrderSkuPurchaseCreateRequest,
    CPaymentRecordCreateRequest,
    CrmLeadRuleUpdateRequest,
    FieldDefinitionCreateRequest,
    FieldDefinitionUpdateRequest,
    FieldOptionCreateRequest,
    FieldOptionSortRequest,
    FieldOptionUpdateRequest,
    FollowRecordCreateRequest,
    SystemReceiptAccountCreateRequest,
    SystemReceiptAccountStatusRequest,
    SystemReceiptAccountUpdateRequest,
    SystemTagCreateRequest,
    SystemTagGroupCreateRequest,
    SystemTagGroupStatusRequest,
    SystemTagGroupUpdateRequest,
    SystemTagUpdateRequest,
)
from app.services.crm import _get_scope_user_ids, _get_user_profile_map, serialize_follow_record
from app.services.notifications import create_notification, send_feishu_notification
from app.services.storage import create_private_access_url, create_upload_credential
from app.services.c_order_events import order_status_snapshot, record_c_order_event


CRM_C_SCOPE_MODULES = {
    "lead": "crm:c-lead:list",
    "lead_pool": "crm:c-lead:pool",
    "customer": "crm:c-customer:list",
    "deal": "crm:c-deal:list",
    "contract": "crm:c-contract:list",
    "payment": "crm:c-payment:list",
}

C_ORDER_APPROVAL_BIZ_TYPES = (
    "crm_c_order_low_price",
    "crm_c_free_service",
    "crm_c_service_first",
    "crm_c_order_fund_ledger",
)
ACTIVE_PRODUCT_CHANGE_STATUSES = {
    "PENDING_APPROVAL",
    "APPROVING",
    "PENDING_EXTRA_PAYMENT",
    "EXTRA_PAYMENT_PENDING_CONFIRM",
    "PENDING_REFUND",
    "REFUNDING",
    "FINANCE_PENDING",
    "READY_TO_APPLY",
}
_C_ORDER_COLUMN_CACHE: dict[str, tuple[str, ...]] = {}
DEFAULT_C_CONTRACT_VALIDITY_YEARS = 1
C_ORDER_RELATED_APPROVAL_LABELS = {
    "crm_c_contract": "C端合同审批",
    "crm_c_order_low_price": "成交低价审批",
    "finance_refund": "退费审批",
    "finance_rebate": "返费审批",
    "crm_c_free_service": "免费服务审批",
    "crm_c_service_first": "先服务后收费审批",
    "crm_c_order_fund_ledger": "订单流水确认审批",
    "crm_c_order_product_change": "产品变更审批",
    "crm_c_order_student_replacement": "订单换人审批",
}

DEAL_PAY_METHODS = {"ONLINE", "SCAN_PAY", "BANK_TRANSFER", "FREE_SERVICE"}
LEDGER_DEAL_PAY_METHODS = {"SCAN_PAY", "BANK_TRANSFER"}
C_ORDER_SORT_FIELDS = {"createdAt"}
C_ORDER_SORT_ORDERS = {"ascend", "descend"}
C_ORDER_ROW_OPERATION_SCOPE_PERMISSIONS = (
    "crm:c-deal:pay",
    "crm:c-deal:cancel",
    "crm:c-deal:refund-apply",
    "crm:c-deal:refund-apply-batch",
    "crm:c-order:product-change-apply",
    "crm:c-order:student-replacement-apply",
    "crm:c-deal:ledger-records",
    "crm:c-deal:material:update",
    "education:student:material:update",
    "crm:c-deal:hanlian-sync",
    "crm:c-deal:hanlian-sync-log",
    "crm:c-deal:invoice-apply",
)
C_ORDER_CANCELLED_STATUSES = {"CANCELLED", "CANCELED"}
LOW_PRICE_PENDING_EFFECT_REASON = "LOW_PRICE_APPROVAL"
LOW_PRICE_REJECTED_EFFECT_REASON = "LOW_PRICE_REJECTED"
LOW_PRICE_CANCELED_EFFECT_REASON = "LOW_PRICE_CANCELED"
CRM_C_EXPORT_LIMIT = 10000
DATA_SCOPE_RANK = {"ALL": 0, "DEPT_AND_CHILD": 1, "DEPT": 2, "CUSTOM": 3, "SELF": 4, "NONE": 5}

STUDENT_REGION_LABELS = {
    "MAIN_CITY": "主城",
    "DISTRICT_COUNTY": "区县",
    "OUT_OF_PROVINCE": "省外",
}

SEX_LABELS = {
    "1": "男",
    "2": "女",
    "0": "未知",
    "UNKNOWN": "未知",
    "MALE": "男",
    "FEMALE": "女",
}


def _audit_target(target_type: str, target_id: int | str, target_name: str | None, content: str, diff_data=None) -> None:
    """Set operation audit target and content for C-end CRM actions."""
    set_audit_target(target_type, target_id, target_name)
    set_audit_content(content)
    if diff_data is not None:
        set_audit_diff(diff_data)


DEFAULT_C_CONTRACT_TEMPLATE = """甲方（学员）：{{customerName}}
联系电话：{{phone}}

乙方：重庆瀚联教育培训学校

一、培训项目：{{productName}}
二、课程/证书：{{courseName}}
三、合同金额：人民币 {{amount}} 元（大写：{{amountUpper}}）。
四、协议有效期：本协议有效期为{{contractValidityYears}}年，{{contractStartDateCn}}至{{contractEndDateCn}}。
五、双方确认以电子签方式签署本合同，签署完成后与纸质合同具有同等效力。
六、学员应按订单约定完成支付，乙方按课程安排提供培训服务。
{{specialTerms}}
"""

DEFAULT_C_CONTRACT_TEMPLATE_HTML = """
<p><strong>重庆市公共消防职业培训学校</strong></p>
<hr>
<h1>重庆市公共消防职业培训学校</h1>
<h1>培<br>训<br>协<br>议</h1>
<p style="margin-top: 220px; text-align: center;"><strong>协议编号</strong>____________________</p>
<p style="text-align: center;"><strong>签订日期</strong>______年______月______日</p>
<div class="contract-page-break"></div>
<p><strong>重庆市公共消防职业培训学校</strong></p>
<hr>
<h2>培训协议</h2>
<p>甲方：{{customerName}} （下称甲方）</p>
<p>身份证号码：</p>
<p>通信地址：</p>
<p>联系电话：{{phone}}</p>
<p>乙方：重庆市公共消防职业培训学校（下称乙方）</p>
<p>注册地址：重庆市北碚区安礼路98号综合楼1楼</p>
<p>统一社会信用代码：52500000556796753P</p>
<p>实训基地地址：重庆市奥林匹克体育中心13号门（九龙坡区奥体三支路）。</p>
<p>乙双方本着诚实信用、公正公平的原则，依据《中华人民共和国民法典》，就甲方参加乙方组织的 {{courseName}} 培训、考证相关事宜，经友好协商，达成如下协议，双方共同遵守。</p>
<p><strong>一、甲方责任与义务</strong></p>
<p>1、甲方自愿参加乙方组织的培训学习，愿意接受乙方所提供的教学内容与培训费用。</p>
<p>2、甲方必须保证提供的资料真实合法有效，并对提供资料的真实性、合法性负责。</p>
<p>3、培训期间，甲方必须服从乙方的培训安排，按时参加国家职业资格鉴定考试。</p>
<p><strong>二、乙方责任与义务</strong></p>
<p>1、乙方负责提供教材及相关辅导资料，并统一组织甲方进行培训。</p>
<p>2、乙方根据培训和考试进度，提前通知甲方参加培训。</p>
<p><strong>三、培训费用及缴费方式</strong></p>
<p>本次培训考试费用：共 {{amount}} 元/人（大写：{{amountUpper}}）。</p>
<p><strong>四、协议有效期</strong></p>
<p>本协议有效期为{{contractValidityYears}}年，{{contractStartDateCn}}至{{contractEndDateCn}}。</p>
<p>{{specialTerms}}</p>
<div class="contract-page-break"></div>
<p>（签署页）</p>
<p style="margin-top: 80px;">甲方：{{signatureBlock}}</p>
<p>乙方：重庆市公共消防职业培训学校</p>
<p>签署日期：______年______月______日</p>
"""

DEFAULT_C_CONTRACT_VARIABLES = [
    {"code": "contractNo", "name": "合同编号", "required": True},
    {"code": "signDate", "name": "签订日期", "required": True},
    {"code": "customerName", "name": "甲方姓名", "required": True},
    {"code": "idCardNo", "name": "身份证号码", "required": False},
    {"code": "sex", "name": "性别", "required": True},
    {"code": "studentRegionType", "name": "所在地区", "required": True},
    {"code": "isEmployed", "name": "是否在职", "required": True},
    {"code": "phone", "name": "联系电话", "required": True},
    {"code": "address", "name": "通信地址", "required": False},
    {"code": "productName", "name": "培训项目", "required": True},
    {"code": "courseName", "name": "课程/证书", "required": False},
    {"code": "amount", "name": "合同金额", "required": True},
    {"code": "amountUpper", "name": "合同金额大写", "required": True},
    {"code": "contractValidityYears", "name": "协议有效期年限", "required": True},
    {"code": "contractStartDateCn", "name": "协议开始日期", "required": True},
    {"code": "contractEndDateCn", "name": "协议结束日期", "required": True},
    {"code": "specialTerms", "name": "特殊约定", "required": False},
    {"code": "signatureBlock", "name": "签署区", "required": True},
]

C_CONTRACT_VARIABLE_FIELD_GROUPS = [
    {
        "group": "合同信息",
        "fields": [
            {"code": "contractNo", "name": "合同编号", "source": "contract.contract_no", "required": True},
            {"code": "contractName", "name": "合同名称", "source": "contract.contract_name"},
            {"code": "signDate", "name": "签订日期", "source": "system.today", "required": True},
            {"code": "amount", "name": "合同金额", "source": "contract.amount", "required": True},
            {"code": "amountUpper", "name": "合同金额大写", "source": "contract.amount_upper", "required": True},
            {"code": "contractValidityYears", "name": "协议有效期年限", "source": "contract.validity_years", "required": True},
            {"code": "contractStartDate", "name": "协议开始日期（数字）", "source": "contract.start_date", "required": True},
            {"code": "contractStartDateCn", "name": "协议开始日期", "source": "contract.start_date_cn", "required": True},
            {"code": "contractStartYear", "name": "协议开始年份", "source": "contract.start_year", "required": True},
            {"code": "contractStartMonth", "name": "协议开始月份", "source": "contract.start_month", "required": True},
            {"code": "contractStartDay", "name": "协议开始日", "source": "contract.start_day", "required": True},
            {"code": "contractEndDate", "name": "协议结束日期（数字）", "source": "contract.end_date", "required": True},
            {"code": "contractEndDateCn", "name": "协议结束日期", "source": "contract.end_date_cn", "required": True},
            {"code": "contractEndYear", "name": "协议结束年份", "source": "contract.end_year", "required": True},
            {"code": "contractEndMonth", "name": "协议结束月份", "source": "contract.end_month", "required": True},
            {"code": "contractEndDay", "name": "协议结束日", "source": "contract.end_day", "required": True},
            {"code": "standardAmount", "name": "标准金额", "source": "contract.standard_amount"},
            {"code": "specialTerms", "name": "特殊约定", "source": "contract.special_terms"},
            {"code": "signatureBlock", "name": "签署区", "source": "signature.block", "required": True},
        ],
    },
    {
        "group": "客户信息",
        "fields": [
            {"code": "customerName", "name": "客户姓名", "source": "customer.customer_name", "required": True},
            {"code": "idCardNo", "name": "身份证号码", "source": "student.id_card_no"},
            {"code": "sex", "name": "性别", "source": "customer.sex", "required": True},
            {"code": "studentRegionType", "name": "所在地区", "source": "order.student_material_snapshot.studentRegionType", "required": True},
            {"code": "isEmployed", "name": "是否在职", "source": "order.student_material_snapshot.isEmployed", "required": True},
            {"code": "phone", "name": "手机号", "source": "customer.phone", "required": True},
            {"code": "wechat", "name": "微信号", "source": "customer.wechat"},
            {"code": "address", "name": "通讯地址", "source": "customer.address"},
            {"code": "education", "name": "学历", "source": "customer.education"},
            {"code": "email", "name": "邮箱", "source": "customer.email"},
            {"code": "companyName", "name": "单位名称", "source": "customer.company_name"},
        ],
    },
    {
        "group": "订单信息",
        "fields": [
            {"code": "orderNo", "name": "订单编号", "source": "order.order_no"},
            {"code": "paidAmount", "name": "已付金额", "source": "order.paid_amount"},
            {"code": "unpaidAmount", "name": "未付金额", "source": "order.unpaid_amount"},
            {"code": "paymentStatus", "name": "支付状态", "source": "order.payment_status"},
        ],
    },
    {
        "group": "产品信息",
        "fields": [
            {"code": "productName", "name": "产品名称", "source": "product.product_name", "required": True},
            {"code": "courseName", "name": "课程/证书", "source": "order.course_name"},
            {"code": "certificateName", "name": "证书名称", "source": "order.certificate_name"},
            {"code": "certificateNumber", "name": "证书编号", "source": "order.certificate_number"},
        ],
    },
]

ALLOWED_CONTRACT_TAGS = {
    "h1",
    "h2",
    "h3",
    "p",
    "br",
    "strong",
    "b",
    "em",
    "i",
    "u",
    "ol",
    "ul",
    "li",
    "blockquote",
    "div",
    "span",
    "table",
    "thead",
    "tbody",
    "tr",
    "td",
    "th",
    "img",
}

ALLOWED_CONTRACT_ATTRS = {
    "class",
    "style",
    "colspan",
    "rowspan",
    "src",
    "alt",
    "width",
    "height",
    "data-contract-signature-block",
    "data-contract-signature-image",
}

CODE_FIXED_OPTIONS = {
    "SEX": [
        {"value": "0", "label": "未知"},
        {"value": "1", "label": "男"},
        {"value": "2", "label": "女"},
    ],
    "CLIENT_TYPE": [
        {"value": "B", "label": "个人"},
        {"value": "C", "label": "企业"},
    ],
}


def _now_iso() -> str:
    """Return the current UTC timestamp as an ISO string."""
    return datetime.now(UTC).isoformat()


def _today_compact() -> str:
    """Return current date as yyyymmdd for business numbers."""
    return datetime.now(UTC).strftime("%Y%m%d")


def _as_float(value: object | None) -> float | None:
    """Convert numeric database values into float for JSON responses."""
    if value is None:
        return None
    return float(value)


def _money(value: object | None) -> float:
    """Convert a nullable amount into a float with zero fallback."""
    return float(value or 0)


def c_order_fund_ledger_match_amount(order: COrder) -> float:
    """Return the amount a bank-transfer ledger should match for one C-end order."""
    if getattr(order, "deposit_enabled", False) and _money(getattr(order, "paid_amount", 0)) <= 0:
        deposit_amount = _money(getattr(order, "deposit_amount", None))
        if deposit_amount > 0:
            return deposit_amount
    return _money(getattr(order, "amount", 0))


def _decimal_money(value: object | None) -> Decimal:
    """Convert one nullable amount into Decimal with two-decimal business precision."""
    return Decimal(str(value or 0))


def _order_effective_invoice_amount(db: Session | None, order_id: int | None) -> Decimal:
    """Return issued invoice amount that still occupies one order amount."""
    if db is None or not order_id:
        return Decimal("0.00")
    item_value = (
        db.query(func.coalesce(func.sum(FinanceInvoiceApplicationItem.invoice_amount - FinanceInvoiceApplicationItem.red_flushed_amount), 0))
        .join(FinanceInvoiceApplication, FinanceInvoiceApplication.id == FinanceInvoiceApplicationItem.application_id)
        .filter(
            FinanceInvoiceApplicationItem.is_deleted.is_(False),
            FinanceInvoiceApplication.is_deleted.is_(False),
            FinanceInvoiceApplication.status.in_(["PENDING_ISSUE", "ISSUED", "PENDING_RED_FLUSH", "PARTIAL_RED_FLUSHED", "EXCEPTION"]),
            FinanceInvoiceApplicationItem.order_id == order_id,
        )
        .scalar()
    )
    direct_value = (
        db.query(func.coalesce(func.sum(FinanceInvoiceApplication.invoice_amount - FinanceInvoiceApplication.red_flushed_amount), 0))
        .filter(
            FinanceInvoiceApplication.is_deleted.is_(False),
            FinanceInvoiceApplication.source_table == "c_orders",
            FinanceInvoiceApplication.source_id == order_id,
            FinanceInvoiceApplication.status.in_(["PENDING_ISSUE", "ISSUED", "PENDING_RED_FLUSH", "PARTIAL_RED_FLUSHED", "EXCEPTION"]),
            ~exists()
            .where(FinanceInvoiceApplicationItem.application_id == FinanceInvoiceApplication.id)
            .where(FinanceInvoiceApplicationItem.is_deleted.is_(False)),
        )
        .scalar()
    )
    return _decimal_money(item_value) + _decimal_money(direct_value)


def _order_approving_invoice_amount(db: Session | None, order_id: int | None) -> Decimal:
    """Return approval-request invoice amount that still occupies one order amount."""
    if db is None or not order_id:
        return Decimal("0.00")
    value = (
        db.query(func.coalesce(func.sum(FinanceInvoiceApprovalRequestItem.requested_amount), 0))
        .join(FinanceInvoiceApprovalRequest, FinanceInvoiceApprovalRequest.id == FinanceInvoiceApprovalRequestItem.request_id)
        .filter(
            FinanceInvoiceApprovalRequestItem.is_deleted.is_(False),
            FinanceInvoiceApprovalRequest.is_deleted.is_(False),
            FinanceInvoiceApprovalRequest.approval_status.in_(["PENDING_APPROVAL", "APPROVING"]),
            FinanceInvoiceApprovalRequestItem.order_id == order_id,
        )
        .scalar()
    )
    return _decimal_money(value)


def _derive_c_order_invoice_status(
    stored_status: str | None,
    paid_amount: Decimal,
    issued_amount: Decimal,
    approving_amount: Decimal,
) -> str:
    """Derive the C-order invoice display status from live invoice amounts."""
    if approving_amount > Decimal("0.00"):
        return "INVOICE_APPROVING"
    if stored_status == "RED_FLUSHED" and issued_amount <= Decimal("0.00"):
        return "RED_FLUSHED"
    if issued_amount <= Decimal("0.00"):
        return "NOT_INVOICED"
    if paid_amount > Decimal("0.00") and issued_amount >= paid_amount:
        return "INVOICED"
    return "PARTIAL_INVOICED"


def _c_order_existing_columns(db: Session) -> list[Any]:
    """Return cached C-order ORM columns that exist in the current database."""
    bind = db.get_bind()
    if bind is None:
        return []
    cache_key = str(id(bind))
    if cache_key not in _C_ORDER_COLUMN_CACHE:
        try:
            inspector = inspect(bind)
            _C_ORDER_COLUMN_CACHE[cache_key] = tuple(sorted(column["name"] for column in inspector.get_columns("c_orders", schema="public")))
        except Exception:
            _C_ORDER_COLUMN_CACHE[cache_key] = ()
    column_names = _C_ORDER_COLUMN_CACHE[cache_key]
    return [getattr(COrder, column_name) for column_name in column_names if hasattr(COrder, column_name)]


def _c_order_invoice_summary_map(db: Session, order_ids: list[int]) -> dict[int, dict[str, Decimal | bool]]:
    """Return invoice occupancy summaries keyed by C-end order id."""
    normalized_order_ids = [int(order_id) for order_id in dict.fromkeys(order_ids) if order_id]
    if not normalized_order_ids:
        return {}
    summary_map: dict[int, dict[str, Decimal | bool]] = {
        order_id: {
            "issuedInvoiceAmount": Decimal("0.00"),
            "approvingInvoiceAmount": Decimal("0.00"),
        }
        for order_id in normalized_order_ids
    }
    active_statuses = ["PENDING_ISSUE", "ISSUED", "PENDING_RED_FLUSH", "PARTIAL_RED_FLUSHED", "EXCEPTION"]
    item_rows = (
        db.query(
            FinanceInvoiceApplicationItem.order_id,
            func.coalesce(func.sum(FinanceInvoiceApplicationItem.invoice_amount - FinanceInvoiceApplicationItem.red_flushed_amount), 0),
        )
        .join(FinanceInvoiceApplication, FinanceInvoiceApplication.id == FinanceInvoiceApplicationItem.application_id)
        .filter(
            FinanceInvoiceApplicationItem.is_deleted.is_(False),
            FinanceInvoiceApplication.is_deleted.is_(False),
            FinanceInvoiceApplication.status.in_(active_statuses),
            FinanceInvoiceApplicationItem.order_id.in_(normalized_order_ids),
        )
        .group_by(FinanceInvoiceApplicationItem.order_id)
        .all()
    )
    for order_id, amount in item_rows:
        summary_map[order_id]["issuedInvoiceAmount"] = _decimal_money(summary_map[order_id]["issuedInvoiceAmount"]) + _decimal_money(amount)

    direct_rows = (
        db.query(
            FinanceInvoiceApplication.source_id,
            func.coalesce(func.sum(FinanceInvoiceApplication.invoice_amount - FinanceInvoiceApplication.red_flushed_amount), 0),
        )
        .filter(
            FinanceInvoiceApplication.is_deleted.is_(False),
            FinanceInvoiceApplication.source_table == "c_orders",
            FinanceInvoiceApplication.source_id.in_(normalized_order_ids),
            FinanceInvoiceApplication.status.in_(active_statuses),
            ~exists()
            .where(FinanceInvoiceApplicationItem.application_id == FinanceInvoiceApplication.id)
            .where(FinanceInvoiceApplicationItem.is_deleted.is_(False)),
        )
        .group_by(FinanceInvoiceApplication.source_id)
        .all()
    )
    for order_id, amount in direct_rows:
        summary_map[order_id]["issuedInvoiceAmount"] = _decimal_money(summary_map[order_id]["issuedInvoiceAmount"]) + _decimal_money(amount)

    approving_rows = (
        db.query(
            FinanceInvoiceApprovalRequestItem.order_id,
            func.coalesce(func.sum(FinanceInvoiceApprovalRequestItem.requested_amount), 0),
        )
        .join(FinanceInvoiceApprovalRequest, FinanceInvoiceApprovalRequest.id == FinanceInvoiceApprovalRequestItem.request_id)
        .filter(
            FinanceInvoiceApprovalRequestItem.is_deleted.is_(False),
            FinanceInvoiceApprovalRequest.is_deleted.is_(False),
            FinanceInvoiceApprovalRequest.approval_status.in_(["PENDING_APPROVAL", "APPROVING"]),
            FinanceInvoiceApprovalRequestItem.order_id.in_(normalized_order_ids),
        )
        .group_by(FinanceInvoiceApprovalRequestItem.order_id)
        .all()
    )
    for order_id, amount in approving_rows:
        summary_map[order_id]["approvingInvoiceAmount"] = _decimal_money(amount)

    return summary_map


def _c_order_payment_subject_map(db: Session, rows: list[COrder]) -> dict[int, dict[str, Any]]:
    """Return fallback payment subject data keyed by order id."""
    order_ids = [
        row.id
        for row in rows
        if row.id and (row.payment_business_subject_id is None or row.payment_business_subject_name is None or row.payment_business_subject_snapshot is None)
    ]
    normalized_order_ids = [int(order_id) for order_id in dict.fromkeys(order_ids)]
    if not normalized_order_ids:
        return {}
    payment_orders = (
        db.query(CPaymentOrder)
        .filter(CPaymentOrder.order_id.in_(normalized_order_ids))
        .order_by(CPaymentOrder.order_id.asc(), CPaymentOrder.paid_at.desc().nullslast(), CPaymentOrder.id.desc())
        .all()
    )
    latest_map: dict[int, CPaymentOrder] = {}
    config_ids = {item.payment_config_id for item in payment_orders if item.payment_config_id}
    config_subject_map = {
        config_id: subject_id
        for config_id, subject_id in db.query(SystemPaymentChannelConfig.id, SystemPaymentChannelConfig.business_subject_id)
        .filter(SystemPaymentChannelConfig.id.in_(config_ids or {-1}), SystemPaymentChannelConfig.is_deleted.is_(False))
        .all()
    }
    for payment_order in payment_orders:
        if payment_order.order_id in latest_map:
            continue
        latest_map[payment_order.order_id] = payment_order
    result: dict[int, dict[str, Any]] = {}
    for order_id, payment_order in latest_map.items():
        snapshot = payment_order.payment_config_snapshot if isinstance(payment_order.payment_config_snapshot, dict) else {}
        result[order_id] = {
            "paymentBusinessSubjectId": payment_order.business_subject_id
            or config_subject_map.get(payment_order.payment_config_id)
            or snapshot.get("businessSubjectId"),
            "paymentBusinessSubjectName": payment_order.business_subject_name,
            "paymentBusinessSubjectSnapshot": payment_order.business_subject_snapshot,
        }
    return result


def _c_order_payment_subject_condition(subject_id: int):
    """Build the payment subject filter for order rows and historical payment orders."""
    payment_order_subject_exists = exists().where(
        CPaymentOrder.order_id == COrder.id,
        CPaymentOrder.business_subject_id == subject_id,
    )
    return or_(
        COrder.payment_business_subject_id == subject_id,
        payment_order_subject_exists,
    )


def _c_order_head_teacher_map(db: Session, rows: list[COrder]) -> dict[int, dict[str, Any] | None]:
    """Return assigned class head-teacher contacts keyed by order id."""
    class_ids = {row.teaching_class_id for row in rows if row.teaching_class_id}
    class_map = {
        item.id: item
        for item in db.query(EducationClass)
        .filter(EducationClass.id.in_(class_ids or {-1}), EducationClass.is_deleted.is_(False))
        .all()
    }
    teacher_ids: set[int] = set()
    teacher_seed: dict[int, tuple[int | None, str | None]] = {}
    for row in rows:
        teacher_id = row.teacher_id
        teacher_name: str | None = None
        education_class = class_map.get(row.teaching_class_id)
        if education_class is not None:
            teacher_id = teacher_id or education_class.head_teacher_id
            teacher_name = education_class.head_teacher_name
        teacher_seed[row.id] = (teacher_id, teacher_name)
        if teacher_id is not None:
            teacher_ids.add(teacher_id)
    user_map = {
        item.id: item
        for item in db.query(UnifiedUser)
        .filter(UnifiedUser.id.in_(teacher_ids or {-1}), UnifiedUser.is_deleted.is_(False), UnifiedUser.status == "ACTIVE")
        .all()
    }
    profile_map = {
        item.user_id: item
        for item in db.query(UnifiedUserWechatProfile)
        .filter(UnifiedUserWechatProfile.user_id.in_(teacher_ids or {-1}))
        .all()
    }
    result: dict[int, dict[str, Any] | None] = {}
    for order_id, (teacher_id, teacher_name) in teacher_seed.items():
        if teacher_id is None:
            result[order_id] = None
            continue
        teacher = user_map.get(teacher_id)
        profile = profile_map.get(teacher_id)
        result[order_id] = {
            "id": teacher_id,
            "name": teacher_name or (teacher.real_name if teacher else None) or (teacher.username if teacher else None),
            "phone": teacher.phone if teacher else None,
            "wechat": profile.wechat if profile else None,
            "wechatQrCodeUrl": profile.wechat_qr_code_url if profile else None,
        }
    return result


def _safe_float(value: object | None) -> float:
    """Convert a nullable amount into float while preserving zero defaults."""
    return float(value or 0)


def _serialize_timestamp(value: object | None) -> str | None:
    """Serialize database timestamps into strings."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _export_text(value: object | None) -> str:
    """Return a CSV-safe display string for nullable export values."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    return str(value)


def _export_region(value: object | None) -> str:
    """Return a readable region path string for CSV exports."""
    if isinstance(value, list):
        return " / ".join(str(item) for item in value if item)
    return _export_text(value)


def _export_tags(tags: list[dict] | None) -> str:
    """Return saved tag names for CSV exports."""
    return "、".join(_tag_names(tags))


def _parse_datetime_text(value: str | None) -> datetime | None:
    """Parse common ISO or SQL datetime text into a datetime object."""
    if not value:
        return None
    normalized = value.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


def _format_order_paid_at_boundary(value: str | None) -> str | None:
    """Normalize paid_at query boundaries to comparable ISO datetime text."""
    parsed = _parse_datetime_text(value)
    return parsed.isoformat() if parsed else value


def _format_c_payment_paid_at_boundary(value: str | None) -> str | None:
    """Normalize C-end payment paid_at query boundaries to comparable text."""
    parsed = _parse_datetime_text(value)
    if parsed is None:
        return value
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(UTC).replace(tzinfo=None)
    return parsed.isoformat(timespec="microseconds")


def _is_postgresql_session(db: Session) -> bool:
    """Return whether the current session is bound to PostgreSQL."""
    bind = db.get_bind()
    return bool(bind is not None and bind.dialect.name == "postgresql")


def _c_payment_paid_at_filter_column(db: Session):
    """Return the comparable paid_at expression for C-end payment record queries."""
    if _is_postgresql_session(db):
        return cast(func.nullif(CPaymentRecord.paid_at, ""), DateTime(timezone=True))
    return CPaymentRecord.paid_at


def _normalize_phone(value: str | None) -> str | None:
    """Normalize a phone value for duplicate checks."""
    if value is None:
        return None
    digits = "".join(ch for ch in value if ch.isdigit())
    return digits or value.strip() or None


def _normalize_id_card_no(value: str | None) -> str:
    """Normalize and validate one resident identity card number."""
    normalized = (value or "").strip().upper()
    if not re.fullmatch(r"(^\d{15}$)|(^\d{17}[\dX]$)", normalized):
        raise AppError("CRM-C-DEAL-IDCARD-001", "请输入正确的身份证号", 400)
    return normalized


def _normalize_optional_id_card_no(value: str | None) -> str | None:
    """Normalize an optional resident identity card number."""
    normalized = _normalize_text(value)
    return normalized.upper() if normalized else None


def _student_region_label(value: str) -> str:
    """Return the Chinese label for one student region type."""
    if value not in STUDENT_REGION_LABELS:
        raise AppError("CRM-C-DEAL-STUDENT-REGION-001", "请选择所在地区", 400)
    return STUDENT_REGION_LABELS[value]


def _student_region_value_from_label(value: str | None) -> str | None:
    """Return a region option value by its stored value or Chinese label."""
    normalized = _normalize_text(value)
    if not normalized:
        return None
    if normalized in STUDENT_REGION_LABELS:
        return normalized
    for code, label in STUDENT_REGION_LABELS.items():
        if normalized == label:
            return code
    return None


def _sex_label(value: str | None) -> str:
    """Return the Chinese label for one sex code."""
    normalized = (value or "").strip()
    return SEX_LABELS.get(normalized.upper()) or SEX_LABELS.get(normalized) or ""


def _format_contract_amount(value: Any) -> str:
    """Return one contract amount formatted with two decimal places."""
    try:
        amount = Decimal(str(value or "0")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        amount = Decimal("0.00")
    return f"{amount:.2f}"


def _upper_money_integer(value: int) -> str:
    """Return the Chinese uppercase text for a non-negative integer."""
    if value == 0:
        return "零"
    digits = "零壹贰叁肆伍陆柒捌玖"
    units = ["", "拾", "佰", "仟"]
    group_units = ["", "万", "亿", "兆"]

    def render_group(group_value: int) -> str:
        parts: list[str] = []
        zero_pending = False
        for position in range(3, -1, -1):
            divisor = 10 ** position
            digit = group_value // divisor
            group_value %= divisor
            if digit == 0:
                zero_pending = bool(parts)
                continue
            if zero_pending:
                parts.append(digits[0])
                zero_pending = False
            parts.append(f"{digits[digit]}{units[position]}")
        return "".join(parts)

    groups: list[int] = []
    remaining = value
    while remaining:
        groups.append(remaining % 10000)
        remaining //= 10000

    parts: list[str] = []
    zero_group_pending = False
    for index in range(len(groups) - 1, -1, -1):
        group_value = groups[index]
        if group_value == 0:
            zero_group_pending = bool(parts)
            continue
        if parts and (zero_group_pending or group_value < 1000):
            parts.append(digits[0])
        parts.append(f"{render_group(group_value)}{group_units[index]}")
        zero_group_pending = False
    return "".join(parts)


def _money_to_chinese_upper(value: Any) -> str:
    """Return RMB amount text in Chinese uppercase for contract templates."""
    try:
        amount = Decimal(str(value or "0")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        amount = Decimal("0.00")
    negative = amount < 0
    amount = abs(amount)
    cents = int((amount * 100).to_integral_value(rounding=ROUND_HALF_UP))
    integer_part = cents // 100
    jiao = cents % 100 // 10
    fen = cents % 10

    digits = "零壹贰叁肆伍陆柒捌玖"
    text = f"{_upper_money_integer(integer_part)}元"
    if jiao == 0 and fen == 0:
        text += "整"
    else:
        if jiao:
            text += f"{digits[jiao]}角"
        elif integer_part and fen:
            text += "零"
        if fen:
            text += f"{digits[fen]}分"
    return f"负{text}" if negative else text


def _add_contract_validity_years(start: date, years: int) -> date:
    """Return the inclusive contract end date after adding validity years."""
    try:
        return start.replace(year=start.year + years) - timedelta(days=1)
    except ValueError:
        return start.replace(month=2, day=28, year=start.year + years) - timedelta(days=1)


def _format_contract_date_cn(value: date) -> str:
    """Return one date formatted for Chinese contract text."""
    return f"{value.year}年{value.month}月{value.day}日"


def _student_gender_code(value: str | None) -> str:
    """Normalize gender values stored on students to 0/1/2."""
    normalized = (value or "").strip().upper()
    if normalized in {"1", "MALE"}:
        return "1"
    if normalized in {"2", "FEMALE"}:
        return "2"
    return "0"


def _normalize_text(value: str | None) -> str | None:
    """Trim text and convert blank strings to None."""
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def _normalize_file_assets(files: object | None) -> list[dict[str, Any]]:
    """Normalize uploaded file assets before storing them in JSON fields."""
    if not isinstance(files, list):
        return []
    allowed_keys = {
        "name",
        "key",
        "url",
        "size",
        "type",
        "hash",
        "provider",
        "visibility",
        "uploadedAt",
        "uploadedBy",
    }
    normalized: list[dict[str, Any]] = []
    for file_asset in files:
        if not isinstance(file_asset, dict):
            continue
        key = _normalize_text(file_asset.get("key"))
        if not key:
            continue
        payload = {name: file_asset.get(name) for name in allowed_keys if file_asset.get(name) is not None}
        payload["key"] = key
        normalized.append(payload)
    return normalized


def _file_asset_keys(files: object | None) -> set[str]:
    """Collect storage keys from serialized file assets."""
    if not isinstance(files, list):
        return set()
    return {
        str(file_asset.get("key") or "")
        for file_asset in files
        if isinstance(file_asset, dict) and file_asset.get("key")
    }


def _mask_account_no(value: str | None) -> str | None:
    """Mask one receipt account number for list and snapshot display."""
    normalized = re.sub(r"\s+", "", value or "")
    if not normalized:
        return None
    if len(normalized) <= 8:
        return normalized[:1] + "*" * max(len(normalized) - 2, 0) + normalized[-1:]
    return f"{normalized[:4]}{'*' * (len(normalized) - 8)}{normalized[-4:]}"


def _receipt_account_snapshot(item: SystemReceiptAccount) -> dict[str, Any]:
    """Build an immutable receipt account snapshot for one order."""
    return {
        "id": item.id,
        "accountName": item.account_name,
        "bankName": item.bank_name,
        "accountNoMasked": item.account_no_masked or _mask_account_no(item.account_no),
        "accountType": item.account_type,
        "businessSubjectId": item.business_subject_id,
        "businessSubjectName": item.business_subject_name,
        "businessSubjectSnapshot": item.business_subject_snapshot,
    }


def _business_subject_snapshot(item: SystemInvoiceSubject | None) -> dict[str, Any] | None:
    """Build an immutable business subject snapshot."""
    if item is None:
        return None
    return {
        "id": item.id,
        "subjectCode": item.subject_code,
        "subjectName": item.subject_name,
        "shortName": item.short_name,
        "sellerTaxNo": item.seller_tax_no,
        "defaultTaxRate": float(item.default_tax_rate or 0),
        "goodsCode": item.goods_code,
        "normalInvoiceTypeCode": item.normal_invoice_type_code,
        "specialInvoiceTypeCode": item.special_invoice_type_code,
        "sellerAddress": item.seller_address,
        "sellerPhone": item.seller_phone,
        "sellerBankName": item.seller_bank_name,
        "sellerBankAccount": item.seller_bank_account,
    }


def _payment_order_subject_id(db: Session, payment_order: CPaymentOrder) -> int | None:
    """Return the configured payment subject id for one payment order."""
    if payment_order.business_subject_id:
        return payment_order.business_subject_id
    if payment_order.payment_config_id:
        return (
            db.query(SystemPaymentChannelConfig.business_subject_id)
            .filter(
                SystemPaymentChannelConfig.id == payment_order.payment_config_id,
                SystemPaymentChannelConfig.is_deleted.is_(False),
            )
            .scalar()
        )
    snapshot = payment_order.payment_config_snapshot if isinstance(payment_order.payment_config_snapshot, dict) else {}
    return snapshot.get("businessSubjectId")


def _active_business_subject_or_404(db: Session, subject_id: int | None) -> SystemInvoiceSubject:
    """Return one active business subject or raise."""
    if subject_id is None:
        raise AppError("SETTINGS-BUSINESS-SUBJECT-REQUIRED", "请选择主体", 400)
    subject = (
        db.query(SystemInvoiceSubject)
        .filter(SystemInvoiceSubject.id == subject_id, SystemInvoiceSubject.is_deleted.is_(False), SystemInvoiceSubject.status == "ACTIVE")
        .first()
    )
    if subject is None:
        raise AppError("SETTINGS-BUSINESS-SUBJECT-404", "请选择启用中的主体", 400)
    return subject


def _default_business_subject_or_404(db: Session) -> SystemInvoiceSubject:
    """Return the default active business subject."""
    subject = (
        db.query(SystemInvoiceSubject)
        .filter(SystemInvoiceSubject.is_deleted.is_(False), SystemInvoiceSubject.status == "ACTIVE")
        .order_by(SystemInvoiceSubject.is_default.desc(), SystemInvoiceSubject.sort_order.asc(), SystemInvoiceSubject.id.asc())
        .first()
    )
    if subject is None:
        raise AppError("SETTINGS-BUSINESS-SUBJECT-DEFAULT-404", "请先在主体管理中配置启用主体", 400)
    return subject


def _normalize_receipt_account_type(account_type: str | None) -> str | None:
    """Normalize legacy receipt account types."""
    if not account_type:
        return None
    normalized = account_type.strip().upper()
    return "BANK_TRANSFER" if normalized == "BANK" else normalized


def _active_receipt_account_for_subject_or_404(
    db: Session,
    subject_id: int | None,
    *,
    account_type: str | None = None,
) -> SystemReceiptAccount:
    """Return the default active receipt account under one business subject."""
    subject = _active_business_subject_or_404(db, subject_id)
    normalized_account_type = _normalize_receipt_account_type(account_type)
    query = (
        db.query(SystemReceiptAccount)
        .filter(
            SystemReceiptAccount.business_subject_id == subject.id,
            SystemReceiptAccount.is_deleted.is_(False),
            SystemReceiptAccount.status == "ACTIVE",
        )
    )
    if normalized_account_type == "BANK_TRANSFER":
        query = query.filter(SystemReceiptAccount.account_type.in_(["BANK_TRANSFER", "BANK"]))
    elif normalized_account_type is not None:
        query = query.filter(SystemReceiptAccount.account_type == normalized_account_type)
    account = query.order_by(SystemReceiptAccount.is_default.desc(), SystemReceiptAccount.created_at.desc(), SystemReceiptAccount.id.desc()).first()
    if account is None:
        raise AppError("CRM-C-DEAL-RECEIPT-ACCOUNT-001", "该支付主体未配置启用中的到账账户", 400)
    return account


def _order_is_effective(order: COrder) -> bool:
    """Return whether one order should be treated as an effective enrolled order."""
    if order.is_deleted:
        return False
    if (
        order.payment_status != "PAID"
        and not (order.payment_status == "FREE_SERVICE" and order.free_service_approval_status == "APPROVED")
        and not (order.service_first and order.service_first_approval_status == "APPROVED")
    ):
        return False
    if order.refund_status in {"REFUNDING", "REFUNDED"}:
        return False
    if order.status in {"CANCELED"}:
        return False
    return True


def _c_order_display_status_expr():
    """Return the SQL expression used by the list page to display order status."""
    return case(
        (COrder.refund_status.in_(["REFUNDED", "PARTIAL_REFUNDED"]), COrder.refund_status),
        (
            and_(
                COrder.paid_amount.is_not(None),
                COrder.refunded_amount.is_not(None),
                COrder.paid_amount > 0,
                COrder.refunded_amount >= COrder.paid_amount,
            ),
            "REFUNDED",
        ),
        else_=COrder.status,
    )


def _check_student_certificate_conflict(db: Session, phone: str, certificate_id: int | None, product_type: str | None) -> None:
    """Raise when the same student or phone already has an active standard-class order for the selected certificate."""
    if certificate_id is None or product_type != "STANDARD_CLASS":
        return
    certificate_name = (
        db.query(Certificate.certificate_name)
        .filter(Certificate.id == certificate_id, Certificate.is_deleted.is_(False))
        .scalar()
    )
    conflict_name = certificate_name or "证书"
    student = db.query(Student).filter(Student.phone == phone, Student.is_deleted.is_(False)).first()
    conditions = [COrder.phone == phone]
    if student is not None:
        conditions.append(COrder.student_id == student.id)
    if not conditions:
        return
    orders = (
        db.query(COrder, CourseProduct.product_type)
        .join(CourseProduct, COrder.product_id == CourseProduct.id)
        .filter(
            COrder.is_deleted.is_(False),
            COrder.certificate_id == certificate_id,
            CourseProduct.is_deleted.is_(False),
            CourseProduct.product_type == "STANDARD_CLASS",
            or_(*conditions),
        )
        .order_by(COrder.created_at.desc(), COrder.id.desc())
        .all()
    )
    for order, _product_type in orders:
        if _order_blocks_certificate_redeal(order):
            raise AppError(
                "CRM-C-DEAL-STUDENT-CONFLICT-001",
                f"该手机号已经存在有效的{conflict_name}标准班型订单",
                409,
                details={
                    "studentId": student.id if student else order.student_id,
                    "studentName": student.student_name if student else order.customer_name,
                    "orderId": order.id,
                    "orderNo": order.order_no,
                    "certificateId": certificate_id,
                },
            )


def _order_blocks_certificate_redeal(order: COrder) -> bool:
    """Return whether one order should block another deal for the same certificate."""
    if order.is_deleted:
        return False
    if order.order_effect_status == "INVALID":
        return False
    if order.status in {"CANCELED", "CANCELLED"}:
        return False
    if order.refund_status in {"REFUNDED", "REFUND_SUCCESS"}:
        return False
    return True


def _is_product_change_invalid_order(order: COrder) -> bool:
    """Return whether one order is invalid only because of product change."""
    return order.order_effect_status == "INVALID" and order.order_effect_reason == "PRODUCT_CHANGED"


def _blocking_certificate_order_filter():
    """Return SQL filters for orders that block duplicate certificate deals."""
    return (
        COrder.is_deleted.is_(False),
        COrder.certificate_id.is_not(None),
        or_(COrder.order_effect_status.is_(None), COrder.order_effect_status != "INVALID"),
        or_(COrder.status.is_(None), COrder.status.notin_(["CANCELED", "CANCELLED"])),
        or_(COrder.refund_status.is_(None), COrder.refund_status.notin_(["REFUNDED", "REFUND_SUCCESS"])),
    )


def _student_related_certificate_ids(db: Session, student_id: int) -> set[int]:
    """Return certificate ids from existing standard-class related orders for one student."""
    rows = (
        db.query(COrder.certificate_id)
        .join(CourseProduct, COrder.product_id == CourseProduct.id)
        .filter(
            COrder.student_id == student_id,
            CourseProduct.is_deleted.is_(False),
            CourseProduct.product_type == "STANDARD_CLASS",
            *_blocking_certificate_order_filter(),
        )
        .all()
    )
    return {int(row[0]) for row in rows if row[0]}


def _deal_identity_related_certificate_ids(
    db: Session,
    *,
    student_id: int | None = None,
    phone: str | None = None,
    id_card_no: str | None = None,
) -> set[int]:
    """Return certificate ids already ordered by the selected deal identity."""
    normalized_phone = _normalize_phone(phone)
    normalized_id_card_no = _normalize_text(id_card_no)
    student_ids: set[int] = set()
    if student_id:
        student_ids.add(student_id)
        student_identity = (
            db.query(Student.phone, Student.id_card_no)
            .filter(Student.id == student_id, Student.is_deleted.is_(False))
            .first()
        )
        if student_identity:
            normalized_phone = normalized_phone or _normalize_phone(student_identity.phone)
            normalized_id_card_no = normalized_id_card_no or _normalize_text(student_identity.id_card_no)
    if normalized_phone or normalized_id_card_no:
        query = db.query(Student.id).filter(Student.is_deleted.is_(False))
        identity_conditions = []
        if normalized_phone:
            identity_conditions.append(Student.phone == normalized_phone)
        if normalized_id_card_no:
            identity_conditions.append(Student.id_card_no == normalized_id_card_no.upper())
        if identity_conditions:
            student_ids.update(row[0] for row in query.filter(or_(*identity_conditions)).all())
    order_conditions = []
    if student_ids:
        order_conditions.append(COrder.student_id.in_(sorted(student_ids)))
    if normalized_phone:
        order_conditions.append(COrder.phone == normalized_phone)
    if not order_conditions:
        return set()
    rows = (
        db.query(COrder.certificate_id)
        .join(CourseProduct, COrder.product_id == CourseProduct.id)
        .filter(
            or_(*order_conditions),
            CourseProduct.is_deleted.is_(False),
            CourseProduct.product_type == "STANDARD_CLASS",
            *_blocking_certificate_order_filter(),
        )
        .all()
    )
    return {int(row[0]) for row in rows if row[0]}


def _check_existing_student_product_conflict(db: Session, student: Student, product: CourseProduct) -> None:
    """Raise when an existing student already has a standard-class order for the product certificate."""
    if product.certificate_id is None or product.product_type != "STANDARD_CLASS":
        return
    if int(product.certificate_id) not in _student_related_certificate_ids(db, student.id):
        return
    certificate_name = (
        db.query(Certificate.certificate_name)
        .filter(Certificate.id == product.certificate_id, Certificate.is_deleted.is_(False))
        .scalar()
    )
    raise AppError(
        "CRM-C-DEAL-STUDENT-CERTIFICATE-EXISTS",
        f"该学员已有{certificate_name or '该证书'}标准班型订单，不能再次成交对应产品",
        409,
        details={"studentId": student.id, "certificateId": product.certificate_id},
    )


def _serialize_student_match_item(student: Student) -> dict:
    """Serialize a minimal student record for deal binding."""
    return {
        "id": student.id,
        "studentNo": student.student_no,
        "studentName": student.student_name,
        "phone": student.phone,
        "idCardNo": student.id_card_no,
        "gender": student.gender,
        "region": student.region,
        "isEmployed": student.is_employed,
        "ownerId": student.owner_id,
    }


def _find_student_by_phone_or_id_card(db: Session, phone: str | None, id_card_no: str | None = None) -> tuple[Student | None, Student | None]:
    """Find active students by normalized phone and ID card number."""
    phone_student = None
    id_card_student = None
    if phone:
        phone_student = db.query(Student).filter(Student.phone == phone, Student.is_deleted.is_(False)).first()
    if id_card_no:
        id_card_student = db.query(Student).filter(Student.id_card_no == id_card_no, Student.is_deleted.is_(False)).first()
    return phone_student, id_card_student


def match_c_deal_student(db: Session, phone: str | None = None, id_card_no: str | None = None) -> dict:
    """Return the existing student matched by phone or ID card for a C-end deal."""
    normalized_phone = _normalize_phone(phone)
    normalized_id_card = (id_card_no or "").strip().upper() or None
    if normalized_id_card and not re.fullmatch(r"(^\d{15}$)|(^\d{17}[\dX]$)", normalized_id_card):
        normalized_id_card = None
    if not normalized_phone and not normalized_id_card:
        return {"matched": False, "conflict": False, "student": None, "matchType": None}
    phone_student, id_card_student = _find_student_by_phone_or_id_card(db, normalized_phone, normalized_id_card)
    if phone_student and id_card_student and phone_student.id != id_card_student.id:
        return {
            "matched": False,
            "conflict": True,
            "message": "手机号和身份证号分别匹配到不同学员，请人工核对",
            "phoneStudent": _serialize_student_match_item(phone_student),
            "idCardStudent": _serialize_student_match_item(id_card_student),
            "matchType": "CONFLICT",
        }
    student = phone_student or id_card_student
    if student is None:
        return {"matched": False, "conflict": False, "student": None, "matchType": None}
    match_type = "PHONE_AND_ID_CARD" if phone_student and id_card_student else "PHONE" if phone_student else "ID_CARD"
    return {
        "matched": True,
        "conflict": False,
        "student": _serialize_student_match_item(student),
        "matchType": match_type,
    }


def _get_existing_student_for_deal(db: Session, payload: CConfirmDealRequest) -> Student:
    """Return an existing student selected for a C-end deal, validating optional identity hints."""
    student_id = payload.student_id
    if student_id is None:
        raise AppError("CRM-C-DEAL-STUDENT-001", "请选择已有学员", 400)
    student = db.query(Student).filter(Student.id == student_id, Student.is_deleted.is_(False)).first()
    if student is None:
        raise AppError("CRM-C-DEAL-STUDENT-002", "选择的学员不存在", 404)
    payload_phone = _normalize_phone(payload.phone)
    payload_id_card_no = _normalize_text(payload.id_card_no)
    if not payload_phone and not payload_id_card_no:
        return student
    student_phone = _normalize_phone(student.phone)
    student_id_card_no = _normalize_text(student.id_card_no)
    phone_matched = bool(payload_phone and student_phone == payload_phone)
    id_card_matched = bool(payload_id_card_no and student_id_card_no == payload_id_card_no.upper())
    if not phone_matched and not id_card_matched:
        raise AppError("CRM-C-DEAL-STUDENT-MATCH-001", "选择的已有学员与手机号或身份证号不匹配", 400)
    return student


def _ensure_new_student_not_duplicated(db: Session, phone: str, id_card_no: str) -> None:
    """Prevent creating a duplicate student from the C-end deal form."""
    phone_student, id_card_student = _find_student_by_phone_or_id_card(db, phone, id_card_no)
    if phone_student:
        raise AppError(
            "CRM-C-DEAL-STUDENT-PHONE-EXISTS",
            "该手机号已存在学员，请绑定已有学员后成交",
            409,
            details={"student": _serialize_student_match_item(phone_student)},
        )
    if id_card_student:
        raise AppError(
            "CRM-C-DEAL-STUDENT-IDCARD-EXISTS",
            "该身份证号已存在学员，请绑定已有学员后成交",
            409,
            details={"student": _serialize_student_match_item(id_card_student)},
        )


class _ContractHtmlSanitizer(HTMLParser):
    """Allow only the contract editor HTML subset used by C-end templates."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Append allowed opening tags and safe attributes."""
        from html import escape

        normalized = tag.lower()
        if normalized not in ALLOWED_CONTRACT_TAGS:
            return
        attr_text = ""
        safe_attrs = []
        for key, value in attrs:
            attr_name = key.lower()
            if attr_name not in ALLOWED_CONTRACT_ATTRS or value is None:
                continue
            attr_value = value.strip()
            if attr_name == "src" and not attr_value.startswith(("data:image/", "http://", "https://")):
                continue
            if attr_name == "style" and re.search(r"expression|javascript:|url\\(", attr_value, re.I):
                continue
            safe_attrs.append(f'{attr_name}="{escape(attr_value, quote=True)}"')
        if safe_attrs:
            attr_text = " " + " ".join(safe_attrs)
        self.parts.append(f"<{normalized}{attr_text}>")

    def handle_endtag(self, tag: str) -> None:
        """Append allowed closing tags."""
        normalized = tag.lower()
        if normalized in ALLOWED_CONTRACT_TAGS and normalized != "br":
            self.parts.append(f"</{normalized}>")

    def handle_data(self, data: str) -> None:
        """Append escaped text nodes."""
        from html import escape

        self.parts.append(escape(data))

    def get_html(self) -> str:
        """Return sanitized HTML."""
        return "".join(self.parts).strip()


def _sanitize_contract_html(content: str) -> str:
    """Sanitize contract template HTML while preserving Word-like formatting."""
    html = (content or "").strip()
    if not html:
        raise AppError("CRM-C-CONTRACT-TEMPLATE-HTML-001", "合同模板内容不能为空", 400)
    html = re.sub(r"<!--\[if[\s\S]*?<!\[endif\]-->", "", html, flags=re.I)
    html = re.sub(r"<\s*(script|iframe|object|embed|link|meta)[^>]*>[\s\S]*?<\s*/\s*\1\s*>", "", html, flags=re.I)
    html = re.sub(r"<\s*(script|iframe|object|embed|link|meta)[^>]*?/?>", "", html, flags=re.I)
    html = re.sub(r"\s+on[a-zA-Z]+\s*=\s*(['\"])[\s\S]*?\1", "", html)
    html = re.sub(r"\s+on[a-zA-Z]+\s*=\s*[^\s>]+", "", html)
    html = re.sub(r"javascript\s*:", "", html, flags=re.I)
    html = re.sub(r"expression\s*\(", "", html, flags=re.I)
    return html


def _content_hash(content: str) -> str:
    """Return a stable SHA-256 hash for contract content."""
    return hashlib.sha256((content or "").encode("utf-8")).hexdigest()


def _safe_contract_pdf_filename(contract: CContract) -> str:
    """Return a browser-safe PDF filename for one C-end contract."""
    raw_name = contract.contract_name or contract.contract_no or "电子合同"
    filename = re.sub(r'[\\/:*?"<>|]+', "_", raw_name).strip(" ._") or "电子合同"
    return f"{filename}.pdf"


def _contract_pdf_html(contract: CContract) -> str:
    """Build the complete HTML document used for C-end contract PDF rendering."""
    content = _refresh_signature_image_sources(contract.content) if contract.sign_status == "SIGNED" else contract.content
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <title>{escape(_safe_contract_pdf_filename(contract))}</title>
  <style>
    @page {{ size: A4; margin: 0; }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: #fff;
      color: #0f172a;
      font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", Arial, sans-serif;
    }}
    .contract-print-page {{
      width: 794px;
      min-height: 1123px;
      margin: 0 auto;
      padding: 74px 72px;
      background: #fff;
      font-size: 16px;
      line-height: 2;
    }}
    .contract-page-break {{ break-after: page; page-break-after: always; }}
    .contract-signature-result {{
      display: inline-flex;
      align-items: center;
      vertical-align: middle;
    }}
    .contract-signature-result img {{
      width: 120px;
      height: auto;
      max-height: 48px;
      object-fit: contain;
    }}
    img {{ max-width: 100%; }}
  </style>
</head>
<body>
  <main class="contract-print-page">{content or ""}</main>
</body>
</html>"""


def _contract_pdf_browser_executable() -> str | None:
    """Return a locally installed Chromium browser executable for PDF rendering."""
    from os import environ

    candidates = [
        environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE"),
        environ.get("CHROME_EXECUTABLE"),
        environ.get("EDGE_EXECUTABLE"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        str(Path.home() / "AppData/Local/Google/Chrome/Application/chrome.exe"),
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        str(Path.home() / "AppData/Local/Microsoft/Edge/Application/msedge.exe"),
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return candidate
    return None

def _render_contract_pdf_bytes(contract: CContract) -> bytes:
    """Render one C-end contract as PDF bytes with Playwright."""
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:  # pragma: no cover - depends on runtime packaging
        raise AppError("CRM-C-CONTRACT-PDF-001", "PDF\u751f\u6210\u7ec4\u4ef6\u4e0d\u53ef\u7528\uff0c\u8bf7\u8054\u7cfb\u7ba1\u7406\u5458", 500) from exc

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                headless=True,
                executable_path=_contract_pdf_browser_executable(),
                args=["--disable-dev-shm-usage", "--disable-gpu", "--no-sandbox"],
            )
            try:
                page = browser.new_page(viewport={"width": 794, "height": 1123})
                page.set_content(_contract_pdf_html(contract), wait_until="networkidle", timeout=30000)
                return page.pdf(
                    format="A4",
                    print_background=True,
                    prefer_css_page_size=True,
                    margin={"top": "0", "right": "0", "bottom": "0", "left": "0"},
                )
            finally:
                browser.close()
    except AppError:
        raise
    except Exception as exc:
        raise AppError("CRM-C-CONTRACT-PDF-002", "PDF\u6587\u4ef6\u751f\u6210\u5931\u8d25\uff0c\u8bf7\u7a0d\u540e\u91cd\u8bd5", 500) from exc


def build_c_contract_pdf_download(db: Session, contract_id: int, current_user: UnifiedUser) -> tuple[bytes, str]:
    """Build a downloadable C-end electronic contract PDF after permission checks."""
    contract = _get_c_contract_or_404(db, contract_id)
    _assert_c_contract_access(db, current_user, contract)
    _audit_target(
        "c_contract",
        contract.id,
        contract.contract_no,
        f"下载C端电子合同《{contract.contract_no}》PDF",
    )
    return _render_contract_pdf_bytes(contract), _safe_contract_pdf_filename(contract)


def build_public_c_contract_pdf_download(
    db: Session,
    token: str,
    *,
    ip: str | None = None,
    user_agent: str | None = None,
) -> tuple[bytes, str]:
    """Build a downloadable signed C-end contract PDF from a public signing token."""
    contract = _get_public_contract_by_token(db, token)
    if contract.sign_status != "SIGNED":
        raise AppError("CRM-C-CONTRACT-PUBLIC-PDF-001", "合同尚未完成签署，暂不能下载PDF", 409)
    record_c_contract_access(db, contract=contract, access_type="DOWNLOAD_PDF", ip=ip, user_agent=user_agent)
    return _render_contract_pdf_bytes(contract), _safe_contract_pdf_filename(contract)

def _signature_image_src(signature_image_url: str) -> str:
    """Return a browser-readable signature image source."""
    value = signature_image_url.strip()
    if value.startswith(("http://", "https://", "data:image/")):
        return value
    return create_private_access_url(key=value, visibility="PRIVATE", expires_seconds=3600)["url"]


def _refresh_signature_image_sources(content: str) -> str:
    """Refresh private signature image sources in public contract HTML."""
    def replace_tag(match: re.Match[str]) -> str:
        tag = match.group(0)
        key = match.group("key")
        src = _signature_image_src(key)
        if re.search(r'\ssrc="[^"]*"', tag, flags=re.I):
            tag = re.sub(r'\ssrc="[^"]*"', f' src="{src}"', tag, count=1, flags=re.I)
        else:
            tag = tag.replace("<img", f'<img src="{src}"', 1)
        signature_style = ' style="width:120px;height:auto;max-height:48px;vertical-align:middle;object-fit:contain;"'
        if re.search(r'\sstyle="[^"]*"', tag, flags=re.I):
            return re.sub(r'\sstyle="[^"]*"', signature_style, tag, count=1, flags=re.I)
        return tag.replace("<img", f"<img{signature_style}", 1)

    return re.sub(
        r'<img(?=[^>]*data-contract-signature-image="(?P<key>[^"]+)")[^>]*>',
        replace_tag,
        content or "",
        flags=re.I,
    )


def _apply_signature_to_contract_content(content: str, signature_image_url: str) -> str:
    """Return contract HTML with the handwritten signature rendered in the signature block."""
    from html import escape

    image_key = signature_image_url.strip()
    safe_url = _signature_image_src(signature_image_url)
    signature_html = (
        '<span class="contract-signature-result" style="display:inline-flex;align-items:center;vertical-align:middle;">'
        f'<img src="{safe_url}" data-contract-signature-image="{escape(image_key, quote=True)}" alt="手写签名" '
        'style="width:120px;height:auto;max-height:48px;vertical-align:middle;object-fit:contain;" />'
        "</span>"
    )
    signature_pattern = re.compile(r"\{\{\s*signatureBlock\s*\}\}")
    if signature_pattern.search(content or ""):
        return signature_pattern.sub(signature_html, content or "")
    block_pattern = re.compile(
        r"(<(?P<tag>span|div|p)[^>]*data-contract-signature-block[^>]*>)([\s\S]*?)(</(?P=tag)>)",
        flags=re.I,
    )
    if block_pattern.search(content or ""):
        return block_pattern.sub(lambda match: f"{match.group(1)}{signature_html}{match.group(4)}", content or "")
    return f"{content or ''}<p style=\"margin-top:24px;\">甲方签名：{signature_html}</p>"


def _hash_sign_token(token: str) -> str:
    """Hash a public signing token before storage."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _strip_html(value: str) -> str:
    """Return readable plain text from a small HTML fragment."""
    without_tags = re.sub(r"<[^>]+>", "", value or "")
    return re.sub(r"\s+", " ", without_tags).strip()


def _serialize_dt(value: datetime | None) -> str | None:
    """Serialize a datetime as an ISO string."""
    return value.isoformat() if value else None


def _normalize_region_codes(value: list[str] | None) -> list[str] | None:
    """Normalize region code path values for JSON storage."""
    if not value:
        return None
    codes = [str(item).strip() for item in value if str(item).strip()]
    return codes or None


def _certificate_map(db: Session, certificate_ids: set[int | None]) -> dict[int, Certificate]:
    """Return active certificates keyed by id."""
    ids = {int(item) for item in certificate_ids if item}
    if not ids:
        return {}
    return {
        item.id: item
        for item in db.query(Certificate).filter(
            Certificate.id.in_(ids),
            Certificate.is_deleted.is_(False),
        ).all()
    }


def _course_product_ids_by_certificate_filters(
    db: Session,
    *,
    certificate_id: int | None = None,
    work_type_id: int | None = None,
    work_level_id: int | None = None,
    work_direction_id: int | None = None,
) -> set[int]:
    """Return course product ids matching certificate hierarchy filters."""
    product_query = (
        db.query(CourseProduct.id)
        .join(Certificate, CourseProduct.certificate_id == Certificate.id)
        .filter(CourseProduct.is_deleted.is_(False), Certificate.is_deleted.is_(False))
    )
    if certificate_id:
        product_query = product_query.filter(CourseProduct.certificate_id == certificate_id)
    if work_type_id:
        product_query = product_query.filter(Certificate.work_type_id == work_type_id)
    if work_level_id:
        product_query = product_query.filter(Certificate.work_level_id == work_level_id)
    if work_direction_id:
        product_query = product_query.filter(Certificate.work_direction_id == work_direction_id)
    return {int(row[0]) for row in product_query.all()}


def _latest_follow_map(db: Session, lead_ids: list[int]) -> dict[int, FollowRecord]:
    """Return the latest follow record for each lead id."""
    if not lead_ids:
        return {}
    subquery = (
        db.query(
            FollowRecord.biz_id.label("biz_id"),
            func.max(FollowRecord.created_at).label("latest_created_at"),
        )
        .filter(FollowRecord.biz_type == "lead", FollowRecord.biz_id.in_(lead_ids))
        .group_by(FollowRecord.biz_id)
        .subquery()
    )
    rows = (
        db.query(FollowRecord)
        .join(
            subquery,
            and_(
                FollowRecord.biz_id == subquery.c.biz_id,
                FollowRecord.created_at == subquery.c.latest_created_at,
            ),
        )
        .filter(FollowRecord.biz_type == "lead")
        .order_by(FollowRecord.biz_id.asc(), FollowRecord.created_at.desc(), FollowRecord.id.desc())
        .all()
    )
    latest: dict[int, FollowRecord] = {}
    for row in rows:
        latest.setdefault(row.biz_id, row)
    return latest


def _resolve_certificate_name(db: Session, certificate_id: int | None) -> str | None:
    """Return the certificate display name for one selected certificate id."""
    if certificate_id is None:
        return None
    certificate = db.query(Certificate).filter(
        Certificate.id == certificate_id,
        Certificate.is_deleted.is_(False),
    ).first()
    if certificate is None:
        raise AppError("CRM-C-CERTIFICATE-NOT_FOUND-001", "意向证书不存在", 404)
    return certificate.certificate_name


def _resolve_lead_certificates(db: Session, certificate_ids: list[int] | None) -> tuple[list[int], list[str]]:
    """Validate selected lead certificate ids and return ids with display names."""
    ids: list[int] = []
    for raw_id in certificate_ids or []:
        try:
            certificate_id = int(raw_id)
        except (TypeError, ValueError):
            continue
        if certificate_id > 0 and certificate_id not in ids:
            ids.append(certificate_id)
    if not ids:
        return [], []
    rows = (
        db.query(Certificate)
        .filter(Certificate.id.in_(ids), Certificate.is_deleted.is_(False))
        .all()
    )
    certificate_map = {int(item.id): item.certificate_name for item in rows}
    missing_ids = [item for item in ids if item not in certificate_map]
    if missing_ids:
        raise AppError("CRM-C-CERTIFICATE-NOT_FOUND-001", "意向证书不存在", 404)
    return ids, [certificate_map[item] for item in ids]


def _lock_biz_no_sequence(db: Session, model, field_name: str, prefix: str) -> None:
    """Serialize one PostgreSQL daily business number sequence in the current transaction."""
    today = _today_compact()
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        lock_key_source = f"{model.__tablename__}:{field_name}:{prefix}:{today}"
        lock_key = int.from_bytes(hashlib.sha256(lock_key_source.encode("utf-8")).digest()[:8], "big", signed=True)
        db.execute(text("SELECT pg_advisory_xact_lock(:lock_key)"), {"lock_key": lock_key})


def _generate_biz_no(db: Session, model, field_name: str, prefix: str) -> str:
    """Generate one readable business number using date and daily sequence."""
    today = _today_compact()
    _lock_biz_no_sequence(db, model, field_name, prefix)
    like_pattern = f"{prefix}{today}%"
    column = getattr(model, field_name)
    latest_no = db.query(column).filter(column.like(like_pattern)).order_by(column.desc()).first()
    if latest_no and latest_no[0]:
        suffix = str(latest_no[0])[-4:]
        if suffix.isdigit():
            return f"{prefix}{today}{int(suffix) + 1:04d}"
    return f"{prefix}{today}0001"


def _create_or_update_student_from_paid_order(db: Session, order: COrder, current_user: UnifiedUser | None) -> Student:
    """Create or update the student record after one C-end order is paid."""
    snapshot = order.student_material_snapshot if isinstance(order.student_material_snapshot, dict) else {}
    customer = db.query(Customer).filter(Customer.id == order.customer_id, Customer.is_deleted.is_(False)).first()
    normalized_phone = _normalize_phone(order.phone) or order.phone
    if not normalized_phone:
        raise AppError("CRM-C-DEAL-PAY-STUDENT-001", "订单缺少手机号，无法创建学员", 400)
    id_card_no = _normalize_text(snapshot.get("idCardNo"))
    if order.student_id:
        student = db.query(Student).filter(Student.id == order.student_id, Student.is_deleted.is_(False)).first()
        if student is None:
            raise AppError("CRM-C-DEAL-PAY-STUDENT-002", "订单绑定的学员不存在，无法更新学员", 400)
    else:
        phone_student, id_card_student = _find_student_by_phone_or_id_card(db, normalized_phone, id_card_no)
        if phone_student and id_card_student and phone_student.id != id_card_student.id:
            raise AppError("CRM-C-DEAL-PAY-STUDENT-003", "订单手机号和身份证号分别匹配到不同学员，无法自动建档", 409)
        student = phone_student or id_card_student
    now = datetime.now(UTC)
    if student is None:
        operator_id = current_user.id if current_user else (order.created_by or 1)
        student = Student(
            student_no=_generate_biz_no(db, Student, "student_no", "STU"),
            student_name=order.customer_name,
            phone=normalized_phone,
            id_card_no=id_card_no,
            gender=_student_gender_code(snapshot.get("sex")),
            education_level=_normalize_text(customer.education if customer else None),
            region=snapshot.get("studentRegionTypeLabel"),
            is_employed=bool(snapshot.get("isEmployed")),
            contact_address=None,
            student_status="ACTIVE",
            latest_order_id=order.id,
            first_enrolled_at=now,
            last_enrolled_at=now,
            order_count=1,
            owner_id=order.owner_id,
            recruiter_id=operator_id,
            source_owner_id=order.owner_id,
            source_type="CRM_C_SKU_PURCHASE" if order.source_type == "SKU_SINGLE_PURCHASE" else "CRM_C_DEAL",
            source_detail=order.order_no,
            created_by=operator_id,
            updated_by=operator_id,
            remark=f"订单支付创建学员；在职：{snapshot.get('isEmployedLabel', '-')}",
        )
        db.add(student)
        db.flush()
        return student
    already_counted = student.latest_order_id == order.id
    student.student_name = order.customer_name or student.student_name
    student.id_card_no = _normalize_text(snapshot.get("idCardNo")) or student.id_card_no
    student.gender = _student_gender_code(snapshot.get("sex")) if snapshot.get("sex") is not None else student.gender
    student.education_level = _normalize_text(customer.education if customer else None) or student.education_level
    student.region = snapshot.get("studentRegionTypeLabel") or student.region
    student.is_employed = snapshot.get("isEmployed") if snapshot.get("isEmployed") is not None else student.is_employed
    student.latest_order_id = order.id
    student.last_enrolled_at = now
    student.order_count = (student.order_count or 0) + (0 if already_counted else 1)
    student.owner_id = student.owner_id or order.owner_id
    student.source_owner_id = student.source_owner_id or order.owner_id
    student.updated_by = current_user.id if current_user else (order.updated_by or order.created_by or 1)
    db.add(student)
    db.flush()
    return student


def create_or_bind_student_from_free_service_order(db: Session, order: COrder, current_user: UnifiedUser | None) -> Student:
    """Create or bind the student after a free service order is approved."""
    student = ensure_c_order_effective_side_effects(db, order, current_user, source="FREE_SERVICE_APPROVED")
    if student is None:
        raise AppError("CRM-C-DEAL-FREE-SERVICE-EFFECTIVE-001", "免费服务订单尚未生效，无法创建学员", 400)
    return student


def _should_apply_c_order_effective_side_effects(order: COrder) -> bool:
    """Return whether one C-end order has reached the effective business state."""
    if order.is_deleted:
        return False
    if order.order_effect_status != "VALID":
        return False
    if order.payment_status == "PAID":
        return True
    if order.payment_status == "FREE_SERVICE" and order.free_service_approval_status == "APPROVED":
        return True
    if order.service_first and order.service_first_approval_status == "APPROVED":
        return True
    return False


def _order_has_unapproved_low_price_approval(
    db: Session,
    order_id: int | None,
    *,
    exclude_instance_id: int | None = None,
) -> bool:
    """Return whether one order has a low-price approval that is not approved yet."""
    if not order_id:
        return False
    from app.models.approval import ApprovalInstance

    direct_rows = (
        db.query(ApprovalInstance.id, ApprovalInstance.status, ApprovalInstance.created_at)
        .filter(
            ApprovalInstance.biz_type == "crm_c_order_low_price",
            ApprovalInstance.biz_id == order_id,
            ApprovalInstance.is_deleted.is_(False),
        )
        .all()
    )
    candidates: list[tuple[Any, int, str]] = []
    for instance_id, status, created_at in direct_rows:
        if exclude_instance_id is not None and instance_id <= exclude_instance_id:
            continue
        candidates.append((created_at, instance_id, status))
    batch_rows = (
        db.query(ApprovalInstance.id, ApprovalInstance.status, ApprovalInstance.snapshot_json, ApprovalInstance.created_at)
        .filter(
            ApprovalInstance.biz_type == "crm_c_order_low_price",
            ApprovalInstance.is_deleted.is_(False),
        )
        .all()
    )
    for instance_id, status, snapshot_json, created_at in batch_rows:
        if exclude_instance_id is not None and instance_id <= exclude_instance_id:
            continue
        snapshot = snapshot_json if isinstance(snapshot_json, dict) else {}
        raw_order_ids = snapshot.get("orderIds") or []
        if not isinstance(raw_order_ids, list):
            continue
        for raw_order_id in raw_order_ids:
            try:
                if int(raw_order_id) == int(order_id):
                    candidates.append((created_at, instance_id, status))
                    break
            except (TypeError, ValueError):
                continue
    if not candidates:
        return False
    latest = max(candidates, key=lambda item: (item[0], item[1]))
    return latest[2] != "APPROVED"


def sync_c_order_low_price_effect_status(
    db: Session,
    order: COrder,
    *,
    approved_low_price_instance_id: int | None = None,
) -> bool:
    """Sync order effective status with low-price approval state and return whether it is effective."""
    low_price_reasons = {
        LOW_PRICE_PENDING_EFFECT_REASON,
        LOW_PRICE_REJECTED_EFFECT_REASON,
        LOW_PRICE_CANCELED_EFFECT_REASON,
    }
    if order.order_effect_status == "INVALID" and order.order_effect_reason not in low_price_reasons:
        return False
    if _order_has_unapproved_low_price_approval(db, order.id, exclude_instance_id=approved_low_price_instance_id):
        order.order_effect_status = "PENDING_APPROVAL"
        order.order_effect_reason = LOW_PRICE_PENDING_EFFECT_REASON
        db.add(order)
        return False
    order.order_effect_status = "VALID"
    if order.order_effect_reason in low_price_reasons:
        order.order_effect_reason = None
    db.add(order)
    return True


def ensure_c_order_effective_side_effects(
    db: Session,
    order: COrder,
    current_user: UnifiedUser | None,
    *,
    source: str,
    approved_low_price_instance_id: int | None = None,
) -> Student | None:
    """Apply student binding, supplier hook and auto class assignment after an order becomes effective."""
    sync_c_order_low_price_effect_status(
        db,
        order,
        approved_low_price_instance_id=approved_low_price_instance_id,
    )
    if not _should_apply_c_order_effective_side_effects(order):
        return None
    student = _create_or_update_student_from_paid_order(db, order, current_user)
    order.student_id = student.id
    order.updated_by = current_user.id if current_user else (order.updated_by or order.created_by or 1)
    db.add(order)
    db.flush()
    if order.source_type == "SKU_SINGLE_PURCHASE":
        sync_order_sku_item_payments(db, order)
        db.flush()
        return student

    from app.services.supplier_finance import create_supplier_expense_for_order

    create_supplier_expense_for_order(db, order, current_user)
    from app.services.booking import trigger_auto_class_assignment_for_order

    trigger_auto_class_assignment_for_order(db, order, current_user, source=source)
    from app.services.booking import ensure_order_booking_entitlement

    ensure_order_booking_entitlement(db, order, current_user.id if current_user else (order.updated_by or order.created_by or 1))
    db.flush()
    return student


def _cancel_running_c_order_low_price_approval(
    db: Session,
    order: COrder,
    operator: UnifiedUser | None,
) -> int | None:
    """Cancel the running low-price approval bound to one canceled C-end order."""
    if operator is None:
        return None
    from app.models.approval import ApprovalInstance
    from app.services.approval_engine import cancel_approval_instance

    instance = (
        db.query(ApprovalInstance)
        .filter(
            ApprovalInstance.biz_type == "crm_c_order_low_price",
            ApprovalInstance.biz_id == order.id,
            ApprovalInstance.status == "RUNNING",
            ApprovalInstance.is_deleted.is_(False),
        )
        .order_by(ApprovalInstance.created_at.desc(), ApprovalInstance.id.desc())
        .first()
    )
    if instance is None:
        return None
    canceled = cancel_approval_instance(
        db,
        instance_id=instance.id,
        comment=f"订单取消自动撤回审批，订单号：{order.order_no}",
        operator=operator,
        force=True,
    )
    return canceled.id


def _serialize_jsonish(value: object | None) -> object | None:
    """Decode JSON strings while preserving non-JSON values."""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def _option_label_map(db: Session) -> dict[str, dict[str, str]]:
    """Return field option labels keyed by field code and value."""
    rows = (
        db.query(FieldDefinition.field_code, FieldOption.option_value, FieldOption.option_label)
        .join(FieldOption, FieldOption.field_definition_id == FieldDefinition.id)
        .filter(FieldDefinition.is_deleted.is_(False), FieldOption.is_deleted.is_(False))
        .all()
    )
    mapping: dict[str, dict[str, str]] = {}
    for field_code, option_value, option_label in rows:
        mapping.setdefault(field_code, {})[str(option_value)] = option_label
    for field_code, options in CODE_FIXED_OPTIONS.items():
        mapping.setdefault(field_code, {})
        mapping[field_code].update({item["value"]: item["label"] for item in options})
    return mapping


def _label(labels: dict[str, dict[str, str]], field_code: str, value: str | None) -> str | None:
    """Return one localized option label."""
    if value is None:
        return None
    return labels.get(field_code, {}).get(str(value), value)


def _apply_related_scope(query, owner_column, created_by_column, visible_user_ids: set[int] | None):
    """Apply related-user data permission to a query."""
    if visible_user_ids is None:
        return query
    if not visible_user_ids:
        return query.filter(owner_column.in_([-1]))
    sorted_ids = sorted(visible_user_ids)
    return query.filter(or_(owner_column.in_(sorted_ids), created_by_column.in_(sorted_ids)))


def _assert_related_access(
    *,
    db: Session,
    current_user: UnifiedUser,
    module: str,
    owner_id: int | None,
    created_by: int | None,
) -> None:
    """Ensure the current user can access one related CRM record."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, module)
    if visible_user_ids is None:
        return
    if {candidate for candidate in [owner_id, created_by] if candidate is not None} & visible_user_ids:
        return
    raise AppError("AUTH-FORBIDDEN-003", "当前数据无权限访问", 403)


def _get_lead_or_404(db: Session, lead_id: int) -> Lead:
    """Return one active lead or raise an error."""
    item = db.query(Lead).filter(Lead.id == lead_id, Lead.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("CRM-C-LEAD-NOT_FOUND-001", "线索不存在", 404)
    return item


def _get_customer_or_404(db: Session, customer_id: int) -> Customer:
    """Return one active customer or raise an error."""
    item = db.query(Customer).filter(Customer.id == customer_id, Customer.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("CRM-C-CUSTOMER-NOT_FOUND-001", "客户不存在", 404)
    return item


def _get_c_order_or_404(db: Session, order_id: int) -> COrder:
    """Return one active C-end order or raise an error."""
    item = _c_order_query(db).filter(COrder.id == order_id, COrder.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("CRM-C-ORDER-NOT_FOUND-001", "成交订单不存在", 404)
    return item


def _c_order_query(db: Session):
    """Return a C-end order query limited to columns that exist in the current database."""
    columns = _c_order_existing_columns(db)
    if columns:
        return db.query(COrder).options(load_only(*columns))
    return db.query(COrder)


def _get_c_contract_or_404(db: Session, contract_id: int) -> CContract:
    """Return one active C-end contract or raise an error."""
    item = db.query(CContract).filter(CContract.id == contract_id, CContract.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("CRM-C-CONTRACT-NOT_FOUND-001", "C端合同不存在", 404)
    return item


def _get_or_create_default_c_template(db: Session, current_user: UnifiedUser | None = None) -> CContractTemplate:
    """Return the default C-end electronic contract template."""
    item = (
        db.query(CContractTemplate)
        .filter(CContractTemplate.is_default.is_(True), CContractTemplate.is_deleted.is_(False))
        .order_by(CContractTemplate.id.asc())
        .first()
    )
    if item is not None:
        return item
    operator_id = current_user.id if current_user else 1
    item = CContractTemplate(
        template_code="DEFAULT_C_E_SIGN",
        template_name="C端培训电子合同默认模板",
        content=DEFAULT_C_CONTRACT_TEMPLATE_HTML,
        variables_schema=DEFAULT_C_CONTRACT_VARIABLES,
        version_no="v1.0",
        published_at=_now_iso(),
        is_default=True,
        status="ACTIVE",
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(item)
    db.flush()
    return item


def _get_c_contract_template_or_404(db: Session, template_id: int) -> CContractTemplate:
    """Return one active C-end contract template or raise an error."""
    item = (
        db.query(CContractTemplate)
        .filter(CContractTemplate.id == template_id, CContractTemplate.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("CRM-C-CONTRACT-TEMPLATE-NOT_FOUND-001", "合同模板不存在", 404)
    return item


def _get_or_create_rule(db: Session) -> CrmLeadRule:
    """Return the global lead rule row, creating it if missing."""
    item = db.query(CrmLeadRule).filter(CrmLeadRule.rule_key == "GLOBAL").first()
    if item is not None:
        return item
    item = CrmLeadRule(
        rule_key="GLOBAL",
        auto_assign_enabled=False,
        auto_assign_strategy="ROUND_ROBIN",
        recycle_enabled=True,
        no_follow_recycle_days=7,
        no_follow_recycle_reason="超期未跟进自动回收",
        max_claim_per_day=20,
        max_owned_leads=200,
        claim_cooldown_minutes=0,
        notify_enabled=True,
        notify_before_minutes=30,
        status="ACTIVE",
        created_by=1,
        updated_by=1,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    _audit_target("crm_c_lead", item.id, item.lead_name, f"新增线索【{item.lead_name}】")
    return item


def _list_owner_options_for_module(db: Session, current_user: UnifiedUser, module: str) -> tuple[dict, list[dict]]:
    """Return selectable owner users for one C-end CRM module."""
    scope, visible_user_ids = _get_scope_user_ids(db, current_user, module)
    query = db.query(UnifiedUser.id, UnifiedUser.real_name).filter(
        UnifiedUser.is_deleted.is_(False),
        UnifiedUser.status == "ACTIVE",
    )
    if visible_user_ids is not None:
        query = query.filter(UnifiedUser.id.in_(sorted(visible_user_ids or {current_user.id})))
    users = query.order_by(UnifiedUser.real_name.asc(), UnifiedUser.id.asc()).all()
    return scope, [{"id": item[0], "name": item[1]} for item in users]


def list_c_crm_meta_options(db: Session, current_user: UnifiedUser) -> dict:
    """Return C-end CRM owner options and current data-scope hints."""
    lead_scope, lead_users = _list_owner_options_for_module(db, current_user, CRM_C_SCOPE_MODULES["lead"])
    customer_scope, customer_users = _list_owner_options_for_module(db, current_user, CRM_C_SCOPE_MODULES["customer"])
    return {
        "currentUser": {"id": current_user.id, "name": current_user.real_name},
        "leadOwnerScopeType": lead_scope["type"],
        "customerOwnerScopeType": customer_scope["type"],
        "leadUsers": lead_users,
        "customerUsers": customer_users,
    }


def _assert_owner_selectable(visible_user_ids: set[int] | None, owner_id: int | None) -> None:
    """Ensure a selected owner belongs to the current user's visible owner set."""
    if owner_id is None or visible_user_ids is None:
        return
    if owner_id not in visible_user_ids:
        raise AppError("CRM-C-OWNER-FORBIDDEN-001", "负责人不在当前可管理范围内", 403)


def _resolve_lead_owner_for_payload(
    db: Session,
    current_user: UnifiedUser,
    requested_owner_id: int | None,
) -> tuple[int | None, dict]:
    """Resolve C-end lead owner from payload and data scope."""
    scope, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["lead"])
    owner_id = current_user.id if requested_owner_id is None and scope["type"] == "SELF" else requested_owner_id
    _assert_owner_selectable(visible_user_ids, owner_id)
    return owner_id, scope


def _resolve_customer_owner_for_payload(
    db: Session,
    current_user: UnifiedUser,
    requested_owner_id: int | None,
) -> int:
    """Resolve C-end customer owner from payload and data scope."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["customer"])
    owner_id = requested_owner_id or current_user.id
    _assert_owner_selectable(visible_user_ids, owner_id)
    return owner_id


def serialize_c_lead(
    item: Lead,
    labels: dict[str, dict[str, str]] | None = None,
    owner_name: str | None = None,
    certificate: Certificate | None = None,
    latest_follow_record: FollowRecord | None = None,
) -> dict:
    """Serialize one C-end lead for API responses."""
    labels = labels or {}
    latest_follow_payload = serialize_follow_record(latest_follow_record) if latest_follow_record else None
    deal_status = "DEAL" if _is_deal_lead(item) else "PENDING_DEAL"
    return {
        "id": item.id,
        "legacyId": item.legacy_id,
        "leadName": item.lead_name,
        "phone": item.phone,
        "sex": item.sex,
        "age": item.age,
        "education": item.education,
        "wechat": item.wechat,
        "customerType": item.customer_type,
        "city": item.city,
        "phoneLocation": item.phone_location,
        "address": item.address,
        "qq": item.qq,
        "email": item.email,
        "companyName": item.company_name,
        "certificateId": item.certificate_id,
        "certificateName": certificate.certificate_name if certificate else item.profession,
        "certificateIds": item.certificate_ids or ([item.certificate_id] if item.certificate_id else []),
        "certificateNames": item.profession.split("、") if item.profession else [],
        "profession": item.profession,
        "clueLevel": item.clue_level,
        "sourceCode": item.source_code,
        "channel": item.channel,
        "channelDetail": item.channel_detail,
        "stage": item.stage,
        "ownerId": item.owner_id,
        "ownerName": owner_name,
        "assignStatus": item.assign_status,
        "assignCount": item.assign_count,
        "assignTime": item.assign_time,
        "intentionLevel": item.intention_level,
        "inPublicPool": item.in_public_pool,
        "poolMethod": item.pool_method,
        "lastPoolTime": item.last_pool_time,
        "returnReason": item.return_reason,
        "receiveCount": item.receive_count,
        "recycleCount": item.recycle_count,
        "conversionStatus": item.conversion_status,
        "status": item.status,
        "dealStatus": deal_status,
        "dealStatusLabel": "已成交线索" if deal_status == "DEAL" else "未成交线索",
        "followStatus": item.follow_status,
        "followCount": item.follow_count,
        "mediaSource": item.media_source,
        "tags": item.tags or [],
        "adInfo": item.ad_info or {},
        "lastFollowTime": item.last_follow_time,
        "latestFollowRecord": latest_follow_payload,
        "nextFollowTime": item.next_follow_time,
        "reminderContent": item.reminder_content,
        "convertedCustomerId": item.converted_customer_id,
        "convertedAt": item.converted_at,
        "remark": item.remark,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def serialize_c_customer(
    item: Customer,
    labels: dict[str, dict[str, str]] | None = None,
    owner_name: str | None = None,
) -> dict:
    """Serialize one C-end customer for API responses."""
    labels = labels or {}
    return {
        "id": item.id,
        "legacyId": item.legacy_id,
        "customerName": item.customer_name,
        "customerType": item.customer_type,
        "ownerId": item.owner_id,
        "ownerName": owner_name,
        "phone": item.phone,
        "idCardNo": item.id_card_no,
        "sex": item.sex,
        "age": item.age,
        "wechat": item.wechat,
        "city": item.city,
        "phoneLocation": item.phone_location,
        "address": item.address,
        "qq": item.qq,
        "email": item.email,
        "companyName": item.company_name,
        "education": item.education,
        "lifecycleStage": item.lifecycle_stage,
        "tags": item.tags or [],
        "lastFollowTime": item.last_follow_time,
        "nextFollowTime": item.next_follow_time,
        "status": item.status,
        "sourceCode": item.source_code,
        "remark": item.remark,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def _build_c_lead_export_row(item: dict, labels: dict[str, dict[str, str]]) -> dict[str, object]:
    """Return one C-end lead row with Chinese CSV headers."""
    latest_follow = item.get("latestFollowRecord") if isinstance(item.get("latestFollowRecord"), dict) else {}
    channel_value = item.get("channel") or item.get("sourceCode")
    return {
        "线索ID": f"X{int(item.get('id') or 0):06d}",
        "客户姓名": _export_text(item.get("leadName")),
        "联系电话": _export_text(item.get("phone")),
        "性别": _label(labels, "SEX", item.get("sex")),
        "年龄": _export_text(item.get("age")),
        "学历": _label(labels, "EDUCATION", item.get("education")),
        "微信": _export_text(item.get("wechat")),
        "所在城市": _export_region(item.get("city")),
        "来源渠道": _label(labels, "CLUE_CHANNEL", channel_value),
        "渠道明细": _export_text(item.get("channelDetail")),
        "阶段": _label(labels, "CLUE_STAGE", item.get("stage")),
        "负责人": _export_text(item.get("ownerName")),
        "分配状态": _export_text(item.get("assignStatus")),
        "跟进状态": _label(labels, "FOLLOW_STATUS", item.get("followStatus")),
        "成交状态": _export_text(item.get("dealStatusLabel")),
        "意向证书": _export_text(item.get("profession") or item.get("certificateName")),
        "线索标签": _export_tags(item.get("tags")),
        "最近跟进时间": _export_text(item.get("lastFollowTime")),
        "最新跟进内容": _export_text(latest_follow.get("content")),
        "下次跟进时间": _export_text(item.get("nextFollowTime")),
        "创建时间": _export_text(item.get("createdAt")),
        "备注": _export_text(item.get("remark")),
    }


def _build_c_customer_export_row(item: dict, labels: dict[str, dict[str, str]]) -> dict[str, object]:
    """Return one C-end customer row with Chinese CSV headers."""
    return {
        "客户ID": f"K{int(item.get('id') or 0):06d}",
        "客户姓名": _export_text(item.get("customerName")),
        "手机号": _export_text(item.get("phone")),
        "身份证号": _export_text(item.get("idCardNo")),
        "微信": _export_text(item.get("wechat")),
        "负责人": _export_text(item.get("ownerName")),
        "客户状态": _label(labels, "CUSTOMER_STATUS", item.get("status")),
        "学历": _label(labels, "EDUCATION", item.get("education")),
        "客户标签": _export_tags(item.get("tags")),
        "所在城市": _export_region(item.get("city")),
        "来源": _export_text(item.get("sourceCode")),
        "最近跟进": _export_text(item.get("lastFollowTime")),
        "下次跟进": _export_text(item.get("nextFollowTime")),
        "创建时间": _export_text(item.get("createdAt")),
        "备注": _export_text(item.get("remark")),
    }


def _build_c_order_export_row(item: dict, labels: dict[str, dict[str, str]]) -> dict[str, object]:
    """Return one C-end deal order row with Chinese CSV headers."""
    latest_approval = item.get("latestApproval") if isinstance(item.get("latestApproval"), dict) else {}
    return {
        "订单编号": _export_text(item.get("orderNo")),
        "客户姓名": _export_text(item.get("customerName")),
        "手机号": _export_text(item.get("phone")),
        "身份证号": _export_text(item.get("idCardNo")),
        "报名项目": _export_text(item.get("productName")),
        "证书": _export_text(item.get("certificateName")),
        "成交金额": _export_text(item.get("amount")),
        "已收金额": _export_text(item.get("paidAmount")),
        "已退金额": _export_text(item.get("refundedAmount")),
        "订单状态": _label(labels, "C_ORDER_STATUS", item.get("status")),
        "支付状态": _label(labels, "C_PAYMENT_STATUS", item.get("paymentStatus")),
        "支付方式": _label(labels, "DEAL_PAY_METHOD", item.get("dealPayMethod")),
        "开票状态": _label(labels, "C_INVOICE_STATUS", item.get("invoiceStatus")),
        "已开票金额": _export_text(item.get("issuedInvoiceAmount")),
        "审批中开票金额": _export_text(item.get("approvingInvoiceAmount")),
        "成交渠道": _export_text(item.get("channelName")),
        "成交站点": _export_text(item.get("siteName")),
        "所属公司": _export_text(item.get("companyName")),
        "负责人": _export_text(item.get("ownerName")),
        "支付时间": _export_text(item.get("paidAt")),
        "合同编号": _export_text(item.get("contractNo")),
        "合同状态": _label(labels, "C_CONTRACT_STATUS", item.get("contractStatus")),
        "签署状态": _label(labels, "C_SIGN_STATUS", item.get("signStatus")),
        "最新审批": _export_text(latest_approval.get("bizTypeLabel")),
        "审批状态": _export_text(latest_approval.get("status")),
        "创建时间": _export_text(item.get("createdAt")),
        "备注": _export_text(item.get("remark")),
    }


def serialize_assignment_record(item: LeadAssignmentRecord, lead: Lead | None = None) -> dict:
    """Serialize one lead assignment operation record."""
    return {
        "id": item.id,
        "legacyId": item.legacy_id,
        "leadId": item.lead_id,
        "leadName": lead.lead_name if lead else None,
        "actionType": item.action_type,
        "fromOwnerId": item.from_owner_id,
        "toOwnerId": item.to_owner_id,
        "reason": item.reason,
        "content": item.content,
        "operatorId": item.operator_id,
        "operatorName": item.operator_name,
        "createdAt": _serialize_timestamp(item.created_at),
    }


def serialize_related_student(item: Student, owner_name: str | None = None) -> dict:
    """Serialize one related student summary for CRM detail pages."""
    return {
        "id": item.id,
        "studentNo": item.student_no,
        "studentName": item.student_name,
        "phone": item.phone,
        "idCardNo": item.id_card_no,
        "gender": item.gender,
        "region": item.region,
        "isEmployed": item.is_employed,
        "studentStatus": item.student_status,
        "latestOrderId": item.latest_order_id,
        "ownerId": item.owner_id,
        "ownerName": owner_name,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def serialize_c_order(
    item: COrder,
    contract: CContract | None = None,
    owner_name: str | None = None,
    product_detail: dict | None = None,
    fee_items: list[dict] | None = None,
    channel: SystemOrderChannel | None = None,
    db: Session | None = None,
    invoice_summary: dict[str, Decimal | bool] | None = None,
    payment_subject: dict[str, Any] | None = None,
    use_preloaded_payment_subject: bool = False,
    head_teacher: dict[str, Any] | None = None,
    use_preloaded_head_teacher: bool = False,
    sku_items: list[dict] | None = None,
) -> dict:
    """Serialize one C-end deal order."""
    issued_invoice_amount = _decimal_money(invoice_summary.get("issuedInvoiceAmount")) if invoice_summary else _order_effective_invoice_amount(db, item.id)
    approving_invoice_amount = _decimal_money(invoice_summary.get("approvingInvoiceAmount")) if invoice_summary else _order_approving_invoice_amount(db, item.id)
    paid_amount = _decimal_money(item.paid_amount)
    invoice_status = _derive_c_order_invoice_status(
        item.invoice_status if item.invoice_status not in {None, "", "NONE"} else None,
        paid_amount,
        issued_invoice_amount,
        approving_invoice_amount,
    )
    available_invoice_amount = max(
        paid_amount - issued_invoice_amount - approving_invoice_amount,
        Decimal("0.00"),
    )
    student_snapshot = item.student_material_snapshot if isinstance(item.student_material_snapshot, dict) else {}
    payment_subject_id = item.payment_business_subject_id
    payment_subject_name = item.payment_business_subject_name
    payment_subject_snapshot = item.payment_business_subject_snapshot
    if payment_subject:
        payment_subject_id = payment_subject_id or payment_subject.get("paymentBusinessSubjectId")
        payment_subject_name = payment_subject_name or payment_subject.get("paymentBusinessSubjectName")
        payment_subject_snapshot = payment_subject_snapshot or payment_subject.get("paymentBusinessSubjectSnapshot")
    elif not use_preloaded_payment_subject and (payment_subject_id is None or payment_subject_name is None or payment_subject_snapshot is None) and db is not None:
        payment_order = (
            db.query(CPaymentOrder)
            .filter(CPaymentOrder.order_id == item.id)
            .order_by(CPaymentOrder.paid_at.desc().nullslast(), CPaymentOrder.id.desc())
            .first()
        )
        if payment_order is not None:
            payment_subject_id = payment_subject_id or _payment_order_subject_id(db, payment_order)
            payment_subject_name = payment_subject_name or payment_order.business_subject_name
            payment_subject_snapshot = payment_subject_snapshot or payment_order.business_subject_snapshot
    if not use_preloaded_head_teacher:
        head_teacher = _c_order_head_teacher(db, item)
    if sku_items is None and db is not None and item.source_type == "SKU_SINGLE_PURCHASE":
        sku_items = serialize_order_sku_items(db, item.id)
    return {
        "id": item.id,
        "orderNo": item.order_no,
        "customerId": item.customer_id,
        "leadId": item.lead_id,
        "studentId": item.student_id,
        "ownerId": item.owner_id,
        "ownerName": owner_name,
        "companyId": item.company_id,
        "companyName": item.company_name_snapshot,
        "siteId": item.site_id,
        "siteName": item.site_name_snapshot,
        "customerName": item.customer_name,
        "phone": item.phone,
        "idCardNo": _normalize_text(student_snapshot.get("idCardNo")),
        "productId": item.product_id,
        "productName": item.product_name,
        "channelId": item.channel_id,
        "channelName": channel.channel_name if channel else None,
        "channelType": channel.channel_type if channel else None,
        "channelAssignedAt": item.channel_assigned_at.isoformat() if item.channel_assigned_at else None,
        "channelAssignedBy": item.channel_assigned_by,
        "supplierId": item.supplier_id,
        "supplierProductPriceId": item.supplier_product_price_id,
        "supplierNameSnapshot": item.supplier_name_snapshot,
        "supplierProductNameSnapshot": item.supplier_product_name_snapshot,
        "supplierPriceSnapshot": _money(item.supplier_price_snapshot),
        "supplierPriceUnitSnapshot": item.supplier_price_unit_snapshot,
        "supplierBoundAt": item.supplier_bound_at.isoformat() if item.supplier_bound_at else None,
        "supplierBoundBy": item.supplier_bound_by,
        "courseName": item.course_name,
        "certificateType": item.certificate_type,
        "certificateId": item.certificate_id,
        "certificateName": item.certificate_name,
        "productDetail": product_detail,
        "feeItems": fee_items or [],
        "skuItems": sku_items or [],
        "amount": _money(item.amount),
        "paidAmount": _money(item.paid_amount),
        "depositEnabled": bool(getattr(item, "deposit_enabled", False)),
        "depositAmount": _money(getattr(item, "deposit_amount", None)) if getattr(item, "deposit_amount", None) is not None else None,
        "revenueAmount": _money(item.revenue_amount) if getattr(item, "revenue_amount", None) is not None else None,
        "commissionBaseAmount": _money(item.commission_base_amount) if getattr(item, "commission_base_amount", None) is not None else None,
        "refundedAmount": _money(item.__dict__.get("refunded_amount", 0)),
        "paymentStatus": item.payment_status,
        "status": item.status,
        "dealPayMethod": item.deal_pay_method,
        "paymentBusinessSubjectId": payment_subject_id,
        "paymentBusinessSubjectName": payment_subject_name,
        "paymentBusinessSubjectSnapshot": payment_subject_snapshot,
        "receiptAccountId": item.receipt_account_id,
        "receiptAccountSnapshot": item.receipt_account_snapshot,
        "fundLedgerId": item.fund_ledger_id,
        "fundLedgerApprovalStatus": item.fund_ledger_approval_status,
        "fundLedgerApprovalInstanceId": item.fund_ledger_approval_instance_id,
        "fundLedgerSnapshot": item.fund_ledger_snapshot,
        "freeServiceApprovalStatus": item.free_service_approval_status,
        "freeServiceApprovalInstanceId": item.free_service_approval_instance_id,
        "serviceFirst": item.service_first,
        "serviceFirstApprovalStatus": item.service_first_approval_status,
        "serviceFirstApprovalInstanceId": item.service_first_approval_instance_id,
        "serviceFirstApprovedAt": _serialize_timestamp(item.service_first_approved_at),
        "serviceFirstReason": item.service_first_reason,
        "refundStatus": item.refund_status,
        "invoiceStatus": invoice_status,
        "issuedInvoiceAmount": _money(issued_invoice_amount),
        "approvingInvoiceAmount": _money(approving_invoice_amount),
        "availableInvoiceAmount": _money(available_invoice_amount),
        "orderEffectStatus": item.__dict__.get("order_effect_status", "VALID"),
        "orderEffectReason": item.__dict__.get("order_effect_reason"),
        "expireAt": _serialize_timestamp(item.expire_at),
        "canceledAt": _serialize_timestamp(item.canceled_at),
        "cancelReason": item.cancel_reason,
        "sourceType": item.source_type,
        "sourceId": item.source_id,
        "contractId": contract.id if contract else None,
        "contractNo": contract.contract_no if contract else None,
        "contractStatus": contract.status if contract else None,
        "signStatus": contract.sign_status if contract else None,
        "remark": item.remark,
        "paidAt": item.paid_at,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
        "headTeacher": head_teacher,
    }


def serialize_order_sku_item(item: COrderSkuItem) -> dict[str, Any]:
    """Serialize one order SKU snapshot item."""
    return {
        "id": item.id,
        "orderId": item.order_id,
        "skuId": item.sku_id,
        "skuCode": item.sku_code_snapshot,
        "skuName": item.sku_name_snapshot,
        "category": item.category_snapshot,
        "certificateId": item.certificate_id,
        "certificateName": item.certificate_name_snapshot,
        "deliveryTemplate": item.delivery_template_snapshot,
        "activationRuleType": item.activation_rule_type_snapshot,
        "activationRule": item.activation_rule_snapshot,
        "resourceRefs": item.resource_refs_snapshot or [],
        "quantity": item.quantity,
        "unitPrice": _money(item.unit_price),
        "amount": _money(item.amount),
        "paidAmount": _money(item.paid_amount),
        "refundedAmount": _money(item.refunded_amount),
        "entitlementStatus": item.entitlement_status,
        "activatedAt": _serialize_timestamp(item.activated_at),
        "status": item.status,
        "snapshot": item.snapshot_json or {},
    }


def serialize_order_sku_items(db: Session, order_id: int) -> list[dict[str, Any]]:
    """Return serialized SKU snapshot rows for one order."""
    rows = (
        db.query(COrderSkuItem)
        .filter(COrderSkuItem.order_id == order_id, COrderSkuItem.is_deleted.is_(False))
        .order_by(COrderSkuItem.id.asc())
        .all()
    )
    return [serialize_order_sku_item(row) for row in rows]


def serialize_related_sku_purchase_items(db: Session, source_order_id: int) -> list[dict[str, Any]]:
    """Return SKU snapshot rows from standalone purchases linked to one source order."""
    rows = (
        db.query(COrderSkuItem, COrder)
        .join(COrder, COrderSkuItem.order_id == COrder.id)
        .filter(
            COrder.source_type == "SKU_SINGLE_PURCHASE",
            COrder.source_id == source_order_id,
            COrder.status.notin_(("CANCELLED", "CANCELED")),
            COrder.payment_status.notin_(("CANCELLED", "CANCELED")),
            COrder.is_deleted.is_(False),
            COrderSkuItem.is_deleted.is_(False),
        )
        .order_by(COrder.created_at.desc().nullslast(), COrder.id.desc(), COrderSkuItem.id.asc())
        .all()
    )
    items: list[dict[str, Any]] = []
    for sku_item, order in rows:
        item = serialize_order_sku_item(sku_item)
        item.update(
            {
                "purchaseOrderId": order.id,
                "purchaseOrderNo": order.order_no,
                "purchaseOrderStatus": order.status,
                "purchasePaymentStatus": order.payment_status,
                "purchaseCreatedAt": _serialize_timestamp(order.created_at),
            }
        )
        items.append(item)
    return items


def _c_order_head_teacher(db: Session | None, item: COrder) -> dict[str, Any] | None:
    """Return the assigned class head teacher contact for one order."""
    if db is None:
        return None
    teacher_id = item.teacher_id
    teacher_name: str | None = None
    if item.teaching_class_id is not None:
        education_class = (
            db.query(EducationClass)
            .filter(
                EducationClass.id == item.teaching_class_id,
                EducationClass.is_deleted.is_(False),
            )
            .first()
        )
        if education_class is not None:
            teacher_id = teacher_id or education_class.head_teacher_id
            teacher_name = education_class.head_teacher_name
    if teacher_id is None:
        return None
    teacher = (
        db.query(UnifiedUser)
        .filter(UnifiedUser.id == teacher_id, UnifiedUser.is_deleted.is_(False), UnifiedUser.status == "ACTIVE")
        .first()
    )
    profile = (
        db.query(UnifiedUserWechatProfile)
        .filter(UnifiedUserWechatProfile.user_id == teacher_id)
        .first()
    )
    return {
        "id": teacher_id,
        "name": teacher_name or (teacher.real_name if teacher else None) or (teacher.username if teacher else None),
        "phone": teacher.phone if teacher else None,
        "wechat": profile.wechat if profile else None,
        "wechatQrCodeUrl": profile.wechat_qr_code_url if profile else None,
    }


def _c_order_student_id_card_no(item: COrder, student_id_card_map: dict[int, str | None] | None = None) -> str | None:
    """Return the C-end order student id-card number from snapshot or bound student."""
    student_snapshot = item.student_material_snapshot if isinstance(item.student_material_snapshot, dict) else {}
    if item.student_id is None:
        return _normalize_text(student_snapshot.get("idCardNo"))
    return _normalize_text(student_snapshot.get("idCardNo")) or (student_id_card_map or {}).get(item.student_id)


def _advance_payment_orders_for_order(db: Session, order_id: int) -> list[FinanceAppraisalFeeAdvancePayment]:
    """Return active appraisal-fee advance payment documents for one source order."""
    return (
        db.query(FinanceAppraisalFeeAdvancePayment)
        .filter(
            FinanceAppraisalFeeAdvancePayment.source_order_id == order_id,
            FinanceAppraisalFeeAdvancePayment.is_deleted.is_(False),
        )
        .order_by(FinanceAppraisalFeeAdvancePayment.created_at.desc(), FinanceAppraisalFeeAdvancePayment.id.desc())
        .all()
    )


def _serialize_advance_payment_document(item: FinanceAppraisalFeeAdvancePayment) -> dict[str, Any]:
    """Serialize one appraisal fee advance payment document for order detail."""
    return {
        "id": item.id,
        "advancePaymentId": item.id,
        "advanceNo": item.advance_no,
        "sourceOrderId": item.source_order_id,
        "sourceOrderNo": item.source_order_no,
        "studentId": item.student_id,
        "customerId": item.customer_id,
        "studentName": item.student_name_snapshot,
        "studentPhone": item.phone_snapshot,
        "certificateId": item.certificate_id,
        "certificateName": item.certificate_name,
        "examArrangementId": item.exam_arrangement_id,
        "amount": _money(item.amount),
        "paidAmount": _money(item.paid_amount),
        "paymentStatus": item.payment_status,
        "payoutStatus": item.payout_status,
        "payoutCount": item.payout_count,
        "payoutLimit": item.payout_limit,
        "paymentOrderId": item.payment_order_id,
        "paymentRecordId": item.payment_record_id,
        "fundLedgerId": item.fund_ledger_id,
        "lastAppraisalApplicationId": item.last_appraisal_application_id,
        "paidAt": _serialize_timestamp(item.paid_at),
        "lastPaidAt": _serialize_timestamp(item.last_paid_at),
        "remark": item.remark,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def _serialize_c_order_approval_instance(instance: Any) -> dict[str, Any]:
    """Serialize one order-related approval instance for the order view."""
    return {
        "id": instance.id,
        "instanceNo": instance.instance_no,
        "bizType": instance.biz_type,
        "bizTypeLabel": C_ORDER_RELATED_APPROVAL_LABELS.get(instance.biz_type, instance.biz_type),
        "bizId": instance.biz_id,
        "bizCode": instance.biz_code,
        "title": instance.title,
        "status": instance.status,
        "currentNodeName": instance.current_node_name,
        "submittedAt": instance.submitted_at,
        "finishedAt": instance.finished_at,
        "createdAt": _serialize_timestamp(instance.created_at),
        "updatedAt": _serialize_timestamp(instance.updated_at),
    }


def _order_related_approval_instances(db: Session, order_ids: list[int]) -> list[Any]:
    """Return all approval instances related to C-end orders."""
    from app.models.approval import ApprovalInstance

    normalized_order_ids = [int(order_id) for order_id in dict.fromkeys(order_ids) if order_id]
    if not normalized_order_ids:
        return []
    related_pairs = {(biz_type, order_id) for order_id in normalized_order_ids for biz_type in C_ORDER_APPROVAL_BIZ_TYPES}

    contract_ids = [
        row[0]
        for row in db.query(CContract.id)
        .filter(CContract.order_id.in_(normalized_order_ids), CContract.is_deleted.is_(False))
        .all()
    ]
    related_pairs.update(("crm_c_contract", contract_id) for contract_id in contract_ids)

    refund_application_ids = [
        row[0]
        for row in db.query(COrderRefundApplication.id)
        .filter(
            COrderRefundApplication.order_id.in_(normalized_order_ids),
            COrderRefundApplication.is_deleted.is_(False),
        )
        .all()
    ]
    related_pairs.update(("finance_refund", application_id) for application_id in refund_application_ids)

    rebate_application_ids = [
        row[0]
        for row in db.query(FinanceRebateApplication.id)
        .join(FinanceRebateApplicationItem, FinanceRebateApplicationItem.application_id == FinanceRebateApplication.id)
        .filter(
            FinanceRebateApplicationItem.order_id.in_(normalized_order_ids),
            FinanceRebateApplicationItem.is_deleted.is_(False),
            FinanceRebateApplication.is_deleted.is_(False),
        )
        .distinct()
        .all()
    ]
    related_pairs.update(("finance_rebate", application_id) for application_id in rebate_application_ids)

    product_change_application_ids = [
        row[0]
        for row in db.query(COrderProductChangeApplication.id)
        .filter(
            COrderProductChangeApplication.order_id.in_(normalized_order_ids),
            COrderProductChangeApplication.is_deleted.is_(False),
        )
        .all()
    ]
    related_pairs.update(("crm_c_order_product_change", application_id) for application_id in product_change_application_ids)

    student_replacement_application_ids = [
        row[0]
        for row in db.query(COrderStudentReplacementApplication.id)
        .filter(
            or_(
                COrderStudentReplacementApplication.source_order_id.in_(normalized_order_ids),
                COrderStudentReplacementApplication.target_order_id.in_(normalized_order_ids),
            ),
            COrderStudentReplacementApplication.is_deleted.is_(False),
        )
        .all()
    ]
    related_pairs.update(("crm_c_order_student_replacement", application_id) for application_id in student_replacement_application_ids)

    if not related_pairs:
        return []
    direct_instances = (
        db.query(ApprovalInstance)
        .filter(
            tuple_(ApprovalInstance.biz_type, ApprovalInstance.biz_id).in_(list(related_pairs)),
            ApprovalInstance.is_deleted.is_(False),
        )
        .order_by(ApprovalInstance.created_at.desc(), ApprovalInstance.id.desc())
        .all()
    )
    batch_instances = (
        db.query(ApprovalInstance)
        .filter(
            ApprovalInstance.biz_type.in_([
                "crm_c_order_low_price",
                "crm_c_free_service",
                "crm_c_service_first",
            ]),
            ApprovalInstance.is_deleted.is_(False),
        )
        .order_by(ApprovalInstance.created_at.desc(), ApprovalInstance.id.desc())
        .all()
    )
    normalized_set = set(normalized_order_ids)
    related_instances = {item.id: item for item in direct_instances}
    for instance in batch_instances:
        snapshot = instance.snapshot_json if isinstance(instance.snapshot_json, dict) else {}
        raw_ids = snapshot.get("orderIds") or []
        if isinstance(raw_ids, list):
            for raw_id in raw_ids:
                try:
                    if int(raw_id) in normalized_set:
                        related_instances[instance.id] = instance
                        break
                except (TypeError, ValueError):
                    continue
    return sorted(related_instances.values(), key=lambda item: (item.created_at, item.id), reverse=True)


def _c_order_latest_approval_summary_map(db: Session, order_ids: list[int]) -> dict[int, dict | None]:
    """Return latest related approval summary keyed by C-end order id."""
    instances = _order_related_approval_instances(db, order_ids)
    if not instances:
        return {}
    order_lookup: dict[tuple[str, int], set[int]] = {}
    normalized_order_ids = [int(order_id) for order_id in dict.fromkeys(order_ids) if order_id]
    for order_id in normalized_order_ids:
        for biz_type in C_ORDER_APPROVAL_BIZ_TYPES:
            order_lookup.setdefault((biz_type, order_id), set()).add(order_id)

    contract_rows = (
        db.query(CContract.id, CContract.order_id)
        .filter(CContract.order_id.in_(normalized_order_ids), CContract.is_deleted.is_(False))
        .all()
    )
    for contract_id, order_id in contract_rows:
        order_lookup.setdefault(("crm_c_contract", contract_id), set()).add(order_id)

    refund_rows = (
        db.query(COrderRefundApplication.id, COrderRefundApplication.order_id)
        .filter(
            COrderRefundApplication.order_id.in_(normalized_order_ids),
            COrderRefundApplication.is_deleted.is_(False),
        )
        .all()
    )
    for application_id, order_id in refund_rows:
        order_lookup.setdefault(("finance_refund", application_id), set()).add(order_id)

    rebate_rows = (
        db.query(FinanceRebateApplicationItem.application_id, FinanceRebateApplicationItem.order_id)
        .join(FinanceRebateApplication, FinanceRebateApplication.id == FinanceRebateApplicationItem.application_id)
        .filter(
            FinanceRebateApplicationItem.order_id.in_(normalized_order_ids),
            FinanceRebateApplicationItem.is_deleted.is_(False),
            FinanceRebateApplication.is_deleted.is_(False),
        )
        .all()
    )
    for application_id, order_id in rebate_rows:
        order_lookup.setdefault(("finance_rebate", application_id), set()).add(order_id)

    product_change_rows = (
        db.query(COrderProductChangeApplication.id, COrderProductChangeApplication.order_id)
        .filter(
            COrderProductChangeApplication.order_id.in_(normalized_order_ids),
            COrderProductChangeApplication.is_deleted.is_(False),
        )
        .all()
    )
    for application_id, order_id in product_change_rows:
        order_lookup.setdefault(("crm_c_order_product_change", application_id), set()).add(order_id)

    replacement_rows = (
        db.query(
            COrderStudentReplacementApplication.id,
            COrderStudentReplacementApplication.source_order_id,
            COrderStudentReplacementApplication.target_order_id,
        )
        .filter(
            or_(
                COrderStudentReplacementApplication.source_order_id.in_(normalized_order_ids),
                COrderStudentReplacementApplication.target_order_id.in_(normalized_order_ids),
            ),
            COrderStudentReplacementApplication.is_deleted.is_(False),
        )
        .all()
    )
    for application_id, source_order_id, target_order_id in replacement_rows:
        for order_id in (source_order_id, target_order_id):
            if order_id in normalized_order_ids:
                order_lookup.setdefault(("crm_c_order_student_replacement", application_id), set()).add(order_id)

    summary_map: dict[int, dict | None] = {}
    for instance in instances:
        related_order_ids = set(order_lookup.get((instance.biz_type, instance.biz_id), set()))
        snapshot = instance.snapshot_json if isinstance(instance.snapshot_json, dict) else {}
        raw_order_ids = snapshot.get("orderIds") or []
        if isinstance(raw_order_ids, list):
            for raw_order_id in raw_order_ids:
                try:
                    normalized_order_id = int(raw_order_id)
                except (TypeError, ValueError):
                    continue
                if normalized_order_id in normalized_order_ids:
                    related_order_ids.add(normalized_order_id)
        for order_id in related_order_ids:
            if order_id not in summary_map:
                summary_map[order_id] = _serialize_c_order_approval_instance(instance)
    return summary_map


def _c_order_product_change_summary_map(db: Session, order_ids: list[int]) -> dict[int, dict[str, Any]]:
    """Return latest and active product-change state keyed by order id."""
    normalized_order_ids = [int(order_id) for order_id in dict.fromkeys(order_ids) if order_id]
    if not normalized_order_ids:
        return {}
    rows = (
        db.query(
            COrderProductChangeApplication.id,
            COrderProductChangeApplication.order_id,
            COrderProductChangeApplication.application_no,
            COrderProductChangeApplication.approval_status,
            COrderProductChangeApplication.change_status,
            COrderProductChangeApplication.created_at,
        )
        .filter(
            COrderProductChangeApplication.order_id.in_(normalized_order_ids),
            COrderProductChangeApplication.is_deleted.is_(False),
        )
        .order_by(COrderProductChangeApplication.created_at.desc(), COrderProductChangeApplication.id.desc())
        .all()
    )
    summary: dict[int, dict[str, Any]] = {}
    for row in rows:
        item = summary.setdefault(
            row.order_id,
            {
                "latestProductChangeStatus": row.change_status,
                "latestProductChangeApprovalStatus": row.approval_status,
                "latestProductChangeApplicationNo": row.application_no,
                "hasActiveProductChange": False,
            },
        )
        if row.change_status in ACTIVE_PRODUCT_CHANGE_STATUSES:
            item["hasActiveProductChange"] = True
        if row.change_status in {"PENDING_EXTRA_PAYMENT", "EXTRA_PAYMENT_PENDING_CONFIRM"}:
            item["status"] = "PENDING_EXTRA_PAYMENT"
            item["paymentStatus"] = "PARTIAL"
    return summary


def list_c_order_approval_history(db: Session, current_user: UnifiedUser, order_id: int) -> dict:
    """List all approval instances related to one C-end order."""
    order = _get_c_order_or_404(db, order_id)
    _assert_c_order_access(db, current_user, order)
    return {
        "orderId": order.id,
        "orderNo": order.order_no,
        "latestApproval": None,
        "items": [],
    } | _build_c_order_approval_history_payload(db, order)


def _build_c_order_approval_history_payload(db: Session, order: COrder) -> dict:
    """Build the order approval history payload after access has been checked."""
    items = [_serialize_c_order_approval_instance(instance) for instance in _order_related_approval_instances(db, [order.id])]
    return {
        "orderId": order.id,
        "orderNo": order.order_no,
        "latestApproval": items[0] if items else None,
        "items": items,
    }


def serialize_c_contract(
    item: CContract,
    order: COrder | None = None,
    customer: Customer | None = None,
    owner_name: str | None = None,
    approval_summary: dict | None = None,
) -> dict:
    """Serialize one C-end electronic contract."""
    content = _refresh_signature_image_sources(item.content) if item.sign_status == "SIGNED" else item.content
    return {
        "id": item.id,
        "contractNo": item.contract_no,
        "contractName": item.contract_name,
        "orderId": item.order_id,
        "orderNo": order.order_no if order else None,
        "customerId": item.customer_id,
        "studentId": order.student_id if order else None,
        "customerName": customer.customer_name if customer else order.customer_name if order else None,
        "phone": customer.phone if customer else order.phone if order else None,
        "leadId": item.lead_id,
        "templateId": item.template_id,
        "ownerId": item.owner_id,
        "ownerName": owner_name,
        "productId": item.product_id,
        "amount": _money(item.amount),
        "standardAmount": _as_float(item.standard_amount),
        "hasSpecialTerms": item.has_special_terms,
        "specialTerms": item.special_terms,
        "content": content,
        "contentHash": item.content_hash,
        "signMethod": item.sign_method,
        "signStatus": item.sign_status,
        "signUrlExpiresAt": _serialize_dt(item.sign_url_expires_at),
        "signInitiatedAt": _serialize_dt(item.sign_initiated_at),
        "status": item.status,
        "approvedAt": item.approved_at,
        "signedAt": item.signed_at,
        "approvalSummary": approval_summary,
        "remark": item.remark,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def serialize_c_payment_record(
    item: CPaymentRecord,
    order: COrder | None = None,
    customer: Customer | None = None,
    owner_name: str | None = None,
    payment_order_id: int | None = None,
    hanlian_sync_record: HanlianAcademyStudentSyncRecord | None = None,
) -> dict:
    """Serialize one C-end payment record."""
    return {
        "id": item.id,
        "paymentNo": item.payment_no,
        "orderId": item.order_id,
        "orderNo": order.order_no if order else None,
        "customerId": item.customer_id,
        "customerName": customer.customer_name if customer else None,
        "contractId": item.contract_id,
        "paymentOrderId": payment_order_id,
        "ownerId": item.owner_id,
        "ownerName": owner_name,
        "hanlianAcademySyncStatus": hanlian_sync_record.status if hanlian_sync_record else None,
        "hanlianAcademySyncScene": hanlian_sync_record.sync_scene if hanlian_sync_record else None,
        "hanlianAcademySyncLastError": hanlian_sync_record.last_error if hanlian_sync_record else None,
        "hanlianAcademySyncLastSyncedAt": hanlian_sync_record.last_synced_at if hanlian_sync_record else None,
        "hanlianAcademySyncAttemptCount": hanlian_sync_record.attempt_count if hanlian_sync_record else None,
        "hanlianAcademyStudentSyncSuccess": hanlian_sync_record.student_sync_success if hanlian_sync_record else None,
        "hanlianAcademyProductSyncSuccess": hanlian_sync_record.product_sync_success if hanlian_sync_record else None,
        "amount": _money(item.amount),
        "payMethod": item.pay_method,
        "transactionNo": item.transaction_no,
        "paidAt": item.paid_at,
        "status": item.status,
        "remark": item.remark,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def serialize_hanlian_academy_sync_record(record: HanlianAcademyStudentSyncRecord | None) -> dict | None:
    """Serialize one Hanlian Academy student-product sync log."""
    if record is None:
        return None
    return {
        "id": record.id,
        "orderId": record.order_id,
        "orderNo": record.order_no,
        "studentId": record.student_id,
        "studentName": record.student_name,
        "phone": record.phone,
        "syncScene": record.sync_scene,
        "status": record.status,
        "attemptCount": record.attempt_count,
        "endpointUrl": record.endpoint_url,
        "requestPayload": record.request_payload,
        "responsePayload": record.response_payload,
        "responseCode": record.response_code,
        "responseMessage": record.response_message,
        "lastError": record.last_error,
        "lastSyncedAt": _serialize_timestamp(record.last_synced_at),
        "studentSyncSuccess": record.student_sync_success,
        "productSyncSuccess": record.product_sync_success,
        "createdAt": _serialize_timestamp(record.created_at),
        "updatedAt": _serialize_timestamp(record.updated_at),
        "remark": record.remark,
    }


def list_c_order_refund_history(db: Session, current_user: UnifiedUser, order_id: int) -> dict:
    """List refund history entries for one C-end order."""
    order = _get_c_order_or_404(db, order_id)
    _assert_c_order_access(db, current_user, order)
    applications = (
        db.query(COrderRefundApplication)
        .filter(COrderRefundApplication.order_id == order.id, COrderRefundApplication.is_deleted.is_(False))
        .order_by(COrderRefundApplication.created_at.asc(), COrderRefundApplication.id.asc())
        .all()
    )
    payment_refund_ids = [item.payment_refund_id for item in applications if item.payment_refund_id]
    payment_refunds = {
        item.id: item
        for item in db.query(CPaymentRefund).filter(CPaymentRefund.id.in_(payment_refund_ids or [-1])).all()
    }
    payment_order_ids = [item.payment_order_id for item in applications if item.payment_order_id]
    payment_orders = {
        item.id: item
        for item in db.query(CPaymentOrder).filter(CPaymentOrder.id.in_(payment_order_ids or [-1])).all()
    }
    applicant_map = _get_user_profile_map(db, {item.created_by for item in applications if item.created_by})
    return {
        "orderId": order.id,
        "orderNo": order.order_no,
        "items": [
            {
                "id": item.id,
                "applicationNo": item.application_no,
                "refundNo": payment_refunds[item.payment_refund_id].refund_no if item.payment_refund_id and item.payment_refund_id in payment_refunds else None,
                "sourceType": item.refund_source_type,
                "refundBizType": item.refund_biz_type or "NORMAL",
                "refundMethod": item.refund_method,
                "refundAmount": _money(item.refund_amount),
                "approvalStatus": item.approval_status,
                "refundStatus": item.refund_status,
                "paymentRefundStatus": payment_refunds[item.payment_refund_id].refund_status if item.payment_refund_id and item.payment_refund_id in payment_refunds else None,
                "refundReason": item.refund_reason,
                "attachmentFiles": getattr(item, "attachment_files", None) or [],
                "financeProcessedAt": item.finance_processed_at,
                "convertToRefundStudent": item.convert_to_refund_student,
                "paymentOrderStatus": payment_orders[item.payment_order_id].status if item.payment_order_id and item.payment_order_id in payment_orders else None,
                "approvalInstanceId": item.approval_instance_id,
                "applicantName": applicant_map.get(item.created_by, {}).get("name"),
                "createdAt": _serialize_timestamp(item.created_at),
                "updatedAt": _serialize_timestamp(item.updated_at),
            }
            for item in applications
        ],
    }


def _new_order_ledger_suppression() -> dict[str, set[Any]]:
    """Create suppression buckets for order-ledger duplicate control."""
    return {
        "payment_record_ids": set(),
        "payment_record_refs": set(),
        "payment_order_ids": set(),
        "payment_order_refs": set(),
        "payment_refund_ids": set(),
        "refund_application_ids": set(),
        "fund_ledger_ids": set(),
        "fund_ledger_sources": set(),
        "fund_ledger_payment_nos": set(),
    }


def _suppress_order_ledger_id(suppression: dict[str, set[Any]], bucket: str, value: object | None) -> None:
    """Suppress one numeric order-ledger related record id."""
    if value:
        suppression[bucket].add(int(value))


def _suppress_order_ledger_ref(suppression: dict[str, set[Any]], bucket: str, ref_type: str | None, ref_id: object | None) -> None:
    """Suppress order-ledger related records by business reference."""
    if ref_type and ref_id:
        suppression[bucket].add((ref_type, int(ref_id)))


def _suppress_order_ledger_value_pair(suppression: dict[str, set[Any]], bucket: str, first: object | None, second: object | None) -> None:
    """Suppress order-ledger related records by two stable string values."""
    if first and second:
        suppression[bucket].add((str(first), str(second)))


def _is_order_ledger_suppressed(
    suppression: dict[str, set[Any]],
    id_bucket: str,
    value: object | None,
    ref_bucket: str | None = None,
    ref_type: str | None = None,
    ref_id: object | None = None,
) -> bool:
    """Check whether one derived ledger row should be hidden by its main business row."""
    if value and int(value) in suppression[id_bucket]:
        return True
    return bool(ref_bucket and ref_type and ref_id and (ref_type, int(ref_id)) in suppression[ref_bucket])


def list_c_order_ledger_records(
    db: Session,
    current_user: UnifiedUser,
    order_id: int,
    operation_scope: dict[str, Any] | None = None,
) -> dict:
    """List finance-ledger-centric order records for one C-end order."""
    order = _get_c_order_or_404(db, order_id)
    if operation_scope is None:
        _assert_c_order_access(db, current_user, order)
    else:
        assert_c_order_operation_scope(
            db,
            current_user,
            order,
            "crm:c-deal:ledger-records",
            CRM_C_SCOPE_MODULES["deal"],
            operation_scope,
        )
    advance_payments = _advance_payment_orders_for_order(db, order.id)
    advance_ids = [item.id for item in advance_payments]
    order_ids = [order.id]
    order_map = {order.id: order}
    items: list[dict[str, Any]] = []
    suppression = _new_order_ledger_suppression()

    for row in advance_payments:
        _suppress_order_ledger_id(suppression, "fund_ledger_ids", row.fund_ledger_id)
        _suppress_order_ledger_ref(suppression, "fund_ledger_sources", "finance_appraisal_fee_advance_payments", row.id)
        items.append(
            {
                "id": f"advance_payment_{row.id}",
                "recordType": "APPRAISAL_FEE_ADVANCE",
                "recordTypeLabel": "代缴鉴定费单据",
                "recordNo": row.advance_no,
                "direction": "INCOME",
                "amount": _money(row.amount),
                "status": row.payment_status,
                "counterpartyName": row.student_name_snapshot,
                "occurredAt": _serialize_timestamp(row.paid_at) or _serialize_timestamp(row.created_at),
                "sourceNo": order.order_no,
                "remark": row.remark or "关联代缴鉴定费单据",
            }
        )

    rebate_items = (
        db.query(FinanceRebateApplicationItem, FinanceRebateApplication)
        .join(FinanceRebateApplication, FinanceRebateApplication.id == FinanceRebateApplicationItem.application_id)
        .filter(
            FinanceRebateApplicationItem.order_id == order.id,
            FinanceRebateApplicationItem.is_deleted.is_(False),
            FinanceRebateApplication.is_deleted.is_(False),
        )
        .order_by(FinanceRebateApplication.created_at.desc(), FinanceRebateApplication.id.desc())
        .all()
    )
    appraisal_fee_items = (
        db.query(FinanceAppraisalFeeApplicationItem, FinanceAppraisalFeeApplication)
        .join(FinanceAppraisalFeeApplication, FinanceAppraisalFeeApplication.id == FinanceAppraisalFeeApplicationItem.application_id)
        .filter(
            FinanceAppraisalFeeApplicationItem.order_id == order.id,
            FinanceAppraisalFeeApplicationItem.is_deleted.is_(False),
            FinanceAppraisalFeeApplication.is_deleted.is_(False),
        )
        .order_by(FinanceAppraisalFeeApplication.created_at.desc(), FinanceAppraisalFeeApplication.id.desc())
        .all()
    )
    order_receivable_ids = [row.id for row in db.query(FinanceReceivable.id).filter(FinanceReceivable.order_id == order.id, FinanceReceivable.is_deleted.is_(False)).all()]
    allocation_rows = (
        db.query(FinanceFundLedgerAllocation)
        .filter(
            FinanceFundLedgerAllocation.is_deleted.is_(False),
            or_(
                FinanceFundLedgerAllocation.target_type == "C_ORDER",
                FinanceFundLedgerAllocation.target_type == "FINANCE_RECEIVABLE",
            ),
            or_(
                FinanceFundLedgerAllocation.target_id == order.id,
                FinanceFundLedgerAllocation.target_id.in_(order_receivable_ids or [-1]),
                FinanceFundLedgerAllocation.allocation_source_id == order.id,
            ),
        )
        .all()
    )
    related_ledger_ids = {row.fund_ledger_id for row in allocation_rows if row.fund_ledger_id}
    if order.fund_ledger_id:
        related_ledger_ids.add(order.fund_ledger_id)
    for _, application in rebate_items:
        if application.approval_status != "APPROVED":
            continue
        _suppress_order_ledger_id(suppression, "fund_ledger_ids", application.fund_ledger_id)
        _suppress_order_ledger_ref(suppression, "fund_ledger_sources", "finance_rebate_applications", application.id)
    for _, application in appraisal_fee_items:
        if application.approval_status != "APPROVED":
            continue
        _suppress_order_ledger_id(suppression, "fund_ledger_ids", application.fund_ledger_id)
        _suppress_order_ledger_ref(suppression, "fund_ledger_sources", "finance_appraisal_fee_applications", application.id)
        items.append(
            {
                "id": f"appraisal_fee_application_{application.id}",
                "recordType": "APPRAISAL_FEE_APPLICATION",
                "recordTypeLabel": "鉴定费支出",
                "recordNo": application.application_no,
                "direction": "EXPENSE",
                "amount": _money(application.paid_amount if application.paid_amount is not None else application.fee_amount),
                "status": application.payment_status,
                "counterpartyName": application.payee_name or application.appraisal_org_name,
                "occurredAt": application.paid_at.isoformat() if application.paid_at else _serialize_timestamp(application.created_at),
                "sourceNo": application.order_no,
                "remark": application.apply_reason or "关联鉴定费支出申请",
            }
        )
    direct_ledgers = (
        db.query(FinanceFundLedger.id)
        .filter(
            or_(
                FinanceFundLedger.order_id.in_(order_ids),
                and_(
                    FinanceFundLedger.source_table == "finance_appraisal_fee_advance_payments",
                    FinanceFundLedger.source_id.in_(advance_ids or [-1]),
                ),
            ),
            FinanceFundLedger.is_deleted.is_(False),
        )
        .all()
    )
    related_ledger_ids.update(row.id for row in direct_ledgers)
    allocation_map: dict[int, list[FinanceFundLedgerAllocation]] = {}
    for allocation in allocation_rows:
        allocation_map.setdefault(allocation.fund_ledger_id, []).append(allocation)
    payment_records = (
        db.query(CPaymentRecord)
        .filter(CPaymentRecord.order_id == order.id, CPaymentRecord.is_deleted.is_(False))
        .order_by(CPaymentRecord.paid_at.desc().nullslast(), CPaymentRecord.id.desc())
        .all()
    )
    payment_record_nos = {
        value
        for row in payment_records
        for value in (row.payment_no, row.transaction_no)
        if value
    }
    for row in payment_records:
        _suppress_order_ledger_value_pair(suppression, "fund_ledger_payment_nos", row.payment_no, row.transaction_no)
        items.append(
            {
                "id": f"payment_record_{row.id}",
                "recordType": "PAYMENT_RECORD",
                "recordTypeLabel": "收款记录",
                "recordNo": row.payment_no,
                "direction": "INCOME",
                "amount": _money(row.amount),
                "status": row.status,
                "counterpartyName": order.customer_name,
                "occurredAt": _serialize_timestamp(row.paid_at) or _serialize_timestamp(row.created_at),
                "sourceNo": row.transaction_no,
                "remark": row.remark,
            }
        )
    fund_ledgers = (
        db.query(FinanceFundLedger)
        .filter(FinanceFundLedger.id.in_(related_ledger_ids or {-1}), FinanceFundLedger.is_deleted.is_(False))
        .order_by(FinanceFundLedger.occurred_at.desc().nullslast(), FinanceFundLedger.id.desc())
        .all()
    )
    order_payment_ledgers = [
        row
        for row in fund_ledgers
        if row.direction == "INCOME" and row.source_table == "c_orders" and row.biz_type in {"C_ORDER_PAYMENT", "C_ORDER_PAYMENT_DEPOSIT", "C_ORDER_PAYMENT_TAIL"}
    ]
    order_payment_ledgers = sorted(
        order_payment_ledgers,
        key=lambda row: (
            row.occurred_at or row.created_at or datetime.min.replace(tzinfo=UTC),
            row.id,
        ),
    )
    order_payment_phase_labels: dict[int, tuple[str, str]] = {}
    for row in order_payment_ledgers:
        if row.biz_type == "C_ORDER_PAYMENT_DEPOSIT":
            order_payment_phase_labels[row.id] = ("DEPOSIT", "订单定金")
        elif row.biz_type == "C_ORDER_PAYMENT_TAIL":
            order_payment_phase_labels[row.id] = ("TAIL", "订单尾款")
    unlabeled_payment_ledgers = [row for row in order_payment_ledgers if row.id not in order_payment_phase_labels]
    if getattr(order, "deposit_enabled", False) and len(unlabeled_payment_ledgers) > 1:
        first_payment_ledger = unlabeled_payment_ledgers[0]
        order_payment_phase_labels[first_payment_ledger.id] = ("DEPOSIT", "订单定金")
        for row in unlabeled_payment_ledgers[1:]:
            order_payment_phase_labels[row.id] = ("TAIL", "订单尾款")
    else:
        for row in unlabeled_payment_ledgers:
            order_payment_phase_labels[row.id] = ("ORDER_PAYMENT", "订单收款")
    for row in fund_ledgers:
        if _is_order_ledger_suppressed(suppression, "fund_ledger_ids", row.id, "fund_ledger_sources", row.source_table, row.source_id):
            continue
        if row.direction == "INCOME" and row.biz_type not in {"C_ORDER_PAYMENT_DEPOSIT", "C_ORDER_PAYMENT_TAIL"} and (
            row.ledger_no in payment_record_nos
            or row.source_no in payment_record_nos
            or row.transaction_no in payment_record_nos
            or (row.source_table, row.source_no) in suppression["fund_ledger_payment_nos"]
            or (row.source_table, row.transaction_no) in suppression["fund_ledger_payment_nos"]
        ):
            continue
        allocation_amount = sum((_money(item.allocated_amount) for item in allocation_map.get(row.id, [])), 0)
        display_amount = allocation_amount if allocation_amount > 0 else _money(row.amount)
        payment_phase_code, payment_phase_label = order_payment_phase_labels.get(row.id, ("", ""))
        record_type_label = payment_phase_label if payment_phase_label else "资金流水"
        items.append(
            {
                "id": f"fund_ledger_{row.id}",
                "recordType": "FUND_LEDGER",
                "recordTypeLabel": record_type_label,
                "paymentPhase": payment_phase_code or None,
                "paymentPhaseLabel": payment_phase_label or None,
                "recordNo": row.ledger_no,
                "direction": row.direction,
                "amount": display_amount,
                "status": row.confirm_status or row.match_status,
                "counterpartyName": row.counterparty_name,
                "occurredAt": row.occurred_at.isoformat() if row.occurred_at else _serialize_timestamp(row.created_at),
                "sourceNo": row.source_no,
                "remark": row.remark or (f"分配到订单金额：{display_amount:.2f}" if allocation_amount > 0 else None),
            }
        )

    supplier_expenses = (
        db.query(FinanceSupplierExpense)
        .filter(FinanceSupplierExpense.order_id == order.id, FinanceSupplierExpense.is_deleted.is_(False))
        .order_by(FinanceSupplierExpense.created_at.desc(), FinanceSupplierExpense.id.desc())
        .all()
    )
    for row in supplier_expenses:
        items.append(
            {
                "id": f"supplier_expense_{row.id}",
                "recordType": "SUPPLIER_EXPENSE",
                "recordTypeLabel": "供应商支出",
                "recordNo": row.expense_no,
                "direction": "EXPENSE",
                "amount": _money(row.actual_payable_amount),
                "status": row.payment_status,
                "counterpartyName": row.supplier_name_snapshot,
                "occurredAt": row.paid_at.isoformat() if row.paid_at else _serialize_timestamp(row.created_at),
                "sourceNo": row.order_no,
                "remark": row.remark,
            }
        )

    def sort_key(item: dict[str, Any]) -> str:
        return str(item.get("occurredAt") or "")

    return {"orderId": order.id, "orderNo": order.order_no, "items": sorted(items, key=sort_key, reverse=True)}


def serialize_c_contract_template(item: CContractTemplate) -> dict:
    """Serialize one C-end contract template."""
    return {
        "id": item.id,
        "templateCode": item.template_code,
        "templateName": item.template_name,
        "content": item.content,
        "variablesSchema": item.variables_schema or DEFAULT_C_CONTRACT_VARIABLES,
        "versionNo": item.version_no,
        "publishedAt": item.published_at,
        "isDefault": item.is_default,
        "status": item.status,
        "remark": item.remark,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def serialize_c_contract_template_version(item: CContractTemplateVersion) -> dict:
    """Serialize one C-end contract template version."""
    return {
        "id": item.id,
        "templateId": item.template_id,
        "versionNo": item.version_no,
        "templateName": item.template_name,
        "content": item.content,
        "variablesSchema": item.variables_schema or [],
        "status": item.status,
        "publishedAt": item.published_at,
        "publishedBy": item.published_by,
        "remark": item.remark,
        "createdAt": _serialize_timestamp(item.created_at),
    }


def list_c_leads(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    channel: str | None = None,
    stage: str | None = None,
    deal_status: str | None = None,
    follow_status: str | None = None,
    assign_status: str | None = None,
    owner_id: int | None = None,
    city: str | None = None,
    work_type_id: int | None = None,
    work_level_id: int | None = None,
    work_direction_id: int | None = None,
    created_from: str | None = None,
    created_to: str | None = None,
    tag_ids: str | None = None,
    in_public_pool: bool | None = False,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int, dict]:
    """List C-end leads with backend filters and pagination."""
    parsed_tag_ids = _parse_tag_ids(tag_ids)
    query = db.query(Lead).filter(Lead.is_deleted.is_(False))
    summary_query = db.query(Lead).filter(Lead.is_deleted.is_(False))
    total_stats_query = db.query(Lead).filter(Lead.is_deleted.is_(False))
    if in_public_pool is not None:
        query = query.filter(Lead.in_public_pool.is_(in_public_pool))
        summary_query = summary_query.filter(Lead.in_public_pool.is_(in_public_pool))
        total_stats_query = total_stats_query.filter(Lead.in_public_pool.is_(in_public_pool))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["lead"])
    if not in_public_pool:
        query = _apply_related_scope(query, Lead.owner_id, Lead.created_by, visible_user_ids)
        summary_query = _apply_related_scope(summary_query, Lead.owner_id, Lead.created_by, visible_user_ids)
        total_stats_query = _apply_related_scope(total_stats_query, Lead.owner_id, Lead.created_by, visible_user_ids)
    channel_stats_query = total_stats_query.enable_assertions(False)
    if channel:
        channel_stats_query = _apply_lead_channel_filter(channel_stats_query, channel)
    query, summary_query = _apply_lead_filters(
        query,
        summary_query,
        keyword,
        channel,
        stage,
        deal_status,
        follow_status,
        assign_status,
        owner_id,
        city,
        work_type_id,
        work_level_id,
        work_direction_id,
        created_from,
        created_to,
        parsed_tag_ids,
    )
    total = query.count()
    rows = (
        query.order_by(Lead.last_follow_time.desc().nullslast(), Lead.created_at.desc(), Lead.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    labels = _option_label_map(db)
    owner_map = _get_user_profile_map(db, {item.owner_id for item in rows if item.owner_id})
    certificate_map = _certificate_map(db, {item.certificate_id for item in rows})
    latest_follow_map = _latest_follow_map(db, [item.id for item in rows])
    stats = _build_lead_stats(db, total_stats_query, channel_stats_query, channel, labels)
    return [
        serialize_c_lead(
            row,
            labels,
            owner_map.get(row.owner_id, {}).get("name"),
            certificate_map.get(row.certificate_id),
            latest_follow_map.get(row.id),
        )
        for row in rows
    ], total, stats


def export_c_leads(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    channel: str | None = None,
    stage: str | None = None,
    deal_status: str | None = None,
    follow_status: str | None = None,
    assign_status: str | None = None,
    owner_id: int | None = None,
    city: str | None = None,
    work_type_id: int | None = None,
    work_level_id: int | None = None,
    work_direction_id: int | None = None,
    created_from: str | None = None,
    created_to: str | None = None,
    tag_ids: str | None = None,
    in_public_pool: bool | None = False,
) -> list[dict[str, object]]:
    """Export C-end leads using the same filters and data scope as the list page."""
    items, total, _ = list_c_leads(
        db,
        current_user=current_user,
        keyword=keyword,
        channel=channel,
        stage=stage,
        deal_status=deal_status,
        follow_status=follow_status,
        assign_status=assign_status,
        owner_id=owner_id,
        city=city,
        work_type_id=work_type_id,
        work_level_id=work_level_id,
        work_direction_id=work_direction_id,
        created_from=created_from,
        created_to=created_to,
        tag_ids=tag_ids,
        in_public_pool=in_public_pool,
        page=1,
        page_size=CRM_C_EXPORT_LIMIT,
    )
    labels = _option_label_map(db)
    set_audit_target("crm_c_lead", "export", "C端线索列表导出")
    set_audit_content(f"导出C端线索列表，共{min(total, CRM_C_EXPORT_LIMIT)}条")
    return [_build_c_lead_export_row(item, labels) for item in items]


def create_c_lead(db: Session, payload: CLeadCreateRequest, current_user: UnifiedUser) -> Lead:
    """Create one C-end lead."""
    data = payload.model_dump(by_alias=False)
    tag_snapshots = _normalize_tag_snapshots(db, data.get("tags"), "LEAD")
    owner_id, _ = _resolve_lead_owner_for_payload(db, current_user, data.get("owner_id"))
    in_public_pool = owner_id is None
    now_text = _now_iso()
    raw_certificate_ids = data.get("certificate_ids") or ([data.get("certificate_id")] if data.get("certificate_id") else [])
    certificate_ids, certificate_names = _resolve_lead_certificates(db, raw_certificate_ids)
    certificate_name = "、".join(certificate_names) if certificate_names else data.get("profession")
    item = Lead(
        lead_name=data["lead_name"],
        phone=_normalize_phone(data.get("phone")),
        sex=data.get("sex"),
        age=data.get("age"),
        education=data.get("education"),
        wechat=data.get("wechat"),
        customer_type=data.get("customer_type"),
        city=_normalize_region_codes(data.get("city")),
        address=data.get("address"),
        source_code=data.get("source_code"),
        channel=data.get("channel"),
        channel_detail=data.get("channel_detail"),
        stage=data.get("stage") or "new_clue",
        owner_id=owner_id,
        clue_level=data.get("clue_level"),
        media_source=data.get("media_source"),
        certificate_id=certificate_ids[0] if certificate_ids else None,
        certificate_ids=certificate_ids,
        profession=certificate_name,
        assign_status="pooled" if in_public_pool else "assigned",
        in_public_pool=in_public_pool,
        pool_method="manual_import" if in_public_pool else None,
        last_pool_time=now_text if in_public_pool else None,
        follow_status="pending",
        status="ACTIVE",
        tags=tag_snapshots,
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=data.get("remark"),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    _audit_target(
        "crm_c_lead",
        item.id,
        item.lead_name,
        f"新增线索【{item.lead_name}】",
        {"tags": _tag_names(item.tags)},
    )
    return item


def update_c_lead(db: Session, lead_id: int, payload: CLeadUpdateRequest, current_user: UnifiedUser) -> Lead:
    """Update one C-end lead."""
    item = _get_lead_or_404(db, lead_id)
    if item.in_public_pool:
        _, visible_pool_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["lead_pool"])
        if visible_pool_user_ids is not None and current_user.id not in visible_pool_user_ids:
            raise AppError("AUTH-FORBIDDEN-003", "无权访问该线索", 403)
    else:
        _assert_related_access(
            db=db,
            current_user=current_user,
            module=CRM_C_SCOPE_MODULES["lead"],
            owner_id=item.owner_id,
            created_by=item.created_by,
        )
    data = payload.model_dump(by_alias=False)
    tag_snapshots = _normalize_tag_snapshots(db, data.get("tags"), "LEAD")
    before = {
        "leadName": item.lead_name,
        "phone": item.phone,
        "ownerId": item.owner_id,
        "stage": item.stage,
        "followStatus": item.follow_status,
        "certificateIds": item.certificate_ids or ([item.certificate_id] if item.certificate_id else []),
        "profession": item.profession,
        "tags": _tag_names(item.tags),
    }
    owner_id, _ = _resolve_lead_owner_for_payload(db, current_user, data.get("owner_id"))
    raw_certificate_ids = data.get("certificate_ids") or ([data.get("certificate_id")] if data.get("certificate_id") else [])
    certificate_ids, certificate_names = _resolve_lead_certificates(db, raw_certificate_ids)
    certificate_name = "、".join(certificate_names) if certificate_names else data.get("profession")
    for field in [
        "lead_name",
        "sex",
        "age",
        "education",
        "wechat",
        "customer_type",
        "city",
        "address",
        "source_code",
        "channel",
        "channel_detail",
        "stage",
        "clue_level",
        "media_source",
        "remark",
    ]:
        setattr(item, field, _normalize_region_codes(data.get(field)) if field == "city" else data.get(field))
    item.certificate_id = certificate_ids[0] if certificate_ids else None
    item.certificate_ids = certificate_ids
    item.profession = certificate_name
    item.owner_id = owner_id
    if owner_id is None:
        item.in_public_pool = True
        item.assign_status = "pooled"
        item.pool_method = item.pool_method or "manual_import"
        item.last_pool_time = item.last_pool_time or _now_iso()
    else:
        item.in_public_pool = False
        item.assign_status = item.assign_status if item.assign_status in {"assigned", "claimed"} else "assigned"
    item.phone = _normalize_phone(data.get("phone"))
    item.tags = tag_snapshots
    item.updated_by = current_user.id
    db.add(item)
    db.commit()
    db.refresh(item)
    _audit_target(
        "crm_c_lead",
        item.id,
        item.lead_name,
        f"修改线索【{item.lead_name}】：联系电话、归属销售、阶段、跟进状态",
        {
            "before": before,
            "after": {
                "leadName": item.lead_name,
                "phone": item.phone,
                "ownerId": item.owner_id,
                "stage": item.stage,
                "followStatus": item.follow_status,
                "certificateIds": item.certificate_ids or ([item.certificate_id] if item.certificate_id else []),
                "profession": item.profession,
                "tags": _tag_names(item.tags),
            },
        },
    )
    return item


def update_lead_reminder(db: Session, lead_id: int, payload: CLeadReminderUpdateRequest, current_user: UnifiedUser) -> Lead:
    """Update only the next follow reminder time for one C-end lead."""
    item = _get_lead_or_404(db, lead_id)
    _assert_related_access(
        db=db,
        current_user=current_user,
        module=CRM_C_SCOPE_MODULES["lead"],
        owner_id=item.owner_id,
        created_by=item.created_by,
    )
    item.next_follow_time = payload.next_follow_time
    item.reminder_content = payload.reminder_content
    item.updated_by = current_user.id
    db.add(item)
    db.commit()
    db.refresh(item)
    _audit_target("crm_c_lead", item.id, item.lead_name, f"设置线索【{item.lead_name}】跟进提醒")
    return item


def update_lead_stage(db: Session, lead_id: int, payload: CLeadStageUpdateRequest, current_user: UnifiedUser) -> Lead:
    """Update only the stage of one visible C-end lead."""
    item = _get_lead_or_404(db, lead_id)
    _assert_related_access(
        db=db,
        current_user=current_user,
        module=CRM_C_SCOPE_MODULES["lead"],
        owner_id=item.owner_id,
        created_by=item.created_by,
    )
    if not _field_option_exists(db, "CLUE_STAGE", payload.stage):
        raise AppError("CRM-C-LEAD-STAGE-001", "线索阶段不合法", 400)
    item.stage = payload.stage
    item.updated_by = current_user.id
    db.add(item)
    db.commit()
    db.refresh(item)
    _audit_target("crm_c_lead", item.id, item.lead_name, f"修改线索【{item.lead_name}】阶段为【{payload.stage}】")
    return item


def get_c_lead_detail(db: Session, lead_id: int, current_user: UnifiedUser) -> dict:
    """Return C-end lead detail with follow and operation records."""
    item = _get_lead_or_404(db, lead_id)
    if item.in_public_pool:
        _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["lead_pool"])
        if visible_user_ids is not None and current_user.id not in visible_user_ids:
            raise AppError("AUTH-FORBIDDEN-003", "无权访问该线索", 403)
    else:
        _assert_related_access(
            db=db,
            current_user=current_user,
            module=CRM_C_SCOPE_MODULES["lead"],
            owner_id=item.owner_id,
            created_by=item.created_by,
        )
    labels = _option_label_map(db)
    owner_map = _get_user_profile_map(db, {item.owner_id, item.created_by} - {None})
    certificate_map = _certificate_map(db, {item.certificate_id})
    follow_rows = _recent_follow_records(db, "lead", lead_id)
    creator_map = _get_user_profile_map(db, {row.created_by for row in follow_rows})
    operation_rows = (
        db.query(LeadAssignmentRecord)
        .filter(LeadAssignmentRecord.lead_id == lead_id)
        .order_by(LeadAssignmentRecord.created_at.desc(), LeadAssignmentRecord.id.desc())
        .limit(20)
        .all()
    )
    deal_orders = _lead_deal_orders(db, item, current_user)
    deal_contracts = _lead_contracts(db, item, current_user)
    related_customer = _visible_related_customer_for_lead(db, item, deal_orders, current_user)
    related_students = _lead_related_students(db, deal_orders, current_user)
    return {
        "lead": serialize_c_lead(item, labels, owner_map.get(item.owner_id, {}).get("name"), certificate_map.get(item.certificate_id)),
        "followRecords": [
            serialize_follow_record(
                row,
                creator_map.get(row.created_by, {}).get("name"),
                creator_map.get(row.created_by, {}).get("avatar"),
            )
            for row in follow_rows
        ],
        "assignmentRecords": [serialize_assignment_record(row, item) for row in operation_rows],
        "relatedCustomer": related_customer,
        "relatedStudents": related_students,
        "dealOrders": deal_orders,
        "contracts": deal_contracts,
        "confirmDealEnabled": False,
    }


def assign_c_lead(db: Session, lead_id: int, payload: CLeadAssignRequest, current_user: UnifiedUser) -> Lead:
    """Assign one lead to a user."""
    item = _get_lead_or_404(db, lead_id)
    if not item.in_public_pool:
        _assert_related_access(
            db=db,
            current_user=current_user,
            module=CRM_C_SCOPE_MODULES["lead"],
            owner_id=item.owner_id,
            created_by=item.created_by,
        )
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["lead"])
    _assert_owner_selectable(visible_user_ids, payload.owner_id)
    previous_owner_id = item.owner_id
    item.owner_id = payload.owner_id
    item.latest_owner_id = previous_owner_id
    item.assign_status = "assigned"
    item.assign_count = (item.assign_count or 0) + 1
    item.assign_time = _now_iso()
    item.in_public_pool = False
    item.updated_by = current_user.id
    db.add(_build_assignment_record(item, "assign", previous_owner_id, payload.owner_id, payload.reason, current_user))
    _create_lead_assignment_notification(db, item, payload.owner_id, current_user)
    db.add(item)
    db.commit()
    db.refresh(item)
    owner_name = _get_user_profile_map(db, {payload.owner_id}).get(payload.owner_id, {}).get("name") or str(payload.owner_id)
    _audit_target("crm_c_lead", item.id, item.lead_name, f"将线索【{item.lead_name}】分配给【{owner_name}】")
    return item


def batch_assign_c_leads(db: Session, payload: CLeadBatchAssignRequest, current_user: UnifiedUser) -> dict:
    """Batch assign visible C-end leads to one owner."""
    if not _normalize_text(payload.reason):
        raise AppError("CRM-C-LEAD-BATCH-ASSIGN-REASON-001", "请输入重新分配原因", 400)
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["lead"])
    _assert_owner_selectable(visible_user_ids, payload.owner_id)
    unique_ids = list(dict.fromkeys(payload.lead_ids))
    assigned_count = 0
    for lead_id in unique_ids:
        item = _get_lead_or_404(db, lead_id)
        if not item.in_public_pool:
            _assert_related_access(
                db=db,
                current_user=current_user,
                module=CRM_C_SCOPE_MODULES["lead"],
                owner_id=item.owner_id,
                created_by=item.created_by,
            )
        previous_owner_id = item.owner_id
        item.owner_id = payload.owner_id
        item.latest_owner_id = previous_owner_id
        item.assign_status = "assigned"
        item.assign_count = (item.assign_count or 0) + 1
        item.assign_time = _now_iso()
        item.in_public_pool = False
        item.updated_by = current_user.id
        db.add(_build_assignment_record(item, "assign", previous_owner_id, payload.owner_id, payload.reason, current_user))
        _create_lead_assignment_notification(db, item, payload.owner_id, current_user)
        db.add(item)
        assigned_count += 1
    db.commit()
    owner_name = _get_user_profile_map(db, {payload.owner_id}).get(payload.owner_id, {}).get("name") or str(payload.owner_id)
    _audit_target(
        "crm_c_lead",
        ",".join(str(item_id) for item_id in unique_ids[:20]),
        f"批量线索{assigned_count}条",
        f"批量重新分配线索 {assigned_count} 条给【{owner_name}】，原因：{payload.reason}",
        {"leadIds": unique_ids, "ownerId": payload.owner_id, "assignedCount": assigned_count, "reason": payload.reason},
    )
    return {"assignedCount": assigned_count}


def sync_c_leads_to_ai_phone(
    db: Session,
    payload: CCrmAiPhoneSyncRequest,
    current_user: UnifiedUser,
) -> dict:
    """Batch import visible C-end leads into AI phone SCRM."""
    lead_ids = _unique_int_ids(payload.ids)
    rows = _visible_leads_by_ids(db, lead_ids, current_user)
    ordered_rows = [rows[item_id] for item_id in lead_ids if item_id in rows]
    if len(ordered_rows) != len(lead_ids):
        raise AppError("CRM-C-AI-PHONE-LEAD-404", "部分线索不存在或无权同步", 404)
    result = _sync_crm_rows_to_ai_phone(
        db,
        "lead",
        ordered_rows,
        current_user,
        "线索",
        lambda row: _lead_ai_phone_clue(row),
    )
    _audit_target(
        "crm_c_lead",
        ",".join(str(item_id) for item_id in lead_ids[:20]),
        f"同步AI手机线索{result['submittedCount']}条",
        _ai_phone_audit_content("线索", result),
        result,
    )
    return result


def sync_c_customers_to_ai_phone(
    db: Session,
    payload: CCrmAiPhoneSyncRequest,
    current_user: UnifiedUser,
) -> dict:
    """Batch import visible C-end customers into AI phone SCRM."""
    customer_ids = _unique_int_ids(payload.ids)
    rows = _visible_customers_by_ids(db, customer_ids, current_user)
    ordered_rows = [rows[item_id] for item_id in customer_ids if item_id in rows]
    if len(ordered_rows) != len(customer_ids):
        raise AppError("CRM-C-AI-PHONE-CUSTOMER-404", "部分客户不存在或无权同步", 404)
    result = _sync_crm_rows_to_ai_phone(
        db,
        "customer",
        ordered_rows,
        current_user,
        "客户",
        lambda row: _customer_ai_phone_clue(row),
    )
    _audit_target(
        "crm_c_customer",
        ",".join(str(item_id) for item_id in customer_ids[:20]),
        f"同步AI手机客户{result['submittedCount']}条",
        _ai_phone_audit_content("客户", result),
        result,
    )
    return result


def _unique_int_ids(values: list[int]) -> list[int]:
    """Return positive ids preserving request order."""
    return list(dict.fromkeys(int(value) for value in values if int(value) > 0))


def _visible_leads_by_ids(
    db: Session,
    lead_ids: list[int],
    current_user: UnifiedUser,
) -> dict[int, Lead]:
    """Return visible lead rows keyed by id."""
    if not lead_ids:
        return {}
    query = db.query(Lead).filter(Lead.id.in_(lead_ids), Lead.is_deleted.is_(False))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["lead"])
    query = _apply_related_scope(query, Lead.owner_id, Lead.created_by, visible_user_ids)
    return {row.id: row for row in query.all()}


def _visible_customers_by_ids(
    db: Session,
    customer_ids: list[int],
    current_user: UnifiedUser,
) -> dict[int, Customer]:
    """Return visible customer rows keyed by id."""
    if not customer_ids:
        return {}
    query = db.query(Customer).filter(Customer.id.in_(customer_ids), Customer.is_deleted.is_(False))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["customer"])
    query = _apply_related_scope(query, Customer.owner_id, Customer.created_by, visible_user_ids)
    return {row.id: row for row in query.all()}


def _sync_crm_rows_to_ai_phone(
    db: Session,
    biz_type: str,
    rows: list[Lead] | list[Customer],
    current_user: UnifiedUser,
    biz_label: str,
    clue_builder,
) -> dict:
    """Import CRM rows to AI phone in OpenAPI-sized batches."""
    owner_ids = {row.owner_id for row in rows if row.owner_id}
    ai_user_map = _ai_phone_user_id_map_by_local_user(db, owner_ids)
    clues: list[dict[str, Any]] = []
    item_snapshots: list[dict[str, Any]] = []
    skipped_items: list[dict[str, Any]] = []
    for row in rows:
        clue = clue_builder(row)
        if not clue.get("mobile") and not clue.get("weixin"):
            skipped_items.append({
                "id": row.id,
                "name": _crm_row_name(row),
                "reason": "缺少手机号和微信号",
            })
            continue
        ai_user_id = ai_user_map.get(row.owner_id)
        if ai_user_id:
            clue["userId"] = ai_user_id
        clues.append(clue)
        item_snapshots.append({
            "id": row.id,
            "name": _crm_row_name(row),
            "phone": getattr(row, "phone", None),
            "wechat": getattr(row, "wechat", None),
            "ownerId": row.owner_id,
            "aiUserId": ai_user_id,
        })
    imported_total = 0
    assigned_total = 0
    failed_total = 0
    updated_total = 0
    created_total = 0
    responses: list[dict[str, Any]] = []
    if not clues:
        return {
            "bizType": biz_type,
            "bizLabel": biz_label,
            "requestedCount": len(rows),
            "submittedCount": 0,
            "skippedCount": len(skipped_items),
            "importedCount": 0,
            "createdCount": 0,
            "updatedCount": 0,
            "failedCount": 0,
            "assignedCount": 0,
            "items": item_snapshots,
            "skippedItems": skipped_items,
            "responses": responses,
        }
    client = AiPhoneOpenApiClient()
    for index in range(0, len(clues), 50):
        batch = clues[index:index + 50]
        request_id = f"jh-{biz_type}-ai-phone-{int(time.time())}-{current_user.id}-{index // 50 + 1}"
        response = client.import_clues(batch, request_id)
        responses.append({
            "requestId": request_id,
            "total": response.get("total", 0),
            "created": response.get("created", 0),
            "updated": response.get("updated", 0),
            "failed": response.get("failed", 0),
            "assigned": response.get("assigned", 0),
            "assignErrors": response.get("assignErrors", []),
        })
        imported_total += int(response.get("total") or 0)
        created_total += int(response.get("created") or 0)
        updated_total += int(response.get("updated") or 0)
        failed_total += int(response.get("failed") or 0)
        assigned_total += int(response.get("assigned") or 0)
    return {
        "bizType": biz_type,
        "bizLabel": biz_label,
        "requestedCount": len(rows),
        "submittedCount": len(clues),
        "skippedCount": len(skipped_items),
        "importedCount": imported_total,
        "createdCount": created_total,
        "updatedCount": updated_total,
        "failedCount": failed_total,
        "assignedCount": assigned_total,
        "items": item_snapshots,
        "skippedItems": skipped_items,
        "responses": responses,
    }


def _ai_phone_user_id_map_by_local_user(
    db: Session,
    local_user_ids: set[int | None],
) -> dict[int, str]:
    """Return AI phone user ids keyed by local user id."""
    ids = {int(user_id) for user_id in local_user_ids if user_id}
    if not ids:
        return {}
    rows = (
        db.query(AiPhoneEmployee)
        .filter(
            AiPhoneEmployee.local_user_id.in_(ids),
            AiPhoneEmployee.bind_status == "BOUND",
            AiPhoneEmployee.is_deleted.is_(False),
        )
        .all()
    )
    return {
        int(row.local_user_id): row.external_id
        for row in rows
        if row.local_user_id and row.external_id
    }


def _lead_ai_phone_clue(row: Lead) -> dict[str, Any]:
    """Build one AI phone OpenAPI clue from a C-end lead."""
    remark_parts = ["来源：金慧系统线索"]
    if row.remark:
        remark_parts.append(row.remark)
    return {
        "mobile": row.phone,
        "weixin": row.wechat,
        "name": row.lead_name,
        "source": "金慧系统线索",
        "remark": "；".join(remark_parts),
    }


def _customer_ai_phone_clue(row: Customer) -> dict[str, Any]:
    """Build one AI phone OpenAPI clue from a C-end customer."""
    remark_parts = ["来源：金慧系统客户"]
    if row.remark:
        remark_parts.append(row.remark)
    return {
        "mobile": row.phone,
        "weixin": row.wechat,
        "name": row.customer_name,
        "source": "金慧系统客户",
        "remark": "；".join(remark_parts),
    }


def _crm_row_name(row: Lead | Customer) -> str:
    """Return a display name for one CRM row."""
    return getattr(row, "lead_name", None) or getattr(row, "customer_name", None) or str(row.id)


def _ai_phone_audit_content(biz_label: str, result: dict) -> str:
    """Return Chinese audit content for AI phone sync."""
    assigned_items = [
        f"{item['name']}->{item.get('aiUserId') or '待分配'}"
        for item in result.get("items", [])[:10]
    ]
    suffix = f"，分配明细：{'、'.join(assigned_items)}" if assigned_items else ""
    return (
        f"同步{biz_label}到AI手机：提交{result['submittedCount']}条，"
        f"导入{result['importedCount']}条，成功分配{result['assignedCount']}条，"
        f"跳过{result['skippedCount']}条，失败{result['failedCount']}条{suffix}"
    )


def claim_c_lead(db: Session, lead_id: int, current_user: UnifiedUser) -> Lead:
    """Claim one lead from public pool."""
    _assert_claim_limits(db, current_user)
    item = db.query(Lead).filter(Lead.id == lead_id, Lead.is_deleted.is_(False)).with_for_update().first()
    if item is None:
        raise AppError("CRM-C-LEAD-NOT_FOUND-001", "线索不存在", 404)
    if not item.in_public_pool:
        raise AppError("CRM-C-LEAD-CLAIM-003", "线索已不在公海池", 409)
    previous_owner_id = item.owner_id
    item.owner_id = current_user.id
    item.in_public_pool = False
    item.assign_status = "claimed"
    item.receive_count = (item.receive_count or 0) + 1
    item.updated_by = current_user.id
    db.add(_build_assignment_record(item, "claim", previous_owner_id, current_user.id, None, current_user))
    db.add(item)
    db.commit()
    db.refresh(item)
    _audit_target("crm_c_lead", item.id, item.lead_name, f"从公海领取线索【{item.lead_name}】")
    return item


def batch_claim_c_leads(db: Session, payload: CLeadBatchClaimRequest, current_user: UnifiedUser) -> dict:
    """Batch claim visible leads from the public pool."""
    unique_ids = list(dict.fromkeys(payload.lead_ids))
    rows = (
        db.query(Lead)
        .filter(Lead.id.in_(unique_ids), Lead.is_deleted.is_(False))
        .with_for_update()
        .all()
    )
    row_map = {int(item.id): item for item in rows}
    failed_items: list[dict] = []
    rule = _get_or_create_rule(db)
    today_start = datetime.combine(date.today(), datetime.min.time())
    claimed_today = db.query(LeadAssignmentRecord).filter(
        LeadAssignmentRecord.action_type == "claim",
        LeadAssignmentRecord.to_owner_id == current_user.id,
        LeadAssignmentRecord.created_at >= today_start,
    ).count()
    owned_count = db.query(Lead).filter(
        Lead.owner_id == current_user.id,
        Lead.in_public_pool.is_(False),
        Lead.is_deleted.is_(False),
    ).count()
    daily_remaining = None if not rule.max_claim_per_day else max(rule.max_claim_per_day - claimed_today, 0)
    owned_remaining = None if not rule.max_owned_leads else max(rule.max_owned_leads - owned_count, 0)
    capacity_candidates = [item for item in [daily_remaining, owned_remaining] if item is not None]
    remaining_capacity = min(capacity_candidates) if capacity_candidates else len(unique_ids)
    claimed_count = 0
    for lead_id in unique_ids:
        item = row_map.get(lead_id)
        if item is None:
            failed_items.append({"id": lead_id, "name": f"线索{lead_id}", "reason": "线索不存在或已删除"})
            continue
        if not item.in_public_pool:
            failed_items.append({
                "id": item.id,
                "name": item.lead_name,
                "reason": "线索已被其他成员领取或已不在公海池",
            })
            continue
        if remaining_capacity <= 0:
            reason = "今日领取数量已达上限" if daily_remaining == 0 else "当前负责线索数量已达上限"
            failed_items.append({"id": item.id, "name": item.lead_name, "reason": reason})
            continue
        previous_owner_id = item.owner_id
        item.owner_id = current_user.id
        item.in_public_pool = False
        item.assign_status = "claimed"
        item.receive_count = (item.receive_count or 0) + 1
        item.updated_by = current_user.id
        db.add(_build_assignment_record(item, "claim", previous_owner_id, current_user.id, None, current_user))
        db.add(item)
        claimed_count += 1
        remaining_capacity -= 1
    db.commit()
    failed_count = len(failed_items)
    _audit_target(
        "crm_c_lead",
        ",".join(str(item_id) for item_id in unique_ids[:20]),
        f"批量领取线索成功{claimed_count}条失败{failed_count}条",
        f"从公海批量领取线索：成功 {claimed_count} 条，失败 {failed_count} 条",
        {"leadIds": unique_ids, "claimedCount": claimed_count, "failedCount": failed_count, "failedItems": failed_items[:20]},
    )
    return {"claimedCount": claimed_count, "failedCount": failed_count, "failedItems": failed_items}


def release_c_lead(db: Session, lead_id: int, payload: CLeadReleaseRequest, current_user: UnifiedUser) -> Lead:
    """Release one lead back to public pool."""
    item = _get_lead_or_404(db, lead_id)
    _assert_related_access(
        db=db,
        current_user=current_user,
        module=CRM_C_SCOPE_MODULES["lead"],
        owner_id=item.owner_id,
        created_by=item.created_by,
    )
    previous_owner_id = item.owner_id
    item.latest_owner_id = previous_owner_id
    item.owner_id = None
    item.in_public_pool = True
    item.pool_method = payload.pool_method or "returned"
    item.last_pool_time = _now_iso()
    item.return_reason = payload.reason
    item.recycle_count = (item.recycle_count or 0) + 1
    item.assign_status = "pooled"
    item.updated_by = current_user.id
    db.add(_build_assignment_record(item, "release", previous_owner_id, None, payload.reason, current_user))
    db.add(item)
    db.commit()
    db.refresh(item)
    _audit_target("crm_c_lead", item.id, item.lead_name, f"将线索【{item.lead_name}】退回公海")
    return item


def batch_release_c_leads(db: Session, payload: CLeadBatchReleaseRequest, current_user: UnifiedUser) -> dict:
    """Batch release visible C-end leads back to the public pool."""
    reason = _normalize_text(payload.reason)
    if not reason:
        raise AppError("CRM-C-LEAD-BATCH-RELEASE-REASON-001", "请输入回收原因", 400)
    unique_ids = list(dict.fromkeys(payload.lead_ids))
    released_count = 0
    for lead_id in unique_ids:
        item = _get_lead_or_404(db, lead_id)
        _assert_related_access(
            db=db,
            current_user=current_user,
            module=CRM_C_SCOPE_MODULES["lead"],
            owner_id=item.owner_id,
            created_by=item.created_by,
        )
        previous_owner_id = item.owner_id
        item.latest_owner_id = previous_owner_id
        item.owner_id = None
        item.in_public_pool = True
        item.pool_method = payload.pool_method or "manual_recycle"
        item.last_pool_time = _now_iso()
        item.return_reason = reason
        item.recycle_count = (item.recycle_count or 0) + 1
        item.assign_status = "pooled"
        item.updated_by = current_user.id
        db.add(_build_assignment_record(item, "release", previous_owner_id, None, reason, current_user))
        db.add(item)
        released_count += 1
    db.commit()
    _audit_target(
        "crm_c_lead",
        ",".join(str(item_id) for item_id in unique_ids[:20]),
        f"批量回收线索{released_count}条",
        f"批量回收线索 {released_count} 条至公海池，原因：{reason}",
        {"leadIds": unique_ids, "releasedCount": released_count, "reason": reason},
    )
    return {"releasedCount": released_count}


def _create_lead_assignment_notification(
    db: Session,
    lead: Lead,
    receiver_id: int | None,
    current_user: UnifiedUser,
) -> None:
    """Create one site notification for C-end lead assignment."""
    if receiver_id is None or receiver_id == current_user.id:
        return
    notification = create_notification(
        db,
        message_type="ASSIGNMENT",
        title="你有一条新的线索分配",
        content=f"线索 {lead.lead_name} 已分配给你，请及时跟进。",
        receiver_id=receiver_id,
        sender_id=current_user.id,
        biz_type="c_lead",
        biz_id=lead.id,
        link_url=f"/crm/leads/{lead.id}",
        operator_id=current_user.id,
    )
    try:
        send_feishu_notification(db, notification)
    except Exception:
        # 飞书失败只进入发送日志，不阻断线索分配主流程。
        return


def list_lead_assignment_records(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    action_type: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int]:
    """List lead assignment operation records."""
    query = db.query(LeadAssignmentRecord, Lead).join(Lead, Lead.id == LeadAssignmentRecord.lead_id)
    query = query.filter(Lead.is_deleted.is_(False))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["lead"])
    query = _apply_related_scope(query, Lead.owner_id, Lead.created_by, visible_user_ids)
    if keyword:
        pattern = f"%{keyword}%"
        query = query.filter(or_(Lead.lead_name.ilike(pattern), Lead.phone.ilike(pattern)))
    if action_type:
        query = query.filter(LeadAssignmentRecord.action_type == action_type)
    total = query.count()
    rows = query.order_by(LeadAssignmentRecord.created_at.desc(), LeadAssignmentRecord.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return [serialize_assignment_record(record, lead) for record, lead in rows], total


def create_lead_follow_record(
    db: Session,
    lead_id: int,
    payload: FollowRecordCreateRequest,
    current_user: UnifiedUser,
) -> FollowRecord:
    """Create one follow record for a lead and update lead follow snapshots."""
    lead = _get_lead_or_404(db, lead_id)
    _assert_related_access(
        db=db,
        current_user=current_user,
        module=CRM_C_SCOPE_MODULES["lead"],
        owner_id=lead.owner_id,
        created_by=lead.created_by,
    )
    record = _build_follow_record("lead", lead.id, lead.stage, payload, current_user)
    lead.last_follow_time = _now_iso()
    lead.next_follow_time = payload.next_follow_time
    lead.follow_count = (lead.follow_count or 0) + 1
    lead.follow_status = "in_progress"
    lead.updated_by = current_user.id
    db.add(record)
    db.add(lead)
    db.commit()
    db.refresh(record)
    _audit_target("crm_c_lead", lead.id, lead.lead_name, f"为线索【{lead.lead_name}】添加跟进记录")
    return record


def list_c_customers(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    status: str | None = None,
    owner_id: int | None = None,
    city: str | None = None,
    tag_ids: str | None = None,
    created_from: str | None = None,
    created_to: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int, dict]:
    """List C-end customers with backend filters and pagination."""
    parsed_tag_ids = _parse_tag_ids(tag_ids)
    query = db.query(Customer).filter(Customer.is_deleted.is_(False))
    summary_query = db.query(Customer).filter(Customer.is_deleted.is_(False))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["customer"])
    query = _apply_related_scope(query, Customer.owner_id, Customer.created_by, visible_user_ids)
    summary_query = _apply_related_scope(summary_query, Customer.owner_id, Customer.created_by, visible_user_ids)
    if keyword:
        pattern = f"%{keyword}%"
        query = query.filter(or_(Customer.customer_name.ilike(pattern), Customer.phone.ilike(pattern)))
        summary_query = summary_query.filter(or_(Customer.customer_name.ilike(pattern), Customer.phone.ilike(pattern)))
    if status == "PENDING_DEAL":
        query = query.filter(Customer.status != "DEAL")
        summary_query = summary_query.filter(Customer.status != "DEAL")
    elif status:
        query = query.filter(Customer.status == status)
        summary_query = summary_query.filter(Customer.status == status)
    if owner_id:
        query = query.filter(Customer.owner_id == owner_id)
        summary_query = summary_query.filter(Customer.owner_id == owner_id)
    query = _apply_tag_filter(query, Customer.tags, parsed_tag_ids)
    summary_query = _apply_tag_filter(summary_query, Customer.tags, parsed_tag_ids)
    query = _apply_city_filter(query, Customer.city, city)
    summary_query = _apply_city_filter(summary_query, Customer.city, city)
    created_start = _parse_datetime_text(created_from)
    if created_start:
        query = query.filter(Customer.created_at >= created_start)
        summary_query = summary_query.filter(Customer.created_at >= created_start)
    created_end = _parse_datetime_text(created_to)
    if created_end:
        query = query.filter(Customer.created_at <= created_end)
        summary_query = summary_query.filter(Customer.created_at <= created_end)
    total = query.count()
    rows = query.order_by(Customer.created_at.desc(), Customer.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    labels = _option_label_map(db)
    owner_map = _get_user_profile_map(db, {item.owner_id for item in rows if item.owner_id})
    stats = {
        "total": summary_query.count(),
        "activeCount": summary_query.filter(Customer.status == "ACTIVE").count(),
        "pendingFollow": summary_query.filter(Customer.next_follow_time.is_not(None)).count(),
    }
    return [serialize_c_customer(row, labels, owner_map.get(row.owner_id, {}).get("name")) for row in rows], total, stats


def export_c_customers(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    status: str | None = None,
    owner_id: int | None = None,
    city: str | None = None,
    tag_ids: str | None = None,
    created_from: str | None = None,
    created_to: str | None = None,
) -> list[dict[str, object]]:
    """Export C-end customers using the same filters and data scope as the list page."""
    items, total, _ = list_c_customers(
        db,
        current_user,
        keyword=keyword,
        status=status,
        owner_id=owner_id,
        city=city,
        tag_ids=tag_ids,
        created_from=created_from,
        created_to=created_to,
        page=1,
        page_size=CRM_C_EXPORT_LIMIT,
    )
    labels = _option_label_map(db)
    set_audit_target("crm_c_customer", "export", "客户列表导出")
    set_audit_content(f"导出客户列表，共{min(total, CRM_C_EXPORT_LIMIT)}条")
    return [_build_c_customer_export_row(item, labels) for item in items]


def create_c_customer(db: Session, payload: CCustomerCreateRequest, current_user: UnifiedUser) -> Customer:
    """Create one C-end customer with phone duplicate protection."""
    phone = _normalize_phone(payload.phone)
    if phone and db.query(Customer.id).filter(Customer.phone == phone, Customer.is_deleted.is_(False)).first():
        raise AppError("CRM-C-CUSTOMER-CONFLICT-001", "手机号已存在客户", 409)
    data = payload.model_dump(by_alias=False)
    tag_snapshots = _normalize_tag_snapshots(db, data.get("tags"), "CUSTOMER")
    owner_id = _resolve_customer_owner_for_payload(db, current_user, data.get("owner_id"))
    item = Customer(
        customer_name=data["customer_name"],
        phone=phone,
        id_card_no=_normalize_optional_id_card_no(data.get("id_card_no")),
        customer_type=data.get("customer_type"),
        owner_id=owner_id,
        sex=data.get("sex"),
        age=data.get("age"),
        wechat=data.get("wechat"),
        city=_normalize_region_codes(data.get("city")),
        address=data.get("address"),
        email=data.get("email"),
        company_name=data.get("company_name"),
        education=data.get("education"),
        lifecycle_stage=data.get("lifecycle_stage"),
        source_code=data.get("source_code"),
        status=data.get("status") or "ACTIVE",
        tags=tag_snapshots,
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=data.get("remark"),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    _audit_target("crm_c_customer", item.id, item.customer_name, f"新增客户【{item.customer_name}】", {"tags": _tag_names(item.tags)})
    return item


def update_c_customer(db: Session, customer_id: int, payload: CCustomerUpdateRequest, current_user: UnifiedUser) -> Customer:
    """Update one C-end customer with phone duplicate protection."""
    item = _get_customer_or_404(db, customer_id)
    _assert_related_access(
        db=db,
        current_user=current_user,
        module=CRM_C_SCOPE_MODULES["customer"],
        owner_id=item.owner_id,
        created_by=item.created_by,
    )
    phone = _normalize_phone(payload.phone)
    if phone:
        exists = db.query(Customer.id).filter(
            Customer.phone == phone,
            Customer.id != item.id,
            Customer.is_deleted.is_(False),
        ).first()
        if exists:
            raise AppError("CRM-C-CUSTOMER-CONFLICT-001", "手机号已存在客户", 409)
    data = payload.model_dump(by_alias=False)
    tag_snapshots = _normalize_tag_snapshots(db, data.get("tags"), "CUSTOMER")
    before = {
        "customerName": item.customer_name,
        "phone": item.phone,
        "idCardNo": item.id_card_no,
        "ownerId": item.owner_id,
        "status": item.status,
        "tags": _tag_names(item.tags),
    }
    owner_id = _resolve_customer_owner_for_payload(db, current_user, data.get("owner_id"))
    for field in [
        "customer_name",
        "id_card_no",
        "customer_type",
        "sex",
        "age",
        "wechat",
        "city",
        "address",
        "email",
        "company_name",
        "education",
        "lifecycle_stage",
        "source_code",
        "status",
        "remark",
    ]:
        if field == "city":
            value = _normalize_region_codes(data.get(field))
        elif field == "id_card_no":
            value = _normalize_optional_id_card_no(data.get(field))
        else:
            value = data.get(field)
        setattr(item, field, value)
    item.owner_id = owner_id
    item.phone = phone
    item.tags = tag_snapshots
    item.updated_by = current_user.id
    db.add(item)
    db.commit()
    db.refresh(item)
    _audit_target(
        "crm_c_customer",
        item.id,
        item.customer_name,
        f"修改客户【{item.customer_name}】：客户姓名、联系电话、归属销售、状态",
        {
            "before": before,
            "after": {
                "customerName": item.customer_name,
                "phone": item.phone,
                "idCardNo": item.id_card_no,
                "ownerId": item.owner_id,
                "status": item.status,
                "tags": _tag_names(item.tags),
            },
        },
    )
    return item


def get_c_customer_detail(db: Session, customer_id: int, current_user: UnifiedUser) -> dict:
    """Return C-end customer detail with follow records."""
    item = _get_customer_or_404(db, customer_id)
    _assert_related_access(
        db=db,
        current_user=current_user,
        module=CRM_C_SCOPE_MODULES["customer"],
        owner_id=item.owner_id,
        created_by=item.created_by,
    )
    labels = _option_label_map(db)
    owner_map = _get_user_profile_map(db, {item.owner_id, item.created_by} - {None})
    follow_rows = _recent_follow_records(db, "customer", customer_id)
    creator_map = _get_user_profile_map(db, {row.created_by for row in follow_rows})
    related_leads = _related_customer_leads(db, item, current_user, labels)
    contracts = _customer_contracts(db, item, current_user)
    deal_orders = _customer_deal_orders(db, item, current_user)
    return {
        "customer": serialize_c_customer(item, labels, owner_map.get(item.owner_id, {}).get("name")),
        "followRecords": [
            serialize_follow_record(
                row,
                creator_map.get(row.created_by, {}).get("name"),
                creator_map.get(row.created_by, {}).get("avatar"),
            )
            for row in follow_rows
        ],
        "relatedLeads": related_leads,
        "contracts": contracts,
        "dealOrders": deal_orders,
        "confirmDealEnabled": False,
    }


def create_customer_follow_record(
    db: Session,
    customer_id: int,
    payload: FollowRecordCreateRequest,
    current_user: UnifiedUser,
) -> FollowRecord:
    """Create one follow record for a customer and update customer follow snapshots."""
    customer = _get_customer_or_404(db, customer_id)
    _assert_related_access(
        db=db,
        current_user=current_user,
        module=CRM_C_SCOPE_MODULES["customer"],
        owner_id=customer.owner_id,
        created_by=customer.created_by,
    )
    record = _build_follow_record("customer", customer.id, None, payload, current_user)
    customer.last_follow_time = _now_iso()
    customer.next_follow_time = payload.next_follow_time
    customer.updated_by = current_user.id
    db.add(record)
    db.add(customer)
    db.commit()
    db.refresh(record)
    _audit_target("crm_c_customer", customer.id, customer.customer_name, f"为客户【{customer.customer_name}】添加跟进记录")
    return record


def list_c_follow_records(
    db: Session,
    current_user: UnifiedUser,
    biz_type: str | None = None,
    keyword: str | None = None,
    follow_way: str | None = None,
    result_status: str | None = None,
    follow_date: str | None = None,
    follow_date_from: str | None = None,
    follow_date_to: str | None = None,
    owner_id: int | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int, dict]:
    """List C-end lead and customer follow records."""
    visible_lead_ids = _visible_lead_ids(db, current_user)
    visible_customer_ids = _visible_customer_ids(db, current_user)
    query = db.query(FollowRecord).filter(FollowRecord.biz_type.in_(["lead", "customer"]))
    query = query.filter(
        or_(
            (FollowRecord.biz_type == "lead") & FollowRecord.biz_id.in_(visible_lead_ids or [-1]),
            (FollowRecord.biz_type == "customer") & FollowRecord.biz_id.in_(visible_customer_ids or [-1]),
        )
    )
    if biz_type:
        query = query.filter(FollowRecord.biz_type == biz_type)
    if follow_way:
        query = query.filter(FollowRecord.follow_way == follow_way)
    if result_status:
        query = query.filter(FollowRecord.record_type == result_status)
    if follow_date:
        query = query.filter(cast(FollowRecord.created_at, String).like(f"{follow_date}%"))
    follow_start = _parse_datetime_text(follow_date_from)
    if follow_start:
        query = query.filter(FollowRecord.created_at >= follow_start)
    follow_end = _parse_datetime_text(follow_date_to)
    if follow_end:
        if len(follow_date_to or "") <= 10:
            follow_end = follow_end + timedelta(days=1) - timedelta(microseconds=1)
        query = query.filter(FollowRecord.created_at <= follow_end)
    if owner_id:
        query = query.filter(FollowRecord.created_by == owner_id)
    if keyword:
        pattern = f"%{keyword}%"
        lead_ids = [
            row[0]
            for row in db.query(Lead.id)
            .filter(Lead.id.in_(visible_lead_ids or [-1]), or_(Lead.lead_name.ilike(pattern), Lead.phone.ilike(pattern)))
            .all()
        ]
        customer_ids = [
            row[0]
            for row in db.query(Customer.id)
            .filter(Customer.id.in_(visible_customer_ids or [-1]), or_(Customer.customer_name.ilike(pattern), Customer.phone.ilike(pattern)))
            .all()
        ]
        query = query.filter(
            or_(
                FollowRecord.content.ilike(pattern),
                (FollowRecord.biz_type == "lead") & FollowRecord.biz_id.in_(lead_ids or [-1]),
                (FollowRecord.biz_type == "customer") & FollowRecord.biz_id.in_(customer_ids or [-1]),
            )
        )
    stats = _follow_record_stats(query)
    total = query.count()
    rows = query.order_by(FollowRecord.created_at.desc(), FollowRecord.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return _serialize_follow_rows(db, rows), total, stats


def list_c_follow_reminders(
    db: Session,
    current_user: UnifiedUser,
    reminder_type: str | None = None,
    biz_type: str | None = None,
    owner_id: int | None = None,
    reminder_date: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int, dict]:
    """List C-end follow reminders from the independent reminder module."""
    from app.services.reminders import list_reminder_tasks_for_crm

    return list_reminder_tasks_for_crm(
        db,
        current_user,
        reminder_type=reminder_type,
        biz_type=biz_type,
        owner_id=owner_id,
        reminder_date=reminder_date,
        page=page,
        page_size=page_size,
    )


def serialize_crm_lead_rule(item: CrmLeadRule) -> dict:
    """Serialize global CRM lead rule settings."""
    return {
        "id": item.id,
        "ruleKey": item.rule_key,
        "autoAssignEnabled": item.auto_assign_enabled,
        "autoAssignStrategy": item.auto_assign_strategy,
        "recycleEnabled": item.recycle_enabled,
        "noFollowRecycleDays": item.no_follow_recycle_days,
        "noFollowRecycleReason": item.no_follow_recycle_reason,
        "maxClaimPerDay": item.max_claim_per_day,
        "maxOwnedLeads": item.max_owned_leads,
        "claimCooldownMinutes": item.claim_cooldown_minutes,
        "notifyEnabled": item.notify_enabled,
        "notifyBeforeMinutes": item.notify_before_minutes,
        "settings": item.settings or {},
        "status": item.status,
        "remark": item.remark,
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def get_crm_lead_rule(db: Session) -> dict:
    """Return global CRM lead rule settings."""
    return serialize_crm_lead_rule(_get_or_create_rule(db))


def update_crm_lead_rule(db: Session, payload: CrmLeadRuleUpdateRequest, current_user: UnifiedUser) -> dict:
    """Update global CRM lead rule settings."""
    item = _get_or_create_rule(db)
    item.auto_assign_enabled = payload.auto_assign_enabled
    item.auto_assign_strategy = payload.auto_assign_strategy
    item.recycle_enabled = payload.recycle_enabled
    item.no_follow_recycle_days = payload.no_follow_recycle_days
    item.no_follow_recycle_reason = payload.no_follow_recycle_reason
    item.max_claim_per_day = payload.max_claim_per_day
    item.max_owned_leads = payload.max_owned_leads
    item.claim_cooldown_minutes = payload.claim_cooldown_minutes
    item.notify_enabled = payload.notify_enabled
    item.notify_before_minutes = payload.notify_before_minutes
    item.settings = payload.settings
    item.remark = payload.remark
    item.updated_by = current_user.id
    db.add(item)
    db.commit()
    db.refresh(item)
    return serialize_crm_lead_rule(item)


def serialize_receipt_account(item: SystemReceiptAccount) -> dict:
    """Serialize one receipt account for settings and deal forms."""
    return {
        "id": item.id,
        "businessSubjectId": item.business_subject_id,
        "businessSubjectName": item.business_subject_name,
        "businessSubjectSnapshot": item.business_subject_snapshot,
        "accountName": item.account_name,
        "bankName": item.bank_name,
        "accountNoMasked": item.account_no_masked or _mask_account_no(item.account_no),
        "accountType": item.account_type,
        "isDefault": item.is_default,
        "status": item.status,
        "remark": item.remark,
        "createdBy": item.created_by,
        "updatedBy": item.updated_by,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def list_receipt_accounts(
    db: Session,
    *,
    keyword: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int]:
    """List receipt accounts with pagination."""
    query = db.query(SystemReceiptAccount).filter(SystemReceiptAccount.is_deleted.is_(False))
    if keyword:
        pattern = f"%{keyword}%"
        query = query.filter(
            or_(
                SystemReceiptAccount.account_name.ilike(pattern),
                SystemReceiptAccount.bank_name.ilike(pattern),
                SystemReceiptAccount.account_no_masked.ilike(pattern),
            )
        )
    if status:
        query = query.filter(SystemReceiptAccount.status == status)
    total = query.count()
    rows = (
        query.order_by(SystemReceiptAccount.is_default.desc(), SystemReceiptAccount.created_at.desc(), SystemReceiptAccount.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return [serialize_receipt_account(item) for item in rows], total


def list_receipt_account_options(db: Session) -> list[dict]:
    """List active receipt account options for bank transfer deals."""
    rows = (
        db.query(SystemReceiptAccount)
        .filter(SystemReceiptAccount.is_deleted.is_(False), SystemReceiptAccount.status == "ACTIVE")
        .order_by(SystemReceiptAccount.is_default.desc(), SystemReceiptAccount.created_at.desc(), SystemReceiptAccount.id.desc())
        .all()
    )
    return [serialize_receipt_account(item) for item in rows]


def _unset_other_default_receipt_accounts(db: Session, *, except_id: int | None = None) -> None:
    """Keep only one active default receipt account."""
    query = db.query(SystemReceiptAccount).filter(SystemReceiptAccount.is_deleted.is_(False), SystemReceiptAccount.is_default.is_(True))
    if except_id is not None:
        query = query.filter(SystemReceiptAccount.id != except_id)
    query.update({"is_default": False}, synchronize_session=False)


def _apply_receipt_account_payload(
    db: Session,
    item: SystemReceiptAccount,
    payload: SystemReceiptAccountCreateRequest | SystemReceiptAccountUpdateRequest,
    current_user: UnifiedUser,
) -> None:
    """Apply validated receipt account form values onto one model."""
    status = payload.status.upper()
    if status not in {"ACTIVE", "DISABLED"}:
        raise AppError("SETTINGS-RECEIPT-ACCOUNT-STATUS-001", "收款账户状态不合法", 400)
    account_type = payload.account_type.upper()
    if account_type not in {"BANK", "BANK_TRANSFER", "SCAN_PAY"}:
        raise AppError("SETTINGS-RECEIPT-ACCOUNT-TYPE-001", "收款账户类型不合法", 400)
    subject = _active_business_subject_or_404(db, payload.business_subject_id)
    item.business_subject_id = subject.id
    item.business_subject_name = subject.subject_name
    item.business_subject_snapshot = _business_subject_snapshot(subject)
    item.account_name = payload.account_name.strip()
    item.bank_name = _normalize_text(payload.bank_name)
    if payload.account_no is not None:
        account_no = payload.account_no.strip()
        item.account_no = account_no
        item.account_no_masked = _mask_account_no(account_no)
    item.account_type = account_type
    item.is_default = payload.is_default
    item.status = status
    item.updated_by = current_user.id
    item.remark = _normalize_text(payload.remark)


def create_receipt_account(db: Session, payload: SystemReceiptAccountCreateRequest, current_user: UnifiedUser) -> dict:
    """Create one receipt account."""
    item = SystemReceiptAccount(created_by=current_user.id)
    _apply_receipt_account_payload(db, item, payload, current_user)
    db.add(item)
    db.flush()
    if item.is_default:
        _unset_other_default_receipt_accounts(db, except_id=item.id)
    db.commit()
    db.refresh(item)
    _audit_target(
        "system_receipt_account",
        item.id,
        item.account_name,
        f"新增收款账户【{item.account_name}】",
        {"accountName": item.account_name, "bankName": item.bank_name, "status": item.status},
    )
    return serialize_receipt_account(item)


def update_receipt_account(
    db: Session,
    account_id: int,
    payload: SystemReceiptAccountUpdateRequest,
    current_user: UnifiedUser,
) -> dict:
    """Update one receipt account."""
    item = (
        db.query(SystemReceiptAccount)
        .filter(SystemReceiptAccount.id == account_id, SystemReceiptAccount.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("SETTINGS-RECEIPT-ACCOUNT-404", "收款账户不存在", 404)
    before = serialize_receipt_account(item)
    _apply_receipt_account_payload(db, item, payload, current_user)
    db.add(item)
    db.flush()
    if item.is_default:
        _unset_other_default_receipt_accounts(db, except_id=item.id)
    db.commit()
    db.refresh(item)
    after = serialize_receipt_account(item)
    _audit_target(
        "system_receipt_account",
        item.id,
        item.account_name,
        f"编辑收款账户【{item.account_name}】",
        {"before": before, "after": after},
    )
    return after


def update_receipt_account_status(
    db: Session,
    account_id: int,
    payload: SystemReceiptAccountStatusRequest,
    current_user: UnifiedUser,
) -> dict:
    """Enable or disable one receipt account."""
    status = payload.status.upper()
    if status not in {"ACTIVE", "DISABLED"}:
        raise AppError("SETTINGS-RECEIPT-ACCOUNT-STATUS-002", "收款账户状态不合法", 400)
    item = (
        db.query(SystemReceiptAccount)
        .filter(SystemReceiptAccount.id == account_id, SystemReceiptAccount.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("SETTINGS-RECEIPT-ACCOUNT-404", "收款账户不存在", 404)
    before_status = item.status
    item.status = status
    item.updated_by = current_user.id
    if status == "DISABLED":
        item.is_default = False
    db.add(item)
    db.commit()
    db.refresh(item)
    _audit_target(
        "system_receipt_account",
        item.id,
        item.account_name,
        f"{'启用' if status == 'ACTIVE' else '停用'}收款账户【{item.account_name}】",
        {"beforeStatus": before_status, "afterStatus": status},
    )
    return serialize_receipt_account(item)


TAG_MODULE_LABELS = {
    "ALL": "全部",
    "LEAD": "线索",
    "CUSTOMER": "客户",
    "SCRIPT": "话术",
}

TAG_MODULE_ORDER = ["LEAD", "CUSTOMER", "SCRIPT"]


def _normalize_tag_module(module: str | None) -> str:
    """Normalize and validate one tag module code."""
    normalized = (module or "CUSTOMER").strip().upper()
    if normalized not in TAG_MODULE_LABELS:
        raise AppError("SETTINGS-TAG-MODULE-001", "标签适用对象不合法", 400)
    return normalized


def _normalize_tag_modules(module: str | list[str] | None) -> list[str]:
    """Normalize tag group module selections; ALL is mutually exclusive."""
    raw_items = module if isinstance(module, list) else str(module or "CUSTOMER").split(",")
    modules: list[str] = []
    for item in raw_items:
        normalized = _normalize_tag_module(str(item))
        if normalized not in modules:
            modules.append(normalized)
    if "ALL" in modules:
        return ["ALL"]
    ordered = [item for item in TAG_MODULE_ORDER if item in modules]
    return ordered or ["CUSTOMER"]


def _normalize_tag_module_storage(module: str | list[str] | None) -> str:
    """Return the canonical storage value for selected tag modules."""
    return ",".join(_normalize_tag_modules(module))


def _tag_group_modules(item_or_module: SystemTagGroup | str | None) -> list[str]:
    """Return normalized module codes saved on a tag group."""
    module = item_or_module.module if isinstance(item_or_module, SystemTagGroup) else item_or_module
    return _normalize_tag_modules(module)


def _tag_module_label(module: str | list[str] | None) -> str:
    """Return Chinese labels for one or more saved tag modules."""
    return "、".join(TAG_MODULE_LABELS.get(item, item) for item in _normalize_tag_modules(module))


def _tag_group_module_condition(column, modules: set[str]):
    """Build a SQL condition that matches comma-separated tag module storage."""
    conditions = []
    for module in modules:
        conditions.extend(
            [
                column == module,
                column.like(f"{module},%"),
                column.like(f"%,{module},%"),
                column.like(f"%,{module}"),
            ]
        )
    return or_(*conditions)


def _validate_tag_status(status: str | None) -> str:
    """Normalize and validate one tag status code."""
    normalized = (status or "ACTIVE").strip().upper()
    if normalized not in {"ACTIVE", "DISABLED"}:
        raise AppError("SETTINGS-TAG-STATUS-001", "标签状态不合法", 400)
    return normalized


def _validate_tag_color(color: str | None) -> str:
    """Normalize and validate one hexadecimal tag color."""
    normalized = (color or "#3D96FF").strip()
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", normalized):
        raise AppError("SETTINGS-TAG-COLOR-001", "标签颜色格式不合法", 400)
    return normalized.upper()


def serialize_tag(item: SystemTag) -> dict:
    """Serialize one tag row for settings management."""
    return {
        "id": item.id,
        "groupId": item.tag_group_id,
        "legacyId": item.legacy_id,
        "tagName": item.tag_name,
        "color": item.color,
        "sort": item.sort,
        "status": item.status,
        "remark": item.remark,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def serialize_tag_group(item: SystemTagGroup, tag_count: int = 0) -> dict:
    """Serialize one tag group row for settings management."""
    return {
        "id": item.id,
        "legacyId": item.legacy_id,
        "groupName": item.group_name,
        "module": item.module,
        "modules": _tag_group_modules(item),
        "moduleLabel": _tag_module_label(item.module),
        "sort": item.sort,
        "status": item.status,
        "tagCount": tag_count,
        "remark": item.remark,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def list_tag_groups(db: Session, *, keyword: str | None = None, module: str | None = None) -> list[dict]:
    """List tag groups ordered by sort and creation time."""
    query = db.query(SystemTagGroup).filter(SystemTagGroup.is_deleted.is_(False))
    if keyword:
        query = query.filter(SystemTagGroup.group_name.ilike(f"%{keyword.strip()}%"))
    if module:
        query = query.filter(_tag_group_module_condition(SystemTagGroup.module, {_normalize_tag_module(module)}))
    rows = query.order_by(SystemTagGroup.sort.asc(), SystemTagGroup.created_at.desc(), SystemTagGroup.id.desc()).all()
    counts = dict(
        db.query(SystemTag.tag_group_id, func.count(SystemTag.id))
        .filter(SystemTag.is_deleted.is_(False))
        .group_by(SystemTag.tag_group_id)
        .all()
    )
    return [serialize_tag_group(item, int(counts.get(item.id, 0))) for item in rows]


def get_tag_group_or_404(db: Session, group_id: int) -> SystemTagGroup:
    """Return one non-deleted tag group or raise a 404 error."""
    item = (
        db.query(SystemTagGroup)
        .filter(SystemTagGroup.id == group_id, SystemTagGroup.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("SETTINGS-TAG-GROUP-404", "标签分组不存在", 404)
    return item


def list_tags(db: Session, group_id: int, *, keyword: str | None = None) -> list[dict]:
    """List tags in one group."""
    get_tag_group_or_404(db, group_id)
    query = db.query(SystemTag).filter(SystemTag.tag_group_id == group_id, SystemTag.is_deleted.is_(False))
    if keyword:
        query = query.filter(SystemTag.tag_name.ilike(f"%{keyword.strip()}%"))
    rows = query.order_by(SystemTag.sort.asc(), SystemTag.created_at.desc(), SystemTag.id.desc()).all()
    return [serialize_tag(item) for item in rows]


def list_tag_options(db: Session, *, module: str) -> list[dict]:
    """List active tag groups and tags for one CRM object module."""
    modules = _allowed_tag_modules(module)
    groups = (
        db.query(SystemTagGroup)
        .filter(
            _tag_group_module_condition(SystemTagGroup.module, modules),
            SystemTagGroup.status == "ACTIVE",
            SystemTagGroup.is_deleted.is_(False),
        )
        .order_by(SystemTagGroup.sort.asc(), SystemTagGroup.created_at.desc(), SystemTagGroup.id.desc())
        .all()
    )
    if not groups:
        return []
    tags = (
        db.query(SystemTag)
        .filter(
            SystemTag.tag_group_id.in_([item.id for item in groups]),
            SystemTag.status == "ACTIVE",
            SystemTag.is_deleted.is_(False),
        )
        .order_by(SystemTag.sort.asc(), SystemTag.created_at.desc(), SystemTag.id.desc())
        .all()
    )
    tags_by_group: dict[int, list[dict]] = {}
    for tag in tags:
        tags_by_group.setdefault(tag.tag_group_id, []).append(serialize_tag(tag))
    return [
        {**serialize_tag_group(group, len(tags_by_group.get(group.id, []))), "tags": tags_by_group.get(group.id, [])}
        for group in groups
        if tags_by_group.get(group.id)
    ]


def _ensure_tag_group_name_unique(db: Session, group_name: str, module: str, *, exclude_id: int | None = None) -> None:
    """Ensure one tag group name is unique across overlapping applicable objects."""
    query = db.query(SystemTagGroup).filter(
        SystemTagGroup.group_name == group_name,
        SystemTagGroup.is_deleted.is_(False),
    )
    if exclude_id is not None:
        query = query.filter(SystemTagGroup.id != exclude_id)
    next_modules = set(_tag_group_modules(module))
    rows = query.all()
    if any(next_modules & set(_tag_group_modules(item)) or "ALL" in next_modules or "ALL" in _tag_group_modules(item) for item in rows):
        raise AppError("SETTINGS-TAG-GROUP-DUPLICATE", "同一适用对象下已存在同名标签分组", 400)


def _ensure_tag_name_unique(db: Session, group_id: int, tag_name: str, *, exclude_id: int | None = None) -> None:
    """Ensure one tag name is unique within the same group."""
    query = db.query(SystemTag).filter(
        SystemTag.tag_group_id == group_id,
        SystemTag.tag_name == tag_name,
        SystemTag.is_deleted.is_(False),
    )
    if exclude_id is not None:
        query = query.filter(SystemTag.id != exclude_id)
    if query.first() is not None:
        raise AppError("SETTINGS-TAG-DUPLICATE", "当前分组下已存在同名标签", 400)


def create_tag_group(db: Session, payload: SystemTagGroupCreateRequest, current_user: UnifiedUser) -> dict:
    """Create one tag group."""
    group_name = payload.group_name.strip()
    module = _normalize_tag_module_storage(payload.module)
    status = _validate_tag_status(payload.status)
    _ensure_tag_group_name_unique(db, group_name, module)
    item = SystemTagGroup(
        group_name=group_name,
        module=module,
        sort=payload.sort,
        status=status,
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=_normalize_text(payload.remark),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    _audit_target(
        "system_tag_group",
        item.id,
        item.group_name,
        f"新增标签分组【{item.group_name}】",
        {"groupName": item.group_name, "module": _tag_module_label(item.module), "status": item.status},
    )
    return serialize_tag_group(item, 0)


def update_tag_group(db: Session, group_id: int, payload: SystemTagGroupUpdateRequest, current_user: UnifiedUser) -> dict:
    """Update one tag group."""
    item = get_tag_group_or_404(db, group_id)
    before = serialize_tag_group(item)
    group_name = payload.group_name.strip()
    module = _normalize_tag_module_storage(payload.module)
    status = _validate_tag_status(payload.status)
    _ensure_tag_group_name_unique(db, group_name, module, exclude_id=item.id)
    item.group_name = group_name
    item.module = module
    item.sort = payload.sort
    item.status = status
    item.updated_by = current_user.id
    item.remark = _normalize_text(payload.remark)
    db.add(item)
    db.commit()
    db.refresh(item)
    after = serialize_tag_group(item)
    _audit_target("system_tag_group", item.id, item.group_name, f"编辑标签分组【{item.group_name}】", {"before": before, "after": after})
    return after


def update_tag_group_status(db: Session, group_id: int, payload: SystemTagGroupStatusRequest, current_user: UnifiedUser) -> dict:
    """Enable or disable one tag group."""
    item = get_tag_group_or_404(db, group_id)
    before_status = item.status
    item.status = _validate_tag_status(payload.status)
    item.updated_by = current_user.id
    db.add(item)
    db.commit()
    db.refresh(item)
    _audit_target(
        "system_tag_group",
        item.id,
        item.group_name,
        f"{'启用' if item.status == 'ACTIVE' else '停用'}标签分组【{item.group_name}】",
        {"beforeStatus": before_status, "afterStatus": item.status},
    )
    return serialize_tag_group(item)


def create_tag(db: Session, group_id: int, payload: SystemTagCreateRequest, current_user: UnifiedUser) -> dict:
    """Create one tag in a group."""
    group = get_tag_group_or_404(db, group_id)
    tag_name = payload.tag_name.strip()
    _ensure_tag_name_unique(db, group.id, tag_name)
    item = SystemTag(
        tag_group_id=group.id,
        tag_name=tag_name,
        color=_validate_tag_color(payload.color),
        sort=payload.sort,
        status=_validate_tag_status(payload.status),
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=_normalize_text(payload.remark),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    _audit_target(
        "system_tag",
        item.id,
        item.tag_name,
        f"在分组【{group.group_name}】新增标签【{item.tag_name}】",
        {"groupId": group.id, "groupName": group.group_name, "tagName": item.tag_name, "color": item.color},
    )
    return serialize_tag(item)


def update_tag(db: Session, tag_id: int, payload: SystemTagUpdateRequest, current_user: UnifiedUser) -> dict:
    """Update one tag."""
    item = db.query(SystemTag).filter(SystemTag.id == tag_id, SystemTag.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("SETTINGS-TAG-404", "标签不存在", 404)
    group = get_tag_group_or_404(db, item.tag_group_id)
    before = serialize_tag(item)
    tag_name = payload.tag_name.strip()
    _ensure_tag_name_unique(db, item.tag_group_id, tag_name, exclude_id=item.id)
    item.tag_name = tag_name
    item.color = _validate_tag_color(payload.color)
    item.sort = payload.sort
    item.status = _validate_tag_status(payload.status)
    item.updated_by = current_user.id
    item.remark = _normalize_text(payload.remark)
    db.add(item)
    db.commit()
    db.refresh(item)
    after = serialize_tag(item)
    _audit_target("system_tag", item.id, item.tag_name, f"编辑分组【{group.group_name}】标签【{item.tag_name}】", {"before": before, "after": after})
    return after


def serialize_field_option(item: FieldOption) -> dict:
    """Serialize one field option."""
    return {
        "id": item.id,
        "fieldDefinitionId": item.field_definition_id,
        "legacyId": item.legacy_id,
        "optionValue": item.option_value,
        "optionLabel": item.option_label,
        "color": item.color,
        "extra": _serialize_jsonish(item.extra) or {},
        "sort": item.sort,
        "status": item.status,
        "remark": item.remark,
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def serialize_field_definition(item: FieldDefinition, options: list[FieldOption] | None = None) -> dict:
    """Serialize one field definition."""
    return {
        "id": item.id,
        "fieldCode": item.field_code,
        "fieldName": item.field_name,
        "bizType": item.biz_type,
        "sourceType": item.source_type,
        "isSystem": item.is_system,
        "sort": item.sort,
        "status": item.status,
        "remark": item.remark,
        "updatedAt": _serialize_timestamp(item.updated_at),
        "options": [serialize_field_option(option) for option in options] if options is not None else [],
    }


def list_field_definitions(
    db: Session,
    keyword: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int]:
    """List field definitions with options."""
    query = db.query(FieldDefinition).filter(FieldDefinition.is_deleted.is_(False))
    if keyword:
        pattern = f"%{keyword}%"
        query = query.filter(or_(FieldDefinition.field_code.ilike(pattern), FieldDefinition.field_name.ilike(pattern)))
    if status:
        query = query.filter(FieldDefinition.status == status)
    total = query.count()
    rows = query.order_by(FieldDefinition.sort.asc(), FieldDefinition.id.asc()).offset((page - 1) * page_size).limit(page_size).all()
    option_map = _option_map_for_definitions(db, [item.id for item in rows])
    return [serialize_field_definition(item, option_map.get(item.id, [])) for item in rows], total


def list_field_option_groups(db: Session) -> dict:
    """Return active field options grouped by field code."""
    definitions = db.query(FieldDefinition).filter(FieldDefinition.is_deleted.is_(False)).all()
    options = db.query(FieldOption).filter(FieldOption.is_deleted.is_(False)).order_by(FieldOption.sort.asc(), FieldOption.id.asc()).all()
    definition_map = {item.id: item for item in definitions}
    grouped: dict[str, list[dict]] = {
        field_code: [{"value": option["value"], "label": option["label"]} for option in rows]
        for field_code, rows in CODE_FIXED_OPTIONS.items()
    }
    for option in options:
        definition = definition_map.get(option.field_definition_id)
        if definition is None:
            continue
        grouped.setdefault(definition.field_code, []).append(
            {
                "value": option.option_value,
                "label": option.option_label,
                "color": option.color,
                "status": option.status,
            }
        )
    return grouped


def create_field_definition(db: Session, payload: FieldDefinitionCreateRequest, current_user: UnifiedUser) -> dict:
    """Create one configurable field definition."""
    exists = db.query(FieldDefinition.id).filter(
        FieldDefinition.field_code == payload.field_code,
        FieldDefinition.is_deleted.is_(False),
    ).first()
    if exists:
        raise AppError("CRM-FIELD-CONFLICT-001", "字段编码已存在", 409)
    item = FieldDefinition(
        field_code=payload.field_code,
        field_name=payload.field_name,
        biz_type=payload.biz_type,
        source_type=payload.source_type,
        is_system=payload.is_system,
        sort=payload.sort,
        status=payload.status,
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=payload.remark,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return serialize_field_definition(item, [])


def update_field_definition(
    db: Session,
    field_id: int,
    payload: FieldDefinitionUpdateRequest,
    current_user: UnifiedUser,
) -> dict:
    """Update one configurable field definition."""
    item = _get_field_definition_or_404(db, field_id)
    item.field_name = payload.field_name
    item.biz_type = payload.biz_type
    item.source_type = payload.source_type
    item.is_system = payload.is_system
    item.sort = payload.sort
    item.status = payload.status
    item.remark = payload.remark
    item.updated_by = current_user.id
    db.add(item)
    db.commit()
    db.refresh(item)
    return serialize_field_definition(item, _option_map_for_definitions(db, [item.id]).get(item.id, []))


def create_field_option(
    db: Session,
    field_id: int,
    payload: FieldOptionCreateRequest,
    current_user: UnifiedUser,
) -> dict:
    """Create one field option."""
    _get_field_definition_or_404(db, field_id)
    _ensure_option_value_unique(db, field_id, payload.option_value)
    item = FieldOption(
        field_definition_id=field_id,
        option_value=payload.option_value,
        option_label=payload.option_label,
        color=payload.color,
        extra=payload.extra,
        sort=payload.sort,
        status=payload.status,
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=payload.remark,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return serialize_field_option(item)


def update_field_option(
    db: Session,
    option_id: int,
    payload: FieldOptionUpdateRequest,
    current_user: UnifiedUser,
) -> dict:
    """Update one field option."""
    item = _get_field_option_or_404(db, option_id)
    _ensure_option_value_unique(db, item.field_definition_id, payload.option_value, option_id)
    item.option_value = payload.option_value
    item.option_label = payload.option_label
    item.color = payload.color
    item.extra = payload.extra
    item.sort = payload.sort
    item.status = payload.status
    item.remark = payload.remark
    item.updated_by = current_user.id
    db.add(item)
    db.commit()
    db.refresh(item)
    return serialize_field_option(item)


def delete_field_option(db: Session, option_id: int, current_user: UnifiedUser) -> None:
    """Soft delete one field option."""
    item = _get_field_option_or_404(db, option_id)
    delete_suffix = f"__deleted_{item.id}"
    item.is_deleted = True
    item.updated_by = current_user.id
    item.option_value = f"{item.option_value[:128 - len(delete_suffix)]}{delete_suffix}"
    db.add(item)
    db.commit()


def sort_field_options(
    db: Session,
    field_id: int,
    payload: FieldOptionSortRequest,
    current_user: UnifiedUser,
) -> list[dict]:
    """Persist field option order by the submitted id sequence."""
    _get_field_definition_or_404(db, field_id)
    option_ids = list(dict.fromkeys(payload.option_ids))
    if len(option_ids) != len(payload.option_ids):
        raise AppError("CRM-FIELD-OPTION-SORT-INVALID-001", "选项排序包含重复数据", 400)
    options = (
        db.query(FieldOption)
        .filter(
            FieldOption.field_definition_id == field_id,
            FieldOption.id.in_(option_ids),
            FieldOption.is_deleted.is_(False),
        )
        .all()
    )
    option_map = {item.id: item for item in options}
    if len(option_map) != len(option_ids):
        raise AppError("CRM-FIELD-OPTION-SORT-INVALID-002", "选项排序数据不完整", 400)
    active_count = (
        db.query(FieldOption.id)
        .filter(FieldOption.field_definition_id == field_id, FieldOption.is_deleted.is_(False))
        .count()
    )
    if active_count != len(option_ids):
        raise AppError("CRM-FIELD-OPTION-SORT-INVALID-003", "选项排序数据不完整", 400)
    for index, option_id in enumerate(option_ids, start=1):
        item = option_map[option_id]
        item.sort = index
        item.updated_by = current_user.id
        db.add(item)
    db.commit()
    ordered_options = (
        db.query(FieldOption)
        .filter(FieldOption.field_definition_id == field_id, FieldOption.is_deleted.is_(False))
        .order_by(FieldOption.sort.asc(), FieldOption.id.asc())
        .all()
    )
    return [serialize_field_option(item) for item in ordered_options]


def _apply_city_filter(query, column, city: str | None):
    """Filter JSON region-code paths by one selected province/city/district code."""
    if not city:
        return query
    return query.filter(cast(column, String).ilike(f"%{city}%"))


def _apply_certificate_dimension_filter(query, work_type_id: int | None, work_level_id: int | None, work_direction_id: int | None):
    """Filter leads by selected certificate work dimensions."""
    if not any([work_type_id, work_level_id, work_direction_id]):
        return query
    query = query.join(Certificate, Lead.certificate_id == Certificate.id)
    if work_type_id:
        query = query.filter(Certificate.work_type_id == work_type_id)
    if work_level_id:
        query = query.filter(Certificate.work_level_id == work_level_id)
    if work_direction_id:
        query = query.filter(Certificate.work_direction_id == work_direction_id)
    return query.filter(Certificate.is_deleted.is_(False))


def _parse_tag_ids(value: str | None) -> list[int]:
    """Parse a comma-separated tag id query parameter."""
    if not value:
        return []
    tag_ids: list[int] = []
    for item in value.split(","):
        stripped = item.strip()
        if not stripped:
            continue
        try:
            tag_id = int(stripped)
        except ValueError as exc:
            raise AppError("CRM-C-TAG-FILTER-001", "标签筛选参数不合法", 400) from exc
        if tag_id > 0 and tag_id not in tag_ids:
            tag_ids.append(tag_id)
    return tag_ids


def _apply_tag_filter(query, column, tag_ids: list[int]):
    """Filter JSON tag snapshots by any selected tag id."""
    if not tag_ids:
        return query
    conditions = []
    text_column = cast(column, String)
    for tag_id in tag_ids:
        for suffix in [",", "}"]:
            conditions.append(text_column.ilike(f'%"tagId": {tag_id}{suffix}%'))
            conditions.append(text_column.ilike(f'%"tagId":{tag_id}{suffix}%'))
            conditions.append(text_column.ilike(f'%"tagId": "{tag_id}"{suffix}%'))
            conditions.append(text_column.ilike(f'%"tagId":"{tag_id}"{suffix}%'))
    return query.filter(or_(*conditions))


def _allowed_tag_modules(module: str) -> set[str]:
    """Return allowed tag group modules for one CRM business object."""
    normalized = _normalize_tag_module(module)
    return {normalized, "ALL"}


def _normalize_tag_snapshots(db: Session, raw_tags: list[dict] | None, module: str) -> list[dict]:
    """Validate selected tag ids and return stable display snapshots."""
    if not raw_tags:
        return []
    tag_ids: list[int] = []
    for item in raw_tags:
        raw_id = item.get("tagId") if isinstance(item, dict) else None
        if raw_id is None:
            continue
        try:
            tag_id = int(raw_id)
        except (TypeError, ValueError) as exc:
            raise AppError("CRM-C-TAG-INVALID-001", "标签数据不合法", 400) from exc
        if tag_id > 0 and tag_id not in tag_ids:
            tag_ids.append(tag_id)
    if not tag_ids:
        return []
    rows = (
        db.query(SystemTag, SystemTagGroup)
        .join(SystemTagGroup, SystemTag.tag_group_id == SystemTagGroup.id)
        .filter(
            SystemTag.id.in_(tag_ids),
            SystemTag.status == "ACTIVE",
            SystemTag.is_deleted.is_(False),
            SystemTagGroup.status == "ACTIVE",
            SystemTagGroup.is_deleted.is_(False),
            _tag_group_module_condition(SystemTagGroup.module, _allowed_tag_modules(module)),
        )
        .all()
    )
    tag_map = {tag.id: (tag, group) for tag, group in rows}
    if len(tag_map) != len(tag_ids):
        raise AppError("CRM-C-TAG-INVALID-002", "包含不可用或不适用的标签", 400)
    return [
        {
            "tagId": tag_map[tag_id][0].id,
            "tagName": tag_map[tag_id][0].tag_name,
            "color": tag_map[tag_id][0].color,
            "groupId": tag_map[tag_id][1].id,
        }
        for tag_id in tag_ids
    ]


def _tag_names(tags: list[dict] | None) -> list[str]:
    """Return tag names from saved tag snapshots."""
    return [str(item.get("tagName")) for item in (tags or []) if isinstance(item, dict) and item.get("tagName")]


def _apply_lead_filters(
    query,
    summary_query,
    keyword,
    channel,
    stage,
    deal_status,
    follow_status,
    assign_status,
    owner_id,
    city,
    work_type_id,
    work_level_id,
    work_direction_id,
    created_from,
    created_to,
    tag_ids,
):
    """Apply shared lead filters to list and summary queries."""
    if keyword:
        pattern = f"%{keyword}%"
        query = query.filter(or_(Lead.lead_name.ilike(pattern), Lead.phone.ilike(pattern), func.cast(Lead.id, String).ilike(pattern)))
        summary_query = summary_query.filter(or_(Lead.lead_name.ilike(pattern), Lead.phone.ilike(pattern), func.cast(Lead.id, String).ilike(pattern)))
    if channel:
        query = _apply_lead_channel_filter(query, channel)
        summary_query = _apply_lead_channel_filter(summary_query, channel)
    if deal_status == "DEAL":
        query = query.filter(_deal_lead_condition())
        summary_query = summary_query.filter(_deal_lead_condition())
    elif deal_status == "PENDING_DEAL":
        query = query.filter(not_(_deal_lead_condition()))
        summary_query = summary_query.filter(not_(_deal_lead_condition()))
    for column, value in [(Lead.stage, stage), (Lead.follow_status, follow_status), (Lead.owner_id, owner_id)]:
        if value:
            query = query.filter(column == value)
            summary_query = summary_query.filter(column == value)
    query = _apply_city_filter(query, Lead.city, city)
    summary_query = _apply_city_filter(summary_query, Lead.city, city)
    query = _apply_certificate_dimension_filter(query, work_type_id, work_level_id, work_direction_id)
    summary_query = _apply_certificate_dimension_filter(summary_query, work_type_id, work_level_id, work_direction_id)
    query = _apply_tag_filter(query, Lead.tags, tag_ids)
    summary_query = _apply_tag_filter(summary_query, Lead.tags, tag_ids)
    if assign_status == "pending":
        query = query.filter(Lead.owner_id.is_(None), Lead.in_public_pool.is_(False))
        summary_query = summary_query.filter(Lead.owner_id.is_(None), Lead.in_public_pool.is_(False))
    elif assign_status == "assigned":
        query = query.filter(Lead.owner_id.is_not(None), Lead.in_public_pool.is_(False))
        summary_query = summary_query.filter(Lead.owner_id.is_not(None), Lead.in_public_pool.is_(False))
    elif assign_status:
        query = query.filter(Lead.assign_status == assign_status)
        summary_query = summary_query.filter(Lead.assign_status == assign_status)
    created_start = _parse_datetime_text(created_from)
    if created_start:
        query = query.filter(Lead.created_at >= created_start)
        summary_query = summary_query.filter(Lead.created_at >= created_start)
    created_end = _parse_datetime_text(created_to)
    if created_end:
        query = query.filter(Lead.created_at <= created_end)
        summary_query = summary_query.filter(Lead.created_at <= created_end)
    return query, summary_query


def _build_lead_stats(db: Session, total_stats_query, channel_stats_query, selected_channel: str | None, labels: dict[str, dict[str, str]]) -> dict:
    """Build KPI stats for lead list pages."""
    today_start = datetime.combine(date.today(), datetime.min.time())
    week_start = today_start - timedelta(days=today_start.weekday())
    channel_summary = _build_channel_summary(total_stats_query, labels)
    channel_stats = _build_channel_stats(channel_stats_query, today_start, week_start) if selected_channel else None
    return {
        "total": total_stats_query.count(),
        "todayNew": total_stats_query.filter(Lead.created_at >= today_start).count(),
        "pendingFollow": total_stats_query.filter(_pending_follow_condition()).count(),
        "poolCount": total_stats_query.filter(Lead.in_public_pool.is_(True)).count(),
        "channelSummary": channel_summary,
        "channelStats": channel_stats,
    }


def _build_channel_stats(query, today_start: datetime, week_start: datetime) -> dict:
    """Build KPI stats for the selected channel tab only."""
    return {
        "todayNew": query.filter(Lead.created_at >= today_start).count(),
        "weekNew": query.filter(Lead.created_at >= week_start).count(),
        "pending": query.filter(Lead.assign_status.in_(["unassigned", "pooled"])).count(),
        "assigned": query.filter(Lead.owner_id.is_not(None), Lead.in_public_pool.is_(False)).count(),
        "conversionRate": _lead_conversion_rate(query),
    }


def _apply_lead_channel_filter(query, channel: str):
    """Filter leads by the unified source channel semantics used by the list tabs."""
    return query.filter(or_(Lead.channel == channel, Lead.source_code == channel))


def _build_channel_summary(query, labels: dict[str, dict[str, str]]) -> list[dict]:
    """Build source channel tab counts for the lead list."""
    channel_expr = func.coalesce(Lead.channel, Lead.source_code)
    rows = (
        query
        .with_entities(channel_expr.label("channel"), func.count(Lead.id))
        .group_by(channel_expr)
        .order_by(func.count(Lead.id).desc())
        .all()
    )
    return [
        {
            "channel": channel,
            "count": count,
        }
        for channel, count in rows
        if channel
    ]


def _pending_follow_condition():
    """Return the shared condition for pending C-end lead follow status."""
    return Lead.follow_status == "pending"


def _deal_lead_condition():
    """Return the shared condition for converted C-end leads."""
    return or_(
        Lead.status == "DEAL",
        Lead.conversion_status == "DEAL",
        Lead.conversion_status == "converted",
        Lead.follow_status == "converted",
        Lead.converted_customer_id.is_not(None),
    )


def _is_deal_lead(item: Lead) -> bool:
    """Return whether a lead has been converted into a deal/customer."""
    return (
        item.status == "DEAL"
        or item.conversion_status in {"DEAL", "converted"}
        or item.follow_status == "converted"
        or item.converted_customer_id is not None
    )


def _lead_conversion_rate(query) -> float:
    """Calculate a lightweight conversion rate for visible leads."""
    total = query.count()
    if total == 0:
        return 0.0
    converted = query.filter(_deal_lead_condition()).count()
    return round(converted * 100 / total, 1)


def _related_customer_leads(
    db: Session,
    customer: Customer,
    current_user: UnifiedUser,
    labels: dict[str, dict[str, str]],
) -> list[dict]:
    """Return visible leads associated with a customer by conversion id or phone."""
    phone = _normalize_phone(customer.phone)
    conditions = [Lead.converted_customer_id == customer.id]
    if phone:
        conditions.append(Lead.phone == phone)
    if not conditions:
        return []
    query = db.query(Lead).filter(Lead.is_deleted.is_(False), or_(*conditions))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["lead"])
    query = _apply_related_scope(query, Lead.owner_id, Lead.created_by, visible_user_ids)
    rows = query.order_by(Lead.created_at.desc(), Lead.id.desc()).limit(20).all()
    owner_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    certificate_map = _certificate_map(db, {row.certificate_id for row in rows})
    return [
        serialize_c_lead(row, labels, owner_map.get(row.owner_id, {}).get("name"), certificate_map.get(row.certificate_id))
        for row in rows
    ]


def _customer_deal_orders(db: Session, customer: Customer, current_user: UnifiedUser) -> list[dict]:
    """Return visible deal orders for one customer."""
    query = _c_order_query(db).filter(
        COrder.customer_id == customer.id,
        COrder.is_deleted.is_(False),
        COrder.product_id.is_not(None),
    )
    query = _apply_c_order_scope(query, current_user, db)
    rows = query.order_by(COrder.created_at.desc(), COrder.id.desc()).limit(20).all()
    contract_map = {
        item.order_id: item
        for item in db.query(CContract).filter(CContract.order_id.in_([row.id for row in rows] or [-1]), CContract.is_deleted.is_(False)).all()
    }
    owner_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    product_map = _c_order_product_detail_map(db, rows)
    fee_item_map = order_fee_item_map(db, [row.id for row in rows])
    channel_map = _c_order_channel_map(db, rows)
    approval_summary_map = _c_order_latest_approval_summary_map(db, [row.id for row in rows])
    product_change_summary_map = _c_order_product_change_summary_map(db, [row.id for row in rows])
    return [
        serialize_c_order(
            row,
            contract_map.get(row.id),
            owner_map.get(row.owner_id, {}).get("name"),
            product_map.get(row.product_id),
            fee_item_map.get(row.id),
            channel_map.get(row.channel_id),
        )
        | {"latestApproval": approval_summary_map.get(row.id)}
        | product_change_summary_map.get(row.id, {"hasActiveProductChange": False})
        for row in rows
    ]


def _c_order_product_detail_map(db: Session, rows: list[COrder]) -> dict[int, dict]:
    """Return product details with SKU items keyed by product id for C-end orders."""
    product_ids = [row.product_id for row in rows if row.product_id]
    if not product_ids:
        return {}
    products = db.query(CourseProduct).filter(CourseProduct.id.in_(product_ids)).all()
    sku_map = product_sku_map(db, [item.id for item in products])
    certificate_names = _certificate_map(db, {item.certificate_id for item in products})
    return {
        item.id: serialize_product(
            item,
            certificate_names.get(item.certificate_id).certificate_name if certificate_names.get(item.certificate_id) else None,
            sku_map.get(item.id, []),
        )
        for item in products
    }


def _c_order_channel_map(db: Session, rows: list[COrder]) -> dict[int, SystemOrderChannel]:
    """Return order channels keyed by channel id for C-end orders."""
    channel_ids = [row.channel_id for row in rows if row.channel_id]
    if not channel_ids:
        return {}
    return {
        item.id: item
        for item in db.query(SystemOrderChannel)
        .filter(SystemOrderChannel.id.in_(channel_ids), SystemOrderChannel.is_deleted.is_(False))
        .all()
    }


def _c_order_has_invoice_condition(db: Session, has_invoice: bool):
    """Return a query condition that reflects real invoice occupancy for C-end orders."""
    issued_order_ids = (
        db.query(FinanceInvoiceApplicationItem.order_id)
        .join(FinanceInvoiceApplication, FinanceInvoiceApplication.id == FinanceInvoiceApplicationItem.application_id)
        .filter(
            FinanceInvoiceApplicationItem.is_deleted.is_(False),
            FinanceInvoiceApplication.is_deleted.is_(False),
            FinanceInvoiceApplicationItem.order_id.is_not(None),
            FinanceInvoiceApplication.status.in_(["PENDING_ISSUE", "ISSUED", "PENDING_RED_FLUSH", "PARTIAL_RED_FLUSHED", "EXCEPTION"]),
        )
        .distinct()
    )
    direct_issued_order_ids = (
        db.query(FinanceInvoiceApplication.source_id)
        .filter(
            FinanceInvoiceApplication.is_deleted.is_(False),
            FinanceInvoiceApplication.source_table == "c_orders",
            FinanceInvoiceApplication.source_id.is_not(None),
            FinanceInvoiceApplication.status.in_(["PENDING_ISSUE", "ISSUED", "PENDING_RED_FLUSH", "PARTIAL_RED_FLUSHED", "EXCEPTION"]),
            ~exists()
            .where(FinanceInvoiceApplicationItem.application_id == FinanceInvoiceApplication.id)
            .where(FinanceInvoiceApplicationItem.is_deleted.is_(False)),
        )
        .distinct()
    )
    approving_order_ids = (
        db.query(FinanceInvoiceApprovalRequest.order_id)
        .filter(
            FinanceInvoiceApprovalRequest.is_deleted.is_(False),
            FinanceInvoiceApprovalRequest.order_id.is_not(None),
            FinanceInvoiceApprovalRequest.approval_status.in_(["PENDING_APPROVAL", "APPROVING"]),
        )
        .distinct()
    )
    has_invoice_condition = or_(COrder.id.in_(issued_order_ids), COrder.id.in_(direct_issued_order_ids), COrder.id.in_(approving_order_ids))
    return has_invoice_condition if has_invoice else not_(has_invoice_condition)


def _visible_related_customer_for_lead(
    db: Session,
    lead: Lead,
    orders: list[dict],
    current_user: UnifiedUser,
) -> dict | None:
    """Return the visible customer converted from one lead or linked order."""
    customer_ids = [lead.converted_customer_id] if lead.converted_customer_id else []
    customer_ids.extend(int(order["customerId"]) for order in orders if order.get("customerId"))
    customer_ids = list(dict.fromkeys(customer_ids))
    if not customer_ids:
        return None
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["customer"])
    query = db.query(Customer).filter(Customer.id.in_(customer_ids), Customer.is_deleted.is_(False))
    query = _apply_related_scope(query, Customer.owner_id, Customer.created_by, visible_user_ids)
    rows = query.all()
    customer_map = {row.id: row for row in rows}
    customer = next((customer_map.get(customer_id) for customer_id in customer_ids if customer_map.get(customer_id)), None)
    if customer is None:
        return None
    owner_map = _get_user_profile_map(db, {customer.owner_id} - {None})
    return serialize_c_customer(customer, None, owner_map.get(customer.owner_id, {}).get("name"))


def _lead_related_students(db: Session, orders: list[dict], current_user: UnifiedUser) -> list[dict]:
    """Return visible students linked to the lead's deal orders."""
    student_ids = sorted({int(order["studentId"]) for order in orders if order.get("studentId")})
    phones = sorted({str(order["phone"]).strip() for order in orders if order.get("phone")})
    if not student_ids and not phones:
        return []
    _, visible_user_ids = _get_scope_user_ids(db, current_user, "education:student:menu")
    filters = []
    if student_ids:
        filters.append(Student.id.in_(student_ids))
    if phones:
        filters.append(Student.phone.in_(phones))
    query = db.query(Student).filter(or_(*filters), Student.is_deleted.is_(False))
    if visible_user_ids is not None:
        if not visible_user_ids:
            return []
        sorted_ids = sorted(visible_user_ids)
        query = query.filter(
            or_(
                Student.owner_id.in_(sorted_ids),
                Student.source_owner_id.in_(sorted_ids),
                Student.recruiter_id.in_(sorted_ids),
                Student.created_by.in_(sorted_ids),
            )
        )
    rows = query.order_by(Student.created_at.desc(), Student.id.desc()).all()
    owner_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    return [serialize_related_student(row, owner_map.get(row.owner_id, {}).get("name")) for row in rows]


def _customer_contracts(db: Session, customer: Customer, current_user: UnifiedUser) -> list[dict]:
    """Return visible contracts for one customer."""
    query = db.query(CContract).filter(CContract.customer_id == customer.id, CContract.is_deleted.is_(False))
    query = _apply_c_contract_scope(query, current_user, db)
    rows = query.order_by(CContract.created_at.desc(), CContract.id.desc()).limit(20).all()
    order_map = {item.id: item for item in _c_order_query(db).filter(COrder.id.in_([row.order_id for row in rows] or [-1])).all()}
    owner_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    approval_map = _get_c_contract_latest_approval_summary(db, [row.id for row in rows])
    return [
        serialize_c_contract(row, order_map.get(row.order_id), customer, owner_map.get(row.owner_id, {}).get("name"), approval_map.get(row.id))
        for row in rows
    ]


def _lead_deal_orders(db: Session, lead: Lead, current_user: UnifiedUser) -> list[dict]:
    """Return visible deal orders for one lead."""
    query = _c_order_query(db).filter(
        COrder.lead_id == lead.id,
        COrder.is_deleted.is_(False),
        COrder.product_id.is_not(None),
    )
    query = _apply_c_order_scope(query, current_user, db)
    rows = query.order_by(COrder.created_at.desc(), COrder.id.desc()).limit(20).all()
    contract_map = {
        item.order_id: item
        for item in db.query(CContract).filter(CContract.order_id.in_([row.id for row in rows] or [-1]), CContract.is_deleted.is_(False)).all()
    }
    owner_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    product_map = _c_order_product_detail_map(db, rows)
    fee_item_map = order_fee_item_map(db, [row.id for row in rows])
    channel_map = _c_order_channel_map(db, rows)
    approval_summary_map = _c_order_latest_approval_summary_map(db, [row.id for row in rows])
    return [
        serialize_c_order(
            row,
            contract_map.get(row.id),
            owner_map.get(row.owner_id, {}).get("name"),
            product_map.get(row.product_id),
            fee_item_map.get(row.id),
            channel_map.get(row.channel_id),
        )
        | {"latestApproval": approval_summary_map.get(row.id)}
        for row in rows
    ]


def _lead_contracts(db: Session, lead: Lead, current_user: UnifiedUser) -> list[dict]:
    """Return visible contracts for one lead."""
    query = db.query(CContract).filter(CContract.lead_id == lead.id, CContract.is_deleted.is_(False))
    query = _apply_c_contract_scope(query, current_user, db)
    rows = query.order_by(CContract.created_at.desc(), CContract.id.desc()).limit(20).all()
    order_map = {item.id: item for item in _c_order_query(db).filter(COrder.id.in_([row.order_id for row in rows] or [-1])).all()}
    customer_map = {item.id: item for item in db.query(Customer).filter(Customer.id.in_([row.customer_id for row in rows] or [-1])).all()}
    owner_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    approval_map = _get_c_contract_latest_approval_summary(db, [row.id for row in rows])
    return [
        serialize_c_contract(
            row,
            order_map.get(row.order_id),
            customer_map.get(row.customer_id),
            owner_map.get(row.owner_id, {}).get("name"),
            approval_map.get(row.id),
        )
        for row in rows
    ]


def _build_assignment_record(lead: Lead, action_type: str, from_owner_id: int | None, to_owner_id: int | None, reason: str | None, current_user: UnifiedUser) -> LeadAssignmentRecord:
    """Build one lead assignment operation record."""
    action_label = {"assign": "分配", "claim": "领取", "release": "退回公海"}.get(action_type, action_type)
    content = f"{action_label}线索【{lead.lead_name}】"
    if reason:
        content = f"{content}，原因：{reason}"
    return LeadAssignmentRecord(
        lead_id=lead.id,
        action_type=action_type,
        from_owner_id=from_owner_id,
        to_owner_id=to_owner_id,
        reason=reason,
        content=content,
        operator_id=current_user.id,
        operator_name=current_user.real_name,
        created_by=current_user.id,
        updated_by=current_user.id,
    )


def _assert_claim_limits(db: Session, current_user: UnifiedUser) -> None:
    """Validate daily and total claim limits for one user."""
    rule = _get_or_create_rule(db)
    today_start = datetime.combine(date.today(), datetime.min.time())
    claimed_today = db.query(LeadAssignmentRecord).filter(
        LeadAssignmentRecord.action_type == "claim",
        LeadAssignmentRecord.to_owner_id == current_user.id,
        LeadAssignmentRecord.created_at >= today_start,
    ).count()
    if rule.max_claim_per_day and claimed_today >= rule.max_claim_per_day:
        raise AppError("CRM-C-LEAD-CLAIM-001", "今日领取数量已达上限", 400)
    owned_count = db.query(Lead).filter(
        Lead.owner_id == current_user.id,
        Lead.in_public_pool.is_(False),
        Lead.is_deleted.is_(False),
    ).count()
    if rule.max_owned_leads and owned_count >= rule.max_owned_leads:
        raise AppError("CRM-C-LEAD-CLAIM-002", "当前负责线索数量已达上限", 400)


def _build_follow_record(
    biz_type: str,
    biz_id: int,
    stage_code: str | None,
    payload: FollowRecordCreateRequest,
    current_user: UnifiedUser,
) -> FollowRecord:
    """Build a follow record for lead or customer."""
    return FollowRecord(
        biz_type=biz_type,
        biz_id=biz_id,
        stage_code=stage_code,
        record_type="normal",
        follow_way=payload.follow_way,
        content=payload.content,
        next_action=payload.next_action,
        next_follow_time=payload.next_follow_time,
        attachments=payload.attachments,
        created_by=current_user.id,
    )


def _recent_follow_records(db: Session, biz_type: str, biz_id: int) -> list[FollowRecord]:
    """Return recent follow records for one C-end object."""
    return db.query(FollowRecord).filter(
        FollowRecord.biz_type == biz_type,
        FollowRecord.biz_id == biz_id,
    ).order_by(FollowRecord.created_at.desc(), FollowRecord.id.desc()).limit(20).all()


def _serialize_follow_rows(db: Session, rows: list[FollowRecord]) -> list[dict]:
    """Attach creator and business names to follow record rows."""
    creator_map = _get_user_profile_map(db, {row.created_by for row in rows})
    lead_map = {
        row.id: row
        for row in db.query(Lead).filter(Lead.id.in_([item.biz_id for item in rows if item.biz_type == "lead"] or [-1])).all()
    }
    customer_map = {
        row.id: row
        for row in db.query(Customer).filter(Customer.id.in_([item.biz_id for item in rows if item.biz_type == "customer"] or [-1])).all()
    }
    items = []
    for row in rows:
        payload = serialize_follow_record(
            row,
            creator_map.get(row.created_by, {}).get("name"),
            creator_map.get(row.created_by, {}).get("avatar"),
        )
        lead = lead_map.get(row.biz_id) if row.biz_type == "lead" else None
        customer = customer_map.get(row.biz_id) if row.biz_type == "customer" else None
        payload["bizName"] = lead.lead_name if lead else customer.customer_name if customer else None
        payload["phone"] = lead.phone if lead else customer.phone if customer else None
        payload["ownerId"] = lead.owner_id if lead else customer.owner_id if customer else None
        payload["customerStatus"] = customer.status if customer else lead.follow_status if lead else None
        items.append(payload)
    return items


def _follow_record_stats(query) -> dict:
    """Return lightweight metrics for the current visible follow-record query."""
    now = datetime.now(UTC)
    month_prefix = now.strftime("%Y-%m")
    today_prefix = now.date().isoformat()
    total_count = query.count()
    object_count = query.with_entities(FollowRecord.biz_type, FollowRecord.biz_id).distinct().count()
    month_count = query.filter(cast(FollowRecord.created_at, String).like(f"{month_prefix}%")).count()
    today_count = query.filter(cast(FollowRecord.created_at, String).like(f"{today_prefix}%")).count()
    phone_count = query.filter(FollowRecord.follow_way == "phone").count()
    return {
        "monthCount": month_count,
        "todayCount": today_count,
        "avgCustomerFollowCount": round(total_count / object_count, 1) if object_count else 0,
        "phoneRate": round(phone_count * 100 / total_count, 1) if total_count else 0,
    }


def _lead_reminder_rows(db: Session, current_user: UnifiedUser) -> list[dict]:
    """Build reminder rows from lead next follow time."""
    query = db.query(Lead).filter(Lead.is_deleted.is_(False), Lead.next_follow_time.is_not(None))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["lead"])
    query = _apply_related_scope(query, Lead.owner_id, Lead.created_by, visible_user_ids)
    return [
        {
            "bizType": "lead",
            "bizId": item.id,
            "bizName": item.lead_name,
            "phone": item.phone,
            "ownerId": item.owner_id,
            "nextFollowTime": item.next_follow_time,
            "reminderContent": item.reminder_content,
            "customerStatus": item.follow_status,
        }
        for item in query.all()
    ]


def _visible_lead_ids(db: Session, current_user: UnifiedUser) -> list[int]:
    """Return lead ids visible to the current user by lead data scope."""
    query = db.query(Lead.id).filter(Lead.is_deleted.is_(False))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["lead"])
    query = _apply_related_scope(query, Lead.owner_id, Lead.created_by, visible_user_ids)
    return [row[0] for row in query.all()]


def _visible_customer_ids(db: Session, current_user: UnifiedUser) -> list[int]:
    """Return customer ids visible to the current user by customer data scope."""
    query = db.query(Customer.id).filter(Customer.is_deleted.is_(False))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["customer"])
    query = _apply_related_scope(query, Customer.owner_id, Customer.created_by, visible_user_ids)
    return [row[0] for row in query.all()]


def _customer_reminder_rows(db: Session, current_user: UnifiedUser) -> list[dict]:
    """Build reminder rows from customer next follow time."""
    query = db.query(Customer).filter(Customer.is_deleted.is_(False), Customer.next_follow_time.is_not(None))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["customer"])
    query = _apply_related_scope(query, Customer.owner_id, Customer.created_by, visible_user_ids)
    return [
        {
            "bizType": "customer",
            "bizId": item.id,
            "bizName": item.customer_name,
            "phone": item.phone,
            "ownerId": item.owner_id,
            "nextFollowTime": item.next_follow_time,
            "reminderContent": item.remark,
            "customerStatus": item.status,
        }
        for item in query.all()
    ]


def _fill_reminder_type(row: dict, now_text: str, today_text: str) -> None:
    """Fill reminder type fields based on next follow time."""
    next_time = row["nextFollowTime"] or ""
    next_datetime = _parse_datetime_text(next_time)
    if next_datetime and next_datetime.tzinfo is None:
        next_datetime = next_datetime.replace(tzinfo=UTC)
    next_date = next_datetime.date() if next_datetime else None
    today = date.today()
    tomorrow_text = (date.today() + timedelta(days=1)).isoformat()
    week_end_text = (date.today() + timedelta(days=7)).isoformat()
    if next_datetime and next_datetime < datetime.now(UTC):
        row["reminderType"] = "overdue"
    elif next_date == today:
        row["reminderType"] = "today"
    elif next_date and next_date.isoformat() == tomorrow_text:
        row["reminderType"] = "tomorrow"
    else:
        row["reminderType"] = "future"
    row["isThisWeek"] = today_text <= next_time[:10] <= week_end_text if len(next_time) >= 10 else False


def _get_field_definition_or_404(db: Session, field_id: int) -> FieldDefinition:
    """Return one field definition or raise an error."""
    item = db.query(FieldDefinition).filter(FieldDefinition.id == field_id, FieldDefinition.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("CRM-FIELD-NOT_FOUND-001", "字段不存在", 404)
    return item


def _get_field_option_or_404(db: Session, option_id: int) -> FieldOption:
    """Return one field option or raise an error."""
    item = db.query(FieldOption).filter(FieldOption.id == option_id, FieldOption.is_deleted.is_(False)).first()
    if item is None:
        raise AppError("CRM-FIELD-OPTION-NOT_FOUND-001", "字段选项不存在", 404)
    return item


def _ensure_option_value_unique(db: Session, field_id: int, option_value: str, current_id: int | None = None) -> None:
    """Ensure one option value is unique inside a field definition."""
    query = db.query(FieldOption.id).filter(
        FieldOption.field_definition_id == field_id,
        FieldOption.option_value == option_value,
        FieldOption.is_deleted.is_(False),
    )
    if current_id is not None:
        query = query.filter(FieldOption.id != current_id)
    if query.first():
        raise AppError("CRM-FIELD-OPTION-CONFLICT-001", "字段选项值已存在", 409)


def _field_option_exists(db: Session, field_code: str, option_value: str) -> bool:
    """Return whether an active option value exists under a field code."""
    return (
        db.query(FieldOption.id)
        .join(FieldDefinition, FieldDefinition.id == FieldOption.field_definition_id)
        .filter(
            FieldDefinition.field_code == field_code,
            FieldDefinition.is_deleted.is_(False),
            FieldOption.option_value == option_value,
            FieldOption.status == "ACTIVE",
            FieldOption.is_deleted.is_(False),
        )
        .first()
        is not None
    )


def _field_option_value_by_labels(db: Session, field_code: str, labels: set[str]) -> str | None:
    """Return the first active option value whose label is in the given labels."""
    row = (
        db.query(FieldOption.option_value)
        .join(FieldDefinition, FieldDefinition.id == FieldOption.field_definition_id)
        .filter(
            FieldDefinition.field_code == field_code,
            FieldDefinition.is_deleted.is_(False),
            FieldOption.is_deleted.is_(False),
            FieldOption.status == "ACTIVE",
            FieldOption.option_label.in_(labels),
        )
        .order_by(FieldOption.sort.asc(), FieldOption.id.asc())
        .first()
    )
    return row[0] if row else None


def _option_map_for_definitions(db: Session, definition_ids: list[int]) -> dict[int, list[FieldOption]]:
    """Return field options keyed by definition id."""
    option_rows = db.query(FieldOption).filter(
        FieldOption.field_definition_id.in_(definition_ids or [-1]),
        FieldOption.is_deleted.is_(False),
    ).order_by(FieldOption.sort.asc(), FieldOption.id.asc()).all()
    option_map: dict[int, list[FieldOption]] = {}
    for option in option_rows:
        option_map.setdefault(option.field_definition_id, []).append(option)
    return option_map


def _render_c_contract_content(
    template: CContractTemplate,
    payload: CConfirmDealRequest,
    product: CourseProduct,
    certificate_name: str | None,
    *,
    contract_no: str,
    customer: Customer | None = None,
    order: COrder | None = None,
) -> str:
    """Render the electronic contract content from the default template."""
    special_terms = _normalize_text(payload.special_terms)
    student_snapshot = order.student_material_snapshot if order and isinstance(order.student_material_snapshot, dict) else {}
    contract_amount = order.amount if order else payload.amount
    unpaid_amount = order.unpaid_amount if order and order.unpaid_amount is not None else contract_amount
    sign_date = date.today()
    validity_years = DEFAULT_C_CONTRACT_VALIDITY_YEARS
    contract_start_date = sign_date
    contract_end_date = _add_contract_validity_years(contract_start_date, validity_years)
    replacements = {
        "contractNo": contract_no,
        "contractName": f"{(payload.customer_name or '').strip()}-{product.product_name}电子合同",
        "signDate": sign_date.isoformat(),
        "customerName": payload.customer_name or "",
        "idCardNo": payload.id_card_no or "",
        "sex": _sex_label(payload.sex),
        "studentRegionType": student_snapshot.get("studentRegionTypeLabel") or _student_region_label(payload.student_region_type or "MAIN_CITY"),
        "isEmployed": "是" if payload.is_employed else "否",
        "phone": payload.phone or "",
        "wechat": payload.wechat or (customer.wechat if customer else "") or "",
        "address": payload.address or (customer.address if customer else "") or "",
        "education": payload.education or (customer.education if customer else "") or "",
        "email": customer.email if customer else "",
        "companyName": customer.company_name if customer else "",
        "productName": product.product_name,
        "courseName": order.course_name if order and order.course_name else certificate_name or "-",
        "certificateName": order.certificate_name if order and order.certificate_name else certificate_name or "",
        "certificateNumber": order.certificate_number if order and order.certificate_number else "",
        "amount": _format_contract_amount(contract_amount),
        "amountUpper": _money_to_chinese_upper(contract_amount),
        "standardAmount": f"{product.sale_price:.2f}" if product.sale_price is not None else "",
        "paidAmount": _format_contract_amount(order.paid_amount) if order else "0.00",
        "unpaidAmount": _format_contract_amount(unpaid_amount),
        "contractValidityYears": validity_years,
        "contractStartDate": contract_start_date.isoformat(),
        "contractStartDateCn": _format_contract_date_cn(contract_start_date),
        "contractStartYear": contract_start_date.year,
        "contractStartMonth": contract_start_date.month,
        "contractStartDay": contract_start_date.day,
        "contractEndDate": contract_end_date.isoformat(),
        "contractEndDateCn": _format_contract_date_cn(contract_end_date),
        "contractEndYear": contract_end_date.year,
        "contractEndMonth": contract_end_date.month,
        "contractEndDay": contract_end_date.day,
        "paymentStatus": order.payment_status if order else "未支付",
        "orderNo": order.order_no if order else "",
        "specialTerms": f"特殊约定：{special_terms}" if special_terms else "",
        "signatureBlock": '<span data-contract-signature-block="true" class="contract-signature-placeholder">待签署</span>',
    }
    content = template.content
    for key, value in replacements.items():
        content = content.replace(f"{{{{{key}}}}}", str(value))
    return content


def _build_public_contract_payload(contract: CContract, order: COrder | None, customer: Customer | None) -> dict:
    """Build the public C-end contract payload."""
    content = _refresh_signature_image_sources(contract.content) if contract.sign_status == "SIGNED" else contract.content
    payable = bool(
        order
        and order.payment_status not in {"PAID", "FREE_SERVICE", "REFUNDED"}
        and order.refund_status not in {"REFUNDED", "REFUND_SUCCESS"}
        and _money(order.unpaid_amount) > 0
    )
    return {
        "id": contract.id,
        "contractNo": contract.contract_no,
        "contractName": contract.contract_name,
        "customerName": customer.customer_name if customer else order.customer_name if order else None,
        "phone": customer.phone if customer else order.phone if order else None,
        "orderId": order.id if order else None,
        "orderNo": order.order_no if order else None,
        "amount": _money(order.amount) if order else _money(contract.amount),
        "paidAmount": _money(order.paid_amount) if order else 0,
        "unpaidAmount": _money(order.unpaid_amount) if order else _money(contract.amount),
        "paymentStatus": order.payment_status if order else None,
        "payable": payable,
        "content": content,
        "contentHash": contract.content_hash or _content_hash(contract.content),
        "status": contract.status,
        "signStatus": contract.sign_status,
        "signedAt": contract.signed_at,
        "signUrlExpiresAt": _serialize_dt(contract.sign_url_expires_at),
    }


def _deal_price_review_amount(payload: CConfirmDealRequest) -> float:
    """Return the amount used for low-price approval checks."""
    return payload.training_fee_amount if payload.training_fee_amount is not None else payload.amount


def _contract_requires_approval(db: Session, payload: CConfirmDealRequest, product: CourseProduct) -> bool:
    """Return whether one C-end contract must enter approval."""
    requires_approval = bool(_normalize_text(payload.special_terms))
    threshold_base_price = _deal_approval_base_price(db, product, payload.channel_id)
    if threshold_base_price is not None:
        requires_approval = requires_approval or _money(_deal_price_review_amount(payload)) < _money(threshold_base_price)
    return requires_approval


def _effective_product_base_price(product: CourseProduct) -> float | None:
    """Return product base price, falling back to sale price when base price is empty or zero."""
    base_price = _as_float(product.base_price)
    if base_price is not None and base_price > 0:
        return base_price
    return _as_float(product.sale_price)


def _deal_approval_base_price(db: Session, product: CourseProduct, channel_id: int | None) -> float | None:
    """Return the low-price approval threshold for one deal payload."""
    product_base_price = _effective_product_base_price(product)
    if channel_id is None:
        return product_base_price
    channel = (
        db.query(SystemOrderChannel.channel_type)
        .filter(SystemOrderChannel.id == channel_id, SystemOrderChannel.is_deleted.is_(False))
        .first()
    )
    if channel is not None and channel[0] == "SPECIAL":
        return product_base_price
    channel_base_price = _order_channel_base_price(db, product.id, channel_id)
    if channel_base_price is not None and channel_base_price > 0:
        return channel_base_price
    return product_base_price


def _deal_requires_low_price_approval(db: Session, payload: CConfirmDealRequest, product: CourseProduct) -> bool:
    """Return whether the training fee amount is lower than the effective base price."""
    threshold_base_price = _deal_approval_base_price(db, product, payload.channel_id)
    return threshold_base_price is not None and _money(_deal_price_review_amount(payload)) < _money(threshold_base_price)


def _get_on_shelf_course_product_or_404(db: Session, product_id: int) -> tuple[CourseProduct, str | None]:
    """Return one on-shelf product package and its certificate name."""
    product = (
        db.query(CourseProduct)
        .filter(
            CourseProduct.id == product_id,
            CourseProduct.is_deleted.is_(False),
            CourseProduct.status == "ON_SHELF",
        )
        .first()
    )
    if product is None:
        raise AppError("CRM-C-DEAL-PRODUCT-001", "请选择已上架的产品套餐", 400)
    certificate_name = (
        db.query(Certificate.certificate_name)
        .filter(Certificate.id == product.certificate_id)
        .scalar()
    )
    return product, certificate_name


def _deal_fee_amounts(
    db: Session,
    product_id: int,
    selected_ids: list[int] | None,
    training_fee_amount: float | None,
) -> tuple[set[int] | None, float | None, float | None]:
    """Validate deal fee components and return selected ids, training fee and total."""
    components = (
        db.query(CourseProductFeeComponent)
        .filter(
            CourseProductFeeComponent.product_id == product_id,
            CourseProductFeeComponent.status == "ACTIVE",
            CourseProductFeeComponent.is_deleted.is_(False),
        )
        .order_by(CourseProductFeeComponent.sort.asc(), CourseProductFeeComponent.id.asc())
        .all()
    )
    if not components:
        if training_fee_amount is None:
            return None, None, None
        resolved_training_amount = Decimal(str(training_fee_amount))
        if resolved_training_amount <= 0:
            raise AppError("CRM-C-DEAL-TRAINING-FEE-001", "培训费金额必须大于0", 400)
        return None, float(resolved_training_amount), float(resolved_training_amount)
    default_optional_ids = {item.id for item in components if item.component_type != "COURSE_FEE"}
    if selected_ids is None:
        selected_optional_ids = default_optional_ids
        selected_component_ids: set[int] | None = None
    else:
        normalized_ids = {int(item) for item in selected_ids if item is not None}
        rows = [item for item in components if item.id in normalized_ids]
        found_ids = {item.id for item in rows}
        invalid_ids = normalized_ids - found_ids
        if invalid_ids:
            raise AppError("CRM-C-DEAL-FEE-COMPONENT-001", "请选择当前产品启用中的其他费用", 400)
        selected_optional_ids = {item.id for item in rows if item.component_type != "COURSE_FEE"}
        selected_component_ids = selected_optional_ids
    default_training_amount = sum(
        (Decimal(str(item.amount or 0)) for item in components if item.component_type == "COURSE_FEE"),
        Decimal("0"),
    )
    resolved_training_amount = Decimal(str(training_fee_amount)) if training_fee_amount is not None else default_training_amount
    if resolved_training_amount <= 0:
        raise AppError("CRM-C-DEAL-TRAINING-FEE-001", "培训费金额必须大于0", 400)
    optional_amount = sum(
        (Decimal(str(item.amount or 0)) for item in components if item.component_type != "COURSE_FEE" and item.id in selected_optional_ids),
        Decimal("0"),
    )
    return selected_component_ids, float(resolved_training_amount), float(resolved_training_amount + optional_amount)


def _order_channel_base_price(db: Session, product_id: int, channel_id: int | None) -> float | None:
    """Return one channel product base price for deal approval checks."""
    if channel_id is None:
        return None
    row = (
        db.query(SystemOrderChannelProductPrice.base_price)
        .filter(
            SystemOrderChannelProductPrice.channel_id == channel_id,
            SystemOrderChannelProductPrice.product_id == product_id,
            SystemOrderChannelProductPrice.is_deleted.is_(False),
            SystemOrderChannelProductPrice.status == "ACTIVE",
        )
        .first()
    )
    return _as_float(row[0]) if row else None


def list_c_deal_product_options(
    db: Session,
    keyword: str | None = None,
    limit: int = 50,
    student_id: int | None = None,
    phone: str | None = None,
    id_card_no: str | None = None,
) -> list[dict]:
    """List on-shelf product package options for C-end deal confirmation."""
    normalized = _normalize_text(keyword)
    query = db.query(CourseProduct).filter(
        CourseProduct.is_deleted.is_(False),
        CourseProduct.status == "ON_SHELF",
    )
    excluded_certificate_ids = _deal_identity_related_certificate_ids(
        db,
        student_id=student_id,
        phone=phone,
        id_card_no=id_card_no,
    )
    if excluded_certificate_ids:
        query = query.filter(
            or_(
                CourseProduct.product_type != "STANDARD_CLASS",
                CourseProduct.certificate_id.is_(None),
                CourseProduct.certificate_id.notin_(sorted(excluded_certificate_ids)),
            )
        )
    if normalized:
        like = f"%{normalized}%"
        query = query.filter(or_(CourseProduct.product_name.ilike(like), CourseProduct.product_code.ilike(like)))
    rows = (
        query.order_by(CourseProduct.sort_order.desc(), CourseProduct.created_at.desc(), CourseProduct.id.desc())
        .limit(limit)
        .all()
    )
    product_ids = [item.id for item in rows]
    certificate_names = {
        row.id: row.name
        for row in db.query(Certificate.id, Certificate.certificate_name.label("name"))
        .filter(Certificate.id.in_([item.certificate_id for item in rows] or [-1]))
        .all()
    }
    fee_components = fee_component_map(db, product_ids)
    return [
        {
            "id": item.id,
            "productCode": item.product_code,
            "productName": item.product_name,
            "certificateId": item.certificate_id,
            "certificateName": certificate_names.get(item.certificate_id),
            "productType": item.product_type,
            "salePrice": _as_float(item.sale_price),
            "basePrice": _as_float(item.base_price),
            "isAgreementPrice": item.is_agreement_price,
            "status": item.status,
            "feeComponents": fee_components.get(item.id, []),
        }
        for item in rows
    ]


def list_c_contract_templates(
    db: Session,
    *,
    keyword: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[dict], int]:
    """List C-end contract templates."""
    query = db.query(CContractTemplate).filter(CContractTemplate.is_deleted.is_(False))
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(or_(CContractTemplate.template_name.ilike(like), CContractTemplate.template_code.ilike(like)))
    if status:
        query = query.filter(CContractTemplate.status == status)
    total = query.count()
    rows = query.order_by(CContractTemplate.is_default.desc(), CContractTemplate.created_at.desc(), CContractTemplate.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return [serialize_c_contract_template(row) for row in rows], total


def list_c_contract_template_options(db: Session) -> list[dict]:
    """List active C-end contract templates for selectors."""
    rows = (
        db.query(CContractTemplate)
        .filter(CContractTemplate.is_deleted.is_(False), CContractTemplate.status == "ACTIVE")
        .order_by(CContractTemplate.is_default.desc(), CContractTemplate.created_at.desc(), CContractTemplate.id.desc())
        .all()
    )
    return [
        {
            "id": item.id,
            "name": f"{item.template_name}{'（默认）' if item.is_default else ''}",
            "isDefault": item.is_default,
        }
        for item in rows
    ]


def list_c_contract_template_versions(db: Session, template_id: int) -> list[dict]:
    """List versions of one C-end contract template."""
    _get_c_contract_template_or_404(db, template_id)
    rows = (
        db.query(CContractTemplateVersion)
        .filter(CContractTemplateVersion.template_id == template_id)
        .order_by(CContractTemplateVersion.created_at.desc(), CContractTemplateVersion.id.desc())
        .all()
    )
    return [serialize_c_contract_template_version(row) for row in rows]


def _next_template_version_no(db: Session, template_id: int) -> str:
    """Return next simple version number for one template."""
    count = db.query(CContractTemplateVersion).filter(CContractTemplateVersion.template_id == template_id).count()
    return f"v{count + 1}.0"


def _snapshot_c_contract_template_version(db: Session, item: CContractTemplate, current_user: UnifiedUser) -> None:
    """Persist one template version snapshot."""
    version = CContractTemplateVersion(
        template_id=item.id,
        version_no=item.version_no or _next_template_version_no(db, item.id),
        template_name=item.template_name,
        content=item.content,
        variables_schema=item.variables_schema,
        status=item.status,
        published_at=item.published_at,
        published_by=current_user.id,
        created_by=current_user.id,
        remark=item.remark,
    )
    db.add(version)


def create_c_contract_template(db: Session, payload: CContractTemplateSaveRequest, current_user: UnifiedUser) -> dict:
    """Create one C-end contract template."""
    template_code = _normalize_text(payload.template_code) or _generate_biz_no(db, CContractTemplate, "template_code", "CCT")
    existing = db.query(CContractTemplate.id).filter(CContractTemplate.template_code == template_code).first()
    if existing:
        raise AppError("CRM-C-CONTRACT-TEMPLATE-CODE-001", "模板编码已存在", 409)
    if payload.is_default:
        db.query(CContractTemplate).filter(CContractTemplate.is_default.is_(True)).update({CContractTemplate.is_default: False})
    item = CContractTemplate(
        template_code=template_code,
        template_name=payload.template_name.strip(),
        content=_sanitize_contract_html(payload.content),
        variables_schema=payload.variables_schema or DEFAULT_C_CONTRACT_VARIABLES,
        version_no="v1.0",
        published_at=_now_iso(),
        is_default=payload.is_default,
        status=payload.status,
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=_normalize_text(payload.remark),
    )
    db.add(item)
    db.flush()
    _snapshot_c_contract_template_version(db, item, current_user)
    db.commit()
    db.refresh(item)
    return serialize_c_contract_template(item)


def update_c_contract_template(db: Session, template_id: int, payload: CContractTemplateSaveRequest, current_user: UnifiedUser) -> dict:
    """Update one C-end contract template and snapshot a new version."""
    item = _get_c_contract_template_or_404(db, template_id)
    if payload.is_default:
        db.query(CContractTemplate).filter(CContractTemplate.id != item.id, CContractTemplate.is_default.is_(True)).update({CContractTemplate.is_default: False})
    item.template_name = payload.template_name.strip()
    item.content = _sanitize_contract_html(payload.content)
    item.variables_schema = payload.variables_schema or []
    item.is_default = payload.is_default
    item.status = payload.status
    item.version_no = _next_template_version_no(db, item.id)
    item.published_at = _now_iso()
    item.remark = _normalize_text(payload.remark)
    item.updated_by = current_user.id
    db.add(item)
    db.flush()
    _snapshot_c_contract_template_version(db, item, current_user)
    db.commit()
    db.refresh(item)
    return serialize_c_contract_template(item)


def set_default_c_contract_template(db: Session, template_id: int, current_user: UnifiedUser) -> dict:
    """Set one C-end contract template as default."""
    item = _get_c_contract_template_or_404(db, template_id)
    if item.status != "ACTIVE":
        raise AppError("CRM-C-CONTRACT-TEMPLATE-DEFAULT-001", "只能设置启用模板为默认模板", 400)
    db.query(CContractTemplate).filter(CContractTemplate.is_default.is_(True)).update({CContractTemplate.is_default: False})
    item.is_default = True
    item.updated_by = current_user.id
    db.add(item)
    db.commit()
    db.refresh(item)
    return serialize_c_contract_template(item)


def list_c_contract_template_variables(db: Session) -> list[dict]:
    """Return merged C-end contract template variables."""
    rows = db.query(CContractTemplate.variables_schema).filter(CContractTemplate.is_deleted.is_(False)).all()
    by_code = {
        field["code"]: {
            "code": field["code"],
            "name": field["name"],
            "required": bool(field.get("required")),
            "source": field.get("source"),
            "group": group["group"],
        }
        for group in C_CONTRACT_VARIABLE_FIELD_GROUPS
        for field in group["fields"]
    }
    for item in DEFAULT_C_CONTRACT_VARIABLES:
        by_code.setdefault(item["code"], item)
    for row in rows:
        for item in row[0] or []:
            code = str(item.get("code") or "").strip()
            name = str(item.get("name") or "").strip()
            if code and name:
                by_code[code] = {
                    "code": code,
                    "name": name,
                    "required": bool(item.get("required")),
                    "source": item.get("source"),
                    "group": item.get("group") or "自定义变量",
                }
    return list(by_code.values())


def add_c_contract_template_variable(db: Session, payload: CContractTemplateVariableRequest) -> dict:
    """Return one validated custom variable definition."""
    _ = db
    return {"code": payload.code.strip(), "name": payload.name.strip(), "required": payload.required}


def list_c_contract_template_variable_fields() -> list[dict]:
    """Return selectable model fields for C-end contract template variables."""
    return C_CONTRACT_VARIABLE_FIELD_GROUPS


def _get_c_contract_latest_approval_summary(db: Session, contract_ids: list[int]) -> dict[int, dict]:
    """Build latest approval summaries for C-end electronic contracts."""
    from app.models.approval import ApprovalInstance

    if not contract_ids:
        return {}
    rows = (
        db.query(ApprovalInstance)
        .filter(
            ApprovalInstance.biz_type == "crm_c_contract",
            ApprovalInstance.biz_id.in_(contract_ids),
            ApprovalInstance.is_deleted.is_(False),
        )
        .order_by(ApprovalInstance.biz_id.asc(), ApprovalInstance.created_at.desc(), ApprovalInstance.id.desc())
        .all()
    )
    summary_map: dict[int, dict] = {}
    for instance in rows:
        if instance.biz_id in summary_map:
            continue
        summary_map[instance.biz_id] = {
            "hasApproval": True,
            "instance": {
                "id": instance.id,
                "instanceNo": instance.instance_no,
                "status": instance.status,
                "currentNodeName": instance.current_node_name,
            },
            "canSubmit": instance.status in {"REJECTED", "CANCELED"},
            "canEdit": instance.status != "RUNNING",
        }
    for contract_id in contract_ids:
        summary_map.setdefault(
            contract_id,
            {"hasApproval": False, "instance": None, "canSubmit": True, "canEdit": True},
        )
    return summary_map


def _apply_c_order_scope(query, current_user: UnifiedUser, db: Session):
    """Apply C-end order related-user data scope."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["deal"])
    return _apply_related_scope(query, COrder.owner_id, COrder.created_by, visible_user_ids)


def _c_order_keyword_condition(db: Session, keyword: str):
    """Build the keyword search condition for C-end deal orders."""
    normalized = _normalize_text(keyword) or ""
    like = f"%{normalized}%"
    student_id_query = db.query(Student.id).filter(
        Student.id_card_no.ilike(like),
        Student.is_deleted.is_(False),
    )
    return or_(
        COrder.order_no.ilike(like),
        COrder.customer_name.ilike(like),
        COrder.phone.ilike(like),
        COrder.student_id.in_(student_id_query),
    )


def _c_order_teacher_filter_condition(teacher_id: int):
    """Build the C-end order assigned academic-teacher filter condition."""
    return or_(
        COrder.teacher_id == teacher_id,
        and_(
            COrder.teacher_id.is_(None),
            COrder.teaching_class_id.is_not(None),
            exists()
            .where(EducationClass.id == COrder.teaching_class_id)
            .where(EducationClass.is_deleted.is_(False))
            .where(EducationClass.head_teacher_id == teacher_id),
        ),
    )


def _normalize_c_order_sort(sort_field: str | None, sort_order: str | None) -> tuple[str | None, str | None]:
    """Return one allowed C-end order sort pair."""
    normalized_field = (sort_field or "").strip()
    normalized_order = (sort_order or "").strip()
    if normalized_field not in C_ORDER_SORT_FIELDS or normalized_order not in C_ORDER_SORT_ORDERS:
        return None, None
    return normalized_field, normalized_order


def _apply_c_contract_scope(query, current_user: UnifiedUser, db: Session):
    """Apply C-end contract related-user data scope."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["contract"])
    return _apply_related_scope(query, CContract.owner_id, CContract.created_by, visible_user_ids)


def _apply_c_payment_scope(query, current_user: UnifiedUser, db: Session):
    """Apply C-end payment related-user data scope."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["payment"])
    return _apply_related_scope(query, CPaymentRecord.owner_id, CPaymentRecord.created_by, visible_user_ids)


def _assert_c_order_access(db: Session, current_user: UnifiedUser, order: COrder) -> None:
    """Ensure the current user can access one C-end order."""
    _assert_related_access(
        db=db,
        current_user=current_user,
        module=CRM_C_SCOPE_MODULES["deal"],
        owner_id=order.owner_id,
        created_by=order.created_by,
    )


def assert_c_service_first_file_access(db: Session, approval_instance_id: int, key: str, current_user: UnifiedUser) -> None:
    """Validate whether the current user can read one service-first approval attachment."""
    from app.models.approval import ApprovalInstance

    row = (
        db.query(ApprovalInstance, COrder)
        .join(COrder, ApprovalInstance.biz_id == COrder.id)
        .filter(
            ApprovalInstance.id == approval_instance_id,
            ApprovalInstance.biz_type == "crm_c_service_first",
            ApprovalInstance.is_deleted.is_(False),
            COrder.is_deleted.is_(False),
        )
        .first()
    )
    if row is None:
        raise AppError("APPROVAL-C-SERVICE-FIRST-404", "先服务后收费审批不存在", 404)
    _instance, order = row
    _assert_c_order_access(db, current_user, order)
    if key not in _file_asset_keys(order.service_first_attachment_files):
        raise AppError("STORAGE-FILE-FORBIDDEN-001", "文件不属于当前业务记录", 403)


def _scope_visible_user_ids_from_payload(db: Session, current_user: UnifiedUser, scope: dict[str, Any]) -> set[int] | None:
    """Convert one resolved operation scope into related user IDs."""
    scope_type = scope.get("type")
    if scope_type == "ALL":
        return None
    if scope_type == "NONE":
        return set()
    if scope_type == "SELF":
        return {current_user.id}
    dept_ids = scope.get("deptIds") or []
    if not dept_ids:
        return set()
    return {
        row[0]
        for row in db.query(UnifiedUser.id)
        .filter(
            UnifiedUser.department_id.in_(dept_ids),
            UnifiedUser.is_deleted.is_(False),
            UnifiedUser.status == "ACTIVE",
        )
        .all()
    }


def _operation_scope_payload(
    scope_type: str | None,
    scope_value: str | None,
    current_user: UnifiedUser,
    db: Session,
    related_user_fields: list[str] | None = None,
    default_user_field: str | None = None,
) -> dict[str, Any]:
    """Convert saved operation scope columns into the runtime payload format."""
    normalized_scope_type = scope_type or "SELF"
    payload: dict[str, Any]
    if normalized_scope_type == "ALL":
        payload = {"type": "ALL"}
    elif normalized_scope_type == "DEPT_AND_CHILD":
        payload = {
            "type": "DEPT_AND_CHILD",
            "deptIds": get_dept_and_children(db, current_user.department_id) if current_user.department_id else [],
        }
    elif normalized_scope_type == "DEPT":
        payload = {"type": "DEPT", "deptIds": [current_user.department_id] if current_user.department_id else []}
    elif normalized_scope_type == "CUSTOM":
        payload = {
            "type": "CUSTOM",
            "deptIds": [int(item) for item in (scope_value or "").split(",") if item.strip().isdigit()],
        }
    elif normalized_scope_type == "NONE":
        payload = {"type": "NONE"}
    else:
        payload = {"type": "SELF", "userId": current_user.id}
    if related_user_fields:
        payload["relatedUserFields"] = related_user_fields
    if default_user_field:
        payload["defaultUserField"] = default_user_field
    return payload


def _resolve_operation_scope_map(
    db: Session,
    current_user: UnifiedUser,
    permission_codes: list[str],
    fallback_module: str,
) -> dict[str, dict[str, Any]]:
    """Resolve operation data scopes for multiple permissions in one pass."""
    normalized_codes = [code for code in dict.fromkeys(permission_codes) if code]
    if not normalized_codes:
        return {}
    fallback_scope = resolve_data_scope(db, current_user, fallback_module)
    role_ids = [
        row.role_id
        for row in db.query(UnifiedUserRole).filter(UnifiedUserRole.user_id == current_user.id).all()
    ]
    if not role_ids:
        return {code: fallback_scope for code in normalized_codes}

    permission_rows = (
        db.query(UnifiedPermission.id, UnifiedPermission.code)
        .filter(
            UnifiedPermission.code.in_(normalized_codes),
            UnifiedPermission.is_deleted.is_(False),
        )
        .all()
    )
    permission_id_to_code = {row.id: row.code for row in permission_rows}
    permission_code_to_id = {row.code: row.id for row in permission_rows}
    result = {code: fallback_scope for code in normalized_codes}
    if not permission_id_to_code:
        return result

    best_rules: dict[int, OperationPermissionRule] = {}
    rules = (
        db.query(OperationPermissionRule)
        .filter(
            OperationPermissionRule.role_id.in_(role_ids),
            OperationPermissionRule.permission_id.in_(permission_id_to_code),
            OperationPermissionRule.status == "ACTIVE",
        )
        .all()
    )
    for rule in rules:
        current_rule = best_rules.get(rule.permission_id)
        if current_rule is None or DATA_SCOPE_RANK.get(rule.scope_type, 99) < DATA_SCOPE_RANK.get(current_rule.scope_type, 99):
            best_rules[rule.permission_id] = rule

    for code, permission_id in permission_code_to_id.items():
        rule = best_rules.get(permission_id)
        if rule is None:
            continue
        result[code] = _operation_scope_payload(
            rule.scope_type,
            rule.scope_value,
            current_user,
            db,
            related_user_fields=rule.related_user_fields,
            default_user_field=rule.default_user_field,
        )
    return result


def c_order_operation_scoped_ids(
    db: Session,
    current_user: UnifiedUser,
    order_ids: list[int],
    permission_code: str,
    fallback_module: str = "crm:c-deal:list",
    operation_scope: dict[str, Any] | None = None,
) -> set[int]:
    """Return C-order ids allowed by one operation data scope."""
    normalized_order_ids = [order_id for order_id in dict.fromkeys(order_ids) if order_id]
    if not normalized_order_ids:
        return set()
    scope = operation_scope or resolve_operation_data_scope(db, current_user, permission_code, fallback_module)
    visible_user_ids = _scope_visible_user_ids_from_payload(db, current_user, scope)
    if visible_user_ids is None:
        return set(normalized_order_ids)
    if not visible_user_ids:
        return set()
    query = db.query(COrder.id).filter(COrder.id.in_(normalized_order_ids), COrder.is_deleted.is_(False))
    return {
        row[0]
        for row in _apply_related_scope(query, COrder.owner_id, COrder.created_by, visible_user_ids).all()
    }


def c_order_operation_scoped_id_map(
    db: Session,
    current_user: UnifiedUser,
    order_ids: list[int],
    permission_codes: list[str],
    fallback_module: str = "crm:c-deal:list",
) -> dict[str, set[int]]:
    """Return allowed C-order ids for multiple operation permissions."""
    normalized_order_ids = [order_id for order_id in dict.fromkeys(order_ids) if order_id]
    normalized_permission_codes = [code for code in dict.fromkeys(permission_codes) if code]
    if not normalized_permission_codes:
        return {}
    if not normalized_order_ids:
        return {code: set() for code in normalized_permission_codes}

    scope_map = _resolve_operation_scope_map(db, current_user, normalized_permission_codes, fallback_module)
    result: dict[str, set[int]] = {}
    grouped_permission_codes: dict[tuple[int, ...], list[str]] = {}
    for permission_code in normalized_permission_codes:
        visible_user_ids = _scope_visible_user_ids_from_payload(db, current_user, scope_map.get(permission_code, {"type": "SELF"}))
        if visible_user_ids is None:
            result[permission_code] = set(normalized_order_ids)
            continue
        if not visible_user_ids:
            result[permission_code] = set()
            continue
        grouped_permission_codes.setdefault(tuple(sorted(visible_user_ids)), []).append(permission_code)

    for visible_user_ids_key, codes in grouped_permission_codes.items():
        query = db.query(COrder.id).filter(COrder.id.in_(normalized_order_ids), COrder.is_deleted.is_(False))
        scoped_ids = {
            row[0]
            for row in _apply_related_scope(query, COrder.owner_id, COrder.created_by, set(visible_user_ids_key)).all()
        }
        for permission_code in codes:
            result[permission_code] = scoped_ids
    return result


def assert_c_order_operation_scope(
    db: Session,
    current_user: UnifiedUser,
    order: COrder,
    permission_code: str,
    fallback_module: str = "crm:c-deal:list",
    operation_scope: dict[str, Any] | None = None,
) -> None:
    """Raise when one C-order is outside an operation data scope."""
    if order.id not in c_order_operation_scoped_ids(
        db,
        current_user,
        [order.id],
        permission_code,
        fallback_module,
        operation_scope,
    ):
        raise AppError("AUTH-FORBIDDEN-003", "当前数据无权限操作", 403)


def _assert_c_contract_access(db: Session, current_user: UnifiedUser, contract: CContract) -> None:
    """Ensure the current user can access one C-end contract."""
    _assert_related_access(
        db=db,
        current_user=current_user,
        module=CRM_C_SCOPE_MODULES["contract"],
        owner_id=contract.owner_id,
        created_by=contract.created_by,
    )


def customer_has_completed_deal_order(db: Session, customer_id: int | None) -> bool:
    """Return whether one customer has at least one valid paid or completed C-end order."""
    if customer_id is None:
        return False
    return (
        db.query(COrder.id)
        .filter(
            COrder.customer_id == customer_id,
            COrder.is_deleted.is_(False),
            or_(COrder.order_effect_status.is_(None), COrder.order_effect_status == "VALID"),
            or_(
                COrder.payment_status == "PAID",
                COrder.status.in_(["PAID", "COMPLETED"]),
            ),
        )
        .first()
        is not None
    )


def sync_customer_deal_status(db: Session, customer_id: int | None, operator_id: int | None = None) -> None:
    """Recalculate one customer status from valid paid or completed C-end orders."""
    if customer_id is None:
        return
    customer = db.query(Customer).filter(Customer.id == customer_id, Customer.is_deleted.is_(False)).first()
    if customer is None:
        return
    next_status = "DEAL" if customer_has_completed_deal_order(db, customer_id) else "ACTIVE"
    if customer.status == next_status:
        return
    customer.status = next_status
    customer.updated_by = operator_id or customer.updated_by
    db.add(customer)


def _sku_allows_single_purchase(sale_mode: str | None) -> bool:
    """Return whether one SKU sale mode supports standalone purchase."""
    return (sale_mode or "").strip().upper() in {
        "SINGLE_AND_BUNDLE",
        "SINGLE",
        "SINGLE_ONLY",
        "STANDALONE",
        "ALL",
        "BOTH",
        "SINGLE_AND_PACKAGE",
    }


def _get_single_purchase_sku_or_404(db: Session, sku_id: int, certificate_id: int) -> tuple[CourseSku, Certificate]:
    """Return one active standalone SKU and its purchase certificate."""
    sku = db.query(CourseSku).filter(CourseSku.id == sku_id, CourseSku.is_deleted.is_(False)).first()
    if sku is None:
        raise AppError("CRM-C-SKU-PURCHASE-SKU-404", "SKU服务项不存在", 404)
    if sku.status != "ACTIVE":
        raise AppError("CRM-C-SKU-PURCHASE-SKU-STATUS-001", "请选择启用中的SKU服务项", 400)
    if not _sku_allows_single_purchase(sku.sale_mode):
        raise AppError("CRM-C-SKU-PURCHASE-SALE-MODE-001", "该SKU不支持单独购买", 400)
    certificate = (
        db.query(Certificate)
        .filter(Certificate.id == certificate_id, Certificate.is_deleted.is_(False))
        .first()
    )
    if certificate is None:
        raise AppError("CRM-C-SKU-PURCHASE-CERTIFICATE-404", "证书不存在", 404)
    binding = (
        db.query(CourseSkuCertificate.id)
        .filter(
            CourseSkuCertificate.sku_id == sku.id,
            CourseSkuCertificate.certificate_id == certificate.id,
            CourseSkuCertificate.status == "ACTIVE",
        )
        .first()
    )
    if binding is None:
        raise AppError("CRM-C-SKU-PURCHASE-CERTIFICATE-001", "该SKU未绑定所选证书", 400)
    return sku, certificate


def _resolve_sku_purchase_customer(
    db: Session,
    payload: COrderSkuPurchaseCreateRequest,
    current_user: UnifiedUser,
) -> tuple[Customer, Student | None]:
    """Resolve or create the customer and optional student for one SKU purchase."""
    student = None
    if payload.student_id is not None:
        student = db.query(Student).filter(Student.id == payload.student_id, Student.is_deleted.is_(False)).first()
        if student is None:
            raise AppError("CRM-C-SKU-PURCHASE-STUDENT-404", "学员不存在", 404)
        payload.customer_name = payload.customer_name or student.student_name
        payload.phone = payload.phone or student.phone
        payload.id_card_no = payload.id_card_no or student.id_card_no
        payload.sex = payload.sex or student.gender
    if payload.customer_id is not None:
        customer = _get_customer_or_404(db, payload.customer_id)
    else:
        phone = _normalize_phone(payload.phone)
        if not phone:
            raise AppError("CRM-C-SKU-PURCHASE-PHONE-001", "手机号不能为空", 400)
        customer = db.query(Customer).filter(Customer.phone == phone, Customer.is_deleted.is_(False)).first()
    customer_name = _normalize_text(payload.customer_name)
    phone = _normalize_phone(payload.phone)
    if customer is None:
        if not customer_name:
            raise AppError("CRM-C-SKU-PURCHASE-CUSTOMER-NAME-001", "请输入客户姓名", 400)
        customer = Customer(
            customer_name=customer_name,
            phone=phone,
            id_card_no=_normalize_optional_id_card_no(payload.id_card_no),
            owner_id=current_user.id,
            sex=_normalize_text(payload.sex),
            wechat=_normalize_text(payload.wechat),
            city=_normalize_region_codes(payload.city),
            address=_normalize_text(payload.address),
            education=_normalize_text(payload.education),
            lifecycle_stage="deal",
            source_code="sku_purchase",
            status="ACTIVE",
            created_by=current_user.id,
            updated_by=current_user.id,
            remark=_normalize_text(payload.remark),
        )
        db.add(customer)
        db.flush()
    else:
        customer.customer_name = customer_name or customer.customer_name
        customer.phone = phone or customer.phone
        customer.id_card_no = _normalize_optional_id_card_no(payload.id_card_no) or customer.id_card_no
        customer.sex = _normalize_text(payload.sex) or customer.sex
        customer.wechat = _normalize_text(payload.wechat) or customer.wechat
        customer.city = _normalize_region_codes(payload.city) or customer.city
        customer.address = _normalize_text(payload.address) or customer.address
        customer.education = _normalize_text(payload.education) or customer.education
        customer.lifecycle_stage = "deal"
        customer.owner_id = customer.owner_id or current_user.id
        customer.updated_by = current_user.id
        db.add(customer)
        db.flush()
    return customer, student


def _create_sku_purchase_fee_item(
    db: Session,
    order: COrder,
    sku: CourseSku,
    amount: float,
    operator_id: int,
) -> COrderFeeItem:
    """Create one order fee snapshot row for a standalone SKU purchase."""
    fee_item = COrderFeeItem(
        order_id=order.id,
        product_id=None,
        source_component_id=None,
        component_code=f"SKU{sku.sku_code}",
        component_name=sku.sku_name,
        component_type="SKU_SERVICE",
        amount=amount,
        paid_amount=0,
        refunded_amount=0,
        revenue_included=True,
        commission_included=True,
        refundable=True,
        payable_required=False,
        payable_type="NONE",
        payable_status="NONE",
        payout_limit=1,
        payout_count=0,
        payout_status="NONE",
        owner_id=order.owner_id,
        created_by=operator_id,
        updated_by=operator_id,
        snapshot_json={
            "source": "SKU_SINGLE_PURCHASE",
            "skuId": sku.id,
            "skuCode": sku.sku_code,
            "skuName": sku.sku_name,
            "saleMode": sku.sale_mode,
        },
    )
    db.add(fee_item)
    db.flush()
    order.revenue_amount = amount
    order.commission_base_amount = amount
    db.add(order)
    return fee_item


def _create_order_sku_item(
    db: Session,
    order: COrder,
    sku: CourseSku,
    certificate: Certificate,
    *,
    quantity: int,
    unit_price: float,
    operator_id: int,
) -> COrderSkuItem:
    """Create one immutable SKU snapshot row for a standalone SKU purchase order."""
    item = COrderSkuItem(
        order_id=order.id,
        sku_id=sku.id,
        sku_code_snapshot=sku.sku_code,
        sku_name_snapshot=sku.sku_name,
        category_snapshot=sku.category,
        certificate_id=certificate.id,
        certificate_name_snapshot=certificate.certificate_name,
        delivery_template_snapshot=sku.delivery_template,
        activation_rule_type_snapshot=sku.activation_rule_type,
        activation_rule_snapshot=sku.activation_rule_config,
        resource_refs_snapshot=sku.resource_refs,
        quantity=quantity,
        unit_price=unit_price,
        amount=_money(unit_price) * quantity,
        paid_amount=0,
        refunded_amount=0,
        entitlement_status="PENDING",
        status="ACTIVE",
        snapshot_json={
            "source": "SKU_SINGLE_PURCHASE",
            "saleMode": sku.sale_mode,
            "basePrice": _as_float(sku.base_price),
        },
        owner_id=order.owner_id,
        created_by=operator_id,
        updated_by=operator_id,
    )
    db.add(item)
    db.flush()
    return item


def _resolve_sku_purchase_source_order(
    db: Session,
    payload: COrderSkuPurchaseCreateRequest,
    current_user: UnifiedUser,
) -> COrder | None:
    """Resolve and apply source order context for one standalone SKU purchase."""
    if payload.source_order_id is None:
        return None
    source_order = _get_c_order_or_404(db, payload.source_order_id)
    _assert_c_order_access(db, current_user, source_order)
    if source_order.source_type == "SKU_SINGLE_PURCHASE":
        raise AppError("CRM-C-SKU-PURCHASE-SOURCE-ORDER-001", "SKU单购订单不能继续发起单购", 400)
    if source_order.certificate_id is None:
        raise AppError("CRM-C-SKU-PURCHASE-SOURCE-ORDER-002", "来源订单缺少证书，无法发起SKU单购", 400)
    payload.source_type = "order"
    payload.source_id = source_order.id
    payload.customer_id = source_order.customer_id
    payload.student_id = source_order.student_id
    payload.customer_name = payload.customer_name or source_order.customer_name
    payload.phone = payload.phone or source_order.phone
    payload.id_card_no = payload.id_card_no or getattr(source_order, "id_card_no", None)
    payload.site_id = payload.site_id or source_order.site_id
    payload.certificate_id = source_order.certificate_id
    payload.business_subject_id = payload.business_subject_id or source_order.payment_business_subject_id
    payload.receipt_account_id = payload.receipt_account_id or source_order.receipt_account_id
    return source_order


def sync_order_sku_item_payments(db: Session, order: COrder) -> None:
    """Synchronize standalone SKU item paid and entitlement status after full payment."""
    if order.payment_status != "PAID":
        return
    rows = (
        db.query(COrderSkuItem)
        .filter(COrderSkuItem.order_id == order.id, COrderSkuItem.is_deleted.is_(False))
        .all()
    )
    now = datetime.now(UTC)
    for row in rows:
        row.paid_amount = row.amount
        row.entitlement_status = "ACTIVE"
        row.activated_at = row.activated_at or now
        row.updated_by = order.updated_by
        db.add(row)


def create_c_order_sku_purchase(
    db: Session,
    payload: COrderSkuPurchaseCreateRequest,
    current_user: UnifiedUser,
) -> dict:
    """Create one C-end standalone SKU purchase order."""
    payload.remark = _normalize_text(payload.remark)
    source_order = _resolve_sku_purchase_source_order(db, payload, current_user)
    if payload.certificate_id is None:
        raise AppError("CRM-C-SKU-PURCHASE-CERTIFICATE-REQUIRED", "请选择来源订单或证书", 400)
    sku, certificate = _get_single_purchase_sku_or_404(db, payload.sku_id, payload.certificate_id)
    customer, student = _resolve_sku_purchase_customer(db, payload, current_user)
    site = resolve_order_site(db, payload.site_id, current_user)
    deal_pay_method = (payload.deal_pay_method or "ONLINE").strip().upper()
    if deal_pay_method not in {"ONLINE", "SCAN_PAY", "BANK_TRANSFER"}:
        raise AppError("CRM-C-SKU-PURCHASE-PAY-METHOD-001", "SKU单购支付方式不合法", 400)
    quantity = payload.quantity or 1
    base_price = _money(sku.base_price)
    order_amount = _money(payload.amount) if payload.amount is not None else base_price * quantity
    unit_price = order_amount / quantity
    if order_amount <= 0:
        raise AppError("CRM-C-SKU-PURCHASE-AMOUNT-001", "SKU单购金额必须大于0", 400)
    receipt_account = None
    payment_business_subject = None
    if deal_pay_method == "BANK_TRANSFER":
        if payload.receipt_account_id is None:
            raise AppError("CRM-C-SKU-PURCHASE-RECEIPT-ACCOUNT-001", "对公转账请选择到账账户", 400)
        receipt_account = (
            db.query(SystemReceiptAccount)
            .filter(
                SystemReceiptAccount.id == payload.receipt_account_id,
                SystemReceiptAccount.is_deleted.is_(False),
                SystemReceiptAccount.status == "ACTIVE",
            )
            .first()
        )
        if receipt_account is None:
            raise AppError("CRM-C-SKU-PURCHASE-RECEIPT-ACCOUNT-002", "请选择启用中的到账账户", 400)
        if receipt_account.business_subject_id:
            _active_business_subject_or_404(db, receipt_account.business_subject_id)
    elif payload.business_subject_id is not None:
        payment_business_subject = _active_business_subject_or_404(db, payload.business_subject_id)

    customer_name = customer.customer_name
    phone = _normalize_phone(customer.phone)
    student_material_snapshot = {
        "studentDealMode": "EXISTING" if student else "NEW",
        "studentId": student.id if student else None,
        "idCardNo": student.id_card_no if student else customer.id_card_no,
        "sex": student.gender if student else customer.sex,
        "sexLabel": _sex_label(student.gender if student else customer.sex),
        "studentRegionType": None,
        "studentRegionTypeLabel": None,
        "isEmployed": bool(student.is_employed) if student else False,
        "isEmployedLabel": "是" if (student and student.is_employed) else "否",
    }
    order = COrder(
        order_no=_generate_biz_no(db, COrder, "order_no", "CO"),
        customer_id=customer.id,
        student_id=student.id if student else None,
        owner_id=customer.owner_id or current_user.id,
        company_id=site.company_id,
        company_name_snapshot=site.company_name_snapshot,
        site_id=site.id,
        site_name_snapshot=site.site_name,
        customer_name=customer_name,
        phone=phone,
        product_id=None,
        product_name=f"SKU单购-{sku.sku_name}",
        course_name=sku.sku_name,
        certificate_type=certificate.certificate_name,
        certificate_id=certificate.id,
        certificate_name=certificate.certificate_name,
        amount=order_amount,
        paid_amount=0,
        revenue_amount=order_amount,
        commission_base_amount=order_amount,
        receivable_amount=order_amount,
        unpaid_amount=order_amount,
        payment_status="UNPAID",
        status="PENDING_PAY",
        order_effect_status="VALID",
        deal_pay_method=deal_pay_method,
        payment_business_subject_id=payment_business_subject.id if payment_business_subject else None,
        payment_business_subject_name=payment_business_subject.subject_name if payment_business_subject else None,
        payment_business_subject_snapshot=_business_subject_snapshot(payment_business_subject) if payment_business_subject else None,
        receipt_account_id=receipt_account.id if receipt_account else None,
        receipt_account_snapshot=_receipt_account_snapshot(receipt_account) if receipt_account else None,
        source_type="SKU_SINGLE_PURCHASE",
        source_id=source_order.id if source_order else payload.source_id,
        expire_at=datetime.now(UTC) + timedelta(days=7),
        student_material_snapshot=student_material_snapshot,
        legacy_payload={
            "skuPurchase": {
                "requestSourceType": payload.source_type,
                "sourceOrderId": source_order.id if source_order else None,
                "sourceOrderNo": source_order.order_no if source_order else None,
                "skuId": sku.id,
                "skuCode": sku.sku_code,
                "certificateId": certificate.id,
                "quantity": quantity,
            }
        },
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=payload.remark,
    )
    db.add(order)
    db.flush()
    _create_order_sku_item(db, order, sku, certificate, quantity=quantity, unit_price=unit_price, operator_id=current_user.id)
    _create_sku_purchase_fee_item(db, order, sku, order_amount, current_user.id)
    record_c_order_event(
        db,
        order,
        event_type="ORDER_CREATED",
        title="订单创建",
        content=f"创建SKU单购订单，金额：¥{order_amount:.2f}",
        operator=current_user,
        source="CRM",
        source_table="c_orders",
        source_id=order.id,
        source_no=order.order_no,
    )
    db.commit()
    db.refresh(order)
    _audit_target(
        "crm_c_deal",
        order.id,
        order.order_no,
        f"为客户【{customer.customer_name}】创建SKU单购订单【{order.order_no}】，SKU【{sku.sku_name}】，金额【{order_amount:.2f}】",
        {
            "orderNo": order.order_no,
            "skuId": sku.id,
            "skuCode": sku.sku_code,
            "skuName": sku.sku_name,
            "sourceOrderId": source_order.id if source_order else None,
            "sourceOrderNo": source_order.order_no if source_order else None,
            "certificateId": certificate.id,
            "certificateName": certificate.certificate_name,
            "amount": f"{order_amount:.2f}",
            "dealPayMethod": deal_pay_method,
        },
    )
    return {
        "order": serialize_c_order(
            order,
            owner_name=current_user.real_name,
            fee_items=order_fee_item_map(db, [order.id]).get(order.id),
            db=db,
        ),
        "customer": serialize_c_customer(customer),
        "studentId": student.id if student else None,
    }


def _sync_customer_basic_info_from_deal(customer: Customer, payload: CConfirmDealRequest, operator_id: int) -> None:
    """Apply the editable basic deal fields back to the customer record."""
    customer.customer_name = payload.customer_name or customer.customer_name
    customer.phone = payload.phone or customer.phone
    customer.id_card_no = _normalize_optional_id_card_no(payload.id_card_no) or customer.id_card_no
    customer.sex = payload.sex or customer.sex
    customer.wechat = _normalize_text(payload.wechat) or customer.wechat
    customer.city = _normalize_region_codes(payload.city) or customer.city
    customer.address = _normalize_text(payload.address) or customer.address
    customer.education = _normalize_text(payload.education) or customer.education
    customer.lifecycle_stage = "deal"
    customer.updated_by = operator_id


def confirm_c_deal(
    db: Session,
    payload: CConfirmDealRequest,
    current_user: UnifiedUser,
    *,
    auto_submit_order_approval: bool = True,
    send_deal_success_notification: bool = True,
) -> dict:
    """Confirm a C-end deal and create customer, order and electronic contract."""
    if payload.source_type not in {"lead", "customer", "manual"}:
        raise AppError("CRM-C-DEAL-SOURCE-001", "成交来源不合法", 400)
    if payload.source_type in {"lead", "customer"} and payload.source_id is None:
        raise AppError("CRM-C-DEAL-SOURCE-002", "成交来源ID不能为空", 400)
    payload.remark = _normalize_text(payload.remark)
    if not payload.remark:
        raise AppError("CRM-C-DEAL-REMARK-001", "请填写成交备注", 400)
    student_deal_mode = (payload.student_deal_mode or "NEW").strip().upper()
    if student_deal_mode not in {"NEW", "EXISTING"}:
        raise AppError("CRM-C-DEAL-STUDENT-MODE-001", "学员成交类型不合法", 400)
    existing_student = _get_existing_student_for_deal(db, payload) if student_deal_mode == "EXISTING" else None
    if existing_student:
        phone = _normalize_phone(existing_student.phone)
        if not phone:
            raise AppError("CRM-C-DEAL-PHONE-001", "已有学员缺少手机号，无法成交", 400)
        customer_name = existing_student.student_name.strip()
        id_card_no = _normalize_text(existing_student.id_card_no) or ""
        if not id_card_no:
            raise AppError("CRM-C-DEAL-STUDENT-IDCARD-001", "已有学员缺少身份证号，无法成交", 400)
        sex = existing_student.gender or "0"
        student_region_type = _student_region_value_from_label(existing_student.region) or "MAIN_CITY"
        student_region_type_label = _normalize_text(existing_student.region) or _student_region_label(student_region_type)
        is_employed = bool(existing_student.is_employed)
    else:
        customer_name = _normalize_text(payload.customer_name)
        if not customer_name:
            raise AppError("CRM-C-DEAL-CUSTOMER-NAME-001", "请输入真实姓名", 400)
        phone = _normalize_phone(payload.phone)
        if not phone:
            raise AppError("CRM-C-DEAL-PHONE-001", "手机号不能为空", 400)
        id_card_no = _normalize_id_card_no(payload.id_card_no)
        sex = _normalize_text(payload.sex)
        if not sex:
            raise AppError("CRM-C-DEAL-SEX-001", "请选择性别", 400)
        student_region_type = _normalize_text(payload.student_region_type)
        if not student_region_type:
            raise AppError("CRM-C-DEAL-STUDENT-REGION-002", "请选择所在地区", 400)
        student_region_type_label = _student_region_label(student_region_type)
        if payload.is_employed is None:
            raise AppError("CRM-C-DEAL-EMPLOYED-001", "请选择是否在职", 400)
        is_employed = bool(payload.is_employed)
        _ensure_new_student_not_duplicated(db, phone, id_card_no)
    payload.customer_name = customer_name
    payload.phone = phone
    payload.id_card_no = id_card_no
    payload.sex = sex
    payload.student_region_type = student_region_type
    payload.is_employed = is_employed
    product, certificate_name = _get_on_shelf_course_product_or_404(db, payload.product_id)
    selected_fee_component_ids, training_fee_amount, calculated_order_amount = _deal_fee_amounts(
        db,
        product.id,
        payload.selected_fee_component_ids,
        payload.training_fee_amount,
    )
    if existing_student:
        _check_existing_student_product_conflict(db, existing_student, product)
    channel = None
    supplier = None
    supplier_price = None
    deal_pay_method = None
    receipt_account = None
    deposit_enabled = bool(payload.deposit_enabled)
    deposit_amount = _money(payload.deposit_amount) if payload.deposit_amount is not None else None
    deal_pay_method = (payload.deal_pay_method or "ONLINE").strip().upper()
    if deal_pay_method not in DEAL_PAY_METHODS:
        raise AppError("CRM-C-DEAL-PAY-METHOD-001", "成交支付方式不合法", 400)
    if payload.channel_id:
        channel = (
            db.query(SystemOrderChannel)
            .filter(
                SystemOrderChannel.id == payload.channel_id,
                SystemOrderChannel.is_deleted.is_(False),
                SystemOrderChannel.status == "ACTIVE",
                SystemOrderChannel.approval_status == "APPROVED",
            )
            .first()
        )
        if channel is None:
            raise AppError("CRM-C-DEAL-CHANNEL-001", "请选择已审核通过且启用的成交渠道", 400)
    if deal_pay_method in LEDGER_DEAL_PAY_METHODS:
        expected_receipt_account_type = "SCAN_PAY" if deal_pay_method == "SCAN_PAY" else "BANK_TRANSFER"
        if payload.receipt_account_id is not None:
            receipt_account = (
                db.query(SystemReceiptAccount)
                .filter(
                    SystemReceiptAccount.id == payload.receipt_account_id,
                    SystemReceiptAccount.is_deleted.is_(False),
                    SystemReceiptAccount.status == "ACTIVE",
                )
                .first()
            )
            if receipt_account is None:
                raise AppError("CRM-C-DEAL-RECEIPT-ACCOUNT-002", "请选择启用中的到账账户", 400)
            if _normalize_receipt_account_type(receipt_account.account_type) != expected_receipt_account_type:
                raise AppError("CRM-C-DEAL-RECEIPT-ACCOUNT-003", "请选择与支付方式匹配的到账账户", 400)
        else:
            receipt_account = _active_receipt_account_for_subject_or_404(
                db,
                payload.business_subject_id,
                account_type=expected_receipt_account_type,
            )
    if payload.supplier_product_price_id:
        supplier_price = (
            db.query(SystemSupplierProductPrice)
            .filter(
                SystemSupplierProductPrice.id == payload.supplier_product_price_id,
                SystemSupplierProductPrice.is_deleted.is_(False),
                SystemSupplierProductPrice.status == "ACTIVE",
                SystemSupplierProductPrice.product_id == payload.product_id,
            )
            .first()
        )
        if supplier_price is None:
            raise AppError("CRM-C-DEAL-SUPPLIER-PRICE-001", "请选择当前产品可用的供应商价格", 400)
        supplier = (
            db.query(SystemSupplier)
            .filter(
                SystemSupplier.id == supplier_price.supplier_id,
                SystemSupplier.is_deleted.is_(False),
                SystemSupplier.status == "ACTIVE",
            )
            .first()
        )
        if supplier is None:
            raise AppError("CRM-C-DEAL-SUPPLIER-001", "请选择合作中的供应商", 400)
    is_free_service = deal_pay_method == "FREE_SERVICE"
    service_first = bool(payload.service_first)
    service_first_reason = _normalize_text(payload.service_first_reason or payload.remark)
    service_first_attachment_files = _normalize_file_assets(payload.service_first_attachment_files)
    if is_free_service and not _normalize_text(payload.remark):
        raise AppError("CRM-C-DEAL-FREE-SERVICE-REASON-001", "免费服务必须在备注中填写申请原因", 400)
    if service_first:
        if is_free_service:
            raise AppError("CRM-C-DEAL-SERVICE-FIRST-001", "免费服务不能同时申请先服务后收费", 400)
        if not service_first_reason:
            raise AppError("CRM-C-DEAL-SERVICE-FIRST-002", "先服务后收费必须填写申请原因", 400)
        if len(service_first_attachment_files) > 10:
            raise AppError("CRM-C-DEAL-SERVICE-FIRST-ATTACHMENT-001", "先服务后收费申请附件不能超过10个", 400)
    if deal_pay_method in LEDGER_DEAL_PAY_METHODS and not service_first and payload.fund_ledger_id is None and not payload.skip_fund_ledger_link:
        raise AppError("CRM-C-DEAL-FUND-LEDGER-007", "当前支付方式必须选择关联收款流水", 400)
    if payload.fund_ledger_id is not None:
        if deal_pay_method not in LEDGER_DEAL_PAY_METHODS:
            raise AppError("CRM-C-DEAL-FUND-LEDGER-001", "只有扫码支付和对公转账可以选择收款流水", 400)
        if service_first:
            raise AppError("CRM-C-DEAL-FUND-LEDGER-003", "已关联实际到账流水的订单不能同时选择先服务后收费", 400)
        ledger = db.query(FinanceFundLedger).filter(FinanceFundLedger.id == payload.fund_ledger_id, FinanceFundLedger.is_deleted.is_(False)).first()
        if ledger is None:
            raise AppError("CRM-C-DEAL-FUND-LEDGER-004", "选择的收款流水不存在", 404)
        if receipt_account is not None:
            from app.services.finance import _ledger_account_matches_receipt_subject

            if not _ledger_account_matches_receipt_subject(db, ledger, receipt_account):
                raise AppError("CRM-C-DEAL-FUND-LEDGER-006", "请选择当前支付主体和支付方式对应的收款流水", 400)
        expected_amount = deposit_amount if deposit_enabled and deposit_amount is not None else (calculated_order_amount if calculated_order_amount is not None else payload.amount)
        if _money(ledger.unsettled_amount) < _money(expected_amount):
            raise AppError("CRM-C-DEAL-FUND-LEDGER-005", "流水剩余可匹配金额不足以覆盖本次匹配金额", 400)
    if receipt_account is not None:
        if receipt_account.business_subject_id is None:
            raise AppError("CRM-C-DEAL-BUSINESS-SUBJECT-001", "到账账户未配置主体，请先到主体管理补充", 400)
        _active_business_subject_or_404(db, receipt_account.business_subject_id)
    payment_business_subject = None
    payment_business_subject_id = payload.business_subject_id
    if deal_pay_method in LEDGER_DEAL_PAY_METHODS and receipt_account is not None:
        if payment_business_subject_id is not None and payment_business_subject_id != receipt_account.business_subject_id:
            raise AppError("CRM-C-DEAL-BUSINESS-SUBJECT-002", "支付主体与到账账户所属主体不一致", 400)
    if payment_business_subject_id is not None and deal_pay_method in {"ONLINE", "SCAN_PAY", "BANK_TRANSFER"}:
        payment_business_subject = _active_business_subject_or_404(db, payment_business_subject_id)
    order_amount = 0 if is_free_service else (calculated_order_amount if calculated_order_amount is not None else payload.amount)
    payload.amount = order_amount
    payload.training_fee_amount = training_fee_amount
    if not is_free_service and order_amount <= 0:
        raise AppError("CRM-C-DEAL-AMOUNT-001", "成交金额必须大于0", 400)
    if deposit_enabled:
        if is_free_service:
            raise AppError("CRM-C-DEAL-DEPOSIT-001", "免费服务订单不能设置定金", 400)
        if deposit_amount is None or deposit_amount <= 0:
            raise AppError("CRM-C-DEAL-DEPOSIT-002", "请填写定金金额", 400)
        if _money(deposit_amount) >= _money(order_amount):
            raise AppError("CRM-C-DEAL-DEPOSIT-003", "定金金额必须小于成交金额", 400)
    _check_student_certificate_conflict(db, phone, product.certificate_id, product.product_type)
    low_price_requires_approval = (not is_free_service) and _deal_requires_low_price_approval(db, payload, product)
    low_price_order_requires_approval = low_price_requires_approval and (
        payload.channel_id is not None or payload.contract_template_id is None or service_first
    )

    lead: Lead | None = None
    source_customer: Customer | None = None
    if payload.source_type == "lead":
        lead = _get_lead_or_404(db, payload.source_id)
        _assert_related_access(
            db=db,
            current_user=current_user,
            module=CRM_C_SCOPE_MODULES["lead"],
            owner_id=lead.owner_id,
            created_by=lead.created_by,
        )
    elif payload.source_type == "customer":
        source_customer = _get_customer_or_404(db, payload.source_id)
        _assert_related_access(
            db=db,
            current_user=current_user,
            module=CRM_C_SCOPE_MODULES["customer"],
            owner_id=source_customer.owner_id,
            created_by=source_customer.created_by,
        )

    site = resolve_order_site(db, payload.site_id, current_user)
    deal_owner_id = lead.owner_id if lead and lead.owner_id else current_user.id
    if source_customer is not None:
        duplicated_phone = (
            db.query(Customer.id)
            .filter(Customer.phone == phone, Customer.id != source_customer.id, Customer.is_deleted.is_(False))
            .first()
        )
        if duplicated_phone:
            raise AppError("CRM-C-DEAL-CUSTOMER-PHONE-CONFLICT-001", "手机号已存在客户，不能同步到当前客户", 409)
        customer = source_customer
    else:
        customer = db.query(Customer).filter(Customer.phone == phone, Customer.is_deleted.is_(False)).first()
    if customer is None:
        customer = Customer(
            customer_name=customer_name,
            phone=phone,
            id_card_no=id_card_no,
            owner_id=deal_owner_id,
            customer_type=lead.customer_type if lead else None,
            sex=sex,
            wechat=_normalize_text(payload.wechat),
            city=_normalize_region_codes(payload.city),
            address=_normalize_text(payload.address),
            education=_normalize_text(payload.education),
            lifecycle_stage="deal",
            source_code=lead.source_code if lead else "manual_deal",
            status="ACTIVE",
            created_by=current_user.id,
            updated_by=current_user.id,
            remark=payload.remark,
        )
        db.add(customer)
        db.flush()
    else:
        _sync_customer_basic_info_from_deal(customer, payload, current_user.id)
        customer.owner_id = customer.owner_id or deal_owner_id
        db.add(customer)
        db.flush()

    owner_id = deal_owner_id
    student_material_snapshot = {
        "studentDealMode": student_deal_mode,
        "studentId": existing_student.id if existing_student else None,
        "idCardNo": id_card_no,
        "sex": sex,
        "sexLabel": _sex_label(sex),
        "studentRegionType": student_region_type,
        "studentRegionTypeLabel": student_region_type_label,
        "isEmployed": is_employed,
        "isEmployedLabel": "是" if is_employed else "否",
    }
    order = COrder(
        order_no=_generate_biz_no(db, COrder, "order_no", "CO"),
        customer_id=customer.id,
        lead_id=lead.id if lead else None,
        student_id=existing_student.id if existing_student else None,
        owner_id=owner_id,
        company_id=site.company_id,
        company_name_snapshot=site.company_name_snapshot,
        site_id=site.id,
        site_name_snapshot=site.site_name,
        customer_name=customer.customer_name,
        phone=customer.phone,
        product_id=product.id,
        product_name=product.product_name,
        course_name=product.product_name,
        certificate_type=certificate_name,
        certificate_id=product.certificate_id,
        certificate_name=certificate_name,
        amount=order_amount,
        paid_amount=0,
        receivable_amount=order_amount,
        unpaid_amount=order_amount,
        payment_status="FREE_SERVICE" if is_free_service else "UNPAID",
        status="FREE_SERVICE" if is_free_service else "PENDING_PAY",
        order_effect_status="PENDING_APPROVAL" if low_price_order_requires_approval else "VALID",
        order_effect_reason=LOW_PRICE_PENDING_EFFECT_REASON if low_price_order_requires_approval else None,
        expire_at=None if is_free_service else datetime.now(UTC) + timedelta(days=7),
        deal_pay_method=deal_pay_method,
        payment_business_subject_id=payment_business_subject.id if payment_business_subject else None,
        payment_business_subject_name=payment_business_subject.subject_name if payment_business_subject else None,
        payment_business_subject_snapshot=_business_subject_snapshot(payment_business_subject) if payment_business_subject else None,
        receipt_account_id=receipt_account.id if receipt_account else None,
        receipt_account_snapshot=_receipt_account_snapshot(receipt_account) if receipt_account else None,
        deposit_enabled=deposit_enabled,
        deposit_amount=deposit_amount,
        fund_ledger_id=None,
        fund_ledger_approval_status=None,
        fund_ledger_snapshot=None,
        free_service_approval_status="PENDING_APPROVAL" if is_free_service else None,
        service_first=service_first,
        service_first_approval_status="PENDING_APPROVAL" if service_first else None,
        service_first_reason=service_first_reason if service_first else None,
        service_first_attachment_files=service_first_attachment_files if service_first else [],
        source_type=payload.source_type,
        source_id=payload.source_id,
        channel_id=channel.id if channel else None,
        channel_assigned_at=datetime.now(UTC) if channel else None,
        channel_assigned_by=current_user.id if channel else None,
        supplier_id=supplier.id if supplier else None,
        supplier_product_price_id=supplier_price.id if supplier_price else None,
        supplier_name_snapshot=supplier.supplier_name if supplier else None,
        supplier_product_name_snapshot=supplier_price.product_name_snapshot if supplier_price else None,
        supplier_price_snapshot=supplier_price.supply_price if supplier_price else None,
        supplier_price_unit_snapshot=supplier_price.price_unit if supplier_price else None,
        supplier_bound_at=datetime.now(UTC) if supplier else None,
        supplier_bound_by=current_user.id if supplier else None,
        student_material_snapshot=student_material_snapshot,
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=_normalize_text(payload.remark),
    )
    db.add(order)
    db.flush()
    record_c_order_event(
        db,
        order,
        event_type="ORDER_CREATED",
        title="订单创建",
        content=f"创建成交订单，金额：¥{_money(order.amount):.2f}",
        operator=current_user,
        source="CRM",
        source_table="c_orders",
        source_id=order.id,
        source_no=order.order_no,
    )
    ensure_product_fee_snapshot(db, order, current_user.id, selected_fee_component_ids, training_fee_amount)

    contract: CContract | None = None
    requires_approval = False
    if channel is None and payload.contract_template_id:
        template = _get_c_contract_template_or_404(db, payload.contract_template_id)
        if template.status != "ACTIVE":
            raise AppError("CRM-C-CONTRACT-TEMPLATE-DISABLED-001", "请选择启用中的合同模板", 400)
        requires_approval = _contract_requires_approval(db, payload, product)
        if is_free_service or service_first:
            requires_approval = False
        contract_no = _generate_biz_no(db, CContract, "contract_no", "CC")
        content = _render_c_contract_content(
            template,
            payload,
            product,
            certificate_name,
            contract_no=contract_no,
            customer=customer,
            order=order,
        )
        contract = CContract(
            contract_no=contract_no,
            contract_name=f"{customer_name}-{product.product_name}电子合同",
            order_id=order.id,
            customer_id=customer.id,
            lead_id=lead.id if lead else None,
            template_id=template.id,
            owner_id=owner_id,
            product_id=product.id,
            amount=order_amount,
            standard_amount=product.sale_price,
            has_special_terms=bool(_normalize_text(payload.special_terms)),
            special_terms=_normalize_text(payload.special_terms),
            content=content,
            sign_method="E_SIGN",
            sign_status="UNSIGNED",
            status="PENDING_REVIEW" if requires_approval else "APPROVED",
            approved_at=None if requires_approval else _now_iso(),
            created_by=current_user.id,
            updated_by=current_user.id,
            remark=_normalize_text(payload.remark),
        )
        contract.content_hash = _content_hash(contract.content)
        db.add(contract)

    if lead is not None:
        deal_stage = _field_option_value_by_labels(db, "CLUE_STAGE", {"成交", "已成交"}) or lead.stage or "deal"
        lead.converted_customer_id = customer.id
        lead.converted_at = _now_iso()
        lead.conversion_status = "DEAL"
        lead.status = "DEAL"
        lead.stage = deal_stage
        lead.in_public_pool = False
        lead.owner_id = owner_id
        lead.updated_by = current_user.id
        db.add(lead)
    db.commit()
    db.refresh(order)
    if contract is not None:
        db.refresh(contract)
    contract_approval_instance = None
    if requires_approval:
        from app.services.approval_engine import submit_c_contract_for_approval

        contract_approval_instance = submit_c_contract_for_approval(
            db,
            contract_id=contract.id,
            operator=current_user,
            submit_source="AUTO",
            comment="C端成交后自动提交合同审批",
            trigger_type="ON_CREATE",
        )
        db.refresh(contract)
    low_price_approval_instance = None
    if low_price_order_requires_approval and auto_submit_order_approval:
        from app.services.approval_engine import submit_c_order_low_price_for_approval

        low_price_approval_instance = submit_c_order_low_price_for_approval(
            db,
            order_id=order.id,
            operator=current_user,
            submit_source="AUTO",
            comment="成交金额低于底价后自动提交审批",
            trigger_type="ON_CREATE",
            approval_base_price=_deal_approval_base_price(db, product, payload.channel_id),
            product_base_price=_effective_product_base_price(product),
            product_sale_price=_as_float(product.sale_price),
            channel_base_price=_order_channel_base_price(db, product.id, payload.channel_id) if payload.channel_id else None,
            channel_type=channel.channel_type if channel else None,
        )
    fund_allocation = None
    if payload.fund_ledger_id is not None:
        from app.services.finance import link_c_order_fund_ledger

        fund_result = link_c_order_fund_ledger(
            db,
            order.id,
            fund_ledger_id=payload.fund_ledger_id,
            current_user=current_user,
            remark="成交时直接关联收款流水",
        )
        fund_allocation = db.query(FinanceFundLedgerAllocation).filter(FinanceFundLedgerAllocation.id == fund_result.get("allocationId")).first()
        order = _get_c_order_or_404(db, order.id)
    free_service_approval_instance = None
    service_first_approval_instance = None
    if is_free_service and auto_submit_order_approval:
        from app.services.approval_engine import submit_c_free_service_for_approval

        free_service_approval_instance = submit_c_free_service_for_approval(
            db,
            order_id=order.id,
            operator=current_user,
            submit_source="AUTO",
            comment="免费服务订单创建后自动提交审批",
            trigger_type="ON_CREATE",
        )
        order = _get_c_order_or_404(db, order.id)
        order.free_service_approval_instance_id = free_service_approval_instance.id
        db.add(order)
        db.commit()
        db.refresh(order)
    elif service_first and auto_submit_order_approval:
        from app.services.approval_engine import submit_c_service_first_for_approval

        service_first_approval_instance = submit_c_service_first_for_approval(
            db,
            order_id=order.id,
            operator=current_user,
            submit_source="AUTO",
            comment="先服务后收费订单创建后自动提交审批",
            trigger_type="ON_CREATE",
        )
        order = _get_c_order_or_404(db, order.id)
        order.service_first_approval_instance_id = service_first_approval_instance.id
        db.add(order)
        db.commit()
        db.refresh(order)
    deferred_order_approval = (
        not auto_submit_order_approval
        and (low_price_order_requires_approval or is_free_service or service_first)
    )
    order = _get_c_order_or_404(db, order.id)
    if not deferred_order_approval:
        ensure_c_order_effective_side_effects(db, order, current_user, source="ORDER_CREATED")
        db.commit()
        db.refresh(order)
    if (
        send_deal_success_notification
        and
        order.payment_status == "PAID"
        and (order.deal_pay_method == "BANK_TRANSFER" or payload.fund_ledger_id is not None)
        and payload.service_first is not True
    ):
        from app.services.feishu_deal_success import TRIGGER_BANK_TRANSFER_PAID, notify_c_order_deal_success

        try:
            notify_c_order_deal_success(db, order, trigger_scene=TRIGGER_BANK_TRANSFER_PAID, operator=current_user)
            db.commit()
        except Exception:
            db.rollback()
    source_name = lead.lead_name if lead else customer.customer_name
    source_type_label = "线索" if payload.source_type == "lead" else "客户" if payload.source_type == "customer" else "手动成交"
    _audit_target(
        "crm_c_deal",
        order.id,
        order.order_no,
        f"{source_type_label}【{source_name}】确认成交，生成订单【{order.order_no}】，成交站点【{order.site_name_snapshot or '-'}】",
        {
            "orderNo": order.order_no,
            "contractNo": contract.contract_no if contract else None,
            "contractApprovalInstanceId": contract_approval_instance.id if contract_approval_instance else None,
            "lowPriceApprovalInstanceId": low_price_approval_instance.id if low_price_approval_instance else None,
            "contractTemplateId": contract.template_id if contract else None,
            "amount": str(order.amount),
            "depositEnabled": deposit_enabled,
            "depositAmount": str(deposit_amount) if deposit_amount is not None else None,
            "companyId": order.company_id,
            "companyName": order.company_name_snapshot,
            "siteId": order.site_id,
            "siteName": order.site_name_snapshot,
            "channelId": channel.id if channel else None,
            "dealPayMethod": deal_pay_method,
            "receiptAccountId": receipt_account.id if receipt_account else None,
            "fundLedgerId": payload.fund_ledger_id,
            "fundLedgerApprovalInstanceId": None,
            "fundAllocationId": fund_allocation.id if fund_allocation else None,
            "freeServiceApprovalInstanceId": free_service_approval_instance.id if free_service_approval_instance else None,
            "serviceFirst": service_first,
            "serviceFirstApprovalInstanceId": service_first_approval_instance.id if service_first_approval_instance else None,
            "serviceFirstAttachmentFileCount": len(service_first_attachment_files) if service_first else 0,
            "selectedFeeComponentIds": sorted(selected_fee_component_ids) if selected_fee_component_ids is not None else None,
            "trainingFeeAmount": str(training_fee_amount) if training_fee_amount is not None else None,
        },
    )
    channel_map = _c_order_channel_map(db, [order])
    owner_map = _get_user_profile_map(db, {order.owner_id} if order.owner_id else set())
    return {
        "order": serialize_c_order(
            order,
            contract=contract,
            owner_name=owner_map.get(order.owner_id, {}).get("name"),
            channel=channel_map.get(order.channel_id),
            db=db,
        ),
        "contract": serialize_c_contract(contract, order, customer, current_user.real_name) if contract else None,
        "requiresApproval": requires_approval or low_price_order_requires_approval,
    }


def _cancel_c_order_internal(
    db: Session,
    order_id: int,
    reason: str,
    operator: UnifiedUser | None,
    *,
    assert_access: bool = True,
) -> dict:
    """Cancel one unpaid C-end order."""
    order = _get_c_order_or_404(db, order_id)
    if assert_access and operator is not None:
        _assert_c_order_access(db, operator, order)
    if order.status in C_ORDER_CANCELLED_STATUSES or order.payment_status in C_ORDER_CANCELLED_STATUSES:
        raise AppError("CRM-C-DEAL-CANCEL-001", "订单已取消，无需重复操作", 409)
    if order.payment_status in {"PAID", "PARTIAL", "REFUNDED", "FREE_SERVICE"}:
        raise AppError("CRM-C-DEAL-CANCEL-002", "已支付或免费服务订单不能直接取消，请先走退款流程", 400)
    if order.refund_status in {"PENDING_APPROVAL", "APPROVING", "PENDING_REFUND", "REFUNDING", "FINANCE_PENDING"}:
        raise AppError("CRM-C-DEAL-CANCEL-003", "订单正在退款处理中，不能直接取消", 400)

    before_snapshot = order_status_snapshot(order)
    active_payment_order = (
        db.query(CPaymentOrder)
        .filter(CPaymentOrder.order_id == order.id, CPaymentOrder.status.in_(["INIT", "QR_CREATED", "WAIT_PAY"]))
        .order_by(CPaymentOrder.id.desc())
        .first()
    )
    now = datetime.now(UTC)
    order.status = "CANCELLED"
    order.payment_status = "CANCELLED"
    order.canceled_at = now
    order.cancel_reason = reason
    order.expire_at = order.expire_at or now
    order.updated_by = operator.id if operator else order.updated_by
    db.add(order)
    if active_payment_order is not None:
        active_payment_order.status = "CANCELLED"
        active_payment_order.updated_by = operator.id if operator else active_payment_order.updated_by
        db.add(active_payment_order)
    pending_red_flush_application_ids: list[int] = []
    closed_receivable_no = None
    if operator is not None:
        from app.services.finance import auto_adjust_invoices_after_order_cancel, close_order_receivable_after_cancel

        pending_red_flush_application_ids = sorted(auto_adjust_invoices_after_order_cancel(db, order=order, reason=reason, operator=operator))
        closed_receivable = close_order_receivable_after_cancel(db, order, operator, reason)
        closed_receivable_no = closed_receivable.receivable_no if closed_receivable and closed_receivable.status == "CLOSED" else None
    record_c_order_event(
        db,
        order,
        event_type="ORDER_CANCELED",
        title="订单已取消",
        content=f"订单取消，原因：{reason}",
        before=before_snapshot,
        operator=operator,
        source="CRM",
        source_table="c_orders",
        source_id=order.id,
        source_no=order.order_no,
        occurred_at=now,
    )
    db.commit()
    canceled_low_price_approval_id = _cancel_running_c_order_low_price_approval(db, order, operator)
    db.refresh(order)
    contract = db.query(CContract).filter(CContract.order_id == order.id, CContract.is_deleted.is_(False)).first()
    channel_map = _c_order_channel_map(db, [order])
    owner_map = _get_user_profile_map(db, {order.owner_id} if order.owner_id else set())
    _audit_target(
        "crm_c_deal",
        order.id,
        order.order_no,
        f"取消订单【{order.order_no}】",
        {
            "orderNo": order.order_no,
            "reason": reason,
            "status": order.status,
            "paymentStatus": order.payment_status,
            "paymentOrderId": active_payment_order.id if active_payment_order else None,
            "canceledLowPriceApprovalInstanceId": canceled_low_price_approval_id,
            "pendingRedFlushApplicationIds": pending_red_flush_application_ids,
            "closedReceivableNo": closed_receivable_no,
        },
    )
    return {
        "order": serialize_c_order(
            order,
            contract=contract,
            owner_name=owner_map.get(order.owner_id, {}).get("name"),
            channel=channel_map.get(order.channel_id),
        ),
    }


def cancel_c_order(
    db: Session,
    order_id: int,
    reason: str,
    current_user: UnifiedUser,
    operation_scope: dict[str, Any] | None = None,
) -> dict:
    """Cancel one unpaid C-end order."""
    order = _get_c_order_or_404(db, order_id)
    if operation_scope is None:
        _assert_c_order_access(db, current_user, order)
    else:
        assert_c_order_operation_scope(
            db,
            current_user,
            order,
            "crm:c-deal:cancel",
            CRM_C_SCOPE_MODULES["deal"],
            operation_scope,
        )
    return _cancel_c_order_internal(db, order_id, reason, current_user, assert_access=False)


def list_c_orders(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    status: str | None = None,
    payment_status: str | None = None,
    invoice_status: str | None = None,
    payment_business_subject_id: int | None = None,
    company_id: int | None = None,
    site_id: int | None = None,
    channel_id: int | None = None,
    product_id: int | None = None,
    certificate_id: int | None = None,
    work_type_id: int | None = None,
    work_level_id: int | None = None,
    work_direction_id: int | None = None,
    owner_id: int | None = None,
    teacher_id: int | None = None,
    has_invoice: bool | None = None,
    created_at_start: str | None = None,
    created_at_end: str | None = None,
    paid_at_start: str | None = None,
    paid_at_end: str | None = None,
    sort_field: str | None = None,
    sort_order: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int, dict]:
    """List C-end deal orders."""
    base_conditions = [
        COrder.is_deleted.is_(False),
        COrder.product_id.is_not(None),
    ]
    query = _c_order_query(db).filter(*base_conditions)
    summary_query = _c_order_query(db).filter(*base_conditions)
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_C_SCOPE_MODULES["deal"])
    query = _apply_related_scope(query, COrder.owner_id, COrder.created_by, visible_user_ids)
    summary_query = _apply_related_scope(summary_query, COrder.owner_id, COrder.created_by, visible_user_ids)
    display_status_expr = _c_order_display_status_expr()
    normalized_keyword = _normalize_text(keyword)
    if normalized_keyword:
        keyword_condition = _c_order_keyword_condition(db, normalized_keyword)
        query = query.filter(keyword_condition)
        summary_query = summary_query.filter(keyword_condition)
    if payment_status:
        query = query.filter(COrder.payment_status == payment_status)
        summary_query = summary_query.filter(COrder.payment_status == payment_status)
    if invoice_status:
        if invoice_status == "NOT_INVOICED":
            invoice_filter = or_(COrder.invoice_status.is_(None), COrder.invoice_status.in_(["", "NONE", "NOT_INVOICED"]))
        else:
            invoice_filter = COrder.invoice_status == invoice_status
        query = query.filter(invoice_filter)
        summary_query = summary_query.filter(invoice_filter)
    if payment_business_subject_id:
        payment_subject_filter = _c_order_payment_subject_condition(payment_business_subject_id)
        query = query.filter(payment_subject_filter)
        summary_query = summary_query.filter(payment_subject_filter)
    if company_id:
        query = query.filter(COrder.company_id == company_id)
        summary_query = summary_query.filter(COrder.company_id == company_id)
    if site_id:
        query = query.filter(COrder.site_id == site_id)
        summary_query = summary_query.filter(COrder.site_id == site_id)
    if channel_id:
        query = query.filter(COrder.channel_id == channel_id)
        summary_query = summary_query.filter(COrder.channel_id == channel_id)
    if product_id:
        query = query.filter(COrder.product_id == product_id)
        summary_query = summary_query.filter(COrder.product_id == product_id)
    if certificate_id or work_type_id or work_level_id or work_direction_id:
        hierarchy_product_ids = _course_product_ids_by_certificate_filters(
            db,
            certificate_id=certificate_id,
            work_type_id=work_type_id,
            work_level_id=work_level_id,
            work_direction_id=work_direction_id,
        )
        query = query.filter(COrder.product_id.in_(sorted(hierarchy_product_ids) or [-1]))
        summary_query = summary_query.filter(COrder.product_id.in_(sorted(hierarchy_product_ids) or [-1]))
    if owner_id:
        query = query.filter(COrder.owner_id == owner_id)
        summary_query = summary_query.filter(COrder.owner_id == owner_id)
    if teacher_id:
        teacher_condition = _c_order_teacher_filter_condition(teacher_id)
        query = query.filter(teacher_condition)
        summary_query = summary_query.filter(teacher_condition)
    if has_invoice is True:
        invoice_condition = _c_order_has_invoice_condition(db, True)
        query = query.filter(invoice_condition)
        summary_query = summary_query.filter(invoice_condition)
    elif has_invoice is False:
        invoice_condition = _c_order_has_invoice_condition(db, False)
        query = query.filter(invoice_condition)
        summary_query = summary_query.filter(invoice_condition)
    created_start = _parse_datetime_text(created_at_start)
    if created_start:
        query = query.filter(COrder.created_at >= created_start)
        summary_query = summary_query.filter(COrder.created_at >= created_start)
    created_end = _parse_datetime_text(created_at_end)
    if created_end:
        query = query.filter(COrder.created_at <= created_end)
        summary_query = summary_query.filter(COrder.created_at <= created_end)
    paid_start = _format_order_paid_at_boundary(paid_at_start)
    if paid_start:
        query = query.filter(COrder.paid_at >= paid_start)
        summary_query = summary_query.filter(COrder.paid_at >= paid_start)
    paid_end = _format_order_paid_at_boundary(paid_at_end)
    if paid_end:
        query = query.filter(COrder.paid_at <= paid_end)
        summary_query = summary_query.filter(COrder.paid_at <= paid_end)
    status_summary_query = summary_query
    if status:
        query = query.filter(display_status_expr == status)
        summary_query = summary_query.filter(display_status_expr == status)
    total = query.count()
    normalized_sort_field, normalized_sort_order = _normalize_c_order_sort(sort_field, sort_order)
    if normalized_sort_field == "createdAt" and normalized_sort_order == "ascend":
        query = query.order_by(COrder.created_at.asc(), COrder.id.asc())
    else:
        query = query.order_by(COrder.created_at.desc(), COrder.id.desc())
    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    contract_map = {
        item.order_id: item
        for item in db.query(CContract).filter(CContract.order_id.in_([row.id for row in rows] or [-1]), CContract.is_deleted.is_(False)).all()
    }
    latest_payment_map = {
        item.order_id: item
        for item in db.query(CPaymentRecord)
        .filter(CPaymentRecord.order_id.in_([row.id for row in rows] or [-1]), CPaymentRecord.is_deleted.is_(False))
        .order_by(CPaymentRecord.created_at.desc(), CPaymentRecord.id.desc())
        .all()
    }
    owner_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    product_map = _c_order_product_detail_map(db, rows)
    fee_item_map = order_fee_item_map(db, [row.id for row in rows])
    channel_map = _c_order_channel_map(db, rows)
    approval_summary_map = _c_order_latest_approval_summary_map(db, [row.id for row in rows])
    product_change_summary_map = _c_order_product_change_summary_map(db, [row.id for row in rows])
    invoice_summary_map = _c_order_invoice_summary_map(db, [row.id for row in rows])
    payment_subject_map = _c_order_payment_subject_map(db, rows)
    head_teacher_map = _c_order_head_teacher_map(db, rows)
    row_order_ids = [row.id for row in rows]
    operation_scoped_id_map = c_order_operation_scoped_id_map(
        db,
        current_user,
        row_order_ids,
        list(C_ORDER_ROW_OPERATION_SCOPE_PERMISSIONS),
        CRM_C_SCOPE_MODULES["deal"],
    )
    student_id_card_map = {
        row.id: row.id_card_no
        for row in db.query(Student.id, Student.id_card_no)
        .filter(Student.id.in_([item.student_id for item in rows if item.student_id] or [-1]), Student.is_deleted.is_(False))
        .all()
    }
    summary_total, paid_count, unpaid_count, total_amount, paid_amount = summary_query.with_entities(
        func.count(COrder.id),
        func.coalesce(func.sum(case((COrder.payment_status == "PAID", 1), else_=0)), 0),
        func.coalesce(func.sum(case((COrder.payment_status == "UNPAID", 1), else_=0)), 0),
        func.coalesce(func.sum(COrder.amount), 0),
        func.coalesce(func.sum(COrder.paid_amount), 0),
    ).one()
    stats = {
        "total": int(summary_total or total),
        "paidCount": int(paid_count or 0),
        "unpaidCount": int(unpaid_count or 0),
        "totalAmount": _money(total_amount),
        "paidAmount": _money(paid_amount),
        "statusCounts": {
            status_value: count
            for status_value, count in status_summary_query.with_entities(display_status_expr.label("status"), func.count(COrder.id))
            .group_by(display_status_expr)
            .all()
        },
    }
    return [
        serialize_c_order(
            row,
            contract_map.get(row.id),
            owner_map.get(row.owner_id, {}).get("name"),
            product_map.get(row.product_id),
            fee_item_map.get(row.id),
            channel_map.get(row.channel_id),
            db=db,
            invoice_summary=invoice_summary_map.get(row.id),
            payment_subject=payment_subject_map.get(row.id),
            use_preloaded_payment_subject=True,
            head_teacher=head_teacher_map.get(row.id),
            use_preloaded_head_teacher=True,
        ) | {
            "paidAt": row.paid_at or latest_payment_map.get(row.id).paid_at if latest_payment_map.get(row.id) else row.paid_at,
            "idCardNo": _c_order_student_id_card_no(row, student_id_card_map),
            "latestApproval": approval_summary_map.get(row.id),
            "operationScopes": {
                permission_code: row.id in scoped_ids
                for permission_code, scoped_ids in operation_scoped_id_map.items()
            },
            "canApplyProductChangeByScope": row.id in operation_scoped_id_map["crm:c-order:product-change-apply"],
        } | product_change_summary_map.get(row.id, {"hasActiveProductChange": False})
        for row in rows
    ], total, stats


def export_c_orders(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    status: str | None = None,
    payment_status: str | None = None,
    invoice_status: str | None = None,
    payment_business_subject_id: int | None = None,
    company_id: int | None = None,
    site_id: int | None = None,
    channel_id: int | None = None,
    product_id: int | None = None,
    certificate_id: int | None = None,
    work_type_id: int | None = None,
    work_level_id: int | None = None,
    work_direction_id: int | None = None,
    owner_id: int | None = None,
    teacher_id: int | None = None,
    has_invoice: bool | None = None,
    created_at_start: str | None = None,
    created_at_end: str | None = None,
    paid_at_start: str | None = None,
    paid_at_end: str | None = None,
    sort_field: str | None = None,
    sort_order: str | None = None,
) -> list[dict[str, object]]:
    """Export C-end deal orders using the same filters and data scope as the list page."""
    items, total, _ = list_c_orders(
        db,
        current_user=current_user,
        keyword=keyword,
        status=status,
        payment_status=payment_status,
        invoice_status=invoice_status,
        payment_business_subject_id=payment_business_subject_id,
        company_id=company_id,
        site_id=site_id,
        channel_id=channel_id,
        product_id=product_id,
        certificate_id=certificate_id,
        work_type_id=work_type_id,
        work_level_id=work_level_id,
        work_direction_id=work_direction_id,
        owner_id=owner_id,
        teacher_id=teacher_id,
        has_invoice=has_invoice,
        created_at_start=created_at_start,
        created_at_end=created_at_end,
        paid_at_start=paid_at_start,
        paid_at_end=paid_at_end,
        sort_field=sort_field,
        sort_order=sort_order,
        page=1,
        page_size=CRM_C_EXPORT_LIMIT,
    )
    labels = _option_label_map(db)
    set_audit_target("crm_c_order", "export", "成交订单列表导出")
    set_audit_content(f"导出成交订单列表，共{min(total, CRM_C_EXPORT_LIMIT)}条")
    return [_build_c_order_export_row(item, labels) for item in items]


def list_c_contracts(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    status: str | None = None,
    sign_status: str | None = None,
    sign_status_group: str | None = None,
    product_id: int | None = None,
    owner_id: int | None = None,
    created_from: str | None = None,
    created_to: str | None = None,
    sort_field: str | None = None,
    sort_order: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int, dict]:
    """List C-end electronic contracts."""
    query = db.query(CContract).filter(CContract.is_deleted.is_(False))
    summary_query = db.query(CContract).filter(CContract.is_deleted.is_(False))
    query = _apply_c_contract_scope(query, current_user, db)
    summary_query = _apply_c_contract_scope(summary_query, current_user, db)
    if keyword:
        order_ids = [row[0] for row in db.query(COrder.id).filter(or_(COrder.order_no.ilike(f"%{keyword}%"), COrder.customer_name.ilike(f"%{keyword}%"), COrder.phone.ilike(f"%{keyword}%"))).all()]
        query = query.filter(or_(CContract.contract_no.ilike(f"%{keyword}%"), CContract.contract_name.ilike(f"%{keyword}%"), CContract.order_id.in_(order_ids or [-1])))
        summary_query = summary_query.filter(or_(CContract.contract_no.ilike(f"%{keyword}%"), CContract.contract_name.ilike(f"%{keyword}%"), CContract.order_id.in_(order_ids or [-1])))
    if status:
        query = query.filter(CContract.status == status)
        summary_query = summary_query.filter(CContract.status == status)
    if sign_status_group == "pending":
        query = query.filter(CContract.sign_status.in_(["UNSIGNED", "PENDING_SIGN"]))
        summary_query = summary_query.filter(CContract.sign_status.in_(["UNSIGNED", "PENDING_SIGN"]))
    elif sign_status_group == "signed":
        query = query.filter(CContract.sign_status == "SIGNED")
        summary_query = summary_query.filter(CContract.sign_status == "SIGNED")
    if sign_status:
        query = query.filter(CContract.sign_status == sign_status)
        summary_query = summary_query.filter(CContract.sign_status == sign_status)
    if product_id:
        query = query.filter(CContract.product_id == product_id)
        summary_query = summary_query.filter(CContract.product_id == product_id)
    if owner_id:
        query = query.filter(CContract.owner_id == owner_id)
        summary_query = summary_query.filter(CContract.owner_id == owner_id)
    created_start = _parse_datetime_text(created_from)
    if created_start:
        query = query.filter(CContract.created_at >= created_start)
        summary_query = summary_query.filter(CContract.created_at >= created_start)
    created_end = _parse_datetime_text(created_to)
    if created_end:
        if len(created_to or "") <= 10:
            created_end = created_end + timedelta(days=1) - timedelta(microseconds=1)
        query = query.filter(CContract.created_at <= created_end)
        summary_query = summary_query.filter(CContract.created_at <= created_end)
    total = query.count()
    if sort_field == "createdAt" and sort_order == "ascend":
        query = query.order_by(CContract.created_at.asc(), CContract.id.asc())
    else:
        query = query.order_by(CContract.created_at.desc(), CContract.id.desc())
    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    order_map = {item.id: item for item in _c_order_query(db).filter(COrder.id.in_([row.order_id for row in rows] or [-1])).all()}
    customer_map = {item.id: item for item in db.query(Customer).filter(Customer.id.in_([row.customer_id for row in rows] or [-1])).all()}
    owner_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    approval_map = _get_c_contract_latest_approval_summary(db, [row.id for row in rows])
    stats = {
        "total": summary_query.count(),
        "pendingReview": summary_query.filter(CContract.status == "PENDING_REVIEW").count(),
        "approved": summary_query.filter(CContract.status == "APPROVED").count(),
        "signed": summary_query.filter(CContract.sign_status == "SIGNED").count(),
    }
    return [
        serialize_c_contract(row, order_map.get(row.order_id), customer_map.get(row.customer_id), owner_map.get(row.owner_id, {}).get("name"), approval_map.get(row.id))
        for row in rows
    ], total, stats


def get_c_contract_detail(db: Session, contract_id: int, current_user: UnifiedUser) -> dict:
    """Return one C-end electronic contract detail."""
    contract = _get_c_contract_or_404(db, contract_id)
    _assert_c_contract_access(db, current_user, contract)
    order = _c_order_query(db).filter(COrder.id == contract.order_id).first()
    customer = db.query(Customer).filter(Customer.id == contract.customer_id).first()
    owner_map = _get_user_profile_map(db, {contract.owner_id} - {None})
    approval = _get_c_contract_latest_approval_summary(db, [contract.id]).get(contract.id)
    return serialize_c_contract(contract, order, customer, owner_map.get(contract.owner_id, {}).get("name"), approval)


def record_c_contract_download(db: Session, contract_id: int, current_user: UnifiedUser) -> dict:
    """Record one C-end electronic contract PDF download operation."""
    contract = _get_c_contract_or_404(db, contract_id)
    _assert_c_contract_access(db, current_user, contract)
    _audit_target(
        "c_contract",
        contract.id,
        contract.contract_no,
        f"下载C端电子合同【{contract.contract_no}】PDF",
    )
    return {"id": contract.id, "contractNo": contract.contract_no}


def initiate_c_contract_signing(db: Session, contract_id: int, current_user: UnifiedUser) -> dict:
    """Create or refresh one public signing link for a C-end contract."""
    contract = _get_c_contract_or_404(db, contract_id)
    _assert_c_contract_access(db, current_user, contract)
    if contract.status not in {"APPROVED", "ACTIVE"}:
        raise AppError("CRM-C-CONTRACT-SIGN-001", "合同未通过审批，不能发起签署", 409)
    if contract.sign_status == "SIGNED":
        raise AppError("CRM-C-CONTRACT-SIGN-002", "合同已签署，不能重复发起", 409)
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(UTC) + timedelta(days=7)
    contract.sign_token_hash = _hash_sign_token(token)
    contract.sign_url_expires_at = expires_at
    contract.sign_initiated_at = datetime.now(UTC)
    contract.content_hash = contract.content_hash or _content_hash(contract.content)
    contract.updated_by = current_user.id
    db.add(contract)
    db.commit()
    db.refresh(contract)
    settings = get_settings()
    base_url = (settings.contract_sign_base_url or "https://fns.hlxfjy.cn/public/contracts/sign").strip()
    if base_url == "https://fns.hlxfjy.cn":
        base_url = "https://fns.hlxfjy.cn/public/contracts/sign"
    sign_url = f"{base_url}?{urlencode({'token': token})}"
    return {
        "contract": get_c_contract_detail(db, contract.id, current_user),
        "signUrl": sign_url,
        "expiresAt": _serialize_dt(expires_at),
    }


def _get_public_contract_by_token(db: Session, token: str) -> CContract:
    """Return one C-end contract by public signing token."""
    token_hash = _hash_sign_token(token)
    contract = (
        db.query(CContract)
        .filter(
            CContract.sign_token_hash == token_hash,
            CContract.is_deleted.is_(False),
        )
        .first()
    )
    if contract is None:
        raise AppError("CRM-C-CONTRACT-PUBLIC-001", "签署链接无效或已失效", 404)
    if contract.sign_url_expires_at and contract.sign_url_expires_at < datetime.now(UTC):
        raise AppError("CRM-C-CONTRACT-PUBLIC-002", "签署链接已过期，请联系工作人员重新发起", 410)
    if contract.status == "VOID":
        raise AppError("CRM-C-CONTRACT-PUBLIC-003", "合同已作废，不能签署", 409)
    return contract


def record_c_contract_access(
    db: Session,
    *,
    contract: CContract,
    access_type: str,
    ip: str | None = None,
    user_agent: str | None = None,
    extra: dict | None = None,
) -> None:
    """Record one public C-end contract access event."""
    db.add(
        CContractAccessLog(
            contract_id=contract.id,
            access_type=access_type,
            access_at=datetime.now(UTC),
            ip=ip,
            user_agent=user_agent,
            extra=extra,
        )
    )
    db.commit()


def create_public_c_contract_signature_upload_credential(db: Session, token: str, filename: str) -> dict:
    """Create one Qiniu upload credential for a public contract signature image."""
    contract = _get_public_contract_by_token(db, token)
    if contract.sign_status == "SIGNED":
        raise AppError("CRM-C-CONTRACT-PUBLIC-UPLOAD-001", "合同已完成签署，不能继续上传签名", 409)
    if contract.status not in {"APPROVED", "ACTIVE"}:
        raise AppError("CRM-C-CONTRACT-PUBLIC-UPLOAD-002", "合同当前状态不能上传签名", 409)
    return create_upload_credential(
        filename=filename,
        biz_type=f"contract/signature/{contract.id}",
        visibility="PRIVATE",
    )


def get_public_c_contract_signing(
    db: Session,
    token: str,
    *,
    ip: str | None = None,
    user_agent: str | None = None,
) -> dict:
    """Return one public C-end contract for signing."""
    contract = _get_public_contract_by_token(db, token)
    order = _c_order_query(db).filter(COrder.id == contract.order_id).first()
    customer = db.query(Customer).filter(Customer.id == contract.customer_id).first()
    record_c_contract_access(db, contract=contract, access_type="VIEW", ip=ip, user_agent=user_agent)
    return _build_public_contract_payload(contract, order, customer)


def submit_public_c_contract_signature(
    db: Session,
    payload: CContractPublicSignRequest,
    *,
    ip: str | None = None,
    user_agent: str | None = None,
) -> dict:
    """Submit one public C-end contract signature."""
    contract = _get_public_contract_by_token(db, payload.token)
    if contract.status not in {"APPROVED", "ACTIVE"}:
        raise AppError("CRM-C-CONTRACT-PUBLIC-004", "合同当前状态不能签署", 409)
    if contract.sign_status == "SIGNED":
        raise AppError("CRM-C-CONTRACT-PUBLIC-005", "合同已完成签署", 409)
    if not payload.read_confirmed:
        raise AppError("CRM-C-CONTRACT-PUBLIC-006", "请先确认已阅读并同意合同内容", 400)
    signature_type = (payload.signature_type or "HANDWRITING").upper()
    if signature_type != "HANDWRITING":
        raise AppError("CRM-C-CONTRACT-PUBLIC-008", "请使用手写签名完成签署", 400)
    if not payload.signature_image_url:
        raise AppError("CRM-C-CONTRACT-PUBLIC-007", "请先完成手写签名", 400)

    now = datetime.now(UTC)
    next_content = _apply_signature_to_contract_content(
        contract.content,
        payload.signature_image_url,
    )
    content_hash = _content_hash(next_content)
    signature = CContractSignature(
        contract_id=contract.id,
        signer_type="STUDENT",
        signer_name=payload.signer_name.strip(),
        signer_phone=db.query(Customer.phone).filter(Customer.id == contract.customer_id).scalar(),
        signature_type=signature_type,
        signature_text=_normalize_text(payload.signature_text) or payload.signer_name.strip(),
        signature_image_url=_normalize_text(payload.signature_image_url),
        content_hash=content_hash,
        read_confirmed=payload.read_confirmed,
        signed_at=now,
        sign_ip=ip,
        user_agent=user_agent,
    )
    contract.content = next_content
    contract.content_hash = content_hash
    contract.sign_status = "SIGNED"
    contract.status = "ACTIVE"
    contract.signed_at = now.isoformat()
    contract.updated_by = contract.updated_by
    db.add(signature)
    db.add(contract)
    db.add(
        CContractAccessLog(
            contract_id=contract.id,
            access_type="SUBMIT_SIGN",
            access_at=now,
            ip=ip,
            user_agent=user_agent,
            extra={"signatureType": signature_type},
        )
    )
    db.commit()
    db.refresh(contract)
    order = _c_order_query(db).filter(COrder.id == contract.order_id).first()
    customer = db.query(Customer).filter(Customer.id == contract.customer_id).first()
    return _build_public_contract_payload(contract, order, customer)


def create_public_c_contract_payment_qrcode(
    db: Session,
    token: str,
    *,
    ip: str | None = None,
    user_agent: str | None = None,
) -> dict:
    """Create one public payment QR code for a signed C-end contract."""
    from app.schemas.chinaums_pay import ChinaumsBillQrCodeCreateRequest
    from app.services.chinaums_pay import create_chinaums_payment_qrcode

    contract = _get_public_contract_by_token(db, token)
    if contract.sign_status != "SIGNED":
        raise AppError("CRM-C-CONTRACT-PUBLIC-PAY-001", "合同签署完成后才能支付", 409)
    order = _c_order_query(db).filter(COrder.id == contract.order_id).first()
    if order is None:
        raise AppError("CRM-C-CONTRACT-PUBLIC-PAY-002", "合同关联订单不存在", 404)
    if order.payment_status == "FREE_SERVICE":
        raise AppError("CRM-C-CONTRACT-PUBLIC-PAY-003", "免费服务订单无需支付", 409)
    if order.payment_status == "PAID":
        raise AppError("CRM-C-CONTRACT-PUBLIC-PAY-004", "订单已支付，无需重复支付", 409)
    if order.payment_status == "REFUNDED" or order.refund_status in {"REFUNDED", "REFUND_SUCCESS"}:
        raise AppError("CRM-C-CONTRACT-PUBLIC-PAY-006", "订单已退款，不能继续支付", 409)
    if _money(order.unpaid_amount) <= 0:
        raise AppError("CRM-C-CONTRACT-PUBLIC-PAY-007", "订单暂无待支付金额", 409)
    operator_id = order.owner_id or order.created_by or contract.owner_id or contract.created_by
    operator = db.query(UnifiedUser).filter(UnifiedUser.id == operator_id, UnifiedUser.is_deleted.is_(False)).first() if operator_id else None
    if operator is None:
        operator = db.query(UnifiedUser).filter(UnifiedUser.is_deleted.is_(False)).order_by(UnifiedUser.id.asc()).first()
    if operator is None:
        raise AppError("CRM-C-CONTRACT-PUBLIC-PAY-005", "系统暂未配置支付操作用户，请联系工作人员", 500)
    payload = ChinaumsBillQrCodeCreateRequest.model_validate(
        {"orderId": order.id, "expireMinutes": 30, "remark": "学员签署合同后自助支付"}
    )
    payment = create_chinaums_payment_qrcode(db, payload, operator)
    record_c_contract_access(
        db,
        contract=contract,
        access_type="PAYMENT_QRCODE",
        ip=ip,
        user_agent=user_agent,
        extra={"orderId": order.id, "paymentOrderId": payment.get("paymentOrderId")},
    )
    return {
        **payment,
        "paymentUrl": payment.get("billQRCode"),
        "orderId": order.id,
        "orderNo": order.order_no,
    }


def list_c_payment_records(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    status: str | None = None,
    paid_from: str | None = None,
    paid_to: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int, dict]:
    """List C-end payment records."""
    query = db.query(CPaymentRecord).filter(CPaymentRecord.is_deleted.is_(False))
    summary_query = db.query(CPaymentRecord).filter(CPaymentRecord.is_deleted.is_(False))
    query = _apply_c_payment_scope(query, current_user, db)
    summary_query = _apply_c_payment_scope(summary_query, current_user, db)
    if keyword:
        order_ids = [row[0] for row in db.query(COrder.id).filter(or_(COrder.order_no.ilike(f"%{keyword}%"), COrder.customer_name.ilike(f"%{keyword}%"), COrder.phone.ilike(f"%{keyword}%"))).all()]
        query = query.filter(or_(CPaymentRecord.payment_no.ilike(f"%{keyword}%"), CPaymentRecord.order_id.in_(order_ids or [-1])))
        summary_query = summary_query.filter(or_(CPaymentRecord.payment_no.ilike(f"%{keyword}%"), CPaymentRecord.order_id.in_(order_ids or [-1])))
    if status:
        query = query.filter(CPaymentRecord.status == status)
        summary_query = summary_query.filter(CPaymentRecord.status == status)
    paid_at_column = _c_payment_paid_at_filter_column(db)
    use_datetime_boundary = _is_postgresql_session(db)
    paid_start = _parse_datetime_text(paid_from) if use_datetime_boundary else _format_c_payment_paid_at_boundary(paid_from)
    if paid_start:
        query = query.filter(paid_at_column >= paid_start)
        summary_query = summary_query.filter(paid_at_column >= paid_start)
    paid_end = _parse_datetime_text(paid_to) if use_datetime_boundary else _format_c_payment_paid_at_boundary(paid_to)
    if paid_end:
        if len(paid_to or "") <= 10:
            parsed_end = _parse_datetime_text(paid_to)
            if parsed_end:
                if use_datetime_boundary:
                    paid_end = parsed_end + timedelta(days=1) - timedelta(microseconds=1)
                else:
                    if parsed_end.tzinfo is not None:
                        parsed_end = parsed_end.astimezone(UTC).replace(tzinfo=None)
                    paid_end = (parsed_end + timedelta(days=1) - timedelta(microseconds=1)).isoformat(timespec="microseconds")
            elif not use_datetime_boundary and isinstance(paid_end, str):
                paid_end = f"{paid_end}T23:59:59.999999"
        elif not use_datetime_boundary and isinstance(paid_end, str):
            parsed_end = _parse_datetime_text(paid_to)
            if parsed_end and parsed_end.tzinfo is not None:
                parsed_end = parsed_end.astimezone(UTC).replace(tzinfo=None)
                paid_end = parsed_end.isoformat(timespec="microseconds")
        query = query.filter(paid_at_column <= paid_end)
        summary_query = summary_query.filter(paid_at_column <= paid_end)
    total = query.count()
    rows = query.order_by(CPaymentRecord.created_at.desc(), CPaymentRecord.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    order_map = {item.id: item for item in _c_order_query(db).filter(COrder.id.in_([row.order_id for row in rows] or [-1])).all()}
    customer_map = {item.id: item for item in db.query(Customer).filter(Customer.id.in_([row.customer_id for row in rows] or [-1])).all()}
    payment_order_map = {
        item.pay_seq_id: item
        for item in db.query(CPaymentOrder)
        .filter(
            CPaymentOrder.order_id.in_([row.order_id for row in rows] or [-1]),
            CPaymentOrder.pay_seq_id.in_([row.transaction_no for row in rows if row.transaction_no] or [""]),
        )
        .all()
        if item.pay_seq_id
    }
    sync_record_map: dict[int, HanlianAcademyStudentSyncRecord] = {}
    for item in (
        db.query(HanlianAcademyStudentSyncRecord)
        .filter(
            HanlianAcademyStudentSyncRecord.order_id.in_([row.order_id for row in rows] or [-1]),
            HanlianAcademyStudentSyncRecord.sync_scene.in_(["PAID_ORDER", "PAID_ORDER_RETRY"]),
        )
        .order_by(HanlianAcademyStudentSyncRecord.last_synced_at.desc().nullslast(), HanlianAcademyStudentSyncRecord.id.desc())
        .all()
    ):
        sync_record_map.setdefault(item.order_id, item)
    owner_map = _get_user_profile_map(db, {row.owner_id for row in rows if row.owner_id})
    stats = {
        "total": summary_query.count(),
        "totalAmount": _money(summary_query.with_entities(func.coalesce(func.sum(CPaymentRecord.amount), 0)).scalar()),
    }
    return [
        serialize_c_payment_record(
            row,
            order_map.get(row.order_id),
            customer_map.get(row.customer_id),
            owner_map.get(row.owner_id, {}).get("name"),
            payment_order_map.get(row.transaction_no).id if row.transaction_no and payment_order_map.get(row.transaction_no) else None,
            sync_record_map.get(row.order_id),
        )
        for row in rows
    ], total, stats


def refresh_paid_order_hanlian_sync(db: Session, payment_record_id: int, current_user: UnifiedUser) -> dict:
    """Retry Hanlian Academy sync for one paid C-end payment record."""
    payment_record = db.query(CPaymentRecord).filter(CPaymentRecord.id == payment_record_id, CPaymentRecord.is_deleted.is_(False)).first()
    if payment_record is None:
        raise AppError("HANLIAN-SYNC-RETRY-404", "收款记录不存在", 404)
    return refresh_c_order_hanlian_sync(db, payment_record.order_id, current_user, payment_record=payment_record)


def refresh_c_order_hanlian_sync(
    db: Session,
    order_id: int,
    current_user: UnifiedUser,
    payment_record: CPaymentRecord | None = None,
    operation_scope: dict[str, Any] | None = None,
) -> dict:
    """Retry Hanlian Academy sync for one C-end deal order."""
    order = _get_c_order_or_404(db, order_id)
    if operation_scope is None:
        _assert_c_order_access(db, current_user, order)
    else:
        assert_c_order_operation_scope(
            db,
            current_user,
            order,
            "crm:c-deal:hanlian-sync",
            CRM_C_SCOPE_MODULES["deal"],
            operation_scope,
        )
    if payment_record is None:
        payment_record = (
            db.query(CPaymentRecord)
            .filter(CPaymentRecord.order_id == order.id, CPaymentRecord.is_deleted.is_(False))
            .order_by(CPaymentRecord.paid_at.desc().nullslast(), CPaymentRecord.id.desc())
            .first()
        )
    student = db.query(Student).filter(Student.id == order.student_id, Student.is_deleted.is_(False)).first() if order.student_id else None
    existing_record = (
        db.query(HanlianAcademyStudentSyncRecord)
        .filter(
            HanlianAcademyStudentSyncRecord.order_id == order.id,
            HanlianAcademyStudentSyncRecord.sync_scene == "PAID_ORDER",
        )
        .first()
    )
    from app.services.hanlian_academy_sync import refresh_paid_order_sync_record

    record = refresh_paid_order_sync_record(db, order, student, current_user)
    if record is None:
        raise AppError("HANLIAN-SYNC-RETRY-001", "瀚联学苑同步未启用或未配置地址", 400)
    set_audit_target("c_orders", order.id, order.order_no)
    content_prefix = f"推送学员产品信息：订单编号 {order.order_no}"
    if payment_record is not None:
        content_prefix += f"，收款编号 {payment_record.payment_no}"
    set_audit_content(content_prefix)
    set_audit_diff(
        {
            "推送前是否已有同步记录": "是" if existing_record else "否",
            "推送前同步状态": existing_record.status if existing_record else None,
            "推送后同步状态": record.status,
            "学员信息同步成功": record.student_sync_success,
            "产品信息同步成功": record.product_sync_success,
        }
    )
    if payment_record is not None:
        db.refresh(payment_record)
    return {
        "success": record.status == "SUCCESS",
        "message": "推送成功" if record.status == "SUCCESS" else "推送失败",
        "syncRecordId": record.id,
        "syncRecordStatus": record.status,
        "syncRecordExisted": existing_record is not None,
        "previousSyncStatus": existing_record.status if existing_record else None,
    }


def list_c_order_hanlian_sync_logs(
    db: Session,
    order_id: int,
    current_user: UnifiedUser,
    page: int = 1,
    page_size: int = 10,
    operation_scope: dict[str, Any] | None = None,
) -> dict:
    """Return paginated Hanlian Academy sync logs for one C-end deal order."""
    order = _get_c_order_or_404(db, order_id)
    if operation_scope is None:
        _assert_c_order_access(db, current_user, order)
    else:
        assert_c_order_operation_scope(
            db,
            current_user,
            order,
            "crm:c-deal:hanlian-sync-log",
            CRM_C_SCOPE_MODULES["deal"],
            operation_scope,
        )
    query = (
        db.query(HanlianAcademyStudentSyncRecord)
        .filter(
            HanlianAcademyStudentSyncRecord.order_id == order.id,
            HanlianAcademyStudentSyncRecord.sync_scene.in_(["PAID_ORDER", "PAID_ORDER_RETRY"]),
        )
    )
    total = query.count()
    records = (
        query.order_by(HanlianAcademyStudentSyncRecord.last_synced_at.desc().nullslast(), HanlianAcademyStudentSyncRecord.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return {
        "order": serialize_c_order(order, db=db),
        "items": [serialize_hanlian_academy_sync_record(record) for record in records if record is not None],
        "syncRecords": [serialize_hanlian_academy_sync_record(record) for record in records if record is not None],
        "page": page,
        "pageSize": page_size,
        "total": total,
    }


def get_c_order_hanlian_sync_log_detail(
    db: Session,
    order_id: int,
    sync_record_id: int,
    current_user: UnifiedUser,
    operation_scope: dict[str, Any] | None = None,
) -> dict:
    """Return one Hanlian Academy sync log detail for a C-end deal order."""
    order = _get_c_order_or_404(db, order_id)
    if operation_scope is None:
        _assert_c_order_access(db, current_user, order)
    else:
        assert_c_order_operation_scope(
            db,
            current_user,
            order,
            "crm:c-deal:hanlian-sync-log",
            CRM_C_SCOPE_MODULES["deal"],
            operation_scope,
        )
    record = (
        db.query(HanlianAcademyStudentSyncRecord)
        .filter(
            HanlianAcademyStudentSyncRecord.id == sync_record_id,
            HanlianAcademyStudentSyncRecord.order_id == order.id,
            HanlianAcademyStudentSyncRecord.sync_scene.in_(["PAID_ORDER", "PAID_ORDER_RETRY"]),
        )
        .first()
    )
    if record is None:
        raise AppError("HANLIAN-SYNC-LOG-404", "同步日志不存在", 404)
    payment_record = (
        db.query(CPaymentRecord)
        .filter(CPaymentRecord.order_id == order.id, CPaymentRecord.is_deleted.is_(False))
        .order_by(CPaymentRecord.paid_at.desc().nullslast(), CPaymentRecord.id.desc())
        .first()
    )
    return {
        "order": serialize_c_order(order, db=db),
        "paymentRecord": (
            serialize_c_payment_record(
                payment_record,
                order,
                db.query(Customer).filter(Customer.id == order.customer_id).first(),
                None,
                None,
                record,
            )
            if payment_record is not None
            else None
        ),
        "syncRecord": serialize_hanlian_academy_sync_record(record),
    }


def get_paid_order_hanlian_sync_log(db: Session, payment_record_id: int, current_user: UnifiedUser) -> dict:
    """Return the latest Hanlian Academy sync log for one paid C-end payment record."""
    payment_record = db.query(CPaymentRecord).filter(CPaymentRecord.id == payment_record_id, CPaymentRecord.is_deleted.is_(False)).first()
    if payment_record is None:
        raise AppError("HANLIAN-SYNC-LOG-404", "收款记录不存在", 404)
    return get_c_order_hanlian_sync_log_detail(db, payment_record.order_id, payment_record.id, current_user)


def create_c_payment_record(db: Session, payload: CPaymentRecordCreateRequest, current_user: UnifiedUser) -> dict:
    """Create one C-end payment record and update order paid amount."""
    order = _get_c_order_or_404(db, payload.order_id)
    _assert_c_order_access(db, current_user, order)
    previous_payment_status = order.payment_status
    before_snapshot = order_status_snapshot(order)
    contract = db.query(CContract).filter(CContract.order_id == order.id, CContract.is_deleted.is_(False)).first()
    paid_at = payload.paid_at or _now_iso()
    item = CPaymentRecord(
        payment_no=_generate_biz_no(db, CPaymentRecord, "payment_no", "CP"),
        order_id=order.id,
        target_type="C_ORDER",
        target_id=order.id,
        target_no=order.order_no,
        customer_id=order.customer_id,
        contract_id=contract.id if contract else None,
        owner_id=order.owner_id,
        amount=payload.amount,
        pay_method=_normalize_text(payload.pay_method),
        transaction_no=_normalize_text(payload.transaction_no),
        paid_at=paid_at,
        status="PAID",
        created_by=current_user.id,
        updated_by=current_user.id,
        remark=_normalize_text(payload.remark),
    )
    order.paid_amount = _money(order.paid_amount) + payload.amount
    order.paid_at = paid_at
    if _money(order.paid_amount) >= _money(order.amount):
        order.payment_status = "PAID"
        order.status = "PAID"
    elif _money(order.paid_amount) > 0:
        order.payment_status = "PARTIAL"
        order.status = "PARTIAL_PAID"
    sync_c_order_low_price_effect_status(db, order)
    order.updated_by = current_user.id
    db.add(item)
    db.add(order)
    if order.payment_status == "PAID":
        ensure_c_order_effective_side_effects(db, order, current_user, source="PAYMENT_RECORD")
        sync_order_sku_item_payments(db, order)
        if previous_payment_status != "PAID":
            db.flush()
            record_c_order_event(
                db,
                order,
                event_type="PAYMENT_SUCCESS",
                title="支付成功",
                content=f"后台确认收款，金额：¥{payload.amount:.2f}",
                before=before_snapshot,
                operator=current_user,
                source="PAYMENT_RECORD",
                source_table="c_payment_records",
                source_id=item.id,
                source_no=item.payment_no,
            )
    db.commit()
    db.refresh(item)
    if previous_payment_status != "PAID" and order.payment_status == "PAID" and (order.deal_pay_method == "BANK_TRANSFER" or item.pay_method == "BANK_TRANSFER"):
        from app.services.feishu_deal_success import TRIGGER_BANK_TRANSFER_PAID, notify_c_order_deal_success

        try:
            notify_c_order_deal_success(db, order, trigger_scene=TRIGGER_BANK_TRANSFER_PAID, operator=current_user)
            db.commit()
        except Exception:
            db.rollback()
    return serialize_c_payment_record(item, order, db.query(Customer).filter(Customer.id == order.customer_id).first(), current_user.real_name)


def simulate_c_order_payment(db: Session, order_id: int, current_user: UnifiedUser) -> dict:
    """Temporarily mark one C-end order as paid and create the related student."""
    order = _get_c_order_or_404(db, order_id)
    if order.product_id is None and order.source_type != "SKU_SINGLE_PURCHASE":
        raise AppError("CRM-C-DEAL-PAY-LEGACY-001", "非产品订单不能按成交订单支付", 400)
    _assert_c_order_access(db, current_user, order)
    if order.payment_status == "PAID":
        raise AppError("CRM-C-DEAL-PAY-001", "订单已支付，无需重复支付", 409)
    if not _normalize_text(order.deal_pay_method):
        order.deal_pay_method = "ONLINE"
        order.updated_by = current_user.id
    payment_order = (
        db.query(CPaymentOrder)
        .filter(CPaymentOrder.order_id == order.id, CPaymentOrder.status.in_(["INIT", "QR_CREATED", "WAIT_PAY"]))
        .order_by(CPaymentOrder.id.desc())
        .first()
    )
    transaction_no = payment_order.bill_no if payment_order is not None else f"SIM-{order.order_no}"
    amount_cent = payment_order.amount_cent if payment_order is not None else int((_money(order.amount) - _money(order.paid_amount)) * 100)
    from app.services.chinaums_pay import finalize_paid_order

    result = finalize_paid_order(
        db,
        order=order,
        amount_cent=amount_cent,
        pay_method="SIMULATED",
        transaction_no=transaction_no,
        paid_at=datetime.now(UTC),
        current_user=current_user,
        payment_order=payment_order,
        source="SIMULATED",
        remark="临时模拟支付，后续接入真实支付后替换",
    )
    if payment_order is not None and payment_order.business_subject_id is not None:
        order.payment_business_subject_id = payment_order.business_subject_id
        order.payment_business_subject_name = payment_order.business_subject_name
        order.payment_business_subject_snapshot = payment_order.business_subject_snapshot
        order.updated_by = current_user.id
        db.add(order)
        db.commit()
        db.refresh(order)
    customer = db.query(Customer).filter(Customer.id == order.customer_id).first()
    contract = db.query(CContract).filter(CContract.order_id == order.id, CContract.is_deleted.is_(False)).first()
    channel_map = _c_order_channel_map(db, [order])
    owner_map = _get_user_profile_map(db, {order.owner_id} if order.owner_id else set())
    return {
        "order": serialize_c_order(
            order,
            contract,
            owner_map.get(order.owner_id, {}).get("name"),
            fee_items=order_fee_item_map(db, [order.id]).get(order.id),
            channel=channel_map.get(order.channel_id),
            db=db,
        ),
        "studentId": result["studentId"],
        "paymentId": result["paymentId"],
        "customer": serialize_c_customer(customer) if customer else None,
    }


def get_c_order_detail(db: Session, current_user: UnifiedUser, order_id: int) -> dict:
    """Return one C-end order detail with fee snapshots."""
    order = _get_c_order_or_404(db, order_id)
    _assert_c_order_access(db, current_user, order)
    contract = db.query(CContract).filter(CContract.order_id == order.id, CContract.is_deleted.is_(False)).first()
    channel_map = _c_order_channel_map(db, [order])
    product_map = _c_order_product_detail_map(db, [order])
    fee_item_map = order_fee_item_map(db, [order.id])
    advance_payment_orders = _advance_payment_orders_for_order(db, order.id)
    related_sku_purchase_items = serialize_related_sku_purchase_items(db, order.id)
    student_replacement = _c_order_student_replacement_detail(db, current_user, order)
    product_change_relation = _c_order_product_change_relation_detail(db, current_user, order)
    question_entitlement_snapshots = [
        serialize_question_entitlement_snapshot(item)
        for item in db.query(COrderQuestionEntitlementSnapshot)
        .filter(
            COrderQuestionEntitlementSnapshot.order_id == order.id,
            COrderQuestionEntitlementSnapshot.is_deleted.is_(False),
        )
        .order_by(COrderQuestionEntitlementSnapshot.id.asc())
        .all()
    ]
    owner_map = _get_user_profile_map(db, {order.owner_id} if order.owner_id else set())
    return {
        "order": serialize_c_order(
            order,
            contract=contract,
            owner_name=owner_map.get(order.owner_id, {}).get("name"),
            product_detail=product_map.get(order.product_id),
            fee_items=fee_item_map.get(order.id),
            channel=channel_map.get(order.channel_id),
            db=db,
        ),
        "feeItems": fee_item_map.get(order.id, []),
        "productDetail": product_map.get(order.product_id),
        "relatedSkuPurchaseItems": related_sku_purchase_items,
        "advancePayments": [_serialize_advance_payment_document(item) for item in advance_payment_orders],
        "advancePaymentOrders": [_serialize_advance_payment_document(item) for item in advance_payment_orders],
        "studentReplacement": student_replacement,
        "productChangeRelation": product_change_relation,
        "questionEntitlementSnapshots": question_entitlement_snapshots,
    }


def _can_access_c_order(db: Session, current_user: UnifiedUser, order: COrder) -> bool:
    """Return whether current user can access one C-order."""
    try:
        _assert_c_order_access(db, current_user, order)
    except AppError:
        return False
    return True


def _limited_product_change_order_summary(db: Session, order: COrder | None) -> dict[str, Any] | None:
    """Serialize a limited order summary for product-change relation cards."""
    if order is None:
        return None
    owner_map = _get_user_profile_map(db, {order.owner_id} if order.owner_id else set())
    return {
        "id": order.id,
        "orderNo": order.order_no,
        "customerName": order.customer_name,
        "phone": order.phone,
        "productName": order.product_name,
        "amount": _money(order.amount),
        "paidAmount": _money(order.paid_amount),
        "status": order.status,
        "paymentStatus": order.payment_status,
        "orderEffectStatus": order.order_effect_status,
        "orderEffectReason": order.order_effect_reason,
        "ownerId": order.owner_id,
        "ownerName": owner_map.get(order.owner_id, {}).get("name"),
    }


def _c_order_product_change_relation_detail(db: Session, current_user: UnifiedUser, order: COrder) -> dict[str, Any] | None:
    """Return product-change source/target order relation for order detail."""
    item = None
    relation_type = None
    if order.order_effect_status == "INVALID" and order.order_effect_reason == "PRODUCT_CHANGED":
        item = (
            db.query(COrderProductChangeApplication)
            .filter(
                COrderProductChangeApplication.order_id == order.id,
                COrderProductChangeApplication.is_deleted.is_(False),
            )
            .order_by(COrderProductChangeApplication.applied_at.desc().nullslast(), COrderProductChangeApplication.id.desc())
            .first()
        )
        relation_type = "SOURCE"
    if item is None and order.source_type == "PRODUCT_CHANGE" and order.source_id:
        item = (
            db.query(COrderProductChangeApplication)
            .filter(
                COrderProductChangeApplication.id == order.source_id,
                COrderProductChangeApplication.is_deleted.is_(False),
            )
            .first()
        )
        relation_type = "TARGET"
    if item is None:
        return None
    source_order = db.query(COrder).filter(COrder.id == item.order_id, COrder.is_deleted.is_(False)).first()
    target_order = db.query(COrder).filter(COrder.id == item.target_order_id, COrder.is_deleted.is_(False)).first() if item.target_order_id else None
    source_accessible = _can_access_c_order(db, current_user, source_order) if source_order else False
    target_accessible = _can_access_c_order(db, current_user, target_order) if target_order else False
    target_contract = db.query(CContract).filter(CContract.order_id == target_order.id, CContract.is_deleted.is_(False)).first() if target_order and target_accessible else None
    target_channel_map = _c_order_channel_map(db, [target_order]) if target_order and target_accessible else {}
    source_contract = db.query(CContract).filter(CContract.order_id == source_order.id, CContract.is_deleted.is_(False)).first() if source_order and source_accessible else None
    source_channel_map = _c_order_channel_map(db, [source_order]) if source_order and source_accessible else {}
    return {
        "relationType": relation_type,
        "applicationId": item.id,
        "applicationNo": item.application_no,
        "approvalInstanceId": item.approval_instance_id,
        "changeStatus": item.change_status,
        "sourceProductName": item.source_product_name,
        "targetProductName": item.target_product_name,
        "extraPaymentAmount": _money(item.extra_payment_amount),
        "refundAmount": _money(item.refund_amount),
        "internalReferrerId": item.internal_referrer_id,
        "internalReferrerName": item.internal_referrer_name_snapshot,
        "appliedAt": _serialize_timestamp(item.applied_at),
        "sourceOrderAccessible": source_accessible,
        "targetOrderAccessible": target_accessible,
        "sourceOrder": serialize_c_order(
            source_order,
            contract=source_contract,
            channel=source_channel_map.get(source_order.channel_id) if source_order else None,
            db=db,
        ) if source_order and source_accessible else _limited_product_change_order_summary(db, source_order),
        "targetOrder": serialize_c_order(
            target_order,
            contract=target_contract,
            channel=target_channel_map.get(target_order.channel_id) if target_order else None,
            db=db,
        ) if target_order and target_accessible else _limited_product_change_order_summary(db, target_order),
    }


def _c_order_student_replacement_detail(db: Session, current_user: UnifiedUser, order: COrder) -> dict[str, Any] | None:
    """Return replacement application and new order info for an invalidated source order."""
    if order.order_effect_status != "INVALID" or order.order_effect_reason != "STUDENT_REPLACED":
        return None
    item = (
        db.query(COrderStudentReplacementApplication)
        .filter(
            COrderStudentReplacementApplication.source_order_id == order.id,
            COrderStudentReplacementApplication.is_deleted.is_(False),
        )
        .order_by(COrderStudentReplacementApplication.applied_at.desc().nullslast(), COrderStudentReplacementApplication.id.desc())
        .first()
    )
    if item is None:
        return None
    target_order = None
    if item.target_order_id:
        target_order = db.query(COrder).filter(COrder.id == item.target_order_id, COrder.is_deleted.is_(False)).first()
        if target_order is not None:
            _assert_c_order_access(db, current_user, target_order)
    target_contract = db.query(CContract).filter(CContract.order_id == target_order.id, CContract.is_deleted.is_(False)).first() if target_order else None
    target_channel_map = _c_order_channel_map(db, [target_order]) if target_order else {}
    return {
        "applicationId": item.id,
        "applicationNo": item.application_no,
        "applicationStatus": item.application_status,
        "approvalInstanceId": item.approval_instance_id,
        "replacementReason": item.replacement_reason,
        "sourceStudentName": item.source_student_name_snapshot,
        "sourcePhone": item.source_phone_snapshot,
        "targetStudentName": item.target_student_name,
        "targetPhone": item.target_phone,
        "targetOrder": serialize_c_order(
            target_order,
            contract=target_contract,
            channel=target_channel_map.get(target_order.channel_id) if target_order else None,
            db=db,
        ) if target_order else None,
        "approvedAt": item.approved_at,
        "appliedAt": item.applied_at,
    }


def get_default_c_contract_template(db: Session, current_user: UnifiedUser) -> dict:
    """Return the default C-end electronic contract template."""
    return serialize_c_contract_template(_get_or_create_default_c_template(db, current_user))


def update_default_c_contract_template(db: Session, payload: CContractTemplateSaveRequest, current_user: UnifiedUser) -> dict:
    """Update the default C-end electronic contract template."""
    item = _get_or_create_default_c_template(db, current_user)
    return update_c_contract_template(db, item.id, payload, current_user)
