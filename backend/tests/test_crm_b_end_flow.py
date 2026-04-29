import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models.approval  # noqa: F401
from app.db.base import Base
from app.models.auth import UnifiedRole, UnifiedUser, UnifiedUserRole
from app.models.business import BiddingLibrary, Contract, OpportunityBidding
from app.schemas.crm import (
    BiddingLibraryFromBiddingRequest,
    ContractCreateRequest,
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
)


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
    for stage in ["requirement_analysis", "proposal_quote", "commercial_negotiation", "won"]:
        change_opportunity_stage(
            db_session,
            opportunity_id,
            OpportunityStageChangeRequest(toStage=stage, changeReason=f"推进到{stage}"),
            user,
        )


def test_b_end_flow_with_bidding_contract_project_delivery(db_session) -> None:
    """Verify enterprise to delivery closure with bidding, contract and library sync."""
    user = _seed_user(db_session)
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
            contractNo="HT-2026-001",
            contractName="2026年度消防培训服务合同",
            contractType="培训合同",
            enterpriseId=enterprise.id,
            amount=498000,
            paidAmount=0,
            currency="CNY",
            status="ACTIVE",
            ownerId=user.id,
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

    assert db_session.query(OpportunityBidding).count() == 0
    assert db_session.query(BiddingLibrary).count() == 0
    assert db_session.query(Contract).count() == 0
    assert get_enterprise_detail(db_session, enterprise.id, user)["summary"]["wonOpportunityCount"] == 1
