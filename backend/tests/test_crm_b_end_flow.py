import os

import pytest
from datetime import UTC, datetime
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models.approval  # noqa: F401
from app.core.exceptions import AppError
from app.core.config import get_settings
from app.db.base import Base
from app.models.approval import ApprovalDefinition, ApprovalDefinitionVersion, ApprovalInstance, ApprovalTask
from app.models.auth import UnifiedCompany, UnifiedRole, UnifiedUser, UnifiedUserRole
from app.models.booking import EducationSite
from app.models.business import (
    BiddingLibrary,
    CContract,
    CContractTemplate,
    COrder,
    Contract,
    Customer,
    FeishuDealSuccessNotification,
    FinanceFundLedger,
    FinanceFundLedgerAllocation,
    FinanceInvoiceApprovalRequest,
    FinanceInvoiceApplication,
    FinanceInvoiceApplicationItem,
    FinanceReceivable,
    OpportunityBidding,
    Student,
    SystemBusinessSubject,
    SystemOrderChannel,
    SystemOrderChannelProductPrice,
    SystemReceiptAccount,
)
from app.models.product import CourseProduct, CourseProductSku, CourseSku, CourseSkuCertificate
from app.models.certificate import Certificate, WorkDirection, WorkLevel, WorkType
from app.schemas.crm import (
    BiddingLibraryFromBiddingRequest,
    ContractCreateRequest,
    CConfirmDealRequest,
    EnterpriseCreateRequest,
    OpportunityBiddingCreateRequest,
    OpportunityCreateRequest,
    OpportunityStageChangeRequest,
    ProjectCreateRequest,
    ProjectStageChangeRequest,
    SystemReceiptAccountCreateRequest,
    SystemReceiptAccountUpdateRequest,
)
from app.services.crm import (
    change_opportunity_stage,
    change_project_stage,
    create_bidding_library_from_bidding,
    create_contract,
    create_enterprise,
    create_opportunity,
    create_opportunity_bidding,
    create_project,
    get_bidding_detail,
    get_contract_detail,
    get_enterprise_detail,
    sync_b_contract_channel,
)
from app.services.crm_c import confirm_c_deal, create_receipt_account, get_c_order_detail, list_c_orders, update_receipt_account
from app.services.crm_c import initiate_c_contract_signing
from app.services.approval_engine import approve_task
from app.services.finance import (
    batch_link_c_order_fund_ledger,
    bind_fund_ledger_to_channel,
    link_c_order_fund_ledger,
    list_channel_fund_ledgers,
    list_channel_matchable_fund_ledgers,
    list_contract_fund_allocations,
    list_finance_invoice_channel_ledger_candidates,
    list_finance_invoice_contract_ledger_candidates,
    list_matchable_fund_ledgers,
)
from app.services.fund_ledger_allocation_release import release_order_fund_ledger_allocations_after_refund
from app.services.students import list_student_orders


