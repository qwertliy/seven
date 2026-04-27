from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user, require_permission
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.models.business import EnterpriseContact
from app.schemas.crm import (
    BiddingLibraryCreateRequest,
    BiddingLibraryFromBiddingRequest,
    BiddingLibraryUpdateRequest,
    ContractCreateRequest,
    ContractUpdateRequest,
    EnterpriseContactCreateRequest,
    EnterpriseContactUpdateRequest,
    EnterpriseCreateRequest,
    EnterpriseUpdateRequest,
    FollowRecordCreateRequest,
    OpportunityBiddingCreateRequest,
    OpportunityBiddingUpdateRequest,
    OpportunityContactCreateRequest,
    OpportunityContactUpdateRequest,
    OpportunityCreateRequest,
    OpportunityStageChangeRequest,
    OpportunityUpdateRequest,
    ProjectCreateRequest,
    ProjectStageChangeRequest,
    ProjectUpdateRequest,
)
from app.services.crm import (
    create_bidding_library,
    create_bidding_library_from_bidding,
    create_contract,
    create_enterprise,
    create_enterprise_contact,
    create_opportunity,
    create_opportunity_bidding,
    create_opportunity_contact,
    create_opportunity_follow_record,
    create_project,
    create_project_follow_record,
    get_enterprise_detail,
    get_bidding_detail,
    get_opportunity_detail,
    get_project_detail,
    list_contact_options,
    list_bidding_library,
    list_biddings,
    list_contracts,
    list_crm_meta_options,
    list_enterprise_options,
    list_enterprises,
    list_opportunities,
    list_projects,
    serialize_enterprise,
    serialize_enterprise_contact,
    serialize_follow_record,
    serialize_bidding_library,
    serialize_contract,
    serialize_opportunity,
    serialize_opportunity_bidding,
    serialize_opportunity_contact,
    serialize_project,
    update_enterprise,
    update_enterprise_contact,
    update_bidding_library,
    update_contract,
    update_opportunity,
    update_opportunity_bidding,
    update_opportunity_contact,
    update_project,
    change_opportunity_stage,
    change_project_stage,
)

router = APIRouter()


