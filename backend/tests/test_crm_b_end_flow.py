import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models.approval  # noqa: F401
from app.core.exceptions import AppError
from app.db.base import Base
from app.models.auth import UnifiedRole, UnifiedUser, UnifiedUserRole
from app.models.business import BiddingLibrary, COrder, Contract, Customer, OpportunityBidding, Student, SystemOrderChannelProductPrice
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
from app.services.crm_c import confirm_c_deal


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
    db_session.add_all([role, user, UnifiedUserRole(user_id=1, role_id=1)])
    db_session.commit()
    return user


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
    assert channel.source_type == "B_CONTRACT"
    assert channel.channel_type == "B_CONTRACT"
    assert channel.status == "ACTIVE"
    assert channel_price.product_id == product.id
    assert float(channel_price.base_price) == 1180
    assert refreshed_detail["channel"]["id"] == channel.id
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
            CConfirmDealRequest.model_validate(
                {
                    "sourceType": "customer",
                    "sourceId": customer.id,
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

    assert exc_info.value.code == "CRM-C-DEAL-STUDENT-CONFLICT-001"
    assert exc_info.value.message == f"该学员已经存在有效的{certificate.certificate_name}订单"

    assert db_session.query(OpportunityBidding).count() == 0
    assert db_session.query(BiddingLibrary).count() == 0
    assert db_session.query(Contract).count() == 0
    assert get_enterprise_detail(db_session, enterprise.id, user)["summary"]["wonOpportunityCount"] == 1