@pytest.fixture()
def db_session():
    """Create an isolated in-memory database for CRM flow tests."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _seed_user(db_session) -> UnifiedUser:
    """Seed one ALL-scope user for service-layer tests."""
    role = UnifiedRole(id=1, code="SUPER_ADMIN", name="超级管理员", data_scope="ALL")
    user = UnifiedUser(
        id=1,
        username="admin",
        password_hash="hashed",
        real_name="管理员",
        status="ACTIVE",
        token_version=0,
        is_deleted=False,
    )
    company = UnifiedCompany(
        id=1,
        code="COMP001",
        name="默认公司",
        status="ACTIVE",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    site = EducationSite(
        id=1,
        company_id=1,
        company_name_snapshot="默认公司",
        site_code="SITE001",
        site_name="默认站点",
        status="ACTIVE",
        is_default=True,
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db_session.add_all([company, role, user, UnifiedUserRole(user_id=1, role_id=1), site])
    db_session.commit()
    return user


def _confirm_deal_request(data: dict) -> CConfirmDealRequest:
    """Build a C-end deal request with the now-required deal remark."""
    return CConfirmDealRequest.model_validate({"remark": "测试成交备注编码QDPEL000297", **data})


def test_update_receipt_account_can_keep_existing_account_no(db_session) -> None:
    """Verify receipt-account edits can keep the stored account number unchanged."""
    user = _seed_user(db_session)
    subject = SystemBusinessSubject(
        id=1,
        subject_code="SUBJECT001",
        subject_name="测试主体",
        seller_tax_no="91500100000000000X",
        default_tax_rate=0.06,
        goods_code="3070202000000000000",
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(subject)
    db_session.commit()

    created = create_receipt_account(
        db_session,
        SystemReceiptAccountCreateRequest.model_validate(
            {
                "businessSubjectId": subject.id,
                "accountName": "测试扫码账户",
                "bankName": "测试银行",
                "accountNo": "6222020202020202",
                "accountType": "SCAN_PAY",
                "isDefault": True,
                "status": "ACTIVE",
            }
        ),
        user,
    )
    account = db_session.get(SystemReceiptAccount, created["id"])

    updated = update_receipt_account(
        db_session,
        created["id"],
        SystemReceiptAccountUpdateRequest.model_validate(
            {
                "businessSubjectId": subject.id,
                "accountName": "测试对公账户",
                "bankName": "测试银行",
                "accountType": "BANK_TRANSFER",
                "isDefault": True,
                "status": "ACTIVE",
            }
        ),
        user,
    )

    db_session.refresh(account)
    assert account.account_no == "6222020202020202"
    assert account.account_no_masked == "6222********0202"
    assert account.account_type == "BANK_TRANSFER"
    assert updated["accountType"] == "BANK_TRANSFER"
    assert updated["accountNoMasked"] == "6222********0202"


def _create_enterprise_and_opportunity(db_session, user: UnifiedUser, *, need_bidding: bool):
    """Create the shared enterprise and opportunity fixtures."""
    enterprise = create_enterprise(
        db_session,
        EnterpriseCreateRequest(
            enterpriseName="闭环测试企业",
            ownerId=user.id,
            status="ACTIVE",
        ),
        user,
    )
    opportunity = create_opportunity(
        db_session,
        OpportunityCreateRequest(
            opportunityName="消防培训闭环商机",
            enterpriseId=enterprise.id,
            ownerId=user.id,
            opportunityType="培训项目",
            certificateType="消防设施操作员",
            estimatedAmount=520000,
            quoteAmount=500000,
            estimatedPeople=120,
            probability=60,
            expectedCloseDate="2026-05-20",
            needBidding=need_bidding,
        ),
        user,
    )
    return enterprise, opportunity


def _win_opportunity_without_bidding(db_session, opportunity_id: int, user: UnifiedUser):
    """Advance a non-bidding opportunity to won."""
    change_opportunity_stage(
        db_session,
        opportunity_id,
        OpportunityStageChangeRequest(toStage="won", changeReason="直接赢单"),
        user,
    )


def test_opportunity_stage_can_jump_directly_to_won(db_session) -> None:
    """Verify opportunity stage can jump directly to a later valid stage."""
    user = _seed_user(db_session)
    _, opportunity = _create_enterprise_and_opportunity(db_session, user, need_bidding=False)

    changed = change_opportunity_stage(
        db_session,
        opportunity.id,
        OpportunityStageChangeRequest(
            toStage="commercial_negotiation",
            changeReason="直接推进到商务谈判",
        ),
        user,
    )

    assert changed.stage == "commercial_negotiation"
    assert changed.status == "ACTIVE"

    won = change_opportunity_stage(
        db_session,
        opportunity.id,
        OpportunityStageChangeRequest(toStage="won", changeReason="直接赢单"),
        user,
    )

    assert won.stage == "won"
    assert won.status == "WON"


def _seed_certificate_product(db_session):
    """Seed one active certificate and matching on-shelf course product."""
    work_type = WorkType(id=1, name="消防设施操作员", status="ACTIVE", is_deleted=False, created_by=1, updated_by=1)
    work_level = WorkLevel(id=1, work_type_id=1, name="初级", status="ACTIVE", is_deleted=False, created_by=1, updated_by=1)
    work_direction = WorkDirection(id=1, work_type_id=1, work_level_id=1, name="方向A", status="ACTIVE", is_deleted=False, created_by=1, updated_by=1)
    certificate = Certificate(
        id=1,
        certificate_name="消防设施操作员",
        certificate_code="CERT-001",
        certificate_category="职业资格",
        work_type_id=1,
        work_level_id=1,
        work_direction_id=1,
        status="ACTIVE",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    sku = CourseSku(
        id=1,
        sku_code="SKU-001",
        sku_name="消防设施操作员核心课",
        category="CERT_SERVICE",
        delivery_template="IMMEDIATE_OPEN",
        sale_mode="SINGLE_AND_BUNDLE",
        status="ACTIVE",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    product = CourseProduct(
        id=1,
        product_code="PROD-001",
        product_name="消防设施操作员精品班",
        certificate_id=1,
        product_type="STANDARD_CLASS",
        sales_channel="TO_C",
        sale_price=1280.0,
        original_price=1680.0,
        is_agreement_price=False,
        sale_scope=["ALL"],
        status="ON_SHELF",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db_session.add_all([work_type, work_level, work_direction, certificate, sku, product])
    db_session.flush()
    db_session.add(
        CourseSkuCertificate(
            sku_id=sku.id,
            certificate_id=certificate.id,
            status="ACTIVE",
            created_by=1,
            updated_by=1,
        )
    )
    db_session.add(
        CourseProductSku(
            product_id=product.id,
            sku_id=sku.id,
            status="ACTIVE",
            created_by=1,
            updated_by=1,
        )
    )
    db_session.flush()
    return certificate, product


def _seed_c_contract_approval_definition(db_session) -> None:
    """Seed the minimal C-end contract approval definition for deal confirmation tests."""
    dsl_json = {
        "meta": {
            "definitionCode": "CRM_C_CONTRACT_APPROVAL",
            "version": 1,
            "bizType": "crm_c_contract",
        },
        "nodes": [
            {"key": "start_1", "type": "start", "name": "开始"},
            {
                "key": "approve_1",
                "type": "approval",
                "name": "主管审批",
                "assigneeRule": {"type": "USER", "userIds": [1]},
            },
            {"key": "end_1", "type": "end", "name": "结束"},
        ],
        "edges": [
            {"source": "start_1", "target": "approve_1"},
            {"source": "approve_1", "target": "end_1"},
        ],
        "variables": [{"field": "amount", "label": "合同金额", "type": "number", "required": True}],
        "settings": {"allowCancelByApplicant": True},
    }
    definition = ApprovalDefinition(
        id=5002,
        code="CRM_C_CONTRACT_APPROVAL",
        name="C端合同审批",
        biz_type="crm_c_contract",
        category="crm",
        status="ACTIVE",
        current_version_id=5002,
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    version = ApprovalDefinitionVersion(
        id=5002,
        definition_id=5002,
        version_no=1,
        status="PUBLISHED",
        dsl_json=dsl_json,
        variables_schema=dsl_json["variables"],
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db_session.add_all([definition, version])
    db_session.flush()


def _seed_service_first_approval_definition(db_session) -> None:
    """Seed the minimal service-first approval definition for deal confirmation tests."""
    dsl_json = {
        "meta": {
            "definitionCode": "CRM_C_SERVICE_FIRST_APPROVAL",
            "version": 1,
            "bizType": "crm_c_service_first",
        },
        "nodes": [
            {"key": "start_1", "type": "start", "name": "开始"},
            {
                "key": "approve_1",
                "type": "approval",
                "name": "主管审批",
                "assigneeRule": {"type": "USER", "userIds": [1]},
            },
            {"key": "end_1", "type": "end", "name": "结束"},
        ],
        "edges": [
            {"source": "start_1", "target": "approve_1"},
            {"source": "approve_1", "target": "end_1"},
        ],
        "variables": [{"field": "amount", "label": "订单金额", "type": "number", "required": True}],
        "settings": {"allowCancelByApplicant": True},
    }
    definition = ApprovalDefinition(
        id=5001,
        code="CRM_C_SERVICE_FIRST_APPROVAL",
        name="先服务后收费审批",
        biz_type="crm_c_service_first",
        category="crm",
        status="ACTIVE",
        current_version_id=5001,
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    version = ApprovalDefinitionVersion(
        id=5001,
        definition_id=5001,
        version_no=1,
        status="PUBLISHED",
        dsl_json=dsl_json,
        variables_schema=dsl_json["variables"],
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db_session.add_all([definition, version])
    db_session.flush()


def _seed_free_service_approval_definition(db_session) -> None:
    """Seed the minimal free-service approval definition for deal confirmation tests."""
    dsl_json = {
        "meta": {
            "definitionCode": "CRM_C_FREE_SERVICE_APPROVAL",
            "version": 1,
            "bizType": "crm_c_free_service",
        },
        "nodes": [
            {"key": "start_1", "type": "start", "name": "开始"},
            {
                "key": "approve_1",
                "type": "approval",
                "name": "主管审批",
                "assigneeRule": {"type": "USER", "userIds": [1]},
            },
            {"key": "end_1", "type": "end", "name": "结束"},
        ],
        "edges": [
            {"source": "start_1", "target": "approve_1"},
            {"source": "approve_1", "target": "end_1"},
        ],
        "variables": [{"field": "amount", "label": "订单金额", "type": "number", "required": True}],
        "settings": {"allowCancelByApplicant": True},
    }
    definition = ApprovalDefinition(
        id=5003,
        code="CRM_C_FREE_SERVICE_APPROVAL",
        name="免费服务审批",
        biz_type="crm_c_free_service",
        category="crm",
        status="ACTIVE",
        current_version_id=5003,
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    version = ApprovalDefinitionVersion(
        id=5003,
        definition_id=5003,
        version_no=1,
        status="PUBLISHED",
        dsl_json=dsl_json,
        variables_schema=dsl_json["variables"],
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db_session.add_all([definition, version])
    db_session.flush()


def _seed_c_order_fund_ledger_approval_definition(db_session) -> None:
    """Seed the minimal order fund-ledger approval definition for deal confirmation tests."""
    dsl_json = {
        "meta": {
            "definitionCode": "CRM_C_ORDER_FUND_LEDGER_APPROVAL",
            "version": 1,
            "bizType": "crm_c_order_fund_ledger",
        },
        "nodes": [
            {"key": "start_1", "type": "start", "name": "开始"},
            {
                "key": "approve_1",
                "type": "approval",
                "name": "财务确认",
                "assigneeRule": {"type": "USER", "userIds": [1]},
            },
            {"key": "end_1", "type": "end", "name": "结束"},
        ],
        "edges": [
            {"source": "start_1", "target": "approve_1"},
            {"source": "approve_1", "target": "end_1"},
        ],
        "variables": [{"field": "amount", "label": "订单金额", "type": "number", "required": True}],
        "settings": {"allowCancelByApplicant": True},
    }
    definition = ApprovalDefinition(
        id=5004,
        code="CRM_C_ORDER_FUND_LEDGER_APPROVAL",
        name="订单流水确认审批",
        biz_type="crm_c_order_fund_ledger",
        category="crm",
        status="ACTIVE",
        current_version_id=5004,
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    version = ApprovalDefinitionVersion(
        id=5004,
        definition_id=5004,
        version_no=1,
        status="PUBLISHED",
        dsl_json=dsl_json,
        variables_schema=dsl_json["variables"],
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db_session.add_all([definition, version])
    db_session.flush()


def _seed_extra_course_product(db_session, product_id: int, name: str) -> CourseProduct:
    """Seed an extra on-shelf course product for contract channel tests."""
    product = CourseProduct(
        id=product_id,
        product_code=f"PROD-{product_id:03d}",
        product_name=name,
        certificate_id=1,
        product_type="SINGLE_SERVICE",
        sales_channel="TO_C",
        sale_price=2280.0,
        original_price=2680.0,
        is_agreement_price=False,
        sale_scope=["ALL"],
        status="ON_SHELF",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db_session.add(product)
    db_session.flush()
    return product


def test_channel_contract_rejects_existing_channel_product(db_session) -> None:
    """Verify a reused signing entity cannot sign a product already priced on its channel."""
    user = _seed_user(db_session)
    _certificate, product = _seed_certificate_product(db_session)
    first_contract = create_contract(
        db_session,
        ContractCreateRequest(
            contractName="个人渠道合同A",
            contractType="渠道合同",
            subjectType="INDIVIDUAL",
            entityPayload={"personName": "mzl", "personPhone": "19112306408"},
            attachments=[{"name": "合同A.pdf", "key": "crm/contract/a.pdf"}],
            products=[{"productId": product.id, "contractPrice": 1180}],
        ),
        user,
    )
    channel = sync_b_contract_channel(db_session, first_contract, user.id)
    db_session.commit()

    with pytest.raises(AppError) as exc_info:
        create_contract(
            db_session,
            ContractCreateRequest(
                contractName="个人渠道合同B",
                contractType="渠道合同",
                subjectType="INDIVIDUAL",
                entityPayload={"personName": "mzl", "personPhone": "19112306408"},
                attachments=[{"name": "合同B.pdf", "key": "crm/contract/b.pdf"}],
                products=[{"productId": product.id, "contractPrice": 1080}],
            ),
            user,
        )

    db_session.rollback()
    assert exc_info.value.code == "CRM-CONTRACT-PRODUCT-CHANNEL-EXISTS-001"
    assert db_session.query(SystemOrderChannel).filter(SystemOrderChannel.id == channel.id).one().entity_id == first_contract.entity_id


def test_channel_contract_prices_accumulate_across_contracts(db_session) -> None:
    """Verify one signing entity channel keeps prices generated by multiple contracts."""
    user = _seed_user(db_session)
    _certificate, product = _seed_certificate_product(db_session)
    other_product = _seed_extra_course_product(db_session, 2, "消防设施操作员进阶班")
    first_contract = create_contract(
        db_session,
        ContractCreateRequest(
            contractName="个人渠道合同A",
            contractType="渠道合同",
            subjectType="INDIVIDUAL",
            entityPayload={"personName": "mzl", "personPhone": "19112306408"},
            attachments=[{"name": "合同A.pdf", "key": "crm/contract/a.pdf"}],
            products=[{"productId": product.id, "contractPrice": 1180}],
        ),
        user,
    )
    first_channel = sync_b_contract_channel(db_session, first_contract, user.id)
    db_session.commit()
    second_contract = create_contract(
        db_session,
        ContractCreateRequest(
            contractName="个人渠道合同B",
            contractType="渠道合同",
            subjectType="INDIVIDUAL",
            entityPayload={"personName": "mzl", "personPhone": "19112306408"},
            attachments=[{"name": "合同B.pdf", "key": "crm/contract/b.pdf"}],
            products=[{"productId": other_product.id, "contractPrice": 2180}],
        ),
        user,
    )
    second_channel = sync_b_contract_channel(db_session, second_contract, user.id)
    db_session.commit()

    active_prices = (
        db_session.query(SystemOrderChannelProductPrice)
        .filter(SystemOrderChannelProductPrice.channel_id == first_channel.id, SystemOrderChannelProductPrice.is_deleted.is_(False))
        .order_by(SystemOrderChannelProductPrice.product_id.asc())
        .all()
    )

    assert second_channel.id == first_channel.id
    assert {price.product_id for price in active_prices} == {product.id, other_product.id}
    assert {price.contract_id for price in active_prices} == {first_contract.id, second_contract.id}


def test_c_contract_signing_url_uses_online_frontend_domain(db_session) -> None:
    """Verify C-end contract signing links point to the public online frontend."""
    os.environ.pop("CONTRACT_SIGN_BASE_URL", None)
    os.environ["PUBLIC_FRONTEND_BASE_URL"] = "https://fns.hlxfjy.cn"
    get_settings.cache_clear()
    _seed_c_contract_approval_definition(db_session)
    user = _seed_user(db_session)
    _certificate, product = _seed_certificate_product(db_session)
    template = CContractTemplate(
        id=1,
        template_code="CCT202606160001",
        template_name="C端合同测试模板",
        content="<p>{{customerName}} {{phone}} {{idCardNo}}</p>",
        variables_schema=[],
        version_no="v1.0",
        is_default=True,
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(template)
    db_session.commit()

    result = confirm_c_deal(
        db_session,
        _confirm_deal_request(
            {
                "sourceType": "manual",
                "studentDealMode": "NEW",
                "customerName": "线上签署客户",
                "phone": "19112306408",
                "idCardNo": "110101199001011239",
                "sex": "1",
                "studentRegionType": "MAIN_CITY",
                "isEmployed": True,
                "productId": product.id,
                "contractTemplateId": template.id,
                "dealPayMethod": "ONLINE",
                "amount": 500.0,
                "serviceFirst": False,
            }
        ),
        user,
    )
    contract = db_session.query(CContract).filter(CContract.order_id == result["order"]["id"]).one()

    result = initiate_c_contract_signing(db_session, contract.id, user)

    assert result["signUrl"].startswith("https://fns.hlxfjy.cn/public/contracts/sign?")
    os.environ.pop("PUBLIC_FRONTEND_BASE_URL", None)
    get_settings.cache_clear()


def test_refund_releases_order_fund_ledger_allocation(db_session) -> None:
    """Verify successful refunds return matched amount to the original income ledger."""
    user = _seed_user(db_session)
    _certificate, product = _seed_certificate_product(db_session)
    ledger = FinanceFundLedger(
        ledger_no="FLREFUNDREL001",
        direction="INCOME",
        amount=10000,
        occurred_at=datetime(2026, 6, 2, tzinfo=UTC),
        biz_type="MANUAL_INCOME",
        match_status="PARTIAL_MATCHED",
        confirm_status="CONFIRMED",
        settled_amount=8800,
        unsettled_amount=1200,
        owner_id=user.id,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    order = COrder(
        order_no="COREFUNDREL001",
        owner_id=user.id,
        customer_name="退款学员",
        phone="13900139003",
        product_id=product.id,
        product_name=product.product_name,
        amount=8800,
        paid_amount=8800,
        refunded_amount=8800,
        payment_status="REFUNDED",
        status="REFUNDED",
        refund_status="REFUNDED",
        fund_ledger_id=None,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add_all([ledger, order])
    db_session.flush()
    allocation = FinanceFundLedgerAllocation(
        fund_ledger_id=ledger.id,
        target_type="C_ORDER",
        target_id=order.id,
        target_no=order.order_no,
        allocated_amount=8800,
        allocated_at=datetime(2026, 6, 2, tzinfo=UTC),
        allocated_by=user.id,
        allocation_source_type="CHANNEL_PAYMENT",
        ledger_amount_snapshot=10000,
        ledger_unsettled_before=10000,
        ledger_unsettled_after=1200,
        target_outstanding_before=8800,
        target_outstanding_after=0,
        owner_id=user.id,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(allocation)
    db_session.flush()

    released = release_order_fund_ledger_allocations_after_refund(db_session, order, 8800, user.id)
    db_session.flush()

    assert float(released) == 8800.0
    assert allocation.is_deleted is True
    assert float(allocation.allocated_amount) == 0.0
    assert float(ledger.settled_amount) == 0.0
    assert float(ledger.unsettled_amount) == 10000.0
    assert ledger.match_status == "UNMATCHED"


def test_contract_detail_filters_related_orders_by_signed_products(db_session) -> None:
    """Verify contract detail only lists channel orders for the contract's signed products."""
    user = _seed_user(db_session)
    _certificate, product = _seed_certificate_product(db_session)
    other_product = _seed_extra_course_product(db_session, 2, "消防设施操作员进阶班")
    contract = create_contract(
        db_session,
        ContractCreateRequest(
            contractName="个人渠道合同",
            contractType="渠道合同",
            subjectType="INDIVIDUAL",
            entityPayload={"personName": "渠道签约人", "personPhone": "19112306409"},
            attachments=[{"name": "合同.pdf", "key": "crm/contract/filter.pdf"}],
            products=[{"productId": product.id, "contractPrice": 1180}],
        ),
        user,
    )
    channel = sync_b_contract_channel(db_session, contract, user.id)
    db_session.add_all(
        [
            COrder(
                order_no="COFILTER0001",
                owner_id=user.id,
                customer_name="签约产品学员",
                phone="13900139001",
                product_id=product.id,
                product_name=product.product_name,
                channel_id=channel.id,
                amount=1180,
                paid_amount=1180,
                payment_status="PAID",
                status="PAID",
                is_deleted=False,
                created_by=user.id,
                updated_by=user.id,
            ),
            COrder(
                order_no="COFILTER0002",
                owner_id=user.id,
                customer_name="非签约产品学员",
                phone="13900139002",
                product_id=other_product.id,
                product_name=other_product.product_name,
                channel_id=channel.id,
                amount=2280,
                paid_amount=2280,
                payment_status="PAID",
                status="PAID",
                is_deleted=False,
                created_by=user.id,
                updated_by=user.id,
            ),
        ]
    )
    db_session.commit()

    detail = get_contract_detail(db_session, contract.id, user)

    assert detail["relatedOrderTotal"] == 1
    assert [order["orderNo"] for order in detail["relatedOrders"]] == ["COFILTER0001"]