@router.get("/crm/meta-options")
def get_crm_meta_options(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Return shared CRM form options."""
    return success_response(list_crm_meta_options(db, current_user), get_request_id())


@router.get("/crm/enterprises/options")
def get_enterprise_options(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Return enterprise options for CRM selectors."""
    return success_response(list_enterprise_options(db, current_user), get_request_id())


@router.get("/crm/contacts/options")
def get_contact_options(
    enterprise_id: int = Query(alias="enterpriseId"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Return contact options scoped to one enterprise."""
    return success_response(list_contact_options(db, enterprise_id, current_user), get_request_id())


@router.get("/crm/enterprises")
def list_enterprises_route(
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    owner_id: int | None = Query(default=None, alias="ownerId"),
    city: str | None = Query(default=None),
    industry: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:enterprise")),
):
    """List enterprise records with pagination."""
    items, total, stats = list_enterprises(
        db,
        current_user=current_user,
        keyword=keyword,
        status=status,
        owner_id=owner_id,
        city=city,
        industry=industry,
        page=page,
        page_size=page_size,
    )
    return success_response(
        {"items": items, "page": page, "pageSize": page_size, "total": total, "stats": stats},
        get_request_id(),
    )


@router.post("/crm/enterprises")
def create_enterprise_route(
    payload: EnterpriseCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:enterprise:create")),
):
    """Create one enterprise record."""
    item = create_enterprise(db, payload, current_user)
    return success_response(serialize_enterprise(item), get_request_id(), status_code=201)


@router.put("/crm/enterprises/{enterprise_id}")
def update_enterprise_route(
    enterprise_id: int,
    payload: EnterpriseUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:enterprise:update")),
):
    """Update one enterprise record."""
    item = update_enterprise(db, enterprise_id, payload, current_user)
    return success_response(serialize_enterprise(item), get_request_id())


@router.get("/crm/enterprises/{enterprise_id}")
def get_enterprise_detail_route(
    enterprise_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:enterprise")),
):
    """Fetch one enterprise detail payload."""
    return success_response(get_enterprise_detail(db, enterprise_id, current_user), get_request_id())


@router.post("/crm/contacts")
def create_enterprise_contact_route(
    payload: EnterpriseContactCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:enterprise:update")),
):
    """Create one enterprise contact."""
    item = create_enterprise_contact(db, payload, current_user)
    return success_response(serialize_enterprise_contact(item), get_request_id(), status_code=201)


@router.put("/crm/contacts/{contact_id}")
def update_enterprise_contact_route(
    contact_id: int,
    payload: EnterpriseContactUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:enterprise:update")),
):
    """Update one enterprise contact."""
    item = update_enterprise_contact(db, contact_id, payload, current_user)
    return success_response(serialize_enterprise_contact(item), get_request_id())


@router.get("/crm/opportunities")
def list_opportunities_route(
    keyword: str | None = Query(default=None),
    stage: str | None = Query(default=None),
    opportunity_type: str | None = Query(default=None, alias="opportunityType"),
    owner_id: int | None = Query(default=None, alias="ownerId"),
    enterprise_id: int | None = Query(default=None, alias="enterpriseId"),
    need_bidding: bool | None = Query(default=None, alias="needBidding"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:opportunity")),
):
    """List opportunity records with stage summaries."""
    items, total, stats, stage_summary = list_opportunities(
        db,
        current_user=current_user,
        keyword=keyword,
        stage=stage,
        opportunity_type=opportunity_type,
        owner_id=owner_id,
        enterprise_id=enterprise_id,
        need_bidding=need_bidding,
        page=page,
        page_size=page_size,
    )
    return success_response(
        {
            "items": items,
            "page": page,
            "pageSize": page_size,
            "total": total,
            "stats": stats,
            "stageSummary": stage_summary,
        },
        get_request_id(),
    )


@router.post("/crm/opportunities")
def create_opportunity_route(
    payload: OpportunityCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:opportunity:create")),
):
    """Create one opportunity."""
    item = create_opportunity(db, payload, current_user)
    return success_response(serialize_opportunity(item), get_request_id(), status_code=201)


@router.put("/crm/opportunities/{opportunity_id}")
def update_opportunity_route(
    opportunity_id: int,
    payload: OpportunityUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:opportunity:update")),
):
    """Update one opportunity."""
    item = update_opportunity(db, opportunity_id, payload, current_user)
    return success_response(serialize_opportunity(item), get_request_id())


@router.get("/crm/opportunities/{opportunity_id}")
def get_opportunity_detail_route(
    opportunity_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:opportunity")),
):
    """Fetch one opportunity detail payload."""
    return success_response(get_opportunity_detail(db, opportunity_id, current_user), get_request_id())


@router.post("/crm/opportunities/{opportunity_id}/change-stage")
def change_opportunity_stage_route(
    opportunity_id: int,
    payload: OpportunityStageChangeRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:opportunity:change-stage")),
):
    """Change one opportunity stage."""
    item = change_opportunity_stage(db, opportunity_id, payload, current_user)
    return success_response(serialize_opportunity(item), get_request_id())


@router.post("/crm/opportunities/{opportunity_id}/follow-records")
def create_opportunity_follow_record_route(
    opportunity_id: int,
    payload: FollowRecordCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:follow:create")),
):
    """Create one opportunity follow record."""
    item = create_opportunity_follow_record(db, opportunity_id, payload, current_user)
    return success_response(serialize_follow_record(item), get_request_id(), status_code=201)


@router.post("/crm/opportunities/{opportunity_id}/contacts")
def create_opportunity_contact_route(
    opportunity_id: int,
    payload: OpportunityContactCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:opportunity:update")),
):
    """Create one opportunity key contact."""
    item = create_opportunity_contact(db, opportunity_id, payload, current_user)
    contact = (
        db.query(EnterpriseContact)
        .filter(EnterpriseContact.id == item.contact_id, EnterpriseContact.is_deleted.is_(False))
        .first()
    )
    return success_response(serialize_opportunity_contact(item, contact), get_request_id(), status_code=201)


@router.put("/crm/opportunity-contacts/{opportunity_contact_id}")
def update_opportunity_contact_route(
    opportunity_contact_id: int,
    payload: OpportunityContactUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:opportunity:update")),
):
    """Update one opportunity key contact."""
    item = update_opportunity_contact(db, opportunity_contact_id, payload, current_user)
    contact = (
        db.query(EnterpriseContact)
        .filter(EnterpriseContact.id == item.contact_id, EnterpriseContact.is_deleted.is_(False))
        .first()
    )
    return success_response(serialize_opportunity_contact(item, contact), get_request_id())


@router.post("/crm/opportunities/{opportunity_id}/biddings")
def create_opportunity_bidding_route(
    opportunity_id: int,
    payload: OpportunityBiddingCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:opportunity:update")),
):
    """Create one opportunity bidding record."""
    item = create_opportunity_bidding(db, opportunity_id, payload, current_user)
    return success_response(serialize_opportunity_bidding(item), get_request_id(), status_code=201)


@router.put("/crm/biddings/{bidding_id}")
def update_opportunity_bidding_route(
    bidding_id: int,
    payload: OpportunityBiddingUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:opportunity:update")),
):
    """Update one opportunity bidding record."""
    item = update_opportunity_bidding(db, bidding_id, payload, current_user)
    return success_response(serialize_opportunity_bidding(item), get_request_id())


@router.get("/crm/biddings/{bidding_id}")
def get_bidding_detail_route(
    bidding_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:bidding")),
):
    """Fetch one bidding detail payload."""
    return success_response(get_bidding_detail(db, bidding_id, current_user), get_request_id())


@router.get("/crm/biddings")
def list_biddings_route(
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    bidding_type: str | None = Query(default=None, alias="biddingType"),
    bid_deadline: str | None = Query(default=None, alias="bidDeadline"),
    owner_id: int | None = Query(default=None, alias="ownerId"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:bidding")),
):
    """List bidding records."""
    items, total, stats = list_biddings(
        db,
        current_user=current_user,
        keyword=keyword,
        status=status,
        bidding_type=bidding_type,
        bid_deadline=bid_deadline,
        owner_id=owner_id,
        page=page,
        page_size=page_size,
    )
    return success_response(
        {"items": items, "page": page, "pageSize": page_size, "total": total, "stats": stats},
        get_request_id(),
    )


@router.post("/crm/biddings/{bidding_id}/sync-library")
def sync_bidding_to_library_route(
    bidding_id: int,
    payload: BiddingLibraryFromBiddingRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:bidding-library:create")),
):
    """Create or update a bidding library record from one bidding."""
    item = create_bidding_library_from_bidding(db, bidding_id, payload, current_user)
    return success_response(serialize_bidding_library(item), get_request_id(), status_code=201)


@router.get("/crm/bidding-library")
def list_bidding_library_route(
    keyword: str | None = Query(default=None),
    bidding_cycle: str | None = Query(default=None, alias="biddingCycle"),
    project_type: str | None = Query(default=None, alias="projectType"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:bidding-library")),
):
    """List bidding library records."""
    items, total, stats, reminders = list_bidding_library(
        db,
        current_user=current_user,
        keyword=keyword,
        bidding_cycle=bidding_cycle,
        project_type=project_type,
        page=page,
        page_size=page_size,
    )
    return success_response(
        {
            "items": items,
            "page": page,
            "pageSize": page_size,
            "total": total,
            "stats": stats,
            "reminders": reminders,
        },
        get_request_id(),
    )


@router.post("/crm/bidding-library")
def create_bidding_library_route(
    payload: BiddingLibraryCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:bidding-library:create")),
):
    """Create one bidding library record."""
    item = create_bidding_library(db, payload, current_user)
    return success_response(serialize_bidding_library(item), get_request_id(), status_code=201)


@router.put("/crm/bidding-library/{bidding_library_id}")
def update_bidding_library_route(
    bidding_library_id: int,
    payload: BiddingLibraryUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:bidding-library:update")),
):
    """Update one bidding library record."""
    item = update_bidding_library(db, bidding_library_id, payload, current_user)
    return success_response(serialize_bidding_library(item), get_request_id())


@router.get("/crm/contracts")
def list_contracts_route(
    keyword: str | None = Query(default=None),
    status: str | None = Query(default=None),
    contract_type: str | None = Query(default=None, alias="contractType"),
    sign_date: str | None = Query(default=None, alias="signDate"),
    owner_id: int | None = Query(default=None, alias="ownerId"),
    enterprise_id: int | None = Query(default=None, alias="enterpriseId"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:contract")),
):
    """List contract records."""
    items, total, stats = list_contracts(
        db,
        current_user=current_user,
        keyword=keyword,
        status=status,
        contract_type=contract_type,
        sign_date=sign_date,
        owner_id=owner_id,
        enterprise_id=enterprise_id,
        page=page,
        page_size=page_size,
    )
    return success_response(
        {"items": items, "page": page, "pageSize": page_size, "total": total, "stats": stats},
        get_request_id(),
    )


@router.post("/crm/contracts")
def create_contract_route(
    payload: ContractCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:contract:create")),
):
    """Create one contract."""
    item = create_contract(db, payload, current_user)
    return success_response(serialize_contract(item), get_request_id(), status_code=201)


@router.put("/crm/contracts/{contract_id}")
def update_contract_route(
    contract_id: int,
    payload: ContractUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:contract:update")),
):
    """Update one contract."""
    item = update_contract(db, contract_id, payload, current_user)
    return success_response(serialize_contract(item), get_request_id())


@router.get("/crm/projects")
def list_projects_route(
    keyword: str | None = Query(default=None),
    project_stage: str | None = Query(default=None, alias="projectStage"),
    project_type: str | None = Query(default=None, alias="projectType"),
    created_date: str | None = Query(default=None, alias="createdDate"),
    owner_id: int | None = Query(default=None, alias="ownerId"),
    enterprise_id: int | None = Query(default=None, alias="enterpriseId"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100, alias="pageSize"),
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:project")),
):
    """List project records with stage summaries."""
    items, total, stats, stage_summary = list_projects(
        db,
        current_user=current_user,
        keyword=keyword,
        project_stage=project_stage,
        project_type=project_type,
        created_date=created_date,
        owner_id=owner_id,
        enterprise_id=enterprise_id,
        page=page,
        page_size=page_size,
    )
    return success_response(
        {
            "items": items,
            "page": page,
            "pageSize": page_size,
            "total": total,
            "stats": stats,
            "stageSummary": stage_summary,
        },
        get_request_id(),
    )


@router.post("/crm/projects")
def create_project_route(
    payload: ProjectCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:project:create")),
):
    """Create one project."""
    item = create_project(db, payload, current_user)
    return success_response(serialize_project(item), get_request_id(), status_code=201)


@router.put("/crm/projects/{project_id}")
def update_project_route(
    project_id: int,
    payload: ProjectUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:project:update")),
):
    """Update one project."""
    item = update_project(db, project_id, payload, current_user)
    return success_response(serialize_project(item), get_request_id())


@router.get("/crm/projects/{project_id}")
def get_project_detail_route(
    project_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:project")),
):
    """Fetch one project detail payload."""
    return success_response(get_project_detail(db, project_id, current_user), get_request_id())


@router.post("/crm/projects/{project_id}/change-stage")
def change_project_stage_route(
    project_id: int,
    payload: ProjectStageChangeRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:project:change-stage")),
):
    """Change one project stage."""
    item = change_project_stage(db, project_id, payload, current_user)
    return success_response(serialize_project(item), get_request_id())


@router.post("/crm/projects/{project_id}/follow-records")
def create_project_follow_record_route(
    project_id: int,
    payload: FollowRecordCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("crm:follow:create")),
):
    """Create one project follow record."""
    item = create_project_follow_record(db, project_id, payload, current_user)
    return success_response(serialize_follow_record(item), get_request_id(), status_code=201)