def test_b_end_flow_with_bidding_contract_project_delivery(db_session) -> None:
    """Verify enterprise to delivery closure with bidding, contract and library sync."""
    user = _seed_user(db_session)
    _certificate, product = _seed_certificate_product(db_session)
    enterprise, opportunity = _create_enterprise_and_opportunity(db_session, user, need_bidding=True)

    change_opportunity_stage(
        db_session,
        opportunity.id,
        OpportunityStageChangeRequest(toStage="requirement_analysis", changeReason="需求确认完成"),
        user,
    )
    change_opportunity_stage(
        db_session,
        opportunity.id,
        OpportunityStageChangeRequest(toStage="proposal_quote", changeReason="方案报价完成"),
        user,
    )
    change_opportunity_stage(
        db_session,
        opportunity.id,
        OpportunityStageChangeRequest(toStage="bidding", changeReason="进入招投标"),
        user,
    )
    bidding = create_opportunity_bidding(
        db_session,
        opportunity.id,
        OpportunityBiddingCreateRequest(
            biddingName="2026年度消防培训招标",
            tenderNo="ZB-2026-001",
            tenderCompany=enterprise.enterprise_name,
            biddingType="公开招标",
            budgetAmount=520000,
            bidDeadline="2026-05-10",
            bidAmount=498000,
            status="WON",
            result="中标",
            tenderRequirements="具备消防培训服务能力，近三年类似案例不少于3个",
            biddingDocuments=[{"name": "投标函.pdf", "type": "投标文件"}],
            competitors=[{"name": "本地培训机构", "strategy": "强调通过率和交付能力"}],
            isPeriodic=True,
        ),
        user,
    )
    change_opportunity_stage(
        db_session,
        opportunity.id,
        OpportunityStageChangeRequest(toStage="commercial_negotiation", changeReason="中标后商务谈判"),
        user,
    )
    change_opportunity_stage(
        db_session,
        opportunity.id,
        OpportunityStageChangeRequest(toStage="won", changeReason="确认成交"),
        user,
    )
    contract = create_contract(
        db_session,
        ContractCreateRequest(
            contractName="2026年度消防培训服务合同",
            contractType="培训合同",
            enterpriseId=enterprise.id,
            opportunityId=opportunity.id,
            amount=498000,
            paidAmount=0,
            currency="CNY",
            status="ACTIVE",
            ownerId=user.id,
            attachments=[{"name": "纸质合同.pdf", "key": "crm/contract/test.pdf"}],
                products=[
                    {
                        "productId": product.id,
                        "contractPrice": 1180,
                }
            ],
        ),
        user,
    )
    project = create_project(
        db_session,
        ProjectCreateRequest(
            projectName="2026年度消防培训交付项目",
            enterpriseId=enterprise.id,
            ownerId=user.id,
            projectType="培训项目",
            estimatedAmount=520000,
            actualAmount=498000,
            serviceTypes=["消防设施操作员"],
            estimatedPeople=120,
            actualPeople=120,
            progressPercentage=0,
            teamMembers=[user.id],
            opportunityIds=[opportunity.id],
        ),
        user,
    )
    contract.project_id = project.id
    contract.status = "ACTIVE"
    db_session.add(contract)
    db_session.commit()
    for stage in ["preparation", "delivery_execution", "stage_acceptance", "project_closure"]:
        change_project_stage(
            db_session,
            project.id,
            ProjectStageChangeRequest(toStage=stage, changeReason=f"项目推进到{stage}"),
            user,
        )
    library = create_bidding_library_from_bidding(
        db_session,
        bidding.id,
        BiddingLibraryFromBiddingRequest(
            biddingCycle="yearly",
            historicalBiddingMonths=[5],
            lastWinner=enterprise.enterprise_name,
            estimatedAmountRange="50万左右",
            reminderDaysAdvance=30,
            reminderRecipients=[user.id],
        ),
        user,
    )

    detail = get_bidding_detail(db_session, bidding.id, user)
    contract_detail = get_contract_detail(db_session, contract.id, user)
    enterprise_detail = get_enterprise_detail(db_session, enterprise.id, user)
    refreshed_bidding = db_session.get(OpportunityBidding, bidding.id)

    assert detail["bidding"]["status"] == "WON"
    assert detail["relatedProjects"][0]["id"] == project.id
    assert detail["relatedContracts"][0]["id"] == contract.id
    assert contract_detail["contract"]["id"] == contract.id
    assert contract_detail["enterprise"]["id"] == enterprise.id
    assert contract_detail["project"]["id"] == project.id
    assert contract_detail["products"][0]["productId"] == product.id
    channel = sync_b_contract_channel(db_session, contract, user.id)
    db_session.commit()
    refreshed_detail = get_contract_detail(db_session, contract.id, user)
    channel_price = db_session.query(SystemOrderChannelProductPrice).filter(SystemOrderChannelProductPrice.channel_id == channel.id).one()
    assert channel.source_type == "CONTRACT_ENTITY"
    assert channel.source_id == contract.entity_id
    assert channel.channel_type == "ENTERPRISE"
    assert channel.status == "ACTIVE"
    assert channel_price.product_id == product.id
    assert float(channel_price.base_price) == 1180
    assert refreshed_detail["channel"]["id"] == channel.id
    ledger = FinanceFundLedger(
        ledger_no="FLBCT000001",
        direction="INCOME",
        amount=498000,
        occurred_at=datetime(2026, 5, 20, tzinfo=UTC),
        biz_type="B_CONTRACT_PAYMENT",
        source_no=contract.contract_no,
        counterparty_type="ENTERPRISE",
        counterparty_name=enterprise.enterprise_name,
        match_status="UNMATCHED",
        confirm_status="CONFIRMED",
        settled_amount=0,
        unsettled_amount=498000,
        account_name="测试收款账户",
        owner_id=user.id,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(ledger)
    db_session.commit()
    bind_fund_ledger_to_channel(db_session, ledger_id=ledger.id, channel_id=channel.id, current_user=user, remark="合同渠道收款")
    allocated_ledger = FinanceFundLedger(
        ledger_no="FLBCT000002",
        direction="INCOME",
        amount=1000,
        occurred_at=datetime(2026, 5, 21, tzinfo=UTC),
        biz_type="B_CONTRACT_PAYMENT",
        source_no=contract.contract_no,
        counterparty_type="ENTERPRISE",
        counterparty_name=enterprise.enterprise_name,
        channel_id=channel.id,
        match_status="PARTIAL_MATCHED",
        confirm_status="CONFIRMED",
        settled_amount=500,
        unsettled_amount=500,
        pay_method="BANK_TRANSFER",
        account_name="测试收款账户",
        owner_id=user.id,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    refund_ledger = FinanceFundLedger(
        ledger_no="FLBCTREFUND001",
        direction="EXPENSE",
        amount=300,
        occurred_at=datetime(2026, 5, 22, tzinfo=UTC),
        biz_type="REFUND",
        source_no=contract.contract_no,
        counterparty_type="ENTERPRISE",
        counterparty_name=enterprise.enterprise_name,
        channel_id=channel.id,
        match_status="MATCHED",
        confirm_status="CONFIRMED",
        settled_amount=300,
        unsettled_amount=1280,
        pay_method="FULL",
        account_name="测试收款账户",
        owner_id=user.id,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add_all([allocated_ledger, refund_ledger])
    db_session.flush()
    linked_order = COrder(
        order_no="COBCT000001",
        customer_id=None,
        owner_id=user.id,
        customer_name="渠道学员",
        phone="13900139000",
        product_id=product.id,
        product_name=product.product_name,
        channel_id=channel.id,
        amount=1000,
        paid_amount=1000,
        payment_status="PAID",
        status="PAID",
        deal_pay_method="BANK_TRANSFER",
        fund_ledger_id=allocated_ledger.id,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(linked_order)
    db_session.flush()
    db_session.add(
        FinanceFundLedgerAllocation(
            fund_ledger_id=allocated_ledger.id,
            target_type="C_ORDER",
            target_id=linked_order.id,
            target_no=linked_order.order_no,
            allocated_amount=500,
            allocated_at=datetime(2026, 5, 21, tzinfo=UTC),
            allocated_by=user.id,
            allocation_source_type="CHANNEL_PAYMENT",
            ledger_amount_snapshot=1000,
            ledger_unsettled_before=1000,
            ledger_unsettled_after=500,
            target_outstanding_before=0,
            target_outstanding_after=0,
            source_snapshot={"ledgerNo": allocated_ledger.ledger_no},
            owner_id=user.id,
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
    )
    invoice_application = FinanceInvoiceApplication(
        application_no="FPBCT000001",
        request_id=1,
        application_mode="SINGLE",
        source_type="C_ORDER",
        source_table="c_orders",
        source_id=linked_order.id,
        source_no=linked_order.order_no,
        order_id=linked_order.id,
        fund_ledger_id=allocated_ledger.id,
        invoice_title="渠道学员",
        title_type="PERSONAL",
        person_id_no="110101199001011234",
        invoice_type="NORMAL",
        invoice_amount=300,
        issued_amount=300,
        status="ISSUED",
        owner_id=user.id,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(invoice_application)
    db_session.flush()
    db_session.add(
        FinanceInvoiceApplicationItem(
            application_id=invoice_application.id,
            item_type="C_ORDER",
            source_table="c_orders",
            source_id=linked_order.id,
            source_no=linked_order.order_no,
            order_id=linked_order.id,
            order_no=linked_order.order_no,
            fund_ledger_id=allocated_ledger.id,
            ledger_no=allocated_ledger.ledger_no,
            invoice_amount=300,
            issued_amount=300,
            red_flushed_amount=0,
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
    )
    db_session.commit()
    fund_allocations = list_contract_fund_allocations(db_session, contract.id, user)
    assert {item["fundLedgerId"] for item in fund_allocations} == {ledger.id, allocated_ledger.id}
    assert refund_ledger.id not in {item["fundLedgerId"] for item in fund_allocations}
    assert next(item for item in fund_allocations if item["fundLedgerId"] == ledger.id)["ledgerNo"] == ledger.ledger_no
    channel_ledgers = list_channel_fund_ledgers(db_session, channel.id, user)
    assert {item["fundLedgerId"] for item in channel_ledgers} == {ledger.id, allocated_ledger.id}
    assert next(item for item in channel_ledgers if item["fundLedgerId"] == ledger.id)["relatedContractId"] == contract.id
    assert next(item for item in channel_ledgers if item["fundLedgerId"] == ledger.id)["relatedContractNo"] == contract.contract_no
    assert next(item for item in channel_ledgers if item["fundLedgerId"] == allocated_ledger.id)["invoiceAvailableAmount"] == 700.0
    channel_invoice_candidates, channel_invoice_candidate_total = list_finance_invoice_channel_ledger_candidates(db_session, channel.id, user, page=1, page_size=10)
    assert channel_invoice_candidate_total == 2
    channel_candidate_map = {item["sourceKey"]: item for item in channel_invoice_candidates}
    assert channel_candidate_map[f"ledger-{ledger.id}"]["availableAmount"] == 498000.0
    assert channel_candidate_map[f"ledger-{allocated_ledger.id}"]["availableAmount"] == 700.0
    invoice_candidates, invoice_candidate_total = list_finance_invoice_contract_ledger_candidates(db_session, contract.id, user, page=1, page_size=10)
    assert invoice_candidate_total == 2
    candidate_map = {item["sourceKey"]: item for item in invoice_candidates}
    assert candidate_map[f"ledger-{ledger.id}"]["sourceType"] == "CHANNEL_LEDGER"
    assert candidate_map[f"ledger-{ledger.id}"]["fundLedgerId"] == ledger.id
    assert candidate_map[f"ledger-{ledger.id}"]["availableAmount"] == 498000.0
    assert candidate_map[f"ledger-{allocated_ledger.id}"]["sourceType"] == "CHANNEL_LEDGER"
    assert candidate_map[f"ledger-{allocated_ledger.id}"]["fundLedgerId"] == allocated_ledger.id
    assert candidate_map[f"ledger-{allocated_ledger.id}"]["ledgerAmount"] == 1000.0
    assert candidate_map[f"ledger-{allocated_ledger.id}"]["issuedAmount"] == 300.0
    assert candidate_map[f"ledger-{allocated_ledger.id}"]["availableAmount"] == 700.0
    assert detail["libraryItem"]["id"] == library.id
    assert refreshed_bidding.synced_library_id == library.id
    assert enterprise_detail["summary"]["wonOpportunityCount"] == 1
    assert enterprise_detail["summary"]["activeContractCount"] == 1
    assert enterprise_detail["summary"]["activeProjectCount"] == 0


def test_b_end_flow_without_bidding_can_close_delivery(db_session) -> None:
    """Verify the enterprise flow can close when no bidding is required."""
    user = _seed_user(db_session)
    enterprise, opportunity = _create_enterprise_and_opportunity(db_session, user, need_bidding=False)

    _win_opportunity_without_bidding(db_session, opportunity.id, user)
    project = create_project(
        db_session,
        ProjectCreateRequest(
            projectName="无招投标成交交付项目",
            enterpriseId=enterprise.id,
            ownerId=user.id,
            projectType="培训项目",
            serviceTypes=["消防设施操作员"],
            progressPercentage=0,
            teamMembers=[user.id],
            opportunityIds=[opportunity.id],
        ),
        user,
    )
    for stage in ["preparation", "delivery_execution", "stage_acceptance", "project_closure"]:
        change_project_stage(
            db_session,
            project.id,
            ProjectStageChangeRequest(toStage=stage, changeReason=f"项目推进到{stage}"),
            user,
        )


def test_confirm_c_deal_rejects_existing_effective_certificate_order(db_session) -> None:
    """Verify deal confirmation rejects duplicate certificate purchases for the same student."""
    user = _seed_user(db_session)
    certificate, product = _seed_certificate_product(db_session)
    customer = Customer(
        customer_name="张三",
        phone="13800138000",
        sex="1",
        education="本科",
        owner_id=user.id,
        status="DEAL",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db_session.add(customer)
    db_session.flush()
    student = Student(
        student_no="STU202605190099",
        student_name="张三",
        phone=customer.phone,
        id_card_no="110101199001011234",
        gender="1",
        education_level="本科",
        student_status="ACTIVE",
        order_count=1,
        owner_id=user.id,
        source_owner_id=user.id,
        recruiter_id=user.id,
        source_type="CRM_C_DEAL",
        source_detail="existing",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db_session.add(student)
    db_session.flush()
    existing_order = COrder(
        order_no="CO202605190099",
        customer_id=customer.id,
        student_id=student.id,
        owner_id=user.id,
        customer_name=customer.customer_name,
        phone=customer.phone,
        product_name="消防设施操作员精品班",
        product_id=product.id,
        certificate_id=certificate.id,
        certificate_name=certificate.certificate_name,
        amount=1280.0,
        paid_amount=1280.0,
        payment_status="PAID",
        status="PAID",
        refund_status=None,
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db_session.add(existing_order)
    db_session.commit()

    with pytest.raises(AppError) as exc_info:
        confirm_c_deal(
            db_session,
            _confirm_deal_request(
                {
                    "sourceType": "customer",
                    "sourceId": customer.id,
                    "studentDealMode": "EXISTING",
                    "studentId": student.id,
                    "customerName": "张三",
                    "phone": customer.phone,
                    "idCardNo": "110101199001011234",
                    "sex": "1",
                    "studentRegionType": "MAIN_CITY",
                    "isEmployed": True,
                    "education": "本科",
                    "productId": product.id,
                    "amount": 1280.0,
                    "remark": "重复成交测试",
                }
            ),
            user,
        )

    assert exc_info.value.code == "CRM-C-DEAL-STUDENT-CERTIFICATE-EXISTS"
    assert exc_info.value.message == f"该学员已有{certificate.certificate_name}标准班型订单，不能再次成交对应产品"


def test_confirm_c_deal_requires_remark(db_session) -> None:
    """Verify deal confirmation requires a business remark."""
    user = _seed_user(db_session)
    _certificate, product = _seed_certificate_product(db_session)

    with pytest.raises(AppError) as exc_info:
        confirm_c_deal(
            db_session,
            CConfirmDealRequest.model_validate(
                {
                    "sourceType": "manual",
                    "studentDealMode": "NEW",
                    "customerName": "缺备注客户",
                    "phone": "13800138100",
                    "idCardNo": "110101199301011234",
                    "sex": "1",
                    "studentRegionType": "MAIN_CITY",
                    "isEmployed": True,
                    "productId": product.id,
                    "amount": 1280.0,
                    "remark": "   ",
                }
            ),
            user,
        )

    assert exc_info.value.code == "CRM-C-DEAL-REMARK-001"
    assert exc_info.value.message == "请填写成交备注"


def test_confirm_c_deal_allows_same_certificate_non_standard_product(db_session) -> None:
    """Verify non-standard products can still be sold when the student already has the certificate."""
    user = _seed_user(db_session)
    certificate, standard_product = _seed_certificate_product(db_session)
    non_standard_product = _seed_extra_course_product(db_session, 2, "消防设施操作员随报班")
    customer = Customer(
        customer_name="李四",
        phone="13800138001",
        sex="1",
        education="本科",
        owner_id=user.id,
        status="DEAL",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db_session.add(customer)
    db_session.flush()
    student = Student(
        student_no="STU202605190100",
        student_name="李四",
        phone=customer.phone,
        id_card_no="110101199101011234",
        gender="1",
        education_level="本科",
        student_status="ACTIVE",
        order_count=1,
        owner_id=user.id,
        source_owner_id=user.id,
        recruiter_id=user.id,
        source_type="CRM_C_DEAL",
        source_detail="existing",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db_session.add(student)
    db_session.flush()
    existing_order = COrder(
        order_no="CO202605190100",
        customer_id=customer.id,
        student_id=student.id,
        owner_id=user.id,
        customer_name=customer.customer_name,
        phone=customer.phone,
        product_name=standard_product.product_name,
        product_id=standard_product.id,
        certificate_id=certificate.id,
        certificate_name=certificate.certificate_name,
        amount=1280.0,
        paid_amount=1280.0,
        payment_status="PAID",
        status="PAID",
        refund_status=None,
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db_session.add(existing_order)
    db_session.commit()

    result = confirm_c_deal(
        db_session,
        _confirm_deal_request(
            {
                "sourceType": "customer",
                "sourceId": customer.id,
                "studentDealMode": "EXISTING",
                "studentId": student.id,
                "customerName": "李四",
                "phone": customer.phone,
                "idCardNo": "110101199101011234",
                "sex": "1",
                "studentRegionType": "MAIN_CITY",
                "isEmployed": True,
                "education": "本科",
                "productId": non_standard_product.id,
                "amount": 2280.0,
                "remark": "非标准班型重复证书测试",
            }
        ),
        user,
    )

    assert result["order"]["productId"] == non_standard_product.id


def test_confirm_c_deal_ignores_existing_single_service_order_for_standard_block(db_session) -> None:
    """Verify an existing single-service order does not block a later standard-class deal check."""
    user = _seed_user(db_session)
    certificate, standard_product = _seed_certificate_product(db_session)
    single_service_product = _seed_extra_course_product(db_session, 2, "消防设施操作员单项服务")
    customer = Customer(
        customer_name="赵六",
        phone="13800138002",
        sex="1",
        education="本科",
        owner_id=user.id,
        status="DEAL",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db_session.add(customer)
    db_session.flush()
    student = Student(
        student_no="STU202605190101",
        student_name="赵六",
        phone=customer.phone,
        id_card_no="110101199201011234",
        gender="1",
        education_level="本科",
        student_status="ACTIVE",
        order_count=1,
        owner_id=user.id,
        source_owner_id=user.id,
        recruiter_id=user.id,
        source_type="CRM_C_DEAL",
        source_detail="existing",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db_session.add(student)
    db_session.flush()
    existing_order = COrder(
        order_no="CO202605190101",
        customer_id=customer.id,
        student_id=student.id,
        owner_id=user.id,
        customer_name=customer.customer_name,
        phone=customer.phone,
        product_name=single_service_product.product_name,
        product_id=single_service_product.id,
        certificate_id=certificate.id,
        certificate_name=certificate.certificate_name,
        amount=2280.0,
        paid_amount=2280.0,
        payment_status="PAID",
        status="PAID",
        refund_status=None,
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db_session.add(existing_order)
    db_session.commit()

    result = confirm_c_deal(
        db_session,
        _confirm_deal_request(
            {
                "sourceType": "customer",
                "sourceId": customer.id,
                "studentDealMode": "EXISTING",
                "studentId": student.id,
                "customerName": "赵六",
                "phone": customer.phone,
                "idCardNo": "110101199201011234",
                "sex": "1",
                "studentRegionType": "MAIN_CITY",
                "isEmployed": True,
                "education": "本科",
                "productId": standard_product.id,
                "amount": 1280.0,
                "remark": "标准班型成交校验",
            }
        ),
        user,
    )

    assert result["order"]["productId"] == standard_product.id


def test_confirm_c_deal_accepts_existing_student_without_identity_payload(db_session) -> None:
    """Verify selecting an existing student does not require resubmitting phone or ID card fields."""
    user = _seed_user(db_session)
    _certificate, product = _seed_certificate_product(db_session)
    student = Student(
        id=24398,
        student_no="STU202605290002",
        student_name="王五",
        phone="13700137000",
        id_card_no="110101199202022345",
        gender="1",
        student_status="ACTIVE",
        owner_id=user.id,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    template = CContractTemplate(
        id=1,
        template_code="CCT202605290001",
        template_name="C端合同测试模板",
        content="<p>{{customerName}} {{phone}} {{idCardNo}}</p>",
        variables_schema=[],
        version_no="v1.0",
        is_default=True,
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add_all([student, template])
    db_session.commit()

    result = confirm_c_deal(
        db_session,
        _confirm_deal_request(
            {
                "studentDealMode": "EXISTING",
                "studentId": student.id,
                "productId": product.id,
                "contractTemplateId": template.id,
                "amount": 1280.0,
                "serviceFirst": False,
                "sourceType": "manual",
            }
        ),
        user,
    )

    assert result["order"]["studentId"] == student.id
    assert result["order"]["customerName"] == student.student_name
    assert result["order"]["phone"] == student.phone


def test_confirm_c_deal_updates_source_customer_basic_info(db_session) -> None:
    """Verify deal form basic fields are synced back to the source customer."""
    user = _seed_user(db_session)
    _certificate, product = _seed_certificate_product(db_session)
    customer = Customer(
        customer_name="旧客户姓名",
        phone="13500135010",
        sex="2",
        wechat="old_wechat",
        city=["110000", "110100"],
        address="旧地址",
        education="HIGH_SCHOOL",
        owner_id=user.id,
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(customer)
    db_session.commit()

    result = confirm_c_deal(
        db_session,
        _confirm_deal_request(
            {
                "sourceType": "customer",
                "sourceId": customer.id,
                "studentDealMode": "NEW",
                "customerName": "新成交姓名",
                "phone": "13500135011",
                "idCardNo": "110101199505053458",
                "sex": "1",
                "studentRegionType": "MAIN_CITY",
                "isEmployed": True,
                "wechat": "new_wechat",
                "education": "本科",
                "city": ["310000", "310100"],
                "address": "新成交地址",
                "productId": product.id,
                "dealPayMethod": "ONLINE",
                "amount": 1280.0,
            }
        ),
        user,
    )

    refreshed_customer = db_session.get(Customer, customer.id)
    assert result["order"]["customerId"] == customer.id
    assert db_session.query(Customer).count() == 1
    assert refreshed_customer.customer_name == "新成交姓名"
    assert refreshed_customer.phone == "13500135011"
    assert refreshed_customer.sex == "1"
    assert refreshed_customer.wechat == "new_wechat"
    assert refreshed_customer.education == "本科"
    assert refreshed_customer.city == ["310000", "310100"]
    assert refreshed_customer.address == "新成交地址"
    assert refreshed_customer.lifecycle_stage == "deal"


def test_confirm_c_deal_allows_service_first_without_channel(db_session, monkeypatch) -> None:
    """Verify service-first applications are available even when no deal channel is selected."""
    monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: False)
    user = _seed_user(db_session)
    _certificate, product = _seed_certificate_product(db_session)
    _seed_service_first_approval_definition(db_session)
    template = CContractTemplate(
        id=1,
        template_code="CCT202606110001",
        template_name="C端合同测试模板",
        content="<p>{{customerName}} {{phone}} {{idCardNo}}</p>",
        variables_schema=[],
        version_no="v1.0",
        is_default=True,
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(template)
    db_session.commit()

    result = confirm_c_deal(
        db_session,
        _confirm_deal_request(
            {
                "sourceType": "manual",
                "studentDealMode": "NEW",
                "customerName": "先服务客户",
                "phone": "13500135000",
                "idCardNo": "110101199505053456",
                "sex": "1",
                "studentRegionType": "MAIN_CITY",
                "isEmployed": True,
                "productId": product.id,
                "contractTemplateId": template.id,
                "dealPayMethod": "ONLINE",
                "amount": 1280.0,
                "serviceFirst": True,
                "serviceFirstReason": "客户需要先培训后付款",
            }
        ),
        user,
    )

    assert result["requiresApproval"] is False
    assert result["order"]["channelId"] is None
    assert result["order"]["serviceFirst"] is True
    assert result["order"]["serviceFirstApprovalStatus"] == "APPROVING"
    assert result["order"]["serviceFirstApprovalInstanceId"] is not None


def test_service_first_approval_sends_feishu_deal_success_card(db_session, monkeypatch) -> None:
    """Verify service-first approval success sends one Feishu deal success card."""
    calls: list[dict[str, object]] = []
    monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: False)
    monkeypatch.setattr("app.services.feishu_deal_success.is_feishu_approval_enabled", lambda: True)
    monkeypatch.setattr(
        "app.services.feishu_deal_success._send_feishu_group_interactive_message",
        lambda **kwargs: calls.append(kwargs) or {"messageId": "msg-service-first"},
    )
    user = _seed_user(db_session)
    _certificate, product = _seed_certificate_product(db_session)
    _seed_service_first_approval_definition(db_session)
    template = CContractTemplate(
        id=1,
        template_code="CCT202606250001",
        template_name="C端合同测试模板",
        content="<p>{{customerName}} {{phone}} {{idCardNo}}</p>",
        variables_schema=[],
        version_no="v1.0",
        is_default=True,
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(template)
    db_session.commit()

    result = confirm_c_deal(
        db_session,
        _confirm_deal_request(
            {
                "sourceType": "manual",
                "studentDealMode": "NEW",
                "customerName": "先服务客户",
                "phone": "13500135000",
                "idCardNo": "110101199505053456",
                "sex": "1",
                "studentRegionType": "MAIN_CITY",
                "isEmployed": True,
                "productId": product.id,
                "contractTemplateId": template.id,
                "dealPayMethod": "ONLINE",
                "amount": 1280.0,
                "serviceFirst": True,
                "serviceFirstReason": "客户需要先培训后付款",
            }
        ),
        user,
    )
    task = (
        db_session.query(ApprovalTask)
        .filter(
            ApprovalTask.instance_id == result["order"]["serviceFirstApprovalInstanceId"],
            ApprovalTask.status == "PENDING",
            ApprovalTask.is_deleted.is_(False),
        )
        .one()
    )

    approve_task(db_session, task_id=task.id, comment="同意", operator=user)

    log = db_session.query(FeishuDealSuccessNotification).filter(FeishuDealSuccessNotification.order_id == result["order"]["id"]).one()
    order = db_session.query(COrder).filter(COrder.id == result["order"]["id"]).one()
    assert len(calls) == 1
    assert order.service_first_approval_status == "APPROVED"
    assert log.send_status == "SUCCESS"
    assert log.trigger_scene == "SERVICE_FIRST_APPROVED"
    assert log.payload["data"]["template_variable"]["amount"] == "1280.00"


def test_confirm_c_deal_bank_transfer_with_fund_ledger_sends_feishu_deal_success_card(db_session, monkeypatch) -> None:
    """Verify bank-transfer deals that become effective immediately send one Feishu deal success card."""
    calls: list[dict[str, object]] = []
    monkeypatch.setattr("app.services.feishu_deal_success.is_feishu_approval_enabled", lambda: True)
    monkeypatch.setattr(
        "app.services.feishu_deal_success._send_feishu_group_interactive_message",
        lambda **kwargs: calls.append(kwargs) or {"messageId": "msg-bank-transfer"},
    )
    user = _seed_user(db_session)
    _certificate, product = _seed_certificate_product(db_session)
    _seed_c_contract_approval_definition(db_session)
    channel = SystemOrderChannel(
        channel_name="对公转账成交渠道",
        channel_code="BANK_TRANSFER_CHANNEL",
        status="ACTIVE",
        approval_status="APPROVED",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(channel)
    db_session.flush()
    receipt_account = SystemReceiptAccount(
        business_subject_id=1,
        business_subject_name="测试主体",
        business_subject_snapshot={"id": 1, "subjectName": "测试主体"},
        account_name="测试到账账户",
        bank_name="测试银行",
        account_no="6222020202020202",
        account_no_masked="6222****0202",
        account_type="BANK",
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(receipt_account)
    db_session.flush()
    template = CContractTemplate(
        id=1,
        template_code="CCT202606290001",
        template_name="C端合同测试模板",
        content="<p>{{customerName}} {{phone}} {{idCardNo}}</p>",
        variables_schema=[],
        version_no="v1.0",
        is_default=True,
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(template)
    db_session.commit()

    ledger = FinanceFundLedger(
        ledger_no="FL202606290001",
        direction="INCOME",
        amount=1280,
        occurred_at=datetime.now(UTC),
        biz_type="C_ORDER_PAYMENT",
        source_table="legacy_payment_ledger",
        source_no="R202606290001",
        counterparty_name="客户A",
        pay_method="BANK_TRANSFER",
        pay_channel="对公转账",
        account_name="收款账户A",
        account_no_masked="A001",
        match_status="MATCHED",
        confirm_status="CONFIRMED",
        settled_amount=1280,
        unsettled_amount=0,
        owner_id=user.id,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(ledger)
    db_session.commit()

    result = confirm_c_deal(
        db_session,
        _confirm_deal_request(
            {
                "sourceType": "manual",
                "studentDealMode": "NEW",
                "customerName": "对公转账客户",
                "phone": "13500135000",
                "idCardNo": "110101199505053456",
                "sex": "1",
                "studentRegionType": "MAIN_CITY",
                "isEmployed": True,
                "productId": product.id,
                "channelId": channel.id,
                "receiptAccountId": receipt_account.id,
                "contractTemplateId": template.id,
                "dealPayMethod": "BANK_TRANSFER",
                "fundLedgerId": ledger.id,
                "amount": 1280.0,
            }
        ),
        user,
    )

    order = db_session.query(COrder).filter(COrder.id == result["order"]["id"]).one()
    log = db_session.query(FeishuDealSuccessNotification).filter(FeishuDealSuccessNotification.order_id == order.id).one()
    assert len(calls) == 1
    assert order.payment_status == "PAID"
    assert log.send_status == "SUCCESS"
    assert log.trigger_scene == "BANK_TRANSFER_PAID"


def test_confirm_c_deal_creates_contract_approval_instance_when_required(db_session, monkeypatch) -> None:
    """Verify a low-price deal creates a real C-end contract approval instance."""
    monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: False)
    user = _seed_user(db_session)
    _certificate, product = _seed_certificate_product(db_session)
    product.base_price = 1000.0
    _seed_c_contract_approval_definition(db_session)
    template = CContractTemplate(
        id=1,
        template_code="CCT202606110002",
        template_name="C端合同测试模板",
        content="<p>{{customerName}} {{phone}} {{idCardNo}}</p>",
        variables_schema=[],
        version_no="v1.0",
        is_default=True,
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(template)
    db_session.commit()

    result = confirm_c_deal(
        db_session,
        _confirm_deal_request(
            {
                "sourceType": "manual",
                "studentDealMode": "NEW",
                "customerName": "需审批客户",
                "phone": "13500135001",
                "idCardNo": "110101199505053457",
                "sex": "1",
                "studentRegionType": "MAIN_CITY",
                "isEmployed": True,
                "productId": product.id,
                "contractTemplateId": template.id,
                "dealPayMethod": "ONLINE",
                "amount": 500.0,
                "serviceFirst": False,
            }
        ),
        user,
    )

    contract = db_session.query(CContract).filter(CContract.order_id == result["order"]["id"]).one()
    instance = db_session.query(ApprovalInstance).filter(ApprovalInstance.biz_type == "crm_c_contract", ApprovalInstance.biz_id == contract.id).one()
    assert result["requiresApproval"] is True
    assert contract.status == "PENDING_REVIEW"
    assert instance.status == "RUNNING"
    assert result["contract"]["status"] == "PENDING_REVIEW"
    assert result["contract"]["id"] == contract.id


def test_confirm_c_deal_allows_direct_payment_without_contract_when_no_channel(db_session, monkeypatch) -> None:
    """Verify a no-channel deal can skip contract creation and still complete."""
    monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: False)
    user = _seed_user(db_session)
    _certificate, product = _seed_certificate_product(db_session)

    result = confirm_c_deal(
        db_session,
        _confirm_deal_request(
            {
                "sourceType": "manual",
                "studentDealMode": "NEW",
                "customerName": "直付客户",
                "phone": "13500135002",
                "idCardNo": "110101199505053458",
                "sex": "1",
                "studentRegionType": "MAIN_CITY",
                "isEmployed": True,
                "productId": product.id,
                "dealPayMethod": "ONLINE",
                "amount": 1280.0,
                "serviceFirst": False,
            }
        ),
        user,
    )

    assert result["requiresApproval"] is False
    assert result["contract"] is None
    assert result["order"]["channelId"] is None
    assert result["order"]["contractId"] is None


def test_confirm_c_deal_allows_scan_pay_without_channel(db_session, monkeypatch) -> None:
    """Verify scan-pay deals keep an independent payment method code."""
    monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: False)
    user = _seed_user(db_session)
    _certificate, product = _seed_certificate_product(db_session)
    subject = SystemBusinessSubject(
        id=1,
        subject_code="SCANPAY001",
        subject_name="扫码支付主体",
        seller_tax_no="91500100000000009X",
        default_tax_rate=0.06,
        goods_code="3070202000000000000",
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(subject)
    db_session.commit()

    result = confirm_c_deal(
        db_session,
        _confirm_deal_request(
            {
                "sourceType": "manual",
                "studentDealMode": "NEW",
                "customerName": "扫码支付客户",
                "phone": "13500135009",
                "idCardNo": "110101199505053465",
                "sex": "1",
                "studentRegionType": "MAIN_CITY",
                "isEmployed": True,
                "productId": product.id,
                "dealPayMethod": "SCAN_PAY",
                "businessSubjectId": subject.id,
                "amount": 1280.0,
                "serviceFirst": False,
            }
        ),
        user,
    )

    order = db_session.query(COrder).filter(COrder.id == result["order"]["id"]).one()
    assert order.deal_pay_method == "SCAN_PAY"
    assert order.payment_business_subject_id == subject.id
    assert order.payment_business_subject_name == subject.subject_name


def test_confirm_c_deal_allows_bank_transfer_without_channel(db_session, monkeypatch) -> None:
    """Verify a no-channel deal can use bank transfer and complete after ledger approval."""
    monkeypatch.setattr("app.services.feishu_deal_success.is_feishu_approval_enabled", lambda: False)
    user = _seed_user(db_session)
    _certificate, product = _seed_certificate_product(db_session)
    _seed_c_order_fund_ledger_approval_definition(db_session)
    subject = SystemBusinessSubject(
        id=1,
        subject_code="SUBJECT001",
        subject_name="测试主体",
        seller_tax_no="91500100000000000X",
        default_tax_rate=0.06,
        goods_code="3070200000000000000",
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    receipt_account = SystemReceiptAccount(
        business_subject_id=subject.id,
        business_subject_name=subject.subject_name,
        business_subject_snapshot={"id": subject.id, "subjectName": subject.subject_name},
        account_name="无渠道到账账户",
        bank_name="测试银行",
        account_no="6222020202020202",
        account_no_masked="6222****0202",
        account_type="BANK",
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add_all([subject, receipt_account])
    db_session.flush()
    ledger = FinanceFundLedger(
        ledger_no="FL202607010001",
        direction="INCOME",
        amount=1280,
        occurred_at=datetime.now(UTC),
        biz_type="C_ORDER_PAYMENT",
        source_table="manual",
        source_no="R202607010001",
        counterparty_name="无渠道客户",
        pay_method="BANK_TRANSFER",
        pay_channel="对公转账",
        account_name=receipt_account.account_name,
        account_no_masked=receipt_account.account_no_masked,
        match_status="UNMATCHED",
        confirm_status="CONFIRMED",
        settled_amount=0,
        unsettled_amount=1280,
        owner_id=user.id,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(ledger)
    db_session.commit()

    result = confirm_c_deal(
        db_session,
        _confirm_deal_request(
            {
                "sourceType": "manual",
                "studentDealMode": "NEW",
                "customerName": "无渠道对公客户",
                "phone": "13500135003",
                "idCardNo": "110101199505053459",
                "sex": "1",
                "studentRegionType": "MAIN_CITY",
                "isEmployed": True,
                "productId": product.id,
                "dealPayMethod": "BANK_TRANSFER",
                "receiptAccountId": receipt_account.id,
                "fundLedgerId": ledger.id,
                "amount": 1280.0,
                "serviceFirst": False,
            }
        ),
        user,
    )

    order = db_session.query(COrder).filter(COrder.id == result["order"]["id"]).one()
    assert order.channel_id is None
    assert order.deal_pay_method == "BANK_TRANSFER"
    assert order.payment_status == "UNPAID"
    assert order.fund_ledger_approval_status == "APPROVING"
    assert order.fund_ledger_approval_instance_id is not None

    task = (
        db_session.query(ApprovalTask)
        .filter(
            ApprovalTask.instance_id == order.fund_ledger_approval_instance_id,
            ApprovalTask.status == "PENDING",
            ApprovalTask.is_deleted.is_(False),
        )
        .one()
    )
    approve_task(db_session, task_id=task.id, comment="同意", operator=user)
    db_session.refresh(order)

    assert order.payment_status == "PAID"


def test_confirm_c_deal_bank_transfer_uses_payment_subject(db_session, monkeypatch) -> None:
    """Verify bank-transfer deals can select a payment subject instead of a receipt account."""
    monkeypatch.setattr("app.services.feishu_deal_success.is_feishu_approval_enabled", lambda: False)
    user = _seed_user(db_session)
    _certificate, product = _seed_certificate_product(db_session)
    _seed_c_order_fund_ledger_approval_definition(db_session)
    subject = SystemBusinessSubject(
        id=2,
        subject_code="SUBJECT002",
        subject_name="主体选择测试",
        seller_tax_no="91500100000000001X",
        default_tax_rate=0.06,
        goods_code="3070200000000000000",
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    receipt_account = SystemReceiptAccount(
        business_subject_id=subject.id,
        business_subject_name=subject.subject_name,
        business_subject_snapshot={"id": subject.id, "subjectName": subject.subject_name},
        account_name="主体默认到账账户",
        bank_name="测试银行",
        account_no="6222020202020404",
        account_no_masked="6222****0404",
        account_type="BANK",
        is_default=True,
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add_all([subject, receipt_account])
    db_session.flush()
    ledger = FinanceFundLedger(
        ledger_no="FL202607010004",
        direction="INCOME",
        amount=1280,
        occurred_at=datetime.now(UTC),
        biz_type="C_ORDER_PAYMENT",
        source_table="manual",
        source_no="R202607010004",
        counterparty_name="主体选择客户",
        pay_method="BANK_TRANSFER",
        pay_channel="对公转账",
        account_name=receipt_account.account_name,
        account_no_masked=receipt_account.account_no_masked,
        match_status="UNMATCHED",
        confirm_status="CONFIRMED",
        settled_amount=0,
        unsettled_amount=1280,
        owner_id=user.id,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(ledger)
    db_session.commit()

    result = confirm_c_deal(
        db_session,
        _confirm_deal_request(
            {
                "sourceType": "manual",
                "studentDealMode": "NEW",
                "customerName": "主体对公客户",
                "phone": "13500135006",
                "idCardNo": "110101199505053462",
                "sex": "1",
                "studentRegionType": "MAIN_CITY",
                "isEmployed": True,
                "productId": product.id,
                "dealPayMethod": "BANK_TRANSFER",
                "businessSubjectId": subject.id,
                "fundLedgerId": ledger.id,
                "amount": 1280.0,
                "serviceFirst": False,
            }
        ),
        user,
    )

    order = db_session.query(COrder).filter(COrder.id == result["order"]["id"]).one()
    assert order.receipt_account_id == receipt_account.id
    assert order.payment_business_subject_id == subject.id
    assert order.receipt_account_snapshot["businessSubjectId"] == subject.id


def test_list_matchable_fund_ledgers_filters_by_business_subject(db_session) -> None:
    """Verify matchable ledger search can filter by selected payment subject."""
    user = _seed_user(db_session)
    subject_a = SystemBusinessSubject(
        id=10,
        subject_code="SUBJECT010",
        subject_name="主体A",
        seller_tax_no="91500100000000010X",
        default_tax_rate=0.06,
        goods_code="3070200000000000000",
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    subject_b = SystemBusinessSubject(
        id=11,
        subject_code="SUBJECT011",
        subject_name="主体B",
        seller_tax_no="91500100000000011X",
        default_tax_rate=0.06,
        goods_code="3070200000000000000",
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    account_a = SystemReceiptAccount(
        business_subject_id=subject_a.id,
        business_subject_name=subject_a.subject_name,
        business_subject_snapshot={"id": subject_a.id, "subjectName": subject_a.subject_name},
        account_name="主体A到账账户",
        bank_name="测试银行",
        account_no="6222020202021010",
        account_no_masked="6222****1010",
        account_type="BANK",
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    account_b = SystemReceiptAccount(
        business_subject_id=subject_b.id,
        business_subject_name=subject_b.subject_name,
        business_subject_snapshot={"id": subject_b.id, "subjectName": subject_b.subject_name},
        account_name="主体B到账账户",
        bank_name="测试银行",
        account_no="6222020202021111",
        account_no_masked="6222****1111",
        account_type="BANK",
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add_all([subject_a, subject_b, account_a, account_b])
    db_session.flush()
    ledger_a = FinanceFundLedger(
        ledger_no="FL202607010010",
        direction="INCOME",
        amount=100,
        occurred_at=datetime.now(UTC),
        biz_type="C_ORDER_PAYMENT",
        source_table="manual",
        source_no="R202607010010",
        counterparty_name="客户A",
        pay_method="BANK_TRANSFER",
        pay_channel="对公转账",
        account_name=account_a.account_name,
        account_no_masked=account_a.account_no_masked,
        match_status="UNMATCHED",
        confirm_status="CONFIRMED",
        settled_amount=0,
        unsettled_amount=100,
        owner_id=user.id,
        created_by=user.id,
        updated_by=user.id,
    )
    ledger_b = FinanceFundLedger(
        ledger_no="FL202607010011",
        direction="INCOME",
        amount=100,
        occurred_at=datetime.now(UTC),
        biz_type="C_ORDER_PAYMENT",
        source_table="manual",
        source_no="R202607010011",
        counterparty_name="客户B",
        pay_method="BANK_TRANSFER",
        pay_channel="对公转账",
        account_name=account_b.account_name,
        account_no_masked=account_b.account_no_masked,
        match_status="UNMATCHED",
        confirm_status="CONFIRMED",
        settled_amount=0,
        unsettled_amount=100,
        owner_id=user.id,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add_all([ledger_a, ledger_b])
    db_session.commit()

    items, total = list_matchable_fund_ledgers(db_session, user, business_subject_id=subject_a.id)

    assert total == 1
    assert [item["ledgerNo"] for item in items] == [ledger_a.ledger_no]


def test_confirm_c_deal_deposit_bank_transfer_matches_deposit_amount(db_session, monkeypatch) -> None:
    """Verify deposit deals only require and allocate the deposit amount from a linked ledger."""
    monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: False)
    user = _seed_user(db_session)
    _certificate, product = _seed_certificate_product(db_session)
    _seed_c_order_fund_ledger_approval_definition(db_session)
    subject = SystemBusinessSubject(
        id=1,
        subject_code="SUBJECT001",
        subject_name="测试主体",
        seller_tax_no="91500100000000000X",
        default_tax_rate=0.06,
        goods_code="3070200000000000000",
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    receipt_account = SystemReceiptAccount(
        business_subject_id=subject.id,
        business_subject_name=subject.subject_name,
        business_subject_snapshot={"id": subject.id, "subjectName": subject.subject_name},
        account_name="定金到账账户",
        bank_name="测试银行",
        account_no="6222020202020303",
        account_no_masked="6222****0303",
        account_type="BANK",
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add_all([subject, receipt_account])
    db_session.flush()
    ledger = FinanceFundLedger(
        ledger_no="FL202607010003",
        direction="INCOME",
        amount=300,
        occurred_at=datetime.now(UTC),
        biz_type="C_ORDER_PAYMENT",
        source_table="manual",
        source_no="R202607010003",
        counterparty_name="定金客户",
        pay_method="BANK_TRANSFER",
        pay_channel="对公转账",
        account_name=receipt_account.account_name,
        account_no_masked=receipt_account.account_no_masked,
        match_status="UNMATCHED",
        confirm_status="CONFIRMED",
        settled_amount=0,
        unsettled_amount=300,
        owner_id=user.id,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(ledger)
    db_session.commit()

    result = confirm_c_deal(
        db_session,
        _confirm_deal_request(
            {
                "sourceType": "manual",
                "studentDealMode": "NEW",
                "customerName": "定金对公客户",
                "phone": "13500135005",
                "idCardNo": "110101199505053461",
                "sex": "1",
                "studentRegionType": "MAIN_CITY",
                "isEmployed": True,
                "productId": product.id,
                "dealPayMethod": "BANK_TRANSFER",
                "receiptAccountId": receipt_account.id,
                "fundLedgerId": ledger.id,
                "depositEnabled": True,
                "depositAmount": 300.0,
                "amount": 1280.0,
                "serviceFirst": False,
            }
        ),
        user,
    )

    order = db_session.query(COrder).filter(COrder.id == result["order"]["id"]).one()
    assert order.fund_ledger_approval_status == "APPROVING"

    task = (
        db_session.query(ApprovalTask)
        .filter(
            ApprovalTask.instance_id == order.fund_ledger_approval_instance_id,
            ApprovalTask.status == "PENDING",
            ApprovalTask.is_deleted.is_(False),
        )
        .one()
    )
    approve_task(db_session, task_id=task.id, comment="同意", operator=user)
    db_session.refresh(order)
    db_session.refresh(ledger)
    allocation = (
        db_session.query(FinanceFundLedgerAllocation)
        .filter(
            FinanceFundLedgerAllocation.fund_ledger_id == ledger.id,
            FinanceFundLedgerAllocation.target_id == order.id,
            FinanceFundLedgerAllocation.target_type == "C_ORDER",
            FinanceFundLedgerAllocation.is_deleted.is_(False),
        )
        .one()
    )

    assert allocation.allocated_amount == 300
    assert ledger.unsettled_amount == 0
    assert order.paid_amount == 300
    assert order.unpaid_amount == 980
    assert order.payment_status == "PARTIAL"
    receivable = (
        db_session.query(FinanceReceivable)
        .filter(
            FinanceReceivable.order_id == order.id,
            FinanceReceivable.receivable_type == "C_ORDER",
            FinanceReceivable.is_deleted.is_(False),
        )
        .one()
    )
    assert receivable.source_snapshot["receivableTrigger"] == "PARTIAL_PAYMENT_TAIL"
    assert receivable.payment_method == "BANK_TRANSFER"
    assert receivable.received_amount == 300
    assert receivable.outstanding_amount == 980


def _seed_cross_channel_fund_ledger_case(db_session):
    """Seed one unpaid C-order and one available ledger under a different channel."""
    user = _seed_user(db_session)
    _certificate, product = _seed_certificate_product(db_session)
    subject = SystemBusinessSubject(
        id=1,
        subject_code="SUBJECT001",
        subject_name="测试主体",
        seller_tax_no="91500100000000000X",
        default_tax_rate=0.06,
        goods_code="3070200000000000000",
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    receipt_account = SystemReceiptAccount(
        id=1,
        business_subject_id=subject.id,
        business_subject_name=subject.subject_name,
        business_subject_snapshot={"id": subject.id, "subjectName": subject.subject_name},
        account_name="跨渠道到账账户",
        bank_name="测试银行",
        account_no="6222020202020606",
        account_no_masked="6222****0606",
        account_type="BANK",
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    order_channel = SystemOrderChannel(
        id=1,
        channel_code="QDORDER000001",
        channel_name="订单成交渠道",
        channel_type="NORMAL",
        source_type="MANUAL",
        status="ACTIVE",
        approval_status="APPROVED",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    ledger_channel = SystemOrderChannel(
        id=2,
        channel_code="QDLEDGER000001",
        channel_name="流水所属渠道",
        channel_type="NORMAL",
        source_type="MANUAL",
        status="ACTIVE",
        approval_status="APPROVED",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    order = COrder(
        order_no="COCROSSCHANNEL001",
        owner_id=user.id,
        customer_name="跨渠道流水客户",
        phone="13900139066",
        product_id=product.id,
        product_name=product.product_name,
        amount=1280,
        paid_amount=0,
        unpaid_amount=1280,
        refunded_amount=0,
        payment_status="UNPAID",
        status="PENDING_PAY",
        deal_pay_method="BANK_TRANSFER",
        receipt_account_id=receipt_account.id,
        channel_id=order_channel.id,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    ledger = FinanceFundLedger(
        ledger_no="FLCROSSCHANNEL001",
        direction="INCOME",
        amount=1280,
        occurred_at=datetime(2026, 7, 13, tzinfo=UTC),
        biz_type="C_ORDER_PAYMENT",
        source_table="manual",
        source_no="RCROSSCHANNEL001",
        counterparty_name="跨渠道流水客户",
        pay_method="BANK_TRANSFER",
        pay_channel="对公转账",
        account_name=receipt_account.account_name,
        account_no_masked=receipt_account.account_no_masked,
        channel_id=ledger_channel.id,
        match_status="UNMATCHED",
        confirm_status="CONFIRMED",
        settled_amount=0,
        unsettled_amount=1280,
        owner_id=user.id,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add_all([subject, receipt_account, order_channel, ledger_channel, order, ledger])
    db_session.commit()
    return user, order, ledger, order_channel


def test_matchable_fund_ledgers_include_different_channel_for_order_binding(db_session) -> None:
    """Verify generic order-binding ledger search does not hide ledgers from other channels."""
    user, _order, ledger, order_channel = _seed_cross_channel_fund_ledger_case(db_session)

    items, total = list_matchable_fund_ledgers(
        db_session,
        user,
        receipt_account_id=1,
        channel_id=order_channel.id,
        ledger_no=ledger.ledger_no,
    )

    assert total == 1
    assert items[0]["id"] == ledger.id


def test_channel_matchable_fund_ledgers_include_different_channel(db_session) -> None:
    """Verify B-end channel ledger binding search no longer hides ledgers from other channels."""
    user, _order, ledger, order_channel = _seed_cross_channel_fund_ledger_case(db_session)

    items, total = list_channel_matchable_fund_ledgers(
        db_session,
        user,
        channel_id=order_channel.id,
        ledger_no=ledger.ledger_no,
    )

    assert total == 1
    assert items[0]["id"] == ledger.id


def test_link_c_order_fund_ledger_allows_different_channel_ledger(db_session) -> None:
    """Verify a C-end order can bind an available ledger that already belongs to another channel."""
    user, order, ledger, _order_channel = _seed_cross_channel_fund_ledger_case(db_session)

    result = link_c_order_fund_ledger(
        db_session,
        order.id,
        fund_ledger_id=ledger.id,
        current_user=user,
        remark="跨渠道流水匹配订单",
    )
    db_session.refresh(order)
    db_session.refresh(ledger)

    assert result["fundLedgerId"] == ledger.id
    assert order.payment_status == "PAID"
    assert order.fund_ledger_id == ledger.id
    assert ledger.channel_id == 2
    assert ledger.unsettled_amount == 0


def test_batch_link_c_order_fund_ledger_allows_different_channel_ledger(db_session) -> None:
    """Verify batch order ledger binding allows a ledger that belongs to another channel."""
    user, order, ledger, _order_channel = _seed_cross_channel_fund_ledger_case(db_session)

    result = batch_link_c_order_fund_ledger(
        db_session,
        [order.id],
        fund_ledger_id=ledger.id,
        current_user=user,
        remark="批量跨渠道流水匹配订单",
    )
    db_session.refresh(order)
    db_session.refresh(ledger)

    assert result["items"][0]["fundLedgerId"] == ledger.id
    assert order.payment_status == "PAID"
    assert order.fund_ledger_id == ledger.id
    assert ledger.channel_id == 2
    assert ledger.unsettled_amount == 0


def test_contract_channel_binding_allows_different_channel_ledger(db_session) -> None:
    """Verify contract receipt binding can use an exact ledger from another channel."""
    user, _order, ledger, order_channel = _seed_cross_channel_fund_ledger_case(db_session)

    result = bind_fund_ledger_to_channel(
        db_session,
        ledger_id=ledger.id,
        channel_id=order_channel.id,
        current_user=user,
        remark="合同收款跨渠道绑定",
    )

    assert result.channel_id == order_channel.id


def test_confirm_receivable_income_allows_different_channel_ledger(db_session) -> None:
    """Verify single receivable income matching ignores ledger channel ownership."""
    user, order, ledger, _order_channel = _seed_cross_channel_fund_ledger_case(db_session)
    receivable = FinanceReceivable(
        receivable_no="ARXCROSS001",
        receivable_type="C_ORDER",
        source_table="c_orders",
        source_id=order.id,
        source_no=order.order_no,
        payer_name=order.customer_name,
        order_id=order.id,
        total_amount=1280,
        received_amount=0,
        outstanding_amount=1280,
        status="PENDING",
        payment_method="BANK_TRANSFER",
        owner_id=user.id,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(receivable)
    db_session.commit()

    from app.services.finance import confirm_receivable_income

    result = confirm_receivable_income(
        db_session,
        receivable.id,
        fund_ledger_id=ledger.id,
        settled_amount=1280,
        remark="尾款跨渠道匹配",
        current_user=user,
    )
    db_session.refresh(ledger)
    db_session.refresh(receivable)

    assert result["status"] == "SETTLED"
    assert receivable.fund_ledger_id == ledger.id
    assert ledger.channel_id == 2
    assert ledger.unsettled_amount == 0


def test_batch_confirm_order_tail_receivables_allows_different_channel_ledger(db_session) -> None:
    """Verify batch tail receivable matching ignores ledger channel ownership."""
    user, order, ledger, _order_channel = _seed_cross_channel_fund_ledger_case(db_session)
    order.status = "PARTIAL_PAID"
    order.payment_status = "PARTIAL"
    order.paid_amount = 300
    order.unpaid_amount = 980
    ledger.amount = 980
    ledger.unsettled_amount = 980
    receivable = FinanceReceivable(
        receivable_no="ARXBATCH001",
        receivable_type="C_ORDER",
        source_table="c_orders",
        source_id=order.id,
        source_no=order.order_no,
        payer_name=order.customer_name,
        order_id=order.id,
        total_amount=980,
        received_amount=0,
        outstanding_amount=980,
        status="PENDING",
        payment_method="BANK_TRANSFER",
        owner_id=user.id,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(receivable)
    db_session.commit()

    from app.services.finance import batch_confirm_order_tail_receivables

    result = batch_confirm_order_tail_receivables(
        db_session,
        order_ids=[order.id],
        fund_ledger_id=ledger.id,
        remark="批量尾款跨渠道匹配",
        current_user=user,
    )
    db_session.refresh(ledger)

    assert result["items"][0]["receivableId"] == receivable.id
    assert ledger.channel_id == 2
    assert ledger.unsettled_amount == 0


def test_batch_confirm_order_receivable_backfills_legacy_effective_order_payment_fields(db_session) -> None:
    """Verify legacy effective receivable orders can bind ledgers and backfill payment fields."""
    user = _seed_user(db_session)
    subject = SystemBusinessSubject(
        subject_code="SUBJECTLEGACY001",
        subject_name="老单收款主体",
        seller_tax_no="91500100000000999X",
        default_tax_rate=0.06,
        goods_code="3070200000000000000",
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(subject)
    db_session.flush()
    receipt_account = SystemReceiptAccount(
        business_subject_id=subject.id,
        business_subject_name=subject.subject_name,
        business_subject_snapshot={"id": subject.id, "subjectName": subject.subject_name},
        account_name="老单到账账户",
        bank_name="测试银行",
        account_no="6222020202029999",
        account_no_masked="6222****9999",
        account_type="BANK",
        status="ACTIVE",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(receipt_account)
    db_session.flush()
    order = COrder(
        order_no="DDLEGACY001",
        owner_id=user.id,
        customer_name="老单客户",
        phone="13900139999",
        product_name="老单课程",
        amount=1550,
        paid_amount=0,
        unpaid_amount=1550,
        refunded_amount=0,
        payment_status="UNPAID",
        status="EFFECTIVE_PENDING_PAYMENT",
        deal_pay_method=None,
        receipt_account_id=None,
        payment_business_subject_id=None,
        payment_business_subject_name=None,
        payment_business_subject_snapshot=None,
        service_first=True,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    ledger = FinanceFundLedger(
        ledger_no="FLLEGACY001",
        direction="INCOME",
        amount=1550,
        occurred_at=datetime(2026, 7, 13, tzinfo=UTC),
        biz_type="C_ORDER_PAYMENT",
        source_table="manual",
        source_no="RLEGACY001",
        counterparty_name="老单客户",
        pay_method="BANK_TRANSFER",
        pay_channel="对公转账",
        account_name=receipt_account.account_name,
        account_no_masked=receipt_account.account_no_masked,
        match_status="UNMATCHED",
        confirm_status="CONFIRMED",
        settled_amount=0,
        unsettled_amount=1550,
        owner_id=user.id,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add_all([order, ledger])
    db_session.flush()
    receivable = FinanceReceivable(
        receivable_no="ARLEGACY001",
        receivable_type="C_ORDER",
        source_table="c_orders",
        source_id=order.id,
        source_no=order.order_no,
        payer_name=order.customer_name,
        order_id=order.id,
        total_amount=1550,
        received_amount=0,
        outstanding_amount=1550,
        status="PENDING",
        payment_method=None,
        owner_id=user.id,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(receivable)
    db_session.commit()

    from app.services.finance import batch_confirm_order_tail_receivables

    result = batch_confirm_order_tail_receivables(
        db_session,
        order_ids=[order.id],
        fund_ledger_id=ledger.id,
        remark="老单应收关联流水",
        current_user=user,
    )
    db_session.refresh(order)
    db_session.refresh(receivable)
    db_session.refresh(ledger)

    assert result["items"][0]["receivableId"] == receivable.id
    assert order.payment_status == "PAID"
    assert order.status == "PAID"
    assert order.deal_pay_method == "BANK_TRANSFER"
    assert order.receipt_account_id == receipt_account.id
    assert order.receipt_account_snapshot["accountName"] == receipt_account.account_name
    assert order.payment_business_subject_id == subject.id
    assert order.payment_business_subject_name == subject.subject_name
    assert order.payment_business_subject_snapshot["subjectName"] == subject.subject_name
    assert receivable.status == "SETTLED"
    assert receivable.payment_method == "BANK_TRANSFER"
    assert ledger.unsettled_amount == 0


def test_confirm_c_deal_allows_different_channel_ledger(db_session, monkeypatch) -> None:
    """Verify deal creation can directly bind an exact ledger from another channel."""
    monkeypatch.setattr("app.services.feishu_deal_success.is_feishu_approval_enabled", lambda: False)
    user, _existing_order, ledger, order_channel = _seed_cross_channel_fund_ledger_case(db_session)

    result = confirm_c_deal(
        db_session,
        _confirm_deal_request(
            {
                "sourceType": "manual",
                "studentDealMode": "NEW",
                "customerName": "成交跨渠道流水客户",
                "phone": "13500135066",
                "idCardNo": "110101199505053466",
                "sex": "1",
                "studentRegionType": "MAIN_CITY",
                "isEmployed": True,
                "productId": 1,
                "channelId": order_channel.id,
                "dealPayMethod": "BANK_TRANSFER",
                "receiptAccountId": 1,
                "fundLedgerId": ledger.id,
                "amount": 1280.0,
                "serviceFirst": False,
            }
        ),
        user,
    )
    created_order = db_session.query(COrder).filter(COrder.id == result["order"]["id"]).one()
    db_session.refresh(ledger)

    assert created_order.fund_ledger_id == ledger.id
    assert created_order.payment_status == "PAID"
    assert ledger.channel_id == 2
    assert ledger.unsettled_amount == 0


def test_confirm_c_deal_allows_free_service_without_channel(db_session, monkeypatch) -> None:
    """Verify a no-channel deal can use the free-service payment method."""
    monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: False)
    user = _seed_user(db_session)
    _certificate, product = _seed_certificate_product(db_session)
    _seed_free_service_approval_definition(db_session)

    result = confirm_c_deal(
        db_session,
        _confirm_deal_request(
            {
                "sourceType": "manual",
                "studentDealMode": "NEW",
                "customerName": "无渠道免费客户",
                "phone": "13500135004",
                "idCardNo": "110101199505053460",
                "sex": "1",
                "studentRegionType": "MAIN_CITY",
                "isEmployed": True,
                "productId": product.id,
                "dealPayMethod": "FREE_SERVICE",
                "amount": 0,
                "remark": "无渠道免费服务申请",
            }
        ),
        user,
    )

    order = db_session.query(COrder).filter(COrder.id == result["order"]["id"]).one()
    assert order.channel_id is None
    assert order.deal_pay_method == "FREE_SERVICE"
    assert order.payment_status == "FREE_SERVICE"
    assert order.free_service_approval_status == "APPROVING"


def test_get_c_order_detail_uses_order_owner_name_not_viewer(db_session) -> None:
    """Verify order detail returns the order owner, not the current viewer."""
    viewer = _seed_user(db_session)
    owner = UnifiedUser(
        id=2,
        username="order_owner",
        password_hash="hashed",
        real_name="订单负责人",
        status="ACTIVE",
        token_version=0,
        is_deleted=False,
    )
    db_session.add(owner)
    _certificate, product = _seed_certificate_product(db_session)
    order = COrder(
        order_no="COOWNERDETAIL001",
        owner_id=owner.id,
        customer_name="负责人测试客户",
        phone="13900139008",
        product_id=product.id,
        product_name=product.product_name,
        amount=1280,
        paid_amount=0,
        refunded_amount=0,
        payment_status="UNPAID",
        status="PENDING_PAY",
        is_deleted=False,
        created_by=viewer.id,
        updated_by=viewer.id,
    )
    db_session.add(order)
    db_session.commit()

    detail = get_c_order_detail(db_session, viewer, order.id)

    assert detail["order"]["ownerId"] == owner.id
    assert detail["order"]["ownerName"] == "订单负责人"
    assert detail["order"]["ownerName"] != viewer.real_name


def test_manual_existing_student_deal_owner_uses_current_user(db_session) -> None:
    """Verify a manual deal for an existing student is owned by the operator, not the reused customer owner."""
    previous_owner = UnifiedUser(
        id=2,
        username="previous",
        password_hash="hashed",
        real_name="原负责人",
        status="ACTIVE",
        token_version=0,
        is_deleted=False,
    )
    db_session.add(previous_owner)
    current_user = _seed_user(db_session)
    _certificate, product = _seed_certificate_product(db_session)
    customer = Customer(
        customer_name="赵六",
        phone="13600136000",
        owner_id=previous_owner.id,
        status="DEAL",
        is_deleted=False,
        created_by=previous_owner.id,
        updated_by=previous_owner.id,
    )
    student = Student(
        student_no="STU202605290003",
        student_name="赵六",
        phone=customer.phone,
        id_card_no="110101199303033456",
        gender="1",
        student_status="ACTIVE",
        owner_id=previous_owner.id,
        is_deleted=False,
        created_by=previous_owner.id,
        updated_by=previous_owner.id,
    )
    template = CContractTemplate(
        id=1,
        template_code="CCT202605290002",
        template_name="C端合同测试模板",
        content="<p>{{customerName}} {{phone}} {{idCardNo}}</p>",
        variables_schema=[],
        version_no="v1.0",
        is_default=True,
        status="ACTIVE",
        is_deleted=False,
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db_session.add_all([customer, student, template])
    db_session.commit()

    result = confirm_c_deal(
        db_session,
        _confirm_deal_request(
            {
                "studentDealMode": "EXISTING",
                "studentId": student.id,
                "productId": product.id,
                "contractTemplateId": template.id,
                "amount": 1280.0,
                "serviceFirst": False,
                "sourceType": "manual",
            }
        ),
        current_user,
    )

    assert result["order"]["ownerId"] == current_user.id
    assert db_session.query(Customer).filter(Customer.id == customer.id).first().owner_id == previous_owner.id


def test_c_deal_list_keyword_matches_student_id_card(db_session) -> None:
    """Verify C-end deal keyword search can match the linked student's ID card number."""
    user = _seed_user(db_session)
    certificate, product = _seed_certificate_product(db_session)
    matched_student = Student(
        student_no="STU202606080001",
        student_name="身份证命中学员",
        phone="13900139001",
        id_card_no="110101199912123456",
        gender="1",
        student_status="ACTIVE",
        order_count=1,
        owner_id=user.id,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    other_student = Student(
        student_no="STU202606080002",
        student_name="普通学员",
        phone="13900139002",
        id_card_no="220202198805056789",
        gender="1",
        student_status="ACTIVE",
        order_count=1,
        owner_id=user.id,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add_all([matched_student, other_student])
    db_session.flush()
    matched_order = COrder(
        order_no="CO202606080001",
        student_id=matched_student.id,
        owner_id=user.id,
        customer_name=matched_student.student_name,
        phone=matched_student.phone,
        product_id=product.id,
        product_name=product.product_name,
        certificate_id=certificate.id,
        certificate_name=certificate.certificate_name,
        amount=1280.0,
        paid_amount=0.0,
        payment_status="UNPAID",
        status="PENDING_PAY",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    other_order = COrder(
        order_no="CO202606080002",
        student_id=other_student.id,
        owner_id=user.id,
        customer_name=other_student.student_name,
        phone=other_student.phone,
        product_id=product.id,
        product_name=product.product_name,
        certificate_id=certificate.id,
        certificate_name=certificate.certificate_name,
        amount=1280.0,
        paid_amount=0.0,
        payment_status="UNPAID",
        status="PENDING_PAY",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add_all([matched_order, other_order])
    db_session.commit()

    items, total, stats = list_c_orders(db_session, user, keyword="199912123456")

    assert total == 1
    assert stats["total"] == 1
    assert [item["orderNo"] for item in items] == [matched_order.order_no]


def test_c_order_list_filters_by_channel_and_invoice_state(db_session) -> None:
    """Verify C-deal list can filter by channel and invoice occupancy."""
    user = _seed_user(db_session)
    certificate, product = _seed_certificate_product(db_session)
    channel = SystemOrderChannel(
        id=1,
        channel_code="CH-001",
        channel_name="测试渠道",
        channel_type="DIRECT",
        status="ACTIVE",
        approval_status="APPROVED",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    invoiced_order = COrder(
        order_no="CO202606150001",
        owner_id=user.id,
        customer_name="已开票学员",
        phone="13800138001",
        product_id=product.id,
        product_name=product.product_name,
        certificate_id=certificate.id,
        certificate_name=certificate.certificate_name,
        channel_id=channel.id,
        amount=1280.0,
        paid_amount=1280.0,
        payment_status="PAID",
        status="PAID",
        invoice_status="NOT_INVOICED",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    uninvoiced_order = COrder(
        order_no="CO202606150002",
        owner_id=user.id,
        customer_name="未开票学员",
        phone="13800138002",
        product_id=product.id,
        product_name=product.product_name,
        certificate_id=certificate.id,
        certificate_name=certificate.certificate_name,
        amount=1280.0,
        paid_amount=1280.0,
        payment_status="PAID",
        status="PAID",
        invoice_status="NOT_INVOICED",
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add_all([channel, invoiced_order, uninvoiced_order])
    db_session.flush()
    invoice_request = FinanceInvoiceApprovalRequest(
        request_no="IR202606150001",
        application_mode="SINGLE",
        source_type="C_ORDER",
        invoice_title="已开票学员",
        title_type="PERSONAL",
        invoice_type="NORMAL",
        received_amount=1280.0,
        issued_amount=1280.0,
        approving_amount=0.0,
        available_amount=0.0,
        requested_amount=1280.0,
        advance_invoice=False,
        advance_amount=0.0,
        approval_status="APPROVED",
        order_id=invoiced_order.id,
        owner_id=user.id,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    invoice_application = FinanceInvoiceApplication(
        application_no="FA202606150001",
        request_id=1,
        application_mode="SINGLE",
        source_type="C_ORDER",
        source_table="c_orders",
        source_id=invoiced_order.id,
        source_no=invoiced_order.order_no,
        order_id=invoiced_order.id,
        invoice_title="已开票学员",
        title_type="PERSONAL",
        person_id_no="110101199001011234",
        invoice_type="NORMAL",
        invoice_amount=1280.0,
        issued_amount=1280.0,
        status="ISSUED",
        owner_id=user.id,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add_all([invoice_request, invoice_application])
    db_session.flush()
    db_session.add(
        FinanceInvoiceApplicationItem(
            application_id=invoice_application.id,
            item_type="C_ORDER",
            source_table="c_orders",
            source_id=invoiced_order.id,
            source_no=invoiced_order.order_no,
            order_id=invoiced_order.id,
            order_no=invoiced_order.order_no,
            invoice_amount=1280.0,
            issued_amount=1280.0,
            red_flushed_amount=0.0,
            is_deleted=False,
            created_by=user.id,
            updated_by=user.id,
        )
    )
    db_session.commit()

    channel_items, channel_total, _ = list_c_orders(db_session, user, channel_id=channel.id)
    assert channel_total == 1
    assert [item["orderNo"] for item in channel_items] == [invoiced_order.order_no]

    has_invoice_items, has_invoice_total, _ = list_c_orders(db_session, user, has_invoice=True)
    assert has_invoice_total == 1
    assert [item["orderNo"] for item in has_invoice_items] == [invoiced_order.order_no]

    no_invoice_items, no_invoice_total, _ = list_c_orders(db_session, user, has_invoice=False)
    assert no_invoice_total == 1
    assert [item["orderNo"] for item in no_invoice_items] == [uninvoiced_order.order_no]


def test_student_order_list_excludes_pending_pay_and_includes_effective_statuses(db_session) -> None:
    """Verify the education order list only includes orders that have taken effect."""
    user = _seed_user(db_session)
    certificate, product = _seed_certificate_product(db_session)
    student = Student(
        student_no="STU202605290001",
        student_name="李四",
        phone="13900139000",
        id_card_no="510202198210134737",
        gender="1",
        student_status="ACTIVE",
        order_count=1,
        owner_id=user.id,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    db_session.add(student)
    db_session.flush()
    pending_order = COrder(
        order_no="CO202605290001",
        student_id=student.id,
        owner_id=user.id,
        teacher_id=user.id,
        customer_name=student.student_name,
        phone=student.phone,
        product_id=product.id,
        product_name=product.product_name,
        certificate_id=certificate.id,
        certificate_name=certificate.certificate_name,
        amount=1280.0,
        paid_amount=0.0,
        payment_status="UNPAID",
        status="PENDING_PAY",
        service_first=False,
        service_first_approval_status=None,
        order_effect_status="VALID",
        refund_status=None,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    effective_order = COrder(
        order_no="CO202605290002",
        student_id=student.id,
        owner_id=user.id,
        teacher_id=user.id,
        customer_name=student.student_name,
        phone=student.phone,
        product_id=product.id,
        product_name=product.product_name,
        certificate_id=certificate.id,
        certificate_name=certificate.certificate_name,
        amount=1280.0,
        paid_amount=0.0,
        payment_status="UNPAID",
        status="EFFECTIVE_PENDING_PAYMENT",
        service_first=True,
        service_first_approval_status="APPROVED",
        service_first_approved_at=datetime(2026, 5, 20, 10, 0, tzinfo=UTC),
        order_effect_status="VALID",
        refund_status=None,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
    )
    legacy_free_service_order = COrder(
        order_no="CO202605290003",
        student_id=student.id,
        owner_id=user.id,
        teacher_id=user.id,
        customer_name=student.student_name,
        phone=student.phone,
        product_id=product.id,
        product_name=product.product_name,
        certificate_id=certificate.id,
        certificate_name=certificate.certificate_name,
        amount=0.0,
        paid_amount=0.0,
        payment_status="FREE_SERVICE",
        status="FREE_SERVICE",
        source_type="legacy_student",
        source_id=1003,
        legacy_student_id=1003,
        free_service_approval_status=None,
        order_effect_status="VALID",
        refund_status=None,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
        created_at=datetime(2026, 5, 22, 9, 0, tzinfo=UTC),
        updated_at=datetime(2026, 5, 28, 9, 0, tzinfo=UTC),
    )
    legacy_paid_order = COrder(
        order_no="CO202605290004",
        student_id=student.id,
        owner_id=user.id,
        teacher_id=user.id,
        customer_name=student.student_name,
        phone=student.phone,
        product_id=product.id,
        product_name=product.product_name,
        certificate_id=certificate.id,
        certificate_name=certificate.certificate_name,
        amount=1280.0,
        paid_amount=1280.0,
        payment_status="PAID",
        status="PAID",
        source_type="legacy_student",
        source_id=1004,
        legacy_student_id=1004,
        paid_at="2026-05-10T10:00:00",
        order_effect_status="VALID",
        refund_status=None,
        is_deleted=False,
        created_by=user.id,
        updated_by=user.id,
        created_at=datetime(2026, 5, 23, 9, 0, tzinfo=UTC),
        updated_at=datetime(2026, 5, 28, 9, 0, tzinfo=UTC),
    )
    db_session.add_all([pending_order, effective_order, legacy_free_service_order, legacy_paid_order])
    db_session.commit()

    items, total, stats = list_student_orders(db_session, user)

    assert total == 3
    assert stats["total"] == 3
    order_nos = {item["orderNo"] for item in items}
    assert pending_order.order_no not in order_nos
    assert effective_order.order_no in order_nos
    assert legacy_free_service_order.order_no in order_nos
    assert legacy_paid_order.order_no in order_nos
    legacy_paid_item = next(item for item in items if item["orderNo"] == legacy_paid_order.order_no)
    assert legacy_paid_item["effectiveAt"].startswith("2026-05-23")
    assert legacy_paid_item["customerName"] == legacy_paid_order.customer_name
    assert legacy_paid_item["refundedAmount"] == 0
    assert legacy_paid_item["availableInvoiceAmount"] == legacy_paid_item["paidAmount"]
    assert legacy_paid_item["hasActiveProductChange"] is False
    assert legacy_paid_item["latestApproval"] is None

    filtered_items, filtered_total, _ = list_student_orders(db_session, user, effective_start="2026-05-21")
    filtered_order_nos = {item["orderNo"] for item in filtered_items}
    assert filtered_total == 2
    assert filtered_order_nos == {legacy_free_service_order.order_no, legacy_paid_order.order_no}

    paid_time_items, paid_time_total, _ = list_student_orders(db_session, user, effective_end="2026-05-21")
    assert paid_time_total == 1
    assert paid_time_items[0]["orderNo"] == effective_order.order_no

    teacher_filtered_items, teacher_filtered_total, _ = list_student_orders(db_session, user, teacher_id=user.id)
    assert teacher_filtered_total == 3
    assert {item["orderNo"] for item in teacher_filtered_items} == {
        effective_order.order_no,
        legacy_free_service_order.order_no,
        legacy_paid_order.order_no,
    }
