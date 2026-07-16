from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import String, cast, func, or_
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.operation_audit import set_audit_content, set_audit_diff, set_audit_target
from app.models.auth import UnifiedUser
from app.models.business import (
    BiddingLibrary,
    COrder,
    Contract,
    ContractEntity,
    ContractProduct,
    EnterpriseContact,
    EnterpriseCustomer,
    FollowRecord,
    Opportunity,
    OpportunityBidding,
    OpportunityContact,
    OpportunityIntelligenceRecord,
    OpportunityProjectRelation,
    Project,
    Student,
    SystemOrderChannel,
    SystemOrderChannelProductPrice,
)
from app.models.product import CourseProduct
from app.models.approval import ApprovalInstance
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
    OpportunityIntelligenceRecordCreateRequest,
    OpportunityIntelligenceRecordUpdateRequest,
    OpportunityStageChangeRequest,
    OpportunityUpdateRequest,
    ProjectCreateRequest,
    ProjectStageChangeRequest,
    ProjectUpdateRequest,
)
from app.services.data_scope import resolve_data_scope
from app.services.approval_engine import trigger_contract_auto_submit


OPPORTUNITY_STAGE_OPTIONS = [
    {"code": "initial_contact", "label": "初步接触"},
    {"code": "requirement_analysis", "label": "需求确认"},
    {"code": "proposal_quote", "label": "方案报价"},
    {"code": "bidding", "label": "招投标"},
    {"code": "commercial_negotiation", "label": "商务谈判"},
    {"code": "won", "label": "赢单"},
    {"code": "lost", "label": "输单"},
]

PROJECT_STAGE_OPTIONS = [
    {"code": "project_init", "label": "项目立项"},
    {"code": "preparation", "label": "启动准备"},
    {"code": "delivery_execution", "label": "交付执行"},
    {"code": "stage_acceptance", "label": "阶段验收"},
    {"code": "project_closure", "label": "项目结项"},
    {"code": "terminated", "label": "已终止"},
]

APPROVAL_ACTION_LABELS = {
    "SUBMIT": "提交审批",
    "AUTO_SUBMIT": "自动提交审批",
    "AUTO_APPROVE": "自动通过",
    "APPROVE": "审批通过",
    "REJECT": "审批驳回",
    "TRANSFER": "审批转交",
    "CANCEL": "撤回审批",
    "SYNC_FEISHU": "同步飞书",
    "SYNC_FEISHU_FAILED": "同步飞书失败",
}

BIDDING_STATUS_OPTIONS = [
    {"code": "PENDING", "label": "准备中"},
    {"code": "SUBMITTED", "label": "已投标"},
    {"code": "WON", "label": "已中标"},
    {"code": "LOST", "label": "未中标"},
    {"code": "ABANDONED", "label": "已放弃"},
]

BIDDING_LIBRARY_CYCLE_OPTIONS = [
    {"code": "yearly", "label": "每年"},
    {"code": "biyearly", "label": "每半年"},
    {"code": "every_two_years", "label": "每两年"},
    {"code": "irregular", "label": "不定期"},
]

CONTRACT_STATUS_OPTIONS = [
    {"code": "DRAFT", "label": "草稿"},
    {"code": "PENDING_REVIEW", "label": "待审批"},
    {"code": "APPROVED", "label": "已审批"},
    {"code": "ACTIVE", "label": "生效中"},
    {"code": "COMPLETED", "label": "已完成"},
    {"code": "ARCHIVED", "label": "已归档"},
    {"code": "TERMINATED", "label": "已终止"},
    {"code": "VOID", "label": "已作废"},
]

PROJECT_STAGE_TRANSITIONS = {
    "project_init": {"preparation", "terminated"},
    "preparation": {"delivery_execution", "terminated"},
    "delivery_execution": {"stage_acceptance", "terminated"},
    "stage_acceptance": {"project_closure", "terminated"},
    "project_closure": set(),
    "terminated": set(),
}

CRM_SCOPE_MODULES = {
    "enterprise": "crm:enterprise",
    "opportunity": "crm:opportunity",
    "project": "crm:project",
    "contract": "crm:contract",
    "bidding": "crm:bidding",
    "bidding_library": "crm:bidding-library",
}


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _normalize_text(value: str | None) -> str | None:
    """Return stripped text or None for blank values."""
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def _generate_contract_no(db: Session) -> str:
    """Generate one readable B-end contract number."""
    today = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%Y%m%d")
    like_pattern = f"HT{today}%"
    count = db.query(Contract.id).filter(Contract.contract_no.like(like_pattern)).count()
    while True:
        count += 1
        candidate = f"HT{today}{count:04d}"
        exists = (
            db.query(Contract.id)
            .filter(Contract.contract_no == candidate, Contract.is_deleted.is_(False))
            .first()
        )
        if exists is None:
            return candidate


def _generate_b_contract_channel_code(db: Session, contract_id: int) -> str:
    """Generate one stable channel code for a B-end contract."""
    candidate = f"QDBCB{contract_id:06d}"
    exists = db.query(SystemOrderChannel.id).filter(SystemOrderChannel.channel_code == candidate).first()
    if exists is None:
        return candidate
    like_pattern = "QDBCB%"
    count = db.query(SystemOrderChannel.id).filter(SystemOrderChannel.channel_code.like(like_pattern)).count()
    while True:
        count += 1
        candidate = f"QDBCB{count:06d}"
        exists = db.query(SystemOrderChannel.id).filter(SystemOrderChannel.channel_code == candidate).first()
        if exists is None:
            return candidate


def _generate_contract_entity_code(db: Session, entity_type: str) -> str:
    """Generate one readable contract entity code."""
    prefix_map = {
        "ENTERPRISE": "QDSJENT",
        "SOCIAL_ORGANIZATION": "QDSJSO",
        "INDIVIDUAL": "QDSJIND",
    }
    prefix = prefix_map.get((entity_type or "").upper(), "QDSJGEN")
    count = db.query(ContractEntity.id).filter(ContractEntity.entity_code.like(f"{prefix}%")).count()
    while True:
        count += 1
        candidate = f"{prefix}{count:06d}"
        exists = db.query(ContractEntity.id).filter(ContractEntity.entity_code == candidate).first()
        if exists is None:
            return candidate


def _generate_contract_entity_channel_code(db: Session, entity: ContractEntity) -> str:
    """Generate one channel code for a signed contract entity."""
    prefix_map = {
        "ENTERPRISE": "QDENTC",
        "SOCIAL_ORGANIZATION": "QDSOC",
        "INDIVIDUAL": "QDINDC",
    }
    prefix = prefix_map.get((entity.entity_type or "").upper(), "QDGENC")
    candidate = f"{prefix}{entity.id:06d}"
    exists = db.query(SystemOrderChannel.id).filter(SystemOrderChannel.channel_code == candidate).first()
    if exists is None:
        return candidate
    count = db.query(SystemOrderChannel.id).filter(SystemOrderChannel.channel_code.like(f"{prefix}%")).count()
    while True:
        count += 1
        candidate = f"{prefix}{count:06d}"
        exists = db.query(SystemOrderChannel.id).filter(SystemOrderChannel.channel_code == candidate).first()
        if exists is None:
            return candidate


def _normalize_region_codes(value: list[str] | None) -> list[str] | None:
    """Normalize region code path values for JSON storage."""
    if not value:
        return None
    codes = [str(item).strip() for item in value if str(item).strip()]
    return codes or None


def _normalize_list(items: list | None) -> list:
    return items or []


def _as_float(value: object | None) -> float | None:
    if value is None:
        return None
    return float(value)


def _serialize_timestamp(value: object | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _stage_label(options: list[dict[str, str]], code: str | None) -> str | None:
    if code is None:
        return None
    mapping = {item["code"]: item["label"] for item in options}
    return mapping.get(code)


def _get_stage_label_by_biz_type(biz_type: str, stage_code: str | None) -> str:
    """Return localized stage label for one business type."""
    if stage_code is None:
        return "-"
    if biz_type == "project":
        return _stage_label(PROJECT_STAGE_OPTIONS, stage_code) or stage_code
    return _stage_label(OPPORTUNITY_STAGE_OPTIONS, stage_code) or stage_code


def _get_user_profile_map(db: Session, user_ids: set[int]) -> dict[int, dict[str, str | None]]:
    if not user_ids:
        return {}
    rows = (
        db.query(UnifiedUser.id, UnifiedUser.real_name, UnifiedUser.avatar)
        .filter(UnifiedUser.id.in_(user_ids), UnifiedUser.is_deleted.is_(False))
        .all()
    )
    return {
        item[0]: {
            "name": item[1],
            "avatar": item[2],
        }
        for item in rows
    }


def _get_scope_user_ids(
    db: Session,
    current_user: UnifiedUser,
    module: str,
) -> tuple[dict, set[int] | None]:
    """Resolve one module data scope into a visible user-id set when needed."""
    scope = resolve_data_scope(db, current_user, module)
    if scope["type"] == "ALL":
        return scope, None
    if scope["type"] == "NONE":
        return scope, set()
    if scope["type"] == "SELF":
        return scope, {current_user.id}

    dept_ids = scope.get("deptIds", [])
    if not dept_ids:
        return scope, set()
    user_ids = {
        row[0]
        for row in db.query(UnifiedUser.id)
        .filter(
            UnifiedUser.department_id.in_(dept_ids),
            UnifiedUser.is_deleted.is_(False),
            UnifiedUser.status == "ACTIVE",
        )
        .all()
    }
    return scope, user_ids


def _apply_owner_scope_filter(query, owner_column, visible_user_ids: set[int] | None):
    """Apply one owner-based data-scope filter to the current query."""
    if visible_user_ids is None:
        return query
    if not visible_user_ids:
        return query.filter(owner_column.in_([-1]))
    return query.filter(owner_column.in_(sorted(visible_user_ids)))


def _apply_related_user_scope_filter(
    query,
    owner_column,
    created_by_column,
    visible_user_ids: set[int] | None,
):
    """Apply one related-user scope filter using owner or creator."""
    if visible_user_ids is None:
        return query
    if not visible_user_ids:
        return query.filter(owner_column.in_([-1]))
    sorted_ids = sorted(visible_user_ids)
    return query.filter(or_(owner_column.in_(sorted_ids), created_by_column.in_(sorted_ids)))


def _apply_contract_scope_filter(query, visible_user_ids: set[int] | None):
    """Apply one contract scope filter using related users."""
    if visible_user_ids is None:
        return query
    if not visible_user_ids:
        return query.filter(Contract.id.in_([-1]))
    sorted_ids = sorted(visible_user_ids)
    return query.filter(or_(Contract.owner_id.in_(sorted_ids), Contract.created_by.in_(sorted_ids)))


def _assert_record_access(
    *,
    db: Session,
    current_user: UnifiedUser,
    module: str,
    owner_id: int | None = None,
    fallback_user_id: int | None = None,
) -> None:
    """Validate whether the current user can access one CRM record."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, module)
    if visible_user_ids is None:
        return
    candidate_ids = {user_id for user_id in [owner_id, fallback_user_id] if user_id is not None}
    if candidate_ids & visible_user_ids:
        return
    raise AppError("AUTH-FORBIDDEN-003", "当前数据无权限访问", 403)


def _get_enterprise_or_404(db: Session, enterprise_id: int) -> EnterpriseCustomer:
    item = (
        db.query(EnterpriseCustomer)
        .filter(
            EnterpriseCustomer.id == enterprise_id,
            EnterpriseCustomer.is_deleted.is_(False),
        )
        .first()
    )
    if item is None:
        raise AppError("CRM-ENTERPRISE-NOT_FOUND-001", "企业不存在", 404)
    return item


def _get_contact_or_404(db: Session, contact_id: int) -> EnterpriseContact:
    item = (
        db.query(EnterpriseContact)
        .filter(EnterpriseContact.id == contact_id, EnterpriseContact.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("CRM-CONTACT-NOT_FOUND-001", "联系人不存在", 404)
    return item


def _get_opportunity_or_404(db: Session, opportunity_id: int) -> Opportunity:
    item = (
        db.query(Opportunity)
        .filter(Opportunity.id == opportunity_id, Opportunity.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("CRM-OPPORTUNITY-NOT_FOUND-001", "商机不存在", 404)
    return item


def _get_project_or_404(db: Session, project_id: int) -> Project:
    item = (
        db.query(Project)
        .filter(Project.id == project_id, Project.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("CRM-PROJECT-NOT_FOUND-001", "项目不存在", 404)
    return item


def _get_contract_or_404(db: Session, contract_id: int) -> Contract:
    item = (
        db.query(Contract)
        .filter(Contract.id == contract_id, Contract.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("CRM-CONTRACT-NOT_FOUND-001", "合同不存在", 404)
    return item


def _get_bidding_or_404(db: Session, bidding_id: int) -> OpportunityBidding:
    """Return one bidding record or raise a business error."""
    item = db.query(OpportunityBidding).filter(OpportunityBidding.id == bidding_id).first()
    if item is None:
        raise AppError("CRM-BIDDING-NOT_FOUND-001", "招投标记录不存在", 404)
    return item


def _get_bidding_library_or_404(db: Session, bidding_library_id: int) -> BiddingLibrary:
    item = (
        db.query(BiddingLibrary)
        .filter(BiddingLibrary.id == bidding_library_id, BiddingLibrary.is_deleted.is_(False))
        .first()
    )
    if item is None:
        raise AppError("CRM-BIDDING-LIBRARY-NOT_FOUND-001", "招标库记录不存在", 404)
    return item


def _ensure_enterprise_name_unique(
    db: Session,
    enterprise_name: str,
    current_id: int | None = None,
) -> None:
    query = db.query(EnterpriseCustomer).filter(
        EnterpriseCustomer.enterprise_name == enterprise_name,
        EnterpriseCustomer.is_deleted.is_(False),
    )
    if current_id is not None:
        query = query.filter(EnterpriseCustomer.id != current_id)
    if query.first() is not None:
        raise AppError("CRM-ENTERPRISE-CONFLICT-001", "企业名称已存在", 409)


def _generate_project_code(db: Session) -> str:
    next_number = 1
    while True:
        candidate = f"PRJ{next_number:04d}"
        exists = db.query(Project.id).filter(Project.project_code == candidate).first()
        if exists is None:
            return candidate
        next_number += 1


def _stage_option_label(options: list[dict[str, str]], code: str | None) -> str | None:
    """Return one option label by code."""
    return _stage_label(options, code)


def _get_enterprise_metric_map(db: Session, enterprise_ids: list[int]) -> dict[int, dict[str, float | int]]:
    """Return enterprise contract and project metrics keyed by enterprise id."""
    if not enterprise_ids:
        return {}

    active_contract_rows = (
        db.query(func.count(Contract.id))
        .with_entities(Contract.enterprise_id, func.count(Contract.id))
        .filter(
            Contract.enterprise_id.in_(enterprise_ids),
            Contract.is_deleted.is_(False),
            Contract.status.in_(["ACTIVE", "APPROVED", "PENDING_REVIEW"]),
        )
        .group_by(Contract.enterprise_id)
        .all()
    )
    total_contract_rows = (
        db.query(Contract.enterprise_id, func.coalesce(func.sum(Contract.amount), 0))
        .filter(
            Contract.enterprise_id.in_(enterprise_ids),
            Contract.is_deleted.is_(False),
            Contract.status != "VOID",
        )
        .group_by(Contract.enterprise_id)
        .all()
    )
    active_project_rows = (
        db.query(Project.enterprise_id, func.count(Project.id))
        .filter(
            Project.enterprise_id.in_(enterprise_ids),
            Project.is_deleted.is_(False),
            Project.project_stage.notin_(["project_closure", "terminated"]),
        )
        .group_by(Project.enterprise_id)
        .all()
    )
    total_trainee_rows = (
        db.query(Project.enterprise_id, func.coalesce(func.sum(Project.actual_people), 0))
        .filter(
            Project.enterprise_id.in_(enterprise_ids),
            Project.is_deleted.is_(False),
        )
        .group_by(Project.enterprise_id)
        .all()
    )

    metric_map: dict[int, dict[str, float | int]] = {
        enterprise_id: {
            "activeContractCount": 0,
            "totalContractValue": 0,
            "activeProjectCount": 0,
            "totalTraineeCount": 0,
        }
        for enterprise_id in enterprise_ids
    }
    for enterprise_id, count in active_contract_rows:
        metric_map[int(enterprise_id)]["activeContractCount"] = int(count or 0)
    for enterprise_id, amount in total_contract_rows:
        metric_map[int(enterprise_id)]["totalContractValue"] = _as_float(amount) or 0
    for enterprise_id, count in active_project_rows:
        metric_map[int(enterprise_id)]["activeProjectCount"] = int(count or 0)
    for enterprise_id, count in total_trainee_rows:
        metric_map[int(enterprise_id)]["totalTraineeCount"] = int(count or 0)
    return metric_map


def _upsert_stage_change_record(
    db: Session,
    biz_type: str,
    biz_id: int,
    from_stage: str,
    to_stage: str,
    change_reason: str | None,
    current_user: UnifiedUser,
) -> FollowRecord:
    from_stage_label = _get_stage_label_by_biz_type(biz_type, from_stage)
    to_stage_label = _get_stage_label_by_biz_type(biz_type, to_stage)
    record = FollowRecord(
        biz_type=biz_type,
        biz_id=biz_id,
        stage_code=to_stage,
        record_type="stage_change",
        content=change_reason or f"阶段由 {from_stage_label} 变更为 {to_stage_label}",
        from_stage=from_stage,
        to_stage=to_stage,
        created_by=current_user.id,
    )
    db.add(record)
    return record


def _sync_enterprise_primary_contact(db: Session, enterprise_id: int) -> None:
    enterprise = _get_enterprise_or_404(db, enterprise_id)
    primary_contact = (
        db.query(EnterpriseContact)
        .filter(
            EnterpriseContact.enterprise_id == enterprise_id,
            EnterpriseContact.is_primary.is_(True),
            EnterpriseContact.is_deleted.is_(False),
        )
        .order_by(EnterpriseContact.updated_at.desc(), EnterpriseContact.id.desc())
        .first()
    )
    if primary_contact is None:
        enterprise.primary_contact_id = None
        return
    enterprise.primary_contact_id = primary_contact.id
    enterprise.contact_name = primary_contact.name
    enterprise.contact_phone = primary_contact.phone


def _validate_opportunity_stage_transition(opportunity: Opportunity, to_stage: str) -> None:
    valid_stages = {item["code"] for item in OPPORTUNITY_STAGE_OPTIONS}
    if to_stage not in valid_stages:
        raise AppError("CRM-OPPORTUNITY-STAGE-001", "目标商机阶段不存在", 400)
    if opportunity.stage in {"won", "lost"} and to_stage != opportunity.stage:
        raise AppError("CRM-OPPORTUNITY-STAGE-004", "已完成商机不可继续推进阶段", 400)
    if to_stage == "bidding" and not opportunity.need_bidding:
        raise AppError("CRM-OPPORTUNITY-STAGE-002", "当前商机未开启招投标，不可推进到招投标阶段", 400)
    if opportunity.stage == "bidding" and to_stage == "commercial_negotiation":
        has_submitted_bid = bool(
            getattr(opportunity, "_has_submitted_bid", False)
        )
        if not has_submitted_bid:
            raise AppError("CRM-OPPORTUNITY-STAGE-003", "招投标阶段需先提交投标或记录中标结果", 400)


def _validate_project_stage_transition(project: Project, to_stage: str) -> None:
    allowed = PROJECT_STAGE_TRANSITIONS.get(project.project_stage, set())
    if to_stage not in allowed:
        raise AppError("CRM-PROJECT-STAGE-001", "当前项目阶段不允许直接推进到目标阶段", 400)


def _validate_opportunity_relations(
    db: Session,
    enterprise_id: int,
    opportunity_ids: list[int],
) -> list[Opportunity]:
    if not opportunity_ids:
        return []
    items = (
        db.query(Opportunity)
        .filter(
            Opportunity.id.in_(sorted(set(opportunity_ids))),
            Opportunity.is_deleted.is_(False),
        )
        .all()
    )
    if len(items) != len(set(opportunity_ids)):
        raise AppError("CRM-PROJECT-RELATION-001", "存在无效的来源商机", 400)
    for item in items:
        if item.enterprise_id != enterprise_id:
            raise AppError("CRM-PROJECT-RELATION-002", "项目关联商机必须属于同一企业", 400)
        if item.stage != "won":
            raise AppError("CRM-PROJECT-RELATION-003", "只有赢单商机才能创建或关联项目", 400)
    return items


def _replace_project_relations(
    db: Session,
    project_id: int,
    opportunity_ids: list[int],
    current_user: UnifiedUser,
) -> None:
    db.query(OpportunityProjectRelation).filter(
        OpportunityProjectRelation.project_id == project_id
    ).delete(synchronize_session=False)
    for opportunity_id in sorted(set(opportunity_ids)):
        db.add(
            OpportunityProjectRelation(
                opportunity_id=opportunity_id,
                project_id=project_id,
                relation_type="derived",
                created_by=current_user.id,
                updated_by=current_user.id,
            )
        )


def serialize_enterprise(item: EnterpriseCustomer, owner_name: str | None = None) -> dict:
    """Serialize enterprise records for API responses."""
    return {
        "id": item.id,
        "enterpriseName": item.enterprise_name,
        "unifiedSocialCreditCode": item.unified_social_credit_code,
        "industry": item.industry,
        "companySize": item.company_size,
        "city": item.city,
        "address": item.address,
        "customerLevel": item.customer_level,
        "contactName": item.contact_name,
        "contactPhone": item.contact_phone,
        "ownerId": item.owner_id,
        "ownerName": owner_name,
        "primaryContactId": item.primary_contact_id,
        "status": item.status,
        "remark": item.remark,
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def serialize_enterprise_contact(item: EnterpriseContact) -> dict:
    """Serialize enterprise contact records for API responses."""
    return {
        "id": item.id,
        "enterpriseId": item.enterprise_id,
        "name": item.name,
        "position": item.position,
        "department": item.department,
        "phone": item.phone,
        "email": item.email,
        "wechat": item.wechat,
        "communicationPreference": item.communication_preference,
        "isPrimary": item.is_primary,
        "contactFrequency": item.contact_frequency,
        "remark": item.remark,
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def serialize_follow_record(
    item: FollowRecord,
    creator_name: str | None = None,
    creator_avatar: str | None = None,
) -> dict:
    """Serialize follow records and stage logs for API responses."""
    return {
        "id": item.id,
        "bizType": item.biz_type,
        "bizId": item.biz_id,
        "stageCode": item.stage_code,
        "recordType": item.record_type,
        "followWay": item.follow_way,
        "content": item.content,
        "nextAction": item.next_action,
        "nextFollowTime": item.next_follow_time,
        "attachments": _normalize_list(item.attachments),
        "externalSource": item.external_source,
        "externalId": item.external_id,
        "externalPayload": item.external_payload,
        "fromStage": item.from_stage,
        "toStage": item.to_stage,
        "createdBy": item.created_by,
        "creatorName": creator_name,
        "creatorAvatar": creator_avatar,
        "createdAt": _serialize_timestamp(item.created_at),
    }


def serialize_opportunity(item: Opportunity, enterprise_name: str | None = None, owner_name: str | None = None) -> dict:
    """Serialize opportunity records for API responses."""
    return {
        "id": item.id,
        "opportunityName": item.opportunity_name,
        "enterpriseId": item.enterprise_id,
        "enterpriseName": enterprise_name,
        "ownerId": item.owner_id,
        "ownerName": owner_name,
        "source": item.source,
        "opportunityType": item.opportunity_type,
        "certificateType": item.certificate_type,
        "estimatedAmount": _as_float(item.estimated_amount),
        "quoteAmount": _as_float(item.quote_amount),
        "estimatedPeople": item.estimated_people,
        "probability": item.probability,
        "stage": item.stage,
        "stageLabel": _stage_label(OPPORTUNITY_STAGE_OPTIONS, item.stage),
        "stageStatus": item.stage_status,
        "currentStageEnteredAt": item.current_stage_entered_at,
        "expectedCloseDate": item.expected_close_date,
        "needBidding": item.need_bidding,
        "biddingStatus": item.bidding_status,
        "status": item.status,
        "winAt": item.win_at,
        "lostAt": item.lost_at,
        "lostReason": item.lost_reason,
        "competitorName": item.competitor_name,
        "reactivatable": item.reactivatable,
        "contractId": None,
        "contractNo": None,
        "lastFollowTime": item.last_follow_time,
        "nextFollowTime": item.next_follow_time,
        "remark": item.remark,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def serialize_opportunity_contact(item: OpportunityContact, contact: EnterpriseContact) -> dict:
    """Serialize opportunity-specific contact intelligence records."""
    return {
        "id": item.id,
        "opportunityId": item.opportunity_id,
        "contactId": item.contact_id,
        "contactName": contact.name,
        "position": contact.position,
        "department": contact.department,
        "phone": contact.phone,
        "email": contact.email,
        "roleType": item.role_type,
        "influenceLevel": item.influence_level,
        "attitude": item.attitude,
        "relationshipLevel": item.relationship_level,
        "isKeyPerson": item.is_key_person,
        "isInsideSource": item.is_inside_source,
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def serialize_opportunity_intelligence_record(
    item: OpportunityIntelligenceRecord,
    contact: EnterpriseContact,
    opportunity: Opportunity | None = None,
) -> dict:
    """Serialize one opportunity intelligence timeline record."""
    return {
        "id": item.id,
        "opportunityContactId": item.opportunity_contact_id,
        "opportunityId": item.opportunity_id,
        "contactId": item.contact_id,
        "contactName": contact.name,
        "position": contact.position,
        "department": contact.department,
        "phone": contact.phone,
        "email": contact.email,
        "opportunityName": opportunity.opportunity_name if opportunity else None,
        "intelligenceTime": item.intelligence_time,
        "intelligenceNote": item.intelligence_note,
        "sourceType": item.source_type,
        "createdBy": item.created_by,
        "updatedAt": _serialize_timestamp(item.updated_at),
        "createdAt": _serialize_timestamp(item.created_at),
    }


def serialize_opportunity_bidding(item: OpportunityBidding) -> dict:
    """Serialize bidding records under an opportunity."""
    return {
        "id": item.id,
        "opportunityId": item.opportunity_id,
        "biddingName": item.bidding_name,
        "tenderNo": item.tender_no,
        "tenderCompany": item.tender_company,
        "biddingType": item.bidding_type,
        "budgetAmount": _as_float(item.budget_amount),
        "bidDeadline": item.bid_deadline,
        "bidAmount": _as_float(item.bid_amount),
        "status": item.status,
        "statusLabel": _stage_option_label(BIDDING_STATUS_OPTIONS, item.status) or item.status,
        "result": item.result,
        "tenderRequirements": item.tender_requirements,
        "biddingDocuments": _normalize_list(item.bidding_documents),
        "competitors": _normalize_list(item.competitors),
        "lostReview": item.lost_review or None,
        "isPeriodic": item.is_periodic,
        "nextExpectedBiddingDate": item.next_expected_bidding_date,
        "syncedLibraryId": item.synced_library_id,
        "remark": item.remark,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def serialize_contract(
    item: Contract,
    enterprise_name: str | None = None,
    project_name: str | None = None,
    opportunity_name: str | None = None,
    owner_name: str | None = None,
    approval_summary: dict | None = None,
    products: list[ContractProduct] | None = None,
    entity: ContractEntity | None = None,
) -> dict:
    """Serialize contract records for API responses."""
    return {
        "id": item.id,
        "contractNo": item.contract_no,
        "contractName": item.contract_name,
        "contractType": item.contract_type,
        "subjectType": item.contract_subject_type,
        "entityId": item.entity_id,
        "entityName": item.entity_name_snapshot,
        "entity": serialize_contract_entity(entity),
        "enterpriseId": item.enterprise_id,
        "enterpriseName": enterprise_name,
        "opportunityId": item.opportunity_id,
        "opportunityName": opportunity_name,
        "projectId": item.project_id,
        "projectName": project_name,
        "amount": _as_float(item.amount),
        "paidAmount": _as_float(item.paid_amount),
        "currency": item.currency,
        "signMethod": item.sign_method,
        "status": item.status,
        "statusLabel": _stage_option_label(CONTRACT_STATUS_OPTIONS, item.status) or item.status,
        "signDate": item.sign_date,
        "startDate": item.start_date,
        "endDate": item.end_date,
        "validityYears": item.validity_years,
        "autoRenew": item.auto_renew,
        "ownerId": item.owner_id,
        "ownerName": owner_name,
        "attachments": _normalize_list(item.attachments),
        "products": [serialize_contract_product(product) for product in (products or [])],
        "approvalSummary": approval_summary,
        "remark": item.remark,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def _contract_audit_payload(item: Contract) -> dict[str, object]:
    """Return compact contract audit summary fields."""
    return {
        "contractId": item.id,
        "contractNo": item.contract_no,
        "entityId": item.entity_id,
        "subjectType": item.contract_subject_type,
        "entityName": item.entity_name_snapshot,
        "enterpriseId": item.enterprise_id,
        "opportunityId": item.opportunity_id,
        "projectId": item.project_id,
        "amount": _as_float(item.amount),
        "paidAmount": _as_float(item.paid_amount),
        "status": item.status,
        "attachmentsCount": len(item.attachments or []) if isinstance(item.attachments, list) else 0,
    }


def serialize_contract_entity(item: ContractEntity | None) -> dict | None:
    """Serialize one contract entity."""
    if item is None:
        return None
    return {
        "id": item.id,
        "entityCode": item.entity_code,
        "entityType": item.entity_type,
        "entityName": item.entity_name,
        "enterpriseId": item.enterprise_id,
        "personName": item.person_name,
        "personPhone": item.person_phone,
        "personIdType": item.person_id_type,
        "personIdNo": item.person_id_no,
        "organizationName": item.organization_name,
        "organizationCreditCode": item.organization_credit_code,
        "contactName": item.contact_name,
        "contactPhone": item.contact_phone,
        "sourceType": item.source_type,
        "sourceId": item.source_id,
        "legacyChannelId": item.legacy_channel_id,
        "status": item.status,
        "ownerId": item.owner_id,
        "remark": item.remark,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def _contract_entity_channel_product_map(db: Session, entity_ids: list[int]) -> dict[int, dict[str, object]]:
    """Return active channel product ids for contract signing entities."""
    if not entity_ids:
        return {}
    channels = (
        db.query(SystemOrderChannel)
        .filter(
            SystemOrderChannel.entity_id.in_(entity_ids),
            SystemOrderChannel.is_deleted.is_(False),
        )
        .all()
    )
    channel_map = {channel.id: channel for channel in channels}
    if not channel_map:
        return {}
    prices = (
        db.query(SystemOrderChannelProductPrice)
        .filter(
            SystemOrderChannelProductPrice.channel_id.in_(list(channel_map)),
            SystemOrderChannelProductPrice.is_deleted.is_(False),
        )
        .all()
    )
    result: dict[int, dict[str, object]] = {}
    for channel in channels:
        result[channel.entity_id] = {"channelId": channel.id, "channelProductIds": []}
    for price in prices:
        channel = channel_map.get(price.channel_id)
        if channel is None or channel.entity_id is None:
            continue
        bucket = result.setdefault(channel.entity_id, {"channelId": channel.id, "channelProductIds": []})
        bucket["channelProductIds"].append(price.product_id)
    return result


def _contract_entity_snapshot(item: ContractEntity) -> tuple[str, dict]:
    """Return entity name and contact snapshot for one contract."""
    contact = {
        "contactName": item.contact_name,
        "contactPhone": item.contact_phone,
        "personName": item.person_name,
        "personPhone": item.person_phone,
        "organizationName": item.organization_name,
        "organizationCreditCode": item.organization_credit_code,
    }
    return item.entity_name, {key: value for key, value in contact.items() if value}


def _resolve_contract_entity(db: Session, payload: ContractCreateRequest, current_user: UnifiedUser) -> ContractEntity:
    """Resolve or create the signing entity for one channel contract."""
    subject_type = (payload.subject_type or "ENTERPRISE").strip().upper()
    if payload.entity_id:
        item = (
            db.query(ContractEntity)
            .filter(ContractEntity.id == payload.entity_id, ContractEntity.is_deleted.is_(False))
            .first()
        )
        if item is None:
            raise AppError("CRM-CONTRACT-ENTITY-404", "签约实体不存在", 404)
        if item.entity_type != subject_type:
            raise AppError("CRM-CONTRACT-ENTITY-TYPE-001", "签约实体类型与合同签约对象类型不一致", 400)
        return item
    if subject_type == "ENTERPRISE":
        if payload.enterprise_id is None:
            raise AppError("CRM-CONTRACT-ENTITY-ENTERPRISE-001", "企业渠道合同请选择企业客户", 400)
        enterprise = _get_enterprise_or_404(db, payload.enterprise_id)
        item = (
            db.query(ContractEntity)
            .filter(
                ContractEntity.enterprise_id == enterprise.id,
                ContractEntity.entity_type == "ENTERPRISE",
                ContractEntity.is_deleted.is_(False),
            )
            .first()
        )
        if item is None:
            item = ContractEntity(
                entity_code=_generate_contract_entity_code(db, "ENTERPRISE"),
                entity_type="ENTERPRISE",
                entity_name=enterprise.enterprise_name,
                enterprise_id=enterprise.id,
                contact_name=enterprise.contact_name,
                contact_phone=enterprise.contact_phone,
                source_type="CRM_CONTRACT",
                status="ACTIVE",
                owner_id=enterprise.owner_id or payload.owner_id or current_user.id,
                created_by=current_user.id,
                updated_by=current_user.id,
            )
        else:
            item.entity_name = enterprise.enterprise_name
            item.contact_name = enterprise.contact_name
            item.contact_phone = enterprise.contact_phone
            item.status = "ACTIVE"
            item.updated_by = current_user.id
        db.add(item)
        db.flush()
        return item

    entity_payload = payload.entity_payload
    if entity_payload is None:
        raise AppError("CRM-CONTRACT-ENTITY-PAYLOAD-001", "请填写签约实体信息", 400)
    entity_payload_type = (entity_payload.entity_type or subject_type).strip().upper()
    if entity_payload_type != subject_type:
        raise AppError("CRM-CONTRACT-ENTITY-TYPE-001", "签约实体类型与合同签约对象类型不一致", 400)
    if subject_type == "SOCIAL_ORGANIZATION":
        organization_name = _normalize_text(entity_payload.organization_name or entity_payload.entity_name)
        if not organization_name:
            raise AppError("CRM-CONTRACT-ENTITY-ORG-001", "请填写社会组织名称", 400)
        item = ContractEntity(
            entity_code=_generate_contract_entity_code(db, "SOCIAL_ORGANIZATION"),
            entity_type="SOCIAL_ORGANIZATION",
            entity_name=organization_name,
            organization_name=organization_name,
            organization_credit_code=_normalize_text(entity_payload.organization_credit_code),
            contact_name=_normalize_text(entity_payload.contact_name),
            contact_phone=_normalize_text(entity_payload.contact_phone),
            source_type="CRM_CONTRACT",
            status="ACTIVE",
            owner_id=payload.owner_id or current_user.id,
            remark=_normalize_text(entity_payload.remark),
            created_by=current_user.id,
            updated_by=current_user.id,
        )
        db.add(item)
        db.flush()
        return item
    if subject_type == "INDIVIDUAL":
        person_name = _normalize_text(entity_payload.person_name or entity_payload.entity_name)
        if not person_name:
            raise AppError("CRM-CONTRACT-ENTITY-PERSON-001", "请填写个人签约实体姓名", 400)
        person_phone = _normalize_text(entity_payload.person_phone)
        item = None
        if person_phone:
            item = (
                db.query(ContractEntity)
                .filter(
                    ContractEntity.entity_type == "INDIVIDUAL",
                    ContractEntity.person_phone == person_phone,
                    ContractEntity.is_deleted.is_(False),
                )
                .first()
            )
        if item is None:
            item = ContractEntity(
                entity_code=_generate_contract_entity_code(db, "INDIVIDUAL"),
                entity_type="INDIVIDUAL",
                entity_name=person_name,
                person_name=person_name,
                person_phone=person_phone,
                person_id_type=_normalize_text(entity_payload.person_id_type),
                person_id_no=_normalize_text(entity_payload.person_id_no),
                contact_name=person_name,
                contact_phone=person_phone,
                source_type="CRM_CONTRACT",
                status="ACTIVE",
                owner_id=payload.owner_id or current_user.id,
                remark=_normalize_text(entity_payload.remark),
                created_by=current_user.id,
                updated_by=current_user.id,
            )
        else:
            item.entity_name = person_name
            item.person_name = person_name
            item.person_id_type = _normalize_text(entity_payload.person_id_type) or item.person_id_type
            item.person_id_no = _normalize_text(entity_payload.person_id_no) or item.person_id_no
            item.contact_name = person_name
            item.contact_phone = person_phone
            item.status = "ACTIVE"
            item.updated_by = current_user.id
        db.add(item)
        db.flush()
        return item
    raise AppError("CRM-CONTRACT-ENTITY-TYPE-002", "签约对象类型不支持", 400)


def list_contract_entities(
    db: Session,
    current_user: UnifiedUser,
    *,
    keyword: str | None = None,
    entity_type: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int]:
    """List contract signing entities for channel contract selection."""
    _ = current_user
    query = db.query(ContractEntity).filter(ContractEntity.is_deleted.is_(False), ContractEntity.status == "ACTIVE")
    if entity_type:
        query = query.filter(ContractEntity.entity_type == entity_type.strip().upper())
    if keyword:
        like = f"%{keyword.strip()}%"
        query = query.filter(
            or_(
                ContractEntity.entity_code.ilike(like),
                ContractEntity.entity_name.ilike(like),
                ContractEntity.person_phone.ilike(like),
                ContractEntity.contact_phone.ilike(like),
                ContractEntity.organization_credit_code.ilike(like),
            )
        )
    total = query.count()
    rows = query.order_by(ContractEntity.updated_at.desc(), ContractEntity.id.desc()).offset((page - 1) * page_size).limit(page_size).all()
    channel_product_map = _contract_entity_channel_product_map(db, [row.id for row in rows])
    items = []
    for row in rows:
        item = serialize_contract_entity(row) or {}
        channel_info = channel_product_map.get(row.id, {})
        item["channelId"] = channel_info.get("channelId")
        item["channelProductIds"] = channel_info.get("channelProductIds", [])
        items.append(item)
    return items, total


def create_contract_entity(db: Session, payload, current_user: UnifiedUser) -> dict:
    """Create one non-enterprise signing entity from channel contract form."""
    entity_type = (payload.entity_type or "").strip().upper()
    if entity_type == "ENTERPRISE":
        raise AppError("CRM-CONTRACT-ENTITY-CREATE-001", "企业签约实体请通过企业客户自动生成", 400)
    if entity_type == "SOCIAL_ORGANIZATION":
        organization_name = _normalize_text(payload.organization_name or payload.entity_name)
        if not organization_name:
            raise AppError("CRM-CONTRACT-ENTITY-ORG-001", "请填写社会组织名称", 400)
        entity = ContractEntity(
            entity_code=_generate_contract_entity_code(db, "SOCIAL_ORGANIZATION"),
            entity_type="SOCIAL_ORGANIZATION",
            entity_name=organization_name,
            organization_name=organization_name,
            organization_credit_code=_normalize_text(payload.organization_credit_code),
            contact_name=_normalize_text(payload.contact_name),
            contact_phone=_normalize_text(payload.contact_phone),
            source_type="CRM_CONTRACT",
            status="ACTIVE",
            owner_id=current_user.id,
            remark=_normalize_text(payload.remark),
            created_by=current_user.id,
            updated_by=current_user.id,
        )
    elif entity_type == "INDIVIDUAL":
        person_name = _normalize_text(payload.person_name or payload.entity_name)
        if not person_name:
            raise AppError("CRM-CONTRACT-ENTITY-PERSON-001", "请填写个人签约实体姓名", 400)
        person_phone = _normalize_text(payload.person_phone)
        entity = ContractEntity(
            entity_code=_generate_contract_entity_code(db, "INDIVIDUAL"),
            entity_type="INDIVIDUAL",
            entity_name=person_name,
            person_name=person_name,
            person_phone=person_phone,
            person_id_type=_normalize_text(payload.person_id_type),
            person_id_no=_normalize_text(payload.person_id_no),
            contact_name=person_name,
            contact_phone=person_phone,
            source_type="CRM_CONTRACT",
            status="ACTIVE",
            owner_id=current_user.id,
            remark=_normalize_text(payload.remark),
            created_by=current_user.id,
            updated_by=current_user.id,
        )
    else:
        raise AppError("CRM-CONTRACT-ENTITY-TYPE-002", "签约对象类型不支持", 400)
    db.add(entity)
    db.flush()
    db.commit()
    db.refresh(entity)
    set_audit_target("contract_entity", entity.id, entity.entity_name)
    set_audit_content(f"新增签约实体【{entity.entity_name}】")
    set_audit_diff(serialize_contract_entity(entity) or {})
    return serialize_contract_entity(entity) or {}


def serialize_contract_product(item: ContractProduct) -> dict:
    """Serialize one B-end contract product row."""
    return {
        "id": item.id,
        "contractId": item.contract_id,
        "productId": item.product_id,
        "productNameSnapshot": item.product_name_snapshot,
        "productPrice": _as_float(item.product_price),
        "contractPrice": _as_float(item.contract_price),
        "channelBasePrice": _as_float(item.channel_base_price),
        "quantity": item.quantity,
        "sort": item.sort,
        "remark": item.remark,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def _get_contract_products(db: Session, contract_id: int) -> list[ContractProduct]:
    """Return active product rows for one B-end contract."""
    return (
        db.query(ContractProduct)
        .filter(ContractProduct.contract_id == contract_id, ContractProduct.is_deleted.is_(False))
        .order_by(ContractProduct.sort.asc(), ContractProduct.id.asc())
        .all()
    )


def _sync_contract_products(db: Session, contract: Contract, payload_products: list, operator_id: int | None) -> list[ContractProduct]:
    """Replace one contract's product rows with validated payload rows."""
    if not payload_products:
        raise AppError("CRM-CONTRACT-PRODUCT-EMPTY-001", "请至少添加一个签约产品", 400)
    existing_channel_prices: dict[int, SystemOrderChannelProductPrice] = {}
    if contract.entity_id:
        channel = (
            db.query(SystemOrderChannel)
            .filter(SystemOrderChannel.entity_id == contract.entity_id, SystemOrderChannel.is_deleted.is_(False))
            .first()
        )
        if channel is not None:
            existing_channel_prices = {
                price.product_id: price
                for price in db.query(SystemOrderChannelProductPrice)
                .filter(
                    SystemOrderChannelProductPrice.channel_id == channel.id,
                    SystemOrderChannelProductPrice.is_deleted.is_(False),
                )
                .all()
            }
    seen_product_ids: set[int] = set()
    normalized_rows: list[dict[str, object]] = []
    for index, payload in enumerate(payload_products):
        product_id = int(payload.product_id)
        if product_id in seen_product_ids:
            raise AppError("CRM-CONTRACT-PRODUCT-DUP-001", "同一合同产品不能重复添加", 409)
        seen_product_ids.add(product_id)
        existing_channel_price = existing_channel_prices.get(product_id)
        if existing_channel_price is not None and existing_channel_price.contract_id != contract.id:
            raise AppError("CRM-CONTRACT-PRODUCT-CHANNEL-EXISTS-001", "该签约对象对应渠道已配置该产品底价，不可重复添加", 409)
        product = (
            db.query(CourseProduct)
            .filter(CourseProduct.id == product_id, CourseProduct.is_deleted.is_(False))
            .first()
        )
        if product is None:
            raise AppError("CRM-CONTRACT-PRODUCT-404", "签约产品不存在", 404)
        product_price = _as_float(product.sale_price)
        contract_price = _as_float(payload.contract_price)
        channel_base_price = _as_float(payload.channel_base_price if payload.channel_base_price is not None else payload.contract_price)
        if product_price is not None and contract_price is not None and contract_price > product_price:
            raise AppError("CRM-CONTRACT-PRODUCT-PRICE-001", f"产品【{product.product_name}】合同价不能高于产品价格", 400)
        normalized_rows.append(
            {
                "product": product,
                "product_price": product_price,
                "contract_price": contract_price,
                "channel_base_price": channel_base_price,
                "remark": _normalize_text(payload.remark),
                "sort": index,
            }
        )

    existing_rows = (
        db.query(ContractProduct)
        .filter(ContractProduct.contract_id == contract.id)
        .order_by(ContractProduct.sort.asc(), ContractProduct.id.asc())
        .all()
    )
    existing_by_product = {row.product_id: row for row in existing_rows}
    next_product_ids = {int(row["product"].id) for row in normalized_rows}
    for row in existing_rows:
        if row.product_id not in next_product_ids:
            row.is_deleted = True
            row.updated_by = operator_id
            db.add(row)

    created_rows: list[ContractProduct] = []
    for row in normalized_rows:
        product = row["product"]
        item = existing_by_product.get(product.id)
        if item is None:
            item = ContractProduct(
                contract_id=contract.id,
                product_id=product.id,
                created_by=operator_id,
            )
        item.product_name_snapshot = product.product_name
        item.product_price = row["product_price"]
        item.contract_price = row["contract_price"]
        item.channel_base_price = row["channel_base_price"]
        item.quantity = None
        item.sort = int(row["sort"])
        item.remark = row["remark"]
        item.is_deleted = False
        item.updated_by = operator_id
        db.add(item)
        created_rows.append(item)
    db.flush()
    return created_rows


def _serialize_contract_channel(channel: SystemOrderChannel | None, prices: list[SystemOrderChannelProductPrice] | None = None) -> dict | None:
    """Serialize the B-end contract channel and its product prices."""
    if channel is None:
        return None
    return {
        "id": channel.id,
        "channelCode": channel.channel_code,
        "channelName": channel.channel_name,
        "channelType": channel.channel_type,
        "sourceType": channel.source_type,
        "sourceId": channel.source_id,
        "approvalStatus": channel.approval_status,
        "status": channel.status,
        "productPrices": [
            {
                "id": price.id,
                "productId": price.product_id,
                "productNameSnapshot": price.product_name_snapshot,
                "basePrice": _as_float(price.base_price),
                "sourceType": price.source_type,
                "sourceId": price.source_id,
                "status": price.status,
            }
            for price in (prices or [])
        ],
    }


def get_contract_b_channel(db: Session, contract_id: int) -> tuple[SystemOrderChannel | None, list[SystemOrderChannelProductPrice]]:
    """Return the auto-created B-end contract channel and its prices."""
    contract = db.query(Contract).filter(Contract.id == contract_id, Contract.is_deleted.is_(False)).first()
    channel = (
        db.query(SystemOrderChannel)
        .filter(
            SystemOrderChannel.entity_id == contract.entity_id if contract and contract.entity_id else SystemOrderChannel.source_id == contract_id,
            SystemOrderChannel.is_deleted.is_(False),
        )
        .first()
    )
    if channel is None:
        return None, []
    prices = (
        db.query(SystemOrderChannelProductPrice)
        .filter(
            SystemOrderChannelProductPrice.channel_id == channel.id,
            SystemOrderChannelProductPrice.is_deleted.is_(False),
        )
        .order_by(SystemOrderChannelProductPrice.id.asc())
        .all()
    )
    return channel, prices


def _serialize_contract_related_order(order: COrder, student: Student | None) -> dict:
    """Serialize one C-end order related to a B-end contract channel."""
    return {
        "id": order.id,
        "orderNo": order.order_no,
        "studentId": order.student_id,
        "studentName": student.student_name if student else order.customer_name,
        "phone": student.phone if student else order.phone,
        "productName": order.product_name,
        "amount": _as_float(order.amount),
        "paidAmount": _as_float(order.paid_amount),
        "paymentStatus": order.payment_status,
        "status": order.status,
        "createdAt": order.created_at.isoformat() if order.created_at else None,
    }


def _contract_related_orders(
    db: Session,
    channel: SystemOrderChannel | None,
    *,
    product_ids: set[int] | None = None,
    page: int = 1,
    page_size: int = 5,
) -> tuple[list[dict], int]:
    """Return paginated C-end orders brought by one B-end contract channel."""
    if channel is None:
        return [], 0
    query = db.query(COrder).filter(COrder.channel_id == channel.id, COrder.is_deleted.is_(False))
    if product_ids:
        query = query.filter(COrder.product_id.in_(list(product_ids)))
    total = query.count()
    rows = (
        query.order_by(COrder.created_at.desc(), COrder.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    student_map = {
        row.id: row
        for row in db.query(Student)
        .filter(Student.id.in_([order.student_id for order in rows if order.student_id] or [-1]), Student.is_deleted.is_(False))
        .all()
    }
    return [_serialize_contract_related_order(order, student_map.get(order.student_id)) for order in rows], total


def list_contract_related_orders(
    db: Session,
    contract_id: int,
    current_user: UnifiedUser,
    *,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int]:
    """Return paginated related C-end orders for one B-end contract."""
    item = _get_contract_or_404(db, contract_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["contract"],
        owner_id=item.owner_id,
        fallback_user_id=item.created_by,
    )
    b_channel, _ = get_contract_b_channel(db, item.id)
    product_ids = {product.product_id for product in _get_contract_products(db, item.id)}
    return _contract_related_orders(db, b_channel, product_ids=product_ids, page=page, page_size=page_size)


def sync_b_contract_channel(db: Session, contract: Contract, operator_id: int | None) -> SystemOrderChannel:
    """Create or update the locked order channel generated by an approved channel contract."""
    products = _get_contract_products(db, contract.id)
    if not products:
        raise AppError("CRM-CONTRACT-B-CHANNEL-PRODUCT-001", "合同未配置签约产品，无法生成渠道", 400)
    if any(product.channel_base_price is None or _as_float(product.channel_base_price) is None or _as_float(product.channel_base_price) < 0 for product in products):
        raise AppError("CRM-CONTRACT-B-CHANNEL-PRICE-001", "合同产品渠道底价不完整，无法生成渠道", 400)
    entity = None
    if contract.entity_id:
        entity = (
            db.query(ContractEntity)
            .filter(ContractEntity.id == contract.entity_id, ContractEntity.is_deleted.is_(False))
            .first()
        )
    if entity is None:
        raise AppError("CRM-CONTRACT-ENTITY-CHANNEL-001", "合同缺少签约实体，无法生成渠道", 400)
    channel_name = entity.entity_name
    channel_type = entity.entity_type
    channel = (
        db.query(SystemOrderChannel)
        .filter(
            SystemOrderChannel.entity_id == entity.id,
            SystemOrderChannel.is_deleted.is_(False),
        )
        .first()
    )
    if channel is None:
        channel = SystemOrderChannel(
            channel_code=_generate_contract_entity_channel_code(db, entity),
            entity_id=entity.id,
            channel_name=channel_name,
            channel_type=channel_type,
            source_type="CONTRACT_ENTITY",
            source_id=entity.id,
            is_system=True,
            approval_status="APPROVED",
            status="ACTIVE",
            remark=f"渠道合同审批通过自动生成：{contract.contract_no}",
            created_by=operator_id,
            updated_by=operator_id,
        )
        db.add(channel)
        db.flush()
    else:
        channel.channel_name = channel_name
        channel.channel_type = channel_type
        channel.source_type = "CONTRACT_ENTITY"
        channel.source_id = entity.id
        channel.entity_id = entity.id
        channel.is_system = True
        channel.approval_status = "APPROVED"
        channel.status = "ACTIVE"
        channel.updated_by = operator_id
        db.add(channel)
        db.flush()

    existing_prices = {
        price.product_id: price
        for price in db.query(SystemOrderChannelProductPrice)
        .filter(SystemOrderChannelProductPrice.channel_id == channel.id, SystemOrderChannelProductPrice.is_deleted.is_(False))
        .all()
    }
    product_ids = {item.product_id for item in products}
    for product_id, price in existing_prices.items():
        if price.contract_id == contract.id and product_id not in product_ids:
            price.is_deleted = True
            price.updated_by = operator_id
            db.add(price)
    for product in products:
        price = existing_prices.get(product.product_id)
        if price is None:
            price = SystemOrderChannelProductPrice(
                channel_id=channel.id,
                entity_id=entity.id,
                contract_id=contract.id,
                contract_product_id=product.id,
                product_id=product.product_id,
                product_name_snapshot=product.product_name_snapshot,
                base_price=product.channel_base_price,
                source_type="B_CONTRACT_PRODUCT",
                source_id=product.id,
                status="ACTIVE",
                created_by=operator_id,
                updated_by=operator_id,
            )
        else:
            price.entity_id = entity.id
            price.contract_id = contract.id
            price.contract_product_id = product.id
            price.product_name_snapshot = product.product_name_snapshot
            price.base_price = product.channel_base_price
            price.source_type = "B_CONTRACT_PRODUCT"
            price.source_id = product.id
            price.status = "ACTIVE"
            price.updated_by = operator_id
        db.add(price)
    db.flush()
    return channel


def _get_latest_contract_by_opportunity(db: Session, opportunity_id: int) -> Contract | None:
    """Return the latest non-deleted contract linked to one opportunity."""
    return (
        db.query(Contract)
        .filter(
            Contract.opportunity_id == opportunity_id,
            Contract.is_deleted.is_(False),
        )
        .order_by(Contract.updated_at.desc(), Contract.id.desc())
        .first()
    )


def _get_contract_latest_approval_summary(db: Session, contract_ids: list[int]) -> dict[int, dict]:
    """Build latest approval summaries for contract list rows."""
    if not contract_ids:
        return {}
    instance_rows = (
        db.query(ApprovalInstance)
        .filter(
            ApprovalInstance.biz_type == "crm_contract",
            ApprovalInstance.biz_id.in_(contract_ids),
            ApprovalInstance.is_deleted.is_(False),
        )
        .order_by(ApprovalInstance.biz_id.asc(), ApprovalInstance.created_at.desc(), ApprovalInstance.id.desc())
        .all()
    )
    summary_map: dict[int, dict] = {}
    for instance in instance_rows:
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
            "historyCount": 0,
        }
    for contract_id in contract_ids:
        summary_map.setdefault(
            contract_id,
            {
                "hasApproval": False,
                "instance": None,
                "canSubmit": True,
                "canEdit": True,
                "historyCount": 0,
            },
        )
    count_rows = (
        db.query(ApprovalInstance.biz_id)
        .filter(
            ApprovalInstance.biz_type == "crm_contract",
            ApprovalInstance.biz_id.in_(contract_ids),
            ApprovalInstance.is_deleted.is_(False),
        )
        .all()
    )
    history_count_map: dict[int, int] = {}
    for (biz_id,) in count_rows:
        history_count_map[biz_id] = history_count_map.get(biz_id, 0) + 1
    for contract_id, summary in summary_map.items():
        summary["historyCount"] = history_count_map.get(contract_id, 0)
    return summary_map


def serialize_bidding_library(
    item: BiddingLibrary,
    enterprise_name: str | None = None,
    reminder_user_names: list[str] | None = None,
) -> dict:
    """Serialize bidding library records for API responses."""
    months = _normalize_list(item.historical_bidding_months)
    return {
        "id": item.id,
        "enterpriseId": item.enterprise_id,
        "enterpriseName": enterprise_name,
        "projectType": item.project_type,
        "biddingCycle": item.bidding_cycle,
        "biddingCycleLabel": _stage_option_label(BIDDING_LIBRARY_CYCLE_OPTIONS, item.bidding_cycle)
        or item.bidding_cycle,
        "historicalBiddingMonths": months,
        "historicalBiddingMonthsLabel": ", ".join([f"{month}月" for month in months]) if months else "-",
        "lastBiddingDate": item.last_bidding_date,
        "lastWinner": item.last_winner,
        "estimatedAmountRange": item.estimated_amount_range,
        "reminderDaysAdvance": item.reminder_days_advance,
        "reminderRecipients": _normalize_list(item.reminder_recipients),
        "reminderRecipientNames": reminder_user_names or [],
        "relatedBids": _normalize_list(item.related_bids),
        "remark": item.remark,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def _serialize_bidding_context(
    db: Session,
    bidding: OpportunityBidding,
) -> dict:
    """Serialize one bidding with opportunity, enterprise, owner and project context."""
    opportunity = (
        db.query(Opportunity)
        .filter(Opportunity.id == bidding.opportunity_id, Opportunity.is_deleted.is_(False))
        .first()
    )
    payload = serialize_opportunity_bidding(bidding)
    if opportunity is None:
        payload.update(
            {
                "opportunityName": None,
                "enterpriseId": None,
                "enterpriseName": None,
                "ownerId": None,
                "ownerName": None,
                "projectId": None,
                "projectName": None,
                "projectCode": None,
                "contractId": None,
                "contractNo": None,
            }
        )
        return payload

    enterprise = _get_enterprise_or_404(db, opportunity.enterprise_id)
    owner_map = _get_user_profile_map(db, {opportunity.owner_id})
    relation = (
        db.query(OpportunityProjectRelation, Project)
        .join(Project, Project.id == OpportunityProjectRelation.project_id)
        .filter(
            OpportunityProjectRelation.opportunity_id == opportunity.id,
            Project.is_deleted.is_(False),
        )
        .order_by(Project.updated_at.desc(), Project.id.desc())
        .first()
    )
    project = relation[1] if relation else None
    contract = None
    if project is not None:
        contract = (
            db.query(Contract)
            .filter(
                Contract.project_id == project.id,
                Contract.is_deleted.is_(False),
                Contract.status != "VOID",
            )
            .order_by(Contract.updated_at.desc(), Contract.id.desc())
            .first()
        )
    if contract is None:
        contract = (
            db.query(Contract)
            .filter(
                Contract.enterprise_id == enterprise.id,
                Contract.is_deleted.is_(False),
                Contract.status != "VOID",
            )
            .order_by(Contract.updated_at.desc(), Contract.id.desc())
            .first()
        )
    payload.update(
        {
            "opportunityName": opportunity.opportunity_name,
            "enterpriseId": enterprise.id,
            "enterpriseName": enterprise.enterprise_name,
            "ownerId": opportunity.owner_id,
            "ownerName": owner_map.get(opportunity.owner_id, {}).get("name"),
            "projectId": project.id if project else None,
            "projectName": project.project_name if project else None,
            "projectCode": project.project_code if project else None,
            "contractId": contract.id if contract else None,
            "contractNo": contract.contract_no if contract else None,
        }
    )
    return payload


def serialize_project(item: Project, enterprise_name: str | None = None, owner_name: str | None = None) -> dict:
    """Serialize project records for API responses."""
    return {
        "id": item.id,
        "projectName": item.project_name,
        "projectCode": item.project_code,
        "enterpriseId": item.enterprise_id,
        "enterpriseName": enterprise_name,
        "ownerId": item.owner_id,
        "ownerName": owner_name,
        "projectType": item.project_type,
        "projectStage": item.project_stage,
        "projectStageLabel": _stage_label(PROJECT_STAGE_OPTIONS, item.project_stage),
        "stageStatus": item.stage_status,
        "currentStageEnteredAt": item.current_stage_entered_at,
        "status": item.status,
        "estimatedAmount": _as_float(item.estimated_amount),
        "actualAmount": _as_float(item.actual_amount),
        "serviceTypes": _normalize_list(item.service_types),
        "estimatedPeople": item.estimated_people,
        "actualPeople": item.actual_people,
        "estimatedPeriod": item.estimated_period,
        "startDate": item.start_date,
        "plannedEndDate": item.planned_end_date,
        "actualEndDate": item.actual_end_date,
        "progressPercentage": _as_float(item.progress_percentage) or 0,
        "budget": _as_float(item.budget),
        "actualCost": _as_float(item.actual_cost),
        "profit": _as_float(item.profit),
        "profitRate": _as_float(item.profit_rate),
        "teamMembers": _normalize_list(item.team_members),
        "milestones": _normalize_list(item.milestones),
        "deliverables": _normalize_list(item.deliverables),
        "closureSummary": item.closure_summary,
        "description": item.description,
        "lastFollowTime": item.last_follow_time,
        "nextFollowTime": item.next_follow_time,
        "remark": item.remark,
        "createdAt": _serialize_timestamp(item.created_at),
        "updatedAt": _serialize_timestamp(item.updated_at),
    }


def list_crm_meta_options(db: Session, current_user: UnifiedUser) -> dict:
    """Return CRM meta options used by enterprise, opportunity and project forms."""
    visible_user_ids: set[int] = set()
    for module in CRM_SCOPE_MODULES.values():
        _, module_user_ids = _get_scope_user_ids(db, current_user, module)
        if module_user_ids is None:
            visible_user_ids = {
                item[0]
                for item in db.query(UnifiedUser.id)
                .filter(UnifiedUser.is_deleted.is_(False), UnifiedUser.status == "ACTIVE")
                .all()
            }
            break
        visible_user_ids.update(module_user_ids)
    users_query = (
        db.query(UnifiedUser.id, UnifiedUser.real_name)
        .filter(UnifiedUser.is_deleted.is_(False), UnifiedUser.status == "ACTIVE")
    )
    if visible_user_ids:
        users_query = users_query.filter(UnifiedUser.id.in_(sorted(visible_user_ids)))
    else:
        users_query = users_query.filter(UnifiedUser.id == current_user.id)
    users = users_query.order_by(UnifiedUser.real_name.asc(), UnifiedUser.id.asc()).all()
    return {
        "users": [{"id": item[0], "name": item[1]} for item in users],
        "opportunityStages": OPPORTUNITY_STAGE_OPTIONS,
        "projectStages": PROJECT_STAGE_OPTIONS,
    }


def list_enterprise_options(db: Session, current_user: UnifiedUser) -> list[dict]:
    """Return active enterprise options for CRM forms."""
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_SCOPE_MODULES["enterprise"])
    query = db.query(EnterpriseCustomer.id, EnterpriseCustomer.enterprise_name).filter(
        EnterpriseCustomer.is_deleted.is_(False)
    )
    query = _apply_related_user_scope_filter(
        query,
        EnterpriseCustomer.owner_id,
        EnterpriseCustomer.created_by,
        visible_user_ids,
    )
    rows = query.order_by(EnterpriseCustomer.enterprise_name.asc(), EnterpriseCustomer.id.asc()).all()
    return [{"id": row[0], "name": row[1]} for row in rows]


def list_contact_options(db: Session, enterprise_id: int, current_user: UnifiedUser) -> list[dict]:
    """Return active contact options within one enterprise."""
    enterprise = _get_enterprise_or_404(db, enterprise_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["enterprise"],
        owner_id=enterprise.owner_id,
        fallback_user_id=enterprise.created_by,
    )
    rows = (
        db.query(EnterpriseContact)
        .filter(
            EnterpriseContact.enterprise_id == enterprise_id,
            EnterpriseContact.is_deleted.is_(False),
        )
        .order_by(EnterpriseContact.is_primary.desc(), EnterpriseContact.name.asc(), EnterpriseContact.id.asc())
        .all()
    )
    return [serialize_enterprise_contact(item) for item in rows]


def list_contracts(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    status: str | None = None,
    contract_type: str | None = None,
    sign_date: str | None = None,
    owner_id: int | None = None,
    enterprise_id: int | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int, dict]:
    """List contract records with KPI summaries."""
    query = db.query(Contract).filter(Contract.is_deleted.is_(False))
    summary_query = db.query(Contract).filter(Contract.is_deleted.is_(False))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_SCOPE_MODULES["contract"])
    query = _apply_contract_scope_filter(query, visible_user_ids)
    summary_query = _apply_contract_scope_filter(summary_query, visible_user_ids)

    if keyword:
        enterprise_ids = [
            row[0]
            for row in db.query(EnterpriseCustomer.id)
            .filter(EnterpriseCustomer.enterprise_name.ilike(f"%{keyword}%"))
            .all()
        ]
        query = query.filter(
            or_(
                Contract.contract_no.ilike(f"%{keyword}%"),
                Contract.contract_name.ilike(f"%{keyword}%"),
                Contract.enterprise_id.in_(enterprise_ids or [-1]),
                Contract.entity_name_snapshot.ilike(f"%{keyword}%"),
            )
        )
        summary_query = summary_query.filter(
            or_(
                Contract.contract_no.ilike(f"%{keyword}%"),
                Contract.contract_name.ilike(f"%{keyword}%"),
                Contract.enterprise_id.in_(enterprise_ids or [-1]),
                Contract.entity_name_snapshot.ilike(f"%{keyword}%"),
            )
        )
    if status:
        query = query.filter(Contract.status == status)
        summary_query = summary_query.filter(Contract.status == status)
    if contract_type:
        query = query.filter(Contract.contract_type == contract_type)
        summary_query = summary_query.filter(Contract.contract_type == contract_type)
    if sign_date:
        query = query.filter(Contract.sign_date == sign_date)
        summary_query = summary_query.filter(Contract.sign_date == sign_date)
    if owner_id:
        query = query.filter(Contract.owner_id == owner_id)
        summary_query = summary_query.filter(Contract.owner_id == owner_id)
    if enterprise_id:
        query = query.filter(Contract.enterprise_id == enterprise_id)
        summary_query = summary_query.filter(Contract.enterprise_id == enterprise_id)

    total = query.count()
    rows = (
        query.order_by(Contract.updated_at.desc(), Contract.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    enterprise_map = {
        row.id: row.enterprise_name
        for row in db.query(EnterpriseCustomer)
        .filter(EnterpriseCustomer.id.in_([item.enterprise_id for item in rows if item.enterprise_id] or [-1]))
        .all()
    }
    opportunity_map = {
        row.id: row.opportunity_name
        for row in db.query(Opportunity)
        .filter(Opportunity.id.in_([item.opportunity_id for item in rows if item.opportunity_id] or [-1]))
        .all()
    }
    project_map = {
        row.id: row.project_name
        for row in db.query(Project)
        .filter(Project.id.in_([item.project_id for item in rows if item.project_id] or [-1]))
        .all()
    }
    owner_map = _get_user_profile_map(db, {item.owner_id for item in rows if item.owner_id})
    entity_map = {
        row.id: row
        for row in db.query(ContractEntity)
        .filter(ContractEntity.id.in_([item.entity_id for item in rows if item.entity_id] or [-1]), ContractEntity.is_deleted.is_(False))
        .all()
    }
    approval_summary_map = _get_contract_latest_approval_summary(db, [item.id for item in rows])
    product_rows = (
        db.query(ContractProduct)
        .filter(ContractProduct.contract_id.in_([item.id for item in rows] or [-1]), ContractProduct.is_deleted.is_(False))
        .order_by(ContractProduct.sort.asc(), ContractProduct.id.asc())
        .all()
    )
    product_map: dict[int, list[ContractProduct]] = {}
    for product in product_rows:
        product_map.setdefault(product.contract_id, []).append(product)
    items = [
        serialize_contract(
            row,
            enterprise_map.get(row.enterprise_id),
            project_map.get(row.project_id),
            opportunity_map.get(row.opportunity_id),
            owner_map.get(row.owner_id, {}).get("name"),
            approval_summary_map.get(row.id),
            product_map.get(row.id, []),
            entity_map.get(row.entity_id),
        )
        for row in rows
    ]

    stats = {
        "total": summary_query.count(),
        "signedCount": summary_query.filter(Contract.status.in_(["ACTIVE", "COMPLETED", "ARCHIVED"])).count(),
        "pendingCount": summary_query.filter(Contract.status.in_(["DRAFT", "PENDING_REVIEW", "APPROVED"])).count(),
        "expiringCount": summary_query.filter(
            Contract.end_date.is_not(None),
            Contract.status == "ACTIVE",
        ).count(),
    }
    return items, total, stats


def get_contract_detail(db: Session, contract_id: int, current_user: UnifiedUser) -> dict:
    """Return one contract detail with enterprise, project and approval context."""
    item = _get_contract_or_404(db, contract_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["contract"],
        owner_id=item.owner_id,
        fallback_user_id=item.created_by,
    )
    enterprise = _get_enterprise_or_404(db, item.enterprise_id) if item.enterprise_id else None
    opportunity = _get_opportunity_or_404(db, item.opportunity_id) if item.opportunity_id else None
    project = _get_project_or_404(db, item.project_id) if item.project_id else None
    contact = None
    if enterprise is not None:
        contact = (
            db.query(EnterpriseContact)
            .filter(
                EnterpriseContact.enterprise_id == enterprise.id,
                EnterpriseContact.is_deleted.is_(False),
            )
            .order_by(EnterpriseContact.is_primary.desc(), EnterpriseContact.updated_at.desc(), EnterpriseContact.id.desc())
            .first()
        )
    owner_ids: set[int] = set()
    if item.owner_id:
        owner_ids.add(item.owner_id)
    if enterprise and enterprise.owner_id:
        owner_ids.add(enterprise.owner_id)
    if project and project.owner_id:
        owner_ids.add(project.owner_id)
    if opportunity and opportunity.owner_id:
        owner_ids.add(opportunity.owner_id)
    owner_map = _get_user_profile_map(db, owner_ids)
    approval_summary = _get_contract_latest_approval_summary(db, [item.id]).get(item.id)
    contract_products = _get_contract_products(db, item.id)
    b_channel, b_channel_prices = get_contract_b_channel(db, item.id)
    related_orders, related_order_total = _contract_related_orders(db, b_channel, product_ids={product.product_id for product in contract_products})
    approval_records = (
        db.query(ApprovalInstance)
        .filter(
            ApprovalInstance.biz_type == "crm_contract",
            ApprovalInstance.biz_id == item.id,
            ApprovalInstance.is_deleted.is_(False),
        )
        .order_by(ApprovalInstance.created_at.desc(), ApprovalInstance.id.desc())
        .all()
    )
    return {
        "contract": serialize_contract(
            item,
            enterprise.enterprise_name if enterprise else None,
            project.project_name if project else None,
            opportunity.opportunity_name if opportunity else None,
            owner_map.get(item.owner_id, {}).get("name"),
            approval_summary,
            contract_products,
            db.query(ContractEntity).filter(ContractEntity.id == item.entity_id, ContractEntity.is_deleted.is_(False)).first() if item.entity_id else None,
        ),
        "enterprise": serialize_enterprise(enterprise, owner_map.get(enterprise.owner_id, {}).get("name")) if enterprise else None,
        "opportunity": serialize_opportunity(
            opportunity,
            enterprise.enterprise_name if enterprise else None,
            owner_map.get(opportunity.owner_id, {}).get("name") if opportunity else None,
        ) if opportunity else None,
        "primaryContact": serialize_enterprise_contact(contact) if contact else None,
        "project": serialize_project(
            project,
            enterprise.enterprise_name if enterprise else None,
            owner_map.get(project.owner_id, {}).get("name") if project else None,
        ) if project else None,
        "products": [serialize_contract_product(product) for product in contract_products],
        "channel": _serialize_contract_channel(b_channel, b_channel_prices),
        "relatedOrders": related_orders,
        "relatedOrderTotal": related_order_total,
        "approvalRecords": [
            {
                "id": approval.id,
                "instanceNo": approval.instance_no,
                "title": approval.title,
                "status": approval.status,
                "currentNodeName": approval.current_node_name,
                "submittedAt": approval.submitted_at,
                "finishedAt": approval.finished_at,
                "latestAction": approval.latest_action,
                "latestActionLabel": APPROVAL_ACTION_LABELS.get(approval.latest_action or ""),
                "latestActionAt": approval.latest_action_at,
                "createdAt": _serialize_timestamp(approval.created_at),
            }
            for approval in approval_records
        ],
    }


def list_biddings(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    status: str | None = None,
    bidding_type: str | None = None,
    bid_deadline: str | None = None,
    owner_id: int | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int, dict]:
    """List bidding records with opportunity and enterprise context."""
    query = db.query(OpportunityBidding).join(Opportunity, Opportunity.id == OpportunityBidding.opportunity_id)
    query = query.filter(Opportunity.is_deleted.is_(False))
    summary_query = db.query(OpportunityBidding).join(Opportunity, Opportunity.id == OpportunityBidding.opportunity_id)
    summary_query = summary_query.filter(Opportunity.is_deleted.is_(False))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_SCOPE_MODULES["bidding"])
    query = _apply_related_user_scope_filter(
        query,
        Opportunity.owner_id,
        Opportunity.created_by,
        visible_user_ids,
    )
    summary_query = _apply_related_user_scope_filter(
        summary_query,
        Opportunity.owner_id,
        Opportunity.created_by,
        visible_user_ids,
    )

    if keyword:
        enterprise_ids = [
            row[0]
            for row in db.query(EnterpriseCustomer.id)
            .filter(EnterpriseCustomer.enterprise_name.ilike(f"%{keyword}%"))
            .all()
        ]
        query = query.filter(
            or_(
                OpportunityBidding.bidding_name.ilike(f"%{keyword}%"),
                OpportunityBidding.tender_company.ilike(f"%{keyword}%"),
                Opportunity.enterprise_id.in_(enterprise_ids or [-1]),
            )
        )
        summary_query = summary_query.filter(
            or_(
                OpportunityBidding.bidding_name.ilike(f"%{keyword}%"),
                OpportunityBidding.tender_company.ilike(f"%{keyword}%"),
                Opportunity.enterprise_id.in_(enterprise_ids or [-1]),
            )
        )
    if status:
        query = query.filter(OpportunityBidding.status == status)
        summary_query = summary_query.filter(OpportunityBidding.status == status)
    if bidding_type:
        query = query.filter(OpportunityBidding.bidding_type == bidding_type)
        summary_query = summary_query.filter(OpportunityBidding.bidding_type == bidding_type)
    if bid_deadline:
        query = query.filter(OpportunityBidding.bid_deadline == bid_deadline)
        summary_query = summary_query.filter(OpportunityBidding.bid_deadline == bid_deadline)
    if owner_id:
        query = query.filter(Opportunity.owner_id == owner_id)
        summary_query = summary_query.filter(Opportunity.owner_id == owner_id)

    total = query.count()
    rows = (
        query.order_by(OpportunityBidding.updated_at.desc(), OpportunityBidding.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    opportunity_ids = [item.opportunity_id for item in rows]
    opportunities = (
        db.query(Opportunity)
        .filter(Opportunity.id.in_(opportunity_ids or [-1]), Opportunity.is_deleted.is_(False))
        .all()
    )
    opportunity_map = {row.id: row for row in opportunities}
    enterprise_map = {
        row.id: row.enterprise_name
        for row in db.query(EnterpriseCustomer)
        .filter(EnterpriseCustomer.id.in_([item.enterprise_id for item in opportunities] or [-1]))
        .all()
    }
    owner_map = _get_user_profile_map(db, {item.owner_id for item in opportunities if item.owner_id})
    items = []
    for row in rows:
        opportunity = opportunity_map.get(row.opportunity_id)
        payload = serialize_opportunity_bidding(row)
        payload["opportunityName"] = opportunity.opportunity_name if opportunity else None
        payload["enterpriseId"] = opportunity.enterprise_id if opportunity else None
        payload["enterpriseName"] = enterprise_map.get(opportunity.enterprise_id) if opportunity else None
        payload["ownerId"] = opportunity.owner_id if opportunity else None
        payload["ownerName"] = owner_map.get(opportunity.owner_id, {}).get("name") if opportunity else None
        items.append(payload)

    counts_map = {
        status_code: count
        for status_code, count in summary_query.with_entities(
            OpportunityBidding.status, func.count(OpportunityBidding.id)
        )
        .group_by(OpportunityBidding.status)
        .all()
    }
    won_count = int(counts_map.get("WON", 0))
    stats = {
        "total": int(sum(counts_map.values())),
        "inProgressCount": int(
            sum(count for code, count in counts_map.items() if code in {"PENDING", "SUBMITTED"})
        ),
        "wonCount": won_count,
        "wonRate": round((won_count / max(sum(counts_map.values()), 1)) * 100, 2),
        "lostCount": int(sum(count for code, count in counts_map.items() if code in {"LOST", "ABANDONED"})),
    }
    return items, total, stats


def list_bidding_library(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    bidding_cycle: str | None = None,
    project_type: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int, dict, list[dict]]:
    """List bidding library records with reminders and KPI summaries."""
    query = db.query(BiddingLibrary).filter(BiddingLibrary.is_deleted.is_(False))
    summary_query = db.query(BiddingLibrary).filter(BiddingLibrary.is_deleted.is_(False))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_SCOPE_MODULES["bidding_library"])
    if visible_user_ids is None:
        pass
    elif not visible_user_ids:
        query = query.filter(BiddingLibrary.id.in_([-1]))
        summary_query = summary_query.filter(BiddingLibrary.id.in_([-1]))
    else:
        enterprise_subquery = (
            db.query(EnterpriseCustomer.id)
            .filter(
                EnterpriseCustomer.is_deleted.is_(False),
                or_(
                    EnterpriseCustomer.owner_id.in_(sorted(visible_user_ids)),
                    EnterpriseCustomer.created_by.in_(sorted(visible_user_ids)),
                ),
            )
            .subquery()
        )
        query = query.filter(
            or_(
                BiddingLibrary.created_by.in_(sorted(visible_user_ids)),
                BiddingLibrary.enterprise_id.in_(enterprise_subquery),
            )
        )
        summary_query = summary_query.filter(
            or_(
                BiddingLibrary.created_by.in_(sorted(visible_user_ids)),
                BiddingLibrary.enterprise_id.in_(enterprise_subquery),
            )
        )

    if keyword:
        enterprise_ids = [
            row[0]
            for row in db.query(EnterpriseCustomer.id)
            .filter(EnterpriseCustomer.enterprise_name.ilike(f"%{keyword}%"))
            .all()
        ]
        query = query.filter(BiddingLibrary.enterprise_id.in_(enterprise_ids or [-1]))
        summary_query = summary_query.filter(BiddingLibrary.enterprise_id.in_(enterprise_ids or [-1]))
    if bidding_cycle:
        query = query.filter(BiddingLibrary.bidding_cycle == bidding_cycle)
        summary_query = summary_query.filter(BiddingLibrary.bidding_cycle == bidding_cycle)
    if project_type:
        query = query.filter(BiddingLibrary.project_type == project_type)
        summary_query = summary_query.filter(BiddingLibrary.project_type == project_type)

    total = query.count()
    rows = (
        query.order_by(BiddingLibrary.updated_at.desc(), BiddingLibrary.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    enterprise_map = {
        row.id: row.enterprise_name
        for row in db.query(EnterpriseCustomer)
        .filter(EnterpriseCustomer.id.in_([item.enterprise_id for item in rows] or [-1]))
        .all()
    }
    reminder_user_ids = {
        user_id
        for row in rows
        for user_id in _normalize_list(row.reminder_recipients)
    }
    user_map = _get_user_profile_map(db, reminder_user_ids)
    items = [
        serialize_bidding_library(
            row,
            enterprise_map.get(row.enterprise_id),
            [user_map[user_id]["name"] for user_id in _normalize_list(row.reminder_recipients) if user_id in user_map],
        )
        for row in rows
    ]

    current_month = datetime.now(UTC).month
    reminder_items = [
        item
        for item in items
        if current_month in (item["historicalBiddingMonths"] or [])
    ][:3]
    stats = {
        "total": summary_query.count(),
        "yearlyCount": summary_query.filter(BiddingLibrary.bidding_cycle == "yearly").count(),
        "biYearlyCount": summary_query.filter(BiddingLibrary.bidding_cycle == "biyearly").count(),
        "focusThisMonthCount": len(reminder_items),
    }
    return items, total, stats, reminder_items


def get_bidding_detail(db: Session, bidding_id: int, current_user: UnifiedUser) -> dict:
    """Return one bidding detail with related opportunity and downstream records."""
    item = _get_bidding_or_404(db, bidding_id)
    opportunity = _get_opportunity_or_404(db, item.opportunity_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["bidding"],
        owner_id=opportunity.owner_id,
        fallback_user_id=opportunity.created_by,
    )
    enterprise = _get_enterprise_or_404(db, opportunity.enterprise_id)
    related_projects = (
        db.query(Project)
        .join(OpportunityProjectRelation, OpportunityProjectRelation.project_id == Project.id)
        .filter(
            OpportunityProjectRelation.opportunity_id == opportunity.id,
            Project.is_deleted.is_(False),
        )
        .order_by(Project.updated_at.desc(), Project.id.desc())
        .all()
    )
    related_contracts_query = db.query(Contract).filter(
        Contract.is_deleted.is_(False),
        Contract.status != "VOID",
        Contract.enterprise_id == enterprise.id,
    )
    if related_projects:
        project_ids = [project.id for project in related_projects]
        related_contracts_query = related_contracts_query.filter(
            or_(Contract.project_id.in_(project_ids), Contract.project_id.is_(None))
        )
    related_contracts = related_contracts_query.order_by(Contract.updated_at.desc(), Contract.id.desc()).all()
    library_item = None
    if item.synced_library_id:
        library_item = (
            db.query(BiddingLibrary)
            .filter(BiddingLibrary.id == item.synced_library_id, BiddingLibrary.is_deleted.is_(False))
            .first()
        )
    if library_item is None:
        library_item = (
            db.query(BiddingLibrary)
            .filter(
                BiddingLibrary.enterprise_id == enterprise.id,
                BiddingLibrary.project_type == (item.bidding_type or opportunity.opportunity_type or ""),
                BiddingLibrary.is_deleted.is_(False),
            )
            .order_by(BiddingLibrary.updated_at.desc(), BiddingLibrary.id.desc())
            .first()
        )
    return {
        "bidding": _serialize_bidding_context(db, item),
        "opportunity": serialize_opportunity(item=opportunity, enterprise_name=enterprise.enterprise_name),
        "enterprise": serialize_enterprise(enterprise),
        "relatedProjects": [serialize_project(project, enterprise.enterprise_name) for project in related_projects],
        "relatedContracts": [serialize_contract(contract, enterprise.enterprise_name) for contract in related_contracts],
        "libraryItem": serialize_bidding_library(library_item, enterprise.enterprise_name) if library_item else None,
    }


def assert_bidding_file_access(db: Session, bidding_id: int, key: str, current_user: UnifiedUser) -> None:
    """Validate whether the current user can read one bidding attachment key."""
    item = _get_bidding_or_404(db, bidding_id)
    opportunity = _get_opportunity_or_404(db, item.opportunity_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["bidding"],
        owner_id=opportunity.owner_id,
        fallback_user_id=opportunity.created_by,
    )
    document_keys = {
        str(document.get("key") or "")
        for document in _normalize_list(item.bidding_documents)
        if isinstance(document, dict)
    }
    if key not in document_keys:
        raise AppError("STORAGE-FILE-FORBIDDEN-001", "文件不属于当前业务记录", 403)


def assert_contract_file_access(db: Session, contract_id: int, key: str, current_user: UnifiedUser) -> None:
    """Validate whether the current user can read one contract attachment key."""
    item = _get_contract_or_404(db, contract_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["contract"],
        owner_id=item.owner_id,
        fallback_user_id=item.created_by,
    )
    document_keys = {
        str(document.get("key") or "")
        for document in _normalize_list(item.attachments)
        if isinstance(document, dict)
    }
    if key not in document_keys:
        raise AppError("STORAGE-FILE-FORBIDDEN-001", "文件不属于当前业务记录", 403)


def create_bidding_library_from_bidding(
    db: Session,
    bidding_id: int,
    payload: BiddingLibraryFromBiddingRequest,
    current_user: UnifiedUser,
) -> BiddingLibrary:
    """Create or update a periodic bidding library record from a bidding."""
    bidding = _get_bidding_or_404(db, bidding_id)
    opportunity = _get_opportunity_or_404(db, bidding.opportunity_id)
    enterprise = _get_enterprise_or_404(db, opportunity.enterprise_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["bidding_library"],
        owner_id=opportunity.owner_id,
        fallback_user_id=opportunity.created_by,
    )
    project_type = _normalize_text(bidding.bidding_type) or _normalize_text(opportunity.opportunity_type) or "综合项目"
    existing = (
        db.query(BiddingLibrary)
        .filter(
            BiddingLibrary.enterprise_id == enterprise.id,
            BiddingLibrary.project_type == project_type,
            BiddingLibrary.is_deleted.is_(False),
        )
        .order_by(BiddingLibrary.updated_at.desc(), BiddingLibrary.id.desc())
        .first()
    )
    months = payload.historical_bidding_months
    if not months and bidding.bid_deadline:
        try:
            months = [date.fromisoformat(bidding.bid_deadline[:10]).month]
        except ValueError:
            months = []
    last_winner = _normalize_text(payload.last_winner)
    if last_winner is None:
        lost_review = bidding.lost_review or {}
        last_winner = _normalize_text(str(lost_review.get("winner") or "")) or enterprise.enterprise_name
    amount_range = _normalize_text(payload.estimated_amount_range)
    if amount_range is None:
        amount = _as_float(bidding.budget_amount) or _as_float(bidding.bid_amount)
        amount_range = f"{amount:,.2f}" if amount is not None else None
    item = existing or BiddingLibrary(
        enterprise_id=enterprise.id,
        project_type=project_type,
        created_by=current_user.id,
    )
    item.bidding_cycle = _normalize_text(payload.bidding_cycle) or "yearly"
    item.historical_bidding_months = months
    item.last_bidding_date = _normalize_text(bidding.bid_deadline)
    item.last_winner = last_winner
    item.estimated_amount_range = amount_range
    item.reminder_days_advance = payload.reminder_days_advance
    item.reminder_recipients = payload.reminder_recipients
    item.related_bids = sorted(set(_normalize_list(item.related_bids) + [bidding.id]))
    item.remark = _normalize_text(payload.remark) or _normalize_text(bidding.remark)
    item.updated_by = current_user.id
    db.add(item)
    db.flush()
    bidding.is_periodic = True
    bidding.synced_library_id = item.id
    bidding.updated_by = current_user.id
    db.add(bidding)
    db.commit()
    db.refresh(item)
    return item


def create_bidding_library(
    db: Session,
    payload: BiddingLibraryCreateRequest,
    current_user: UnifiedUser,
) -> BiddingLibrary:
    """Create one bidding library record."""
    enterprise = _get_enterprise_or_404(db, payload.enterprise_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["bidding_library"],
        owner_id=enterprise.owner_id,
        fallback_user_id=enterprise.created_by,
    )
    item = BiddingLibrary(
        enterprise_id=payload.enterprise_id,
        project_type=payload.project_type.strip(),
        bidding_cycle=_normalize_text(payload.bidding_cycle),
        historical_bidding_months=payload.historical_bidding_months,
        last_bidding_date=_normalize_text(payload.last_bidding_date),
        last_winner=_normalize_text(payload.last_winner),
        estimated_amount_range=_normalize_text(payload.estimated_amount_range),
        reminder_days_advance=payload.reminder_days_advance,
        reminder_recipients=payload.reminder_recipients,
        related_bids=payload.related_bids,
        remark=_normalize_text(payload.remark),
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_bidding_library(
    db: Session,
    bidding_library_id: int,
    payload: BiddingLibraryUpdateRequest,
    current_user: UnifiedUser,
) -> BiddingLibrary:
    """Update one bidding library record."""
    item = _get_bidding_library_or_404(db, bidding_library_id)
    enterprise = _get_enterprise_or_404(db, payload.enterprise_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["bidding_library"],
        owner_id=item.created_by,
        fallback_user_id=enterprise.owner_id or enterprise.created_by,
    )
    item.enterprise_id = payload.enterprise_id
    item.project_type = payload.project_type.strip()
    item.bidding_cycle = _normalize_text(payload.bidding_cycle)
    item.historical_bidding_months = payload.historical_bidding_months
    item.last_bidding_date = _normalize_text(payload.last_bidding_date)
    item.last_winner = _normalize_text(payload.last_winner)
    item.estimated_amount_range = _normalize_text(payload.estimated_amount_range)
    item.reminder_days_advance = payload.reminder_days_advance
    item.reminder_recipients = payload.reminder_recipients
    item.related_bids = payload.related_bids
    item.remark = _normalize_text(payload.remark)
    item.updated_by = current_user.id
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def list_enterprises(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    status: str | None = None,
    owner_id: int | None = None,
    city: str | None = None,
    industry: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int, dict]:
    """List enterprises with paginated summaries."""
    query = db.query(EnterpriseCustomer).filter(EnterpriseCustomer.is_deleted.is_(False))
    summary_query = db.query(EnterpriseCustomer).filter(EnterpriseCustomer.is_deleted.is_(False))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_SCOPE_MODULES["enterprise"])
    query = _apply_related_user_scope_filter(
        query,
        EnterpriseCustomer.owner_id,
        EnterpriseCustomer.created_by,
        visible_user_ids,
    )
    summary_query = _apply_related_user_scope_filter(
        summary_query,
        EnterpriseCustomer.owner_id,
        EnterpriseCustomer.created_by,
        visible_user_ids,
    )

    if keyword:
        query = query.filter(
            or_(
                EnterpriseCustomer.enterprise_name.ilike(f"%{keyword}%"),
                EnterpriseCustomer.contact_name.ilike(f"%{keyword}%"),
                EnterpriseCustomer.contact_phone.ilike(f"%{keyword}%"),
            )
        )
        summary_query = summary_query.filter(
            or_(
                EnterpriseCustomer.enterprise_name.ilike(f"%{keyword}%"),
                EnterpriseCustomer.contact_name.ilike(f"%{keyword}%"),
                EnterpriseCustomer.contact_phone.ilike(f"%{keyword}%"),
            )
        )
    if status:
        query = query.filter(EnterpriseCustomer.status == status)
        summary_query = summary_query.filter(EnterpriseCustomer.status == status)
    if owner_id:
        query = query.filter(EnterpriseCustomer.owner_id == owner_id)
        summary_query = summary_query.filter(EnterpriseCustomer.owner_id == owner_id)
    if city:
        query = query.filter(cast(EnterpriseCustomer.city, String).ilike(f"%{city}%"))
        summary_query = summary_query.filter(cast(EnterpriseCustomer.city, String).ilike(f"%{city}%"))
    if industry:
        query = query.filter(EnterpriseCustomer.industry == industry)
        summary_query = summary_query.filter(EnterpriseCustomer.industry == industry)

    total = query.count()
    rows = (
        query.order_by(EnterpriseCustomer.updated_at.desc(), EnterpriseCustomer.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    enterprise_ids = [item.id for item in rows]
    owner_map = _get_user_profile_map(db, {item.owner_id for item in rows if item.owner_id})

    opportunity_counts = {
        enterprise_id: count
        for enterprise_id, count in (
            db.query(Opportunity.enterprise_id, func.count(Opportunity.id))
            .filter(
                Opportunity.enterprise_id.in_(enterprise_ids or [-1]),
                Opportunity.is_deleted.is_(False),
            )
            .group_by(Opportunity.enterprise_id)
            .all()
        )
    }
    project_counts = {
        enterprise_id: count
        for enterprise_id, count in (
            db.query(Project.enterprise_id, func.count(Project.id))
            .filter(Project.enterprise_id.in_(enterprise_ids or [-1]), Project.is_deleted.is_(False))
            .group_by(Project.enterprise_id)
            .all()
        )
    }
    metric_map = _get_enterprise_metric_map(db, enterprise_ids)
    total_contract_value = (
        db.query(func.coalesce(func.sum(Contract.amount), 0))
        .filter(
            Contract.is_deleted.is_(False),
            Contract.status != "VOID",
        )
        .scalar()
    )

    stats = {
        "total": summary_query.count(),
        "activeCount": summary_query.filter(EnterpriseCustomer.status == "ACTIVE").count(),
        "highValueCount": summary_query.filter(EnterpriseCustomer.customer_level.in_(["A", "VIP"])).count(),
        "totalContractValue": _as_float(total_contract_value) or 0,
    }

    items = []
    for row in rows:
        payload = serialize_enterprise(row, owner_map.get(row.owner_id, {}).get("name"))
        payload["opportunityCount"] = int(opportunity_counts.get(row.id, 0))
        payload["projectCount"] = int(project_counts.get(row.id, 0))
        payload["metrics"] = metric_map.get(
            row.id,
            {
                "activeContractCount": 0,
                "totalContractValue": 0,
                "activeProjectCount": 0,
                "totalTraineeCount": 0,
            },
        )
        items.append(payload)
    return items, total, stats


def create_enterprise(db: Session, payload: EnterpriseCreateRequest, current_user: UnifiedUser) -> EnterpriseCustomer:
    """Create one enterprise master record."""
    enterprise_name = payload.enterprise_name.strip()
    _ensure_enterprise_name_unique(db, enterprise_name)
    item = EnterpriseCustomer(
        enterprise_name=enterprise_name,
        unified_social_credit_code=_normalize_text(payload.unified_social_credit_code),
        industry=_normalize_text(payload.industry),
        company_size=_normalize_text(payload.company_size),
        city=_normalize_region_codes(payload.city),
        address=_normalize_text(payload.address),
        customer_level=_normalize_text(payload.customer_level),
        contact_name=_normalize_text(payload.contact_name),
        contact_phone=_normalize_text(payload.contact_phone),
        owner_id=payload.owner_id,
        status=payload.status,
        remark=_normalize_text(payload.remark),
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_enterprise(
    db: Session,
    enterprise_id: int,
    payload: EnterpriseUpdateRequest,
    current_user: UnifiedUser,
) -> EnterpriseCustomer:
    """Update one enterprise master record."""
    item = _get_enterprise_or_404(db, enterprise_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["enterprise"],
        owner_id=item.owner_id,
        fallback_user_id=item.created_by,
    )
    enterprise_name = payload.enterprise_name.strip()
    _ensure_enterprise_name_unique(db, enterprise_name, current_id=enterprise_id)
    item.enterprise_name = enterprise_name
    item.unified_social_credit_code = _normalize_text(payload.unified_social_credit_code)
    item.industry = _normalize_text(payload.industry)
    item.company_size = _normalize_text(payload.company_size)
    item.city = _normalize_region_codes(payload.city)
    item.address = _normalize_text(payload.address)
    item.customer_level = _normalize_text(payload.customer_level)
    item.contact_name = _normalize_text(payload.contact_name)
    item.contact_phone = _normalize_text(payload.contact_phone)
    item.owner_id = payload.owner_id
    item.status = payload.status
    item.remark = _normalize_text(payload.remark)
    item.updated_by = current_user.id
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def get_enterprise_detail(db: Session, enterprise_id: int, current_user: UnifiedUser) -> dict:
    """Return enterprise detail with contacts, opportunities, projects and recent follow-ups."""
    item = _get_enterprise_or_404(db, enterprise_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["enterprise"],
        owner_id=item.owner_id,
        fallback_user_id=item.created_by,
    )
    contacts = (
        db.query(EnterpriseContact)
        .filter(
            EnterpriseContact.enterprise_id == enterprise_id,
            EnterpriseContact.is_deleted.is_(False),
        )
        .order_by(EnterpriseContact.is_primary.desc(), EnterpriseContact.updated_at.desc())
        .all()
    )
    opportunities = (
        db.query(Opportunity)
        .filter(Opportunity.enterprise_id == enterprise_id, Opportunity.is_deleted.is_(False))
        .order_by(Opportunity.updated_at.desc(), Opportunity.id.desc())
        .all()
    )
    projects = (
        db.query(Project)
        .filter(Project.enterprise_id == enterprise_id, Project.is_deleted.is_(False))
        .order_by(Project.updated_at.desc(), Project.id.desc())
        .all()
    )
    owner_ids = {item.owner_id} | {row.owner_id for row in opportunities} | {row.owner_id for row in projects}
    owner_map = _get_user_profile_map(db, {user_id for user_id in owner_ids if user_id})
    follow_scope = defaultdict(list)
    if opportunities:
        follow_scope["opportunity"] = [row.id for row in opportunities]
    if projects:
        follow_scope["project"] = [row.id for row in projects]
    follow_records: list[FollowRecord] = []
    if follow_scope:
        conditions = []
        if follow_scope.get("opportunity"):
            conditions.append(
                (FollowRecord.biz_type == "opportunity") & FollowRecord.biz_id.in_(follow_scope["opportunity"])
            )
        if follow_scope.get("project"):
            conditions.append((FollowRecord.biz_type == "project") & FollowRecord.biz_id.in_(follow_scope["project"]))
        follow_records = (
            db.query(FollowRecord)
            .filter(or_(*conditions))
            .order_by(FollowRecord.created_at.desc(), FollowRecord.id.desc())
            .limit(10)
            .all()
    )
    follow_creator_map = _get_user_profile_map(db, {record.created_by for record in follow_records})
    intelligence_records = (
        db.query(OpportunityIntelligenceRecord, EnterpriseContact, Opportunity)
        .join(OpportunityContact, OpportunityContact.id == OpportunityIntelligenceRecord.opportunity_contact_id)
        .join(EnterpriseContact, EnterpriseContact.id == OpportunityIntelligenceRecord.contact_id)
        .join(Opportunity, Opportunity.id == OpportunityIntelligenceRecord.opportunity_id)
        .filter(
            Opportunity.enterprise_id == enterprise_id,
            OpportunityIntelligenceRecord.is_deleted.is_(False),
        )
        .order_by(OpportunityIntelligenceRecord.created_at.desc(), OpportunityIntelligenceRecord.id.desc())
        .all()
    )
    intelligence_creator_map = _get_user_profile_map(db, {record.created_by for record, _, _ in intelligence_records})
    metric_map = _get_enterprise_metric_map(db, [enterprise_id])
    metrics = metric_map.get(
        enterprise_id,
        {
            "activeContractCount": 0,
            "totalContractValue": 0,
            "activeProjectCount": 0,
            "totalTraineeCount": 0,
        },
    )
    enterprise_payload = serialize_enterprise(item, owner_map.get(item.owner_id, {}).get("name"))
    enterprise_payload["metrics"] = metrics
    return {
        "enterprise": enterprise_payload,
        "contacts": [serialize_enterprise_contact(contact) for contact in contacts],
        "opportunities": [
            serialize_opportunity(row, item.enterprise_name, owner_map.get(row.owner_id, {}).get("name"))
            for row in opportunities
        ],
        "projects": [
            serialize_project(row, item.enterprise_name, owner_map.get(row.owner_id, {}).get("name"))
            for row in projects
        ],
        "opportunityIntelligenceRecords": [
            {
                **serialize_opportunity_intelligence_record(record, contact, opportunity),
                "creatorName": intelligence_creator_map.get(record.created_by, {}).get("name"),
                "creatorAvatar": intelligence_creator_map.get(record.created_by, {}).get("avatar"),
            }
            for record, contact, opportunity in intelligence_records
        ],
        "recentFollowRecords": [
            serialize_follow_record(
                record,
                follow_creator_map.get(record.created_by, {}).get("name"),
                follow_creator_map.get(record.created_by, {}).get("avatar"),
            )
            for record in follow_records
        ],
        "summary": {
            "opportunityCount": len(opportunities),
            "projectCount": len(projects),
            "wonOpportunityCount": sum(1 for row in opportunities if row.stage == "won"),
            "activeProjectCount": sum(1 for row in projects if row.project_stage not in {"project_closure", "terminated"}),
            "activeContractCount": int(metrics["activeContractCount"]),
            "totalContractValue": _as_float(metrics["totalContractValue"]) or 0,
            "totalTraineeCount": int(metrics["totalTraineeCount"]),
        },
    }


def create_enterprise_contact(
    db: Session,
    payload: EnterpriseContactCreateRequest,
    current_user: UnifiedUser,
) -> EnterpriseContact:
    """Create one enterprise contact under the selected enterprise."""
    enterprise = _get_enterprise_or_404(db, payload.enterprise_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["enterprise"],
        owner_id=enterprise.owner_id,
        fallback_user_id=enterprise.created_by,
    )
    item = EnterpriseContact(
        enterprise_id=payload.enterprise_id,
        name=payload.name.strip(),
        position=_normalize_text(payload.position),
        department=_normalize_text(payload.department),
        phone=_normalize_text(payload.phone),
        email=_normalize_text(payload.email),
        wechat=_normalize_text(payload.wechat),
        communication_preference=_normalize_text(payload.communication_preference),
        is_primary=payload.is_primary,
        contact_frequency=payload.contact_frequency,
        remark=_normalize_text(payload.remark),
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    if payload.is_primary:
        db.query(EnterpriseContact).filter(
            EnterpriseContact.enterprise_id == payload.enterprise_id,
            EnterpriseContact.is_deleted.is_(False),
        ).update({"is_primary": False}, synchronize_session=False)
    db.add(item)
    db.flush()
    _sync_enterprise_primary_contact(db, payload.enterprise_id)
    db.commit()
    db.refresh(item)
    return item


def update_enterprise_contact(
    db: Session,
    contact_id: int,
    payload: EnterpriseContactUpdateRequest,
    current_user: UnifiedUser,
) -> EnterpriseContact:
    """Update one enterprise contact record."""
    item = _get_contact_or_404(db, contact_id)
    enterprise = _get_enterprise_or_404(db, item.enterprise_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["enterprise"],
        owner_id=enterprise.owner_id,
        fallback_user_id=enterprise.created_by,
    )
    if payload.is_primary:
        db.query(EnterpriseContact).filter(
            EnterpriseContact.enterprise_id == item.enterprise_id,
            EnterpriseContact.id != item.id,
            EnterpriseContact.is_deleted.is_(False),
        ).update({"is_primary": False}, synchronize_session=False)
    item.name = payload.name.strip()
    item.position = _normalize_text(payload.position)
    item.department = _normalize_text(payload.department)
    item.phone = _normalize_text(payload.phone)
    item.email = _normalize_text(payload.email)
    item.wechat = _normalize_text(payload.wechat)
    item.communication_preference = _normalize_text(payload.communication_preference)
    item.is_primary = payload.is_primary
    item.contact_frequency = payload.contact_frequency
    item.remark = _normalize_text(payload.remark)
    item.updated_by = current_user.id
    db.add(item)
    _sync_enterprise_primary_contact(db, item.enterprise_id)
    db.commit()
    db.refresh(item)
    return item


def list_opportunities(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    stage: str | None = None,
    opportunity_type: str | None = None,
    owner_id: int | None = None,
    enterprise_id: int | None = None,
    need_bidding: bool | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int, dict, list[dict]]:
    """List opportunities with stage summaries and KPI stats."""
    query = db.query(Opportunity).filter(Opportunity.is_deleted.is_(False))
    summary_query = db.query(Opportunity).filter(Opportunity.is_deleted.is_(False))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_SCOPE_MODULES["opportunity"])
    query = _apply_related_user_scope_filter(
        query,
        Opportunity.owner_id,
        Opportunity.created_by,
        visible_user_ids,
    )
    summary_query = _apply_related_user_scope_filter(
        summary_query,
        Opportunity.owner_id,
        Opportunity.created_by,
        visible_user_ids,
    )

    if keyword:
        query = query.join(EnterpriseCustomer, EnterpriseCustomer.id == Opportunity.enterprise_id).filter(
            or_(
                Opportunity.opportunity_name.ilike(f"%{keyword}%"),
                EnterpriseCustomer.enterprise_name.ilike(f"%{keyword}%"),
            )
        )
        summary_query = summary_query.join(
            EnterpriseCustomer, EnterpriseCustomer.id == Opportunity.enterprise_id
        ).filter(
            or_(
                Opportunity.opportunity_name.ilike(f"%{keyword}%"),
                EnterpriseCustomer.enterprise_name.ilike(f"%{keyword}%"),
            )
        )
    if owner_id:
        query = query.filter(Opportunity.owner_id == owner_id)
        summary_query = summary_query.filter(Opportunity.owner_id == owner_id)
    if enterprise_id:
        query = query.filter(Opportunity.enterprise_id == enterprise_id)
        summary_query = summary_query.filter(Opportunity.enterprise_id == enterprise_id)
    if opportunity_type:
        query = query.filter(Opportunity.opportunity_type == opportunity_type)
        summary_query = summary_query.filter(Opportunity.opportunity_type == opportunity_type)
    if need_bidding is not None:
        query = query.filter(Opportunity.need_bidding.is_(need_bidding))
        summary_query = summary_query.filter(Opportunity.need_bidding.is_(need_bidding))

    stage_rows = (
        summary_query.with_entities(Opportunity.stage, func.count(Opportunity.id))
        .group_by(Opportunity.stage)
        .all()
    )
    if stage:
        query = query.filter(Opportunity.stage == stage)

    total = query.count()
    rows = (
        query.order_by(Opportunity.updated_at.desc(), Opportunity.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    enterprise_map = {
        row.id: row.enterprise_name
        for row in db.query(EnterpriseCustomer.id, EnterpriseCustomer.enterprise_name)
        .filter(EnterpriseCustomer.id.in_([item.enterprise_id for item in rows] or [-1]))
        .all()
    }
    owner_map = _get_user_profile_map(db, {item.owner_id for item in rows})
    contract_rows = (
        db.query(Contract)
        .filter(
            Contract.opportunity_id.in_([item.id for item in rows if item.stage == "won"] or [-1]),
            Contract.is_deleted.is_(False),
        )
        .order_by(Contract.updated_at.desc(), Contract.id.desc())
        .all()
    )
    contract_map: dict[int, Contract] = {}
    for contract in contract_rows:
        if contract.opportunity_id is not None and contract.opportunity_id not in contract_map:
            contract_map[contract.opportunity_id] = contract
    items = [
        serialize_opportunity(
            row,
            enterprise_map.get(row.enterprise_id),
            owner_map.get(row.owner_id, {}).get("name"),
        )
        for row in rows
    ]
    for item in items:
        contract = contract_map.get(item["id"])
        if contract is not None:
            item["contractId"] = contract.id
            item["contractNo"] = contract.contract_no

    counts_map = {stage_code: count for stage_code, count in stage_rows}
    stage_summary = [
        {"stageCode": "all", "label": "全部", "count": sum(counts_map.values())}
    ] + [
        {
            "stageCode": item["code"],
            "label": item["label"],
            "count": int(counts_map.get(item["code"], 0)),
        }
        for item in OPPORTUNITY_STAGE_OPTIONS
    ]

    won_count = int(counts_map.get("won", 0))
    stats = {
        "total": int(sum(counts_map.values())),
        "pipelineAmount": _as_float(
            summary_query.with_entities(func.coalesce(func.sum(Opportunity.estimated_amount), 0)).scalar()
        )
        or 0,
        "openCount": int(sum(count for code, count in counts_map.items() if code not in {"won", "lost"})),
        "wonRate": round((won_count / max(sum(counts_map.values()), 1)) * 100, 2),
    }
    return items, total, stats, stage_summary


def create_opportunity(
    db: Session,
    payload: OpportunityCreateRequest,
    current_user: UnifiedUser,
) -> Opportunity:
    """Create one opportunity under the selected enterprise."""
    enterprise = _get_enterprise_or_404(db, payload.enterprise_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["opportunity"],
        owner_id=enterprise.owner_id,
        fallback_user_id=enterprise.created_by,
    )
    item = Opportunity(
        opportunity_name=payload.opportunity_name.strip(),
        enterprise_id=payload.enterprise_id,
        owner_id=payload.owner_id,
        source=_normalize_text(payload.source),
        opportunity_type=_normalize_text(payload.opportunity_type),
        certificate_type=_normalize_text(payload.certificate_type),
        estimated_amount=payload.estimated_amount,
        quote_amount=payload.quote_amount,
        estimated_people=payload.estimated_people,
        probability=payload.probability,
        stage="initial_contact",
        stage_status="ACTIVE",
        current_stage_entered_at=_now_iso(),
        expected_close_date=_normalize_text(payload.expected_close_date),
        need_bidding=payload.need_bidding,
        bidding_status=_normalize_text(payload.bidding_status),
        status="ACTIVE",
        remark=_normalize_text(payload.remark),
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_opportunity(
    db: Session,
    opportunity_id: int,
    payload: OpportunityUpdateRequest,
    current_user: UnifiedUser,
) -> Opportunity:
    """Update core fields of one opportunity record."""
    item = _get_opportunity_or_404(db, opportunity_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["opportunity"],
        owner_id=item.owner_id,
        fallback_user_id=item.created_by,
    )
    target_enterprise = _get_enterprise_or_404(db, payload.enterprise_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["enterprise"],
        owner_id=target_enterprise.owner_id,
        fallback_user_id=target_enterprise.created_by,
    )
    item.opportunity_name = payload.opportunity_name.strip()
    item.enterprise_id = payload.enterprise_id
    item.owner_id = payload.owner_id
    item.source = _normalize_text(payload.source)
    item.opportunity_type = _normalize_text(payload.opportunity_type)
    item.certificate_type = _normalize_text(payload.certificate_type)
    item.estimated_amount = payload.estimated_amount
    item.quote_amount = payload.quote_amount
    item.estimated_people = payload.estimated_people
    item.probability = payload.probability
    item.expected_close_date = _normalize_text(payload.expected_close_date)
    item.need_bidding = payload.need_bidding
    item.bidding_status = _normalize_text(payload.bidding_status)
    item.remark = _normalize_text(payload.remark)
    item.updated_by = current_user.id
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def get_opportunity_detail(db: Session, opportunity_id: int, current_user: UnifiedUser) -> dict:
    """Return one opportunity detail with stage logs, key people, bidding and related projects."""
    item = _get_opportunity_or_404(db, opportunity_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["opportunity"],
        owner_id=item.owner_id,
        fallback_user_id=item.created_by,
    )
    enterprise = _get_enterprise_or_404(db, item.enterprise_id)
    owner_map = _get_user_profile_map(db, {item.owner_id})
    relation_rows = (
        db.query(OpportunityProjectRelation, Project)
        .join(Project, Project.id == OpportunityProjectRelation.project_id)
        .filter(
            OpportunityProjectRelation.opportunity_id == opportunity_id,
            Project.is_deleted.is_(False),
        )
        .order_by(Project.updated_at.desc(), Project.id.desc())
        .all()
    )
    related_projects = [serialize_project(project) for _, project in relation_rows]
    opportunity_contacts = (
        db.query(OpportunityContact, EnterpriseContact)
        .join(EnterpriseContact, EnterpriseContact.id == OpportunityContact.contact_id)
        .filter(
            OpportunityContact.opportunity_id == opportunity_id,
            OpportunityContact.is_deleted.is_(False),
            EnterpriseContact.is_deleted.is_(False),
        )
        .order_by(OpportunityContact.is_key_person.desc(), OpportunityContact.updated_at.desc())
        .all()
    )
    biddings = (
        db.query(OpportunityBidding)
        .filter(OpportunityBidding.opportunity_id == opportunity_id)
        .order_by(OpportunityBidding.updated_at.desc(), OpportunityBidding.id.desc())
        .all()
    )
    opportunity_contract = _get_latest_contract_by_opportunity(db, opportunity_id)
    opportunity_contract_owner_map = _get_user_profile_map(
        db,
        {opportunity_contract.owner_id} if opportunity_contract and opportunity_contract.owner_id else set(),
    )
    intelligence_records = (
        db.query(OpportunityIntelligenceRecord, EnterpriseContact)
        .join(EnterpriseContact, EnterpriseContact.id == OpportunityIntelligenceRecord.contact_id)
        .filter(
            OpportunityIntelligenceRecord.opportunity_id == opportunity_id,
            OpportunityIntelligenceRecord.is_deleted.is_(False),
        )
        .order_by(OpportunityIntelligenceRecord.created_at.desc(), OpportunityIntelligenceRecord.id.desc())
        .all()
    )
    follow_records = (
        db.query(FollowRecord)
        .filter(FollowRecord.biz_type == "opportunity", FollowRecord.biz_id == opportunity_id)
        .order_by(FollowRecord.created_at.desc(), FollowRecord.id.desc())
        .all()
    )
    follow_creator_map = _get_user_profile_map(db, {record.created_by for record in follow_records})
    intelligence_creator_map = _get_user_profile_map(db, {record.created_by for record, _ in intelligence_records})
    follow_count_map = defaultdict(int)
    for record in follow_records:
        if record.stage_code:
            follow_count_map[record.stage_code] += 1
    return {
        "opportunity": serialize_opportunity(
            item,
            enterprise.enterprise_name,
            owner_map.get(item.owner_id, {}).get("name"),
        ),
        "enterprise": serialize_enterprise(enterprise),
        "opportunityContract": (
            serialize_contract(
                opportunity_contract,
                enterprise.enterprise_name,
                None,
                item.opportunity_name,
                opportunity_contract_owner_map.get(opportunity_contract.owner_id, {}).get("name")
                if opportunity_contract and opportunity_contract.owner_id
                else None,
                None,
            )
            if opportunity_contract
            else None
        ),
        "contacts": [
            serialize_opportunity_contact(relation, contact)
            for relation, contact in opportunity_contacts
        ],
        "opportunityIntelligenceRecords": [
            {
                **serialize_opportunity_intelligence_record(record, contact, item),
                "creatorName": intelligence_creator_map.get(record.created_by, {}).get("name"),
                "creatorAvatar": intelligence_creator_map.get(record.created_by, {}).get("avatar"),
            }
            for record, contact in intelligence_records
        ],
        "biddings": [serialize_opportunity_bidding(row) for row in biddings],
        "relatedProjects": related_projects,
        "followRecords": [
            serialize_follow_record(
                record,
                follow_creator_map.get(record.created_by, {}).get("name"),
                follow_creator_map.get(record.created_by, {}).get("avatar"),
            )
            for record in follow_records
        ],
        "followSummary": [
            {
                "stageCode": stage_item["code"],
                "label": stage_item["label"],
                "count": int(follow_count_map.get(stage_item["code"], 0)),
            }
            for stage_item in OPPORTUNITY_STAGE_OPTIONS
            if item.need_bidding or stage_item["code"] != "bidding"
        ],
    }


def change_opportunity_stage(
    db: Session,
    opportunity_id: int,
    payload: OpportunityStageChangeRequest,
    current_user: UnifiedUser,
) -> Opportunity:
    """Advance an opportunity to any valid target stage and persist a stage log."""
    item = _get_opportunity_or_404(db, opportunity_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["opportunity"],
        owner_id=item.owner_id,
        fallback_user_id=item.created_by,
    )
    to_stage = payload.to_stage.strip()
    if item.stage == "bidding" and to_stage == "commercial_negotiation":
        item._has_submitted_bid = (
            db.query(OpportunityBidding.id)
            .filter(
                OpportunityBidding.opportunity_id == item.id,
                OpportunityBidding.status.in_(["SUBMITTED", "WON"]),
            )
            .first()
            is not None
        )
    _validate_opportunity_stage_transition(item, to_stage)
    previous_stage = item.stage
    item.stage = to_stage
    item.current_stage_entered_at = _now_iso()
    item.stage_status = "CLOSED" if to_stage in {"won", "lost"} else "ACTIVE"
    item.updated_by = current_user.id
    if to_stage == "won":
        item.status = "WON"
        item.win_at = _now_iso()
        item.lost_at = None
        item.lost_reason = None
        item.competitor_name = None
        item.reactivatable = False
    elif to_stage == "lost":
        item.status = "LOST"
        item.lost_at = _now_iso()
        item.lost_reason = _normalize_text(payload.lost_reason)
        item.competitor_name = _normalize_text(payload.competitor_name)
        item.reactivatable = payload.reactivatable
    else:
        item.status = "ACTIVE"
        item.win_at = None
    db.add(item)
    _upsert_stage_change_record(
        db,
        biz_type="opportunity",
        biz_id=item.id,
        from_stage=previous_stage,
        to_stage=to_stage,
        change_reason=_normalize_text(payload.change_reason),
        current_user=current_user,
    )
    set_audit_target("crm_opportunity", item.id, item.opportunity_name)
    set_audit_content(
        f"推进商机【{item.opportunity_name}】阶段至【{_get_stage_label_by_biz_type('opportunity', to_stage)}】"
    )
    set_audit_diff(
        {
            "opportunityId": item.id,
            "fromStage": previous_stage,
            "toStage": to_stage,
            "status": item.status,
            "changeReason": _normalize_text(payload.change_reason),
        }
    )
    db.commit()
    db.refresh(item)
    return item


def create_opportunity_follow_record(
    db: Session,
    opportunity_id: int,
    payload: FollowRecordCreateRequest,
    current_user: UnifiedUser,
) -> FollowRecord:
    """Create one follow record under the current opportunity stage."""
    opportunity = _get_opportunity_or_404(db, opportunity_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["opportunity"],
        owner_id=opportunity.owner_id,
        fallback_user_id=opportunity.created_by,
    )
    record = FollowRecord(
        biz_type="opportunity",
        biz_id=opportunity_id,
        stage_code=opportunity.stage,
        record_type="normal",
        follow_way=_normalize_text(payload.follow_way),
        content=payload.content.strip(),
        next_action=_normalize_text(payload.next_action),
        next_follow_time=_normalize_text(payload.next_follow_time),
        attachments=payload.attachments,
        created_by=current_user.id,
    )
    opportunity.last_follow_time = _now_iso()
    opportunity.next_follow_time = _normalize_text(payload.next_follow_time)
    opportunity.updated_by = current_user.id
    db.add(record)
    db.add(opportunity)
    db.commit()
    db.refresh(record)
    return record


def create_opportunity_contact(
    db: Session,
    opportunity_id: int,
    payload: OpportunityContactCreateRequest,
    current_user: UnifiedUser,
) -> OpportunityContact:
    """Create one opportunity-specific key contact or inside source record."""
    opportunity = _get_opportunity_or_404(db, opportunity_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["opportunity"],
        owner_id=opportunity.owner_id,
        fallback_user_id=opportunity.created_by,
    )
    contact = _get_contact_or_404(db, payload.contact_id)
    if contact.enterprise_id != opportunity.enterprise_id:
        raise AppError("CRM-OPPORTUNITY-CONTACT-001", "关键人必须来自当前企业联系人库", 400)
    exists = (
        db.query(OpportunityContact)
        .filter(
            OpportunityContact.opportunity_id == opportunity_id,
            OpportunityContact.contact_id == payload.contact_id,
            OpportunityContact.is_deleted.is_(False),
        )
        .first()
    )
    if exists is not None:
        raise AppError("CRM-OPPORTUNITY-CONTACT-002", "该联系人已存在于当前商机", 409)
    item = OpportunityContact(
        opportunity_id=opportunity_id,
        contact_id=payload.contact_id,
        role_type=_normalize_text(payload.role_type),
        influence_level=_normalize_text(payload.influence_level),
        attitude=_normalize_text(payload.attitude),
        relationship_level=_normalize_text(payload.relationship_level),
        is_key_person=payload.is_key_person,
        is_inside_source=payload.is_inside_source,
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_opportunity_contact(
    db: Session,
    opportunity_contact_id: int,
    payload: OpportunityContactUpdateRequest,
    current_user: UnifiedUser,
) -> OpportunityContact:
    """Update one opportunity key-contact relationship record."""
    item = (
        db.query(OpportunityContact)
        .filter(
            OpportunityContact.id == opportunity_contact_id,
            OpportunityContact.is_deleted.is_(False),
        )
        .first()
    )
    if item is None:
        raise AppError("CRM-OPPORTUNITY-CONTACT-003", "商机关联人不存在", 404)
    opportunity = _get_opportunity_or_404(db, item.opportunity_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["opportunity"],
        owner_id=opportunity.owner_id,
        fallback_user_id=opportunity.created_by,
    )
    item.role_type = _normalize_text(payload.role_type)
    item.influence_level = _normalize_text(payload.influence_level)
    item.attitude = _normalize_text(payload.attitude)
    item.relationship_level = _normalize_text(payload.relationship_level)
    item.is_key_person = payload.is_key_person
    item.is_inside_source = payload.is_inside_source
    item.updated_by = current_user.id
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_opportunity_intelligence_record(
    db: Session,
    intelligence_record_id: int,
    payload: OpportunityIntelligenceRecordUpdateRequest,
    current_user: UnifiedUser,
) -> OpportunityIntelligenceRecord:
    """Update one opportunity intelligence timeline record."""
    item = (
        db.query(OpportunityIntelligenceRecord)
        .filter(
            OpportunityIntelligenceRecord.id == intelligence_record_id,
            OpportunityIntelligenceRecord.is_deleted.is_(False),
        )
        .first()
    )
    if item is None:
        raise AppError("CRM-OPPORTUNITY-INTELLIGENCE-002", "商机情报记录不存在", 404)
    opportunity = _get_opportunity_or_404(db, item.opportunity_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["opportunity"],
        owner_id=opportunity.owner_id,
        fallback_user_id=opportunity.created_by,
    )
    item.intelligence_time = _normalize_text(payload.intelligence_time)
    item.intelligence_note = payload.intelligence_note.strip()
    item.updated_by = current_user.id
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def list_opportunity_intelligence_records(
    db: Session,
    opportunity_id: int,
    current_user: UnifiedUser,
) -> list[dict]:
    """Return one opportunity intelligence timeline."""
    opportunity = _get_opportunity_or_404(db, opportunity_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["opportunity"],
        owner_id=opportunity.owner_id,
        fallback_user_id=opportunity.created_by,
    )
    rows = (
        db.query(OpportunityIntelligenceRecord, OpportunityContact, EnterpriseContact)
        .join(OpportunityContact, OpportunityContact.id == OpportunityIntelligenceRecord.opportunity_contact_id)
        .join(EnterpriseContact, EnterpriseContact.id == OpportunityIntelligenceRecord.contact_id)
        .filter(
            OpportunityIntelligenceRecord.opportunity_id == opportunity_id,
            OpportunityIntelligenceRecord.is_deleted.is_(False),
            OpportunityContact.is_deleted.is_(False),
            EnterpriseContact.is_deleted.is_(False),
        )
        .order_by(OpportunityIntelligenceRecord.created_at.desc(), OpportunityIntelligenceRecord.id.desc())
        .all()
    )
    creator_map = _get_user_profile_map(db, {record.created_by for record, _, _ in rows})
    return [
        {
            **serialize_opportunity_intelligence_record(record, contact, opportunity),
            "creatorName": creator_map.get(record.created_by, {}).get("name"),
            "creatorAvatar": creator_map.get(record.created_by, {}).get("avatar"),
        }
        for record, _, contact in rows
    ]


def create_opportunity_intelligence_record_route_payload(
    db: Session,
    opportunity_id: int,
    payload: OpportunityIntelligenceRecordCreateRequest,
    current_user: UnifiedUser,
) -> OpportunityIntelligenceRecord:
    """Compatibility wrapper for creating intelligence records."""
    return create_opportunity_intelligence_record(db, opportunity_id, payload, current_user)


def create_opportunity_intelligence_record(
    db: Session,
    opportunity_id: int,
    payload: OpportunityIntelligenceRecordCreateRequest,
    current_user: UnifiedUser,
) -> OpportunityIntelligenceRecord:
    """Create one opportunity intelligence timeline record."""
    opportunity = _get_opportunity_or_404(db, opportunity_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["opportunity"],
        owner_id=opportunity.owner_id,
        fallback_user_id=opportunity.created_by,
    )
    relation = (
        db.query(OpportunityContact)
        .filter(
            OpportunityContact.id == payload.opportunity_contact_id,
            OpportunityContact.opportunity_id == opportunity_id,
            OpportunityContact.is_deleted.is_(False),
        )
        .first()
    )
    if relation is None:
        raise AppError("CRM-OPPORTUNITY-INTELLIGENCE-001", "商机关联人不存在", 404)
    contact = _get_contact_or_404(db, relation.contact_id)
    item = OpportunityIntelligenceRecord(
        opportunity_contact_id=relation.id,
        opportunity_id=opportunity_id,
        contact_id=relation.contact_id,
        intelligence_time=_normalize_text(payload.intelligence_time),
        intelligence_note=payload.intelligence_note.strip(),
        source_type="manual",
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    relation.updated_by = current_user.id
    db.add(item)
    db.add(relation)
    db.commit()
    db.refresh(item)
    db.refresh(relation)
    return item


def create_opportunity_bidding(
    db: Session,
    opportunity_id: int,
    payload: OpportunityBiddingCreateRequest,
    current_user: UnifiedUser,
) -> OpportunityBidding:
    """Create one bidding record under the selected opportunity."""
    opportunity = _get_opportunity_or_404(db, opportunity_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["bidding"],
        owner_id=opportunity.owner_id,
        fallback_user_id=opportunity.created_by,
    )
    opportunity.need_bidding = True
    opportunity.bidding_status = payload.status
    item = OpportunityBidding(
        opportunity_id=opportunity_id,
        bidding_name=payload.bidding_name.strip(),
        tender_no=_normalize_text(payload.tender_no),
        tender_company=_normalize_text(payload.tender_company),
        bidding_type=_normalize_text(payload.bidding_type),
        budget_amount=payload.budget_amount,
        bid_deadline=_normalize_text(payload.bid_deadline),
        bid_amount=payload.bid_amount,
        status=payload.status,
        result=_normalize_text(payload.result),
        tender_requirements=_normalize_text(payload.tender_requirements),
        bidding_documents=payload.bidding_documents,
        competitors=payload.competitors,
        lost_review=payload.lost_review,
        is_periodic=payload.is_periodic,
        next_expected_bidding_date=_normalize_text(payload.next_expected_bidding_date),
        remark=_normalize_text(payload.remark),
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db.add(opportunity)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_opportunity_bidding(
    db: Session,
    bidding_id: int,
    payload: OpportunityBiddingUpdateRequest,
    current_user: UnifiedUser,
) -> OpportunityBidding:
    """Update one bidding record under an opportunity."""
    item = _get_bidding_or_404(db, bidding_id)
    opportunity = _get_opportunity_or_404(db, item.opportunity_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["bidding"],
        owner_id=opportunity.owner_id,
        fallback_user_id=opportunity.created_by,
    )
    item.bidding_name = payload.bidding_name.strip()
    item.tender_no = _normalize_text(payload.tender_no)
    item.tender_company = _normalize_text(payload.tender_company)
    item.bidding_type = _normalize_text(payload.bidding_type)
    item.budget_amount = payload.budget_amount
    item.bid_deadline = _normalize_text(payload.bid_deadline)
    item.bid_amount = payload.bid_amount
    item.status = payload.status
    item.result = _normalize_text(payload.result)
    item.tender_requirements = _normalize_text(payload.tender_requirements)
    item.bidding_documents = payload.bidding_documents
    item.competitors = payload.competitors
    item.lost_review = payload.lost_review
    item.is_periodic = payload.is_periodic
    item.next_expected_bidding_date = _normalize_text(payload.next_expected_bidding_date)
    item.remark = _normalize_text(payload.remark)
    item.updated_by = current_user.id
    opportunity.need_bidding = True
    opportunity.bidding_status = payload.status
    db.add(opportunity)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def create_contract(
    db: Session,
    payload: ContractCreateRequest,
    current_user: UnifiedUser,
) -> Contract:
    """Create one contract record."""
    sign_method = "纸质合同"
    entity = _resolve_contract_entity(db, payload, current_user)
    if payload.enterprise_id is not None:
        enterprise = _get_enterprise_or_404(db, payload.enterprise_id)
        _assert_record_access(
            db=db,
            current_user=current_user,
            module=CRM_SCOPE_MODULES["contract"],
            owner_id=enterprise.owner_id,
            fallback_user_id=enterprise.created_by,
        )
    if payload.project_id is not None:
        project = _get_project_or_404(db, payload.project_id)
        _assert_record_access(
            db=db,
            current_user=current_user,
            module=CRM_SCOPE_MODULES["contract"],
            owner_id=project.owner_id,
            fallback_user_id=project.created_by,
        )
    if payload.opportunity_id is not None:
        opportunity = _get_opportunity_or_404(db, payload.opportunity_id)
        _assert_record_access(
            db=db,
            current_user=current_user,
            module=CRM_SCOPE_MODULES["contract"],
            owner_id=opportunity.owner_id,
            fallback_user_id=opportunity.created_by,
        )
        if opportunity.stage != "won":
            raise AppError("CRM-CONTRACT-OPPORTUNITY-001", "只有赢单商机才能签合同", 400)
    if not payload.attachments:
        raise AppError("CRM-CONTRACT-FILE-001", "请上传纸质合同文件", 400)
    contract_no = _generate_contract_no(db)
    item = Contract(
        contract_no=contract_no,
        contract_name=payload.contract_name.strip(),
        contract_type=payload.contract_type.strip(),
        entity_id=entity.id,
        contract_subject_type=entity.entity_type,
        entity_name_snapshot=_contract_entity_snapshot(entity)[0],
        entity_contact_snapshot=_contract_entity_snapshot(entity)[1],
        enterprise_id=payload.enterprise_id,
        opportunity_id=payload.opportunity_id,
        project_id=payload.project_id,
        amount=payload.amount,
        paid_amount=payload.paid_amount or 0,
        currency="CNY",
        sign_method=sign_method,
        status="DRAFT",
        sign_date=_normalize_text(payload.sign_date),
        start_date=None,
        end_date=None,
        validity_years=payload.validity_years,
        auto_renew=payload.auto_renew,
        owner_id=payload.owner_id,
        attachments=payload.attachments,
        remark=_normalize_text(payload.remark),
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db.add(item)
    db.flush()
    contract_products = _sync_contract_products(db, item, payload.products, current_user.id)
    set_audit_target("crm_contract", item.id, item.contract_no)
    set_audit_content(
        f"新增合同【{item.contract_no}】"
        + (f"，关联商机【{opportunity.opportunity_name}】" if payload.opportunity_id is not None else "")
    )
    set_audit_diff({**_contract_audit_payload(item), "productCount": len(contract_products)})
    db.commit()
    trigger_contract_auto_submit(db, contract_id=item.id, operator=current_user)
    db.refresh(item)
    return item


def update_contract(
    db: Session,
    contract_id: int,
    payload: ContractUpdateRequest,
    current_user: UnifiedUser,
) -> Contract:
    """Update one contract record."""
    item = _get_contract_or_404(db, contract_id)
    latest_instance = (
        db.query(ApprovalInstance)
        .filter(
            ApprovalInstance.biz_type == "crm_contract",
            ApprovalInstance.biz_id == item.id,
            ApprovalInstance.is_deleted.is_(False),
        )
        .order_by(ApprovalInstance.created_at.desc(), ApprovalInstance.id.desc())
        .first()
    )
    if latest_instance is not None and latest_instance.status == "RUNNING":
        raise AppError("CRM-CONTRACT-APPROVAL-001", "合同审批中不可编辑", 409)
    if latest_instance is not None and latest_instance.status == "APPROVED":
        raise AppError("CRM-CONTRACT-APPROVAL-002", "已审批通过的渠道合同不可直接编辑，请通过新合同或合同变更处理", 409)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["contract"],
        owner_id=item.owner_id,
        fallback_user_id=item.created_by,
    )
    if payload.enterprise_id is not None:
        enterprise = _get_enterprise_or_404(db, payload.enterprise_id)
        _assert_record_access(
            db=db,
            current_user=current_user,
            module=CRM_SCOPE_MODULES["contract"],
            owner_id=enterprise.owner_id,
            fallback_user_id=enterprise.created_by,
        )
    if payload.project_id is not None:
        project = _get_project_or_404(db, payload.project_id)
        _assert_record_access(
            db=db,
            current_user=current_user,
            module=CRM_SCOPE_MODULES["contract"],
            owner_id=project.owner_id,
            fallback_user_id=project.created_by,
        )
    if payload.opportunity_id is not None:
        opportunity = _get_opportunity_or_404(db, payload.opportunity_id)
        _assert_record_access(
            db=db,
            current_user=current_user,
            module=CRM_SCOPE_MODULES["contract"],
            owner_id=opportunity.owner_id,
            fallback_user_id=opportunity.created_by,
        )
        if opportunity.stage != "won":
            raise AppError("CRM-CONTRACT-OPPORTUNITY-001", "只有赢单商机才能签合同", 400)
    previous_snapshot = _contract_audit_payload(item)
    if not payload.attachments:
        raise AppError("CRM-CONTRACT-FILE-001", "请上传纸质合同文件", 400)
    entity = _resolve_contract_entity(db, payload, current_user)
    entity_name, entity_contact = _contract_entity_snapshot(entity)
    item.contract_name = payload.contract_name.strip()
    item.contract_type = payload.contract_type.strip()
    item.entity_id = entity.id
    item.contract_subject_type = entity.entity_type
    item.entity_name_snapshot = entity_name
    item.entity_contact_snapshot = entity_contact
    item.enterprise_id = payload.enterprise_id
    item.opportunity_id = payload.opportunity_id
    item.project_id = payload.project_id
    item.amount = payload.amount
    if payload.paid_amount is not None:
        item.paid_amount = payload.paid_amount
    item.currency = "CNY"
    item.sign_method = "纸质合同"
    item.status = "DRAFT"
    item.sign_date = _normalize_text(payload.sign_date)
    item.start_date = None
    item.end_date = None
    item.validity_years = payload.validity_years
    item.auto_renew = payload.auto_renew
    item.owner_id = payload.owner_id
    item.attachments = payload.attachments
    item.remark = _normalize_text(payload.remark)
    item.updated_by = current_user.id
    db.add(item)
    db.flush()
    contract_products = _sync_contract_products(db, item, payload.products, current_user.id)
    set_audit_target("crm_contract", item.id, item.contract_no)
    set_audit_content(f"修改合同【{item.contract_no}】")
    set_audit_diff({"before": previous_snapshot, "after": {**_contract_audit_payload(item), "productCount": len(contract_products)}})
    db.commit()
    db.refresh(item)
    return item


def list_projects(
    db: Session,
    current_user: UnifiedUser,
    keyword: str | None = None,
    project_stage: str | None = None,
    project_type: str | None = None,
    created_date: str | None = None,
    owner_id: int | None = None,
    enterprise_id: int | None = None,
    page: int = 1,
    page_size: int = 10,
) -> tuple[list[dict], int, dict, list[dict]]:
    """List projects with stage summaries and KPI stats."""
    query = db.query(Project).filter(Project.is_deleted.is_(False))
    summary_query = db.query(Project).filter(Project.is_deleted.is_(False))
    _, visible_user_ids = _get_scope_user_ids(db, current_user, CRM_SCOPE_MODULES["project"])
    query = _apply_related_user_scope_filter(
        query,
        Project.owner_id,
        Project.created_by,
        visible_user_ids,
    )
    summary_query = _apply_related_user_scope_filter(
        summary_query,
        Project.owner_id,
        Project.created_by,
        visible_user_ids,
    )

    if keyword:
        query = query.join(EnterpriseCustomer, EnterpriseCustomer.id == Project.enterprise_id).filter(
            or_(
                Project.project_name.ilike(f"%{keyword}%"),
                EnterpriseCustomer.enterprise_name.ilike(f"%{keyword}%"),
                Project.project_code.ilike(f"%{keyword}%"),
            )
        )
        summary_query = summary_query.join(EnterpriseCustomer, EnterpriseCustomer.id == Project.enterprise_id).filter(
            or_(
                Project.project_name.ilike(f"%{keyword}%"),
                EnterpriseCustomer.enterprise_name.ilike(f"%{keyword}%"),
                Project.project_code.ilike(f"%{keyword}%"),
            )
        )
    if owner_id:
        query = query.filter(Project.owner_id == owner_id)
        summary_query = summary_query.filter(Project.owner_id == owner_id)
    if enterprise_id:
        query = query.filter(Project.enterprise_id == enterprise_id)
        summary_query = summary_query.filter(Project.enterprise_id == enterprise_id)
    if project_type:
        query = query.filter(Project.project_type == project_type)
        summary_query = summary_query.filter(Project.project_type == project_type)
    if created_date:
        try:
            selected_date = date.fromisoformat(created_date)
        except ValueError as error:
            raise AppError("CRM-PROJECT-DATE-001", "创建时间格式不正确", 400) from error
        china_timezone = ZoneInfo("Asia/Shanghai")
        start_at = datetime.combine(selected_date, time.min, tzinfo=china_timezone).astimezone(UTC)
        end_at = start_at + timedelta(days=1)
        query = query.filter(Project.created_at >= start_at, Project.created_at < end_at)
        summary_query = summary_query.filter(Project.created_at >= start_at, Project.created_at < end_at)

    stage_rows = (
        summary_query.with_entities(Project.project_stage, func.count(Project.id))
        .group_by(Project.project_stage)
        .all()
    )
    if project_stage:
        query = query.filter(Project.project_stage == project_stage)

    total = query.count()
    rows = (
        query.order_by(Project.updated_at.desc(), Project.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    enterprise_map = {
        row.id: row.enterprise_name
        for row in db.query(EnterpriseCustomer.id, EnterpriseCustomer.enterprise_name)
        .filter(EnterpriseCustomer.id.in_([item.enterprise_id for item in rows] or [-1]))
        .all()
    }
    owner_map = _get_user_profile_map(db, {item.owner_id for item in rows})
    items = [
        serialize_project(
            row,
            enterprise_map.get(row.enterprise_id),
            owner_map.get(row.owner_id, {}).get("name"),
        )
        for row in rows
    ]

    counts_map = {stage_code: count for stage_code, count in stage_rows}
    stage_summary = [{"stageCode": "all", "label": "全部", "count": sum(counts_map.values())}] + [
        {
            "stageCode": item["code"],
            "label": item["label"],
            "count": int(counts_map.get(item["code"], 0)),
        }
        for item in PROJECT_STAGE_OPTIONS
    ]
    stats = {
        "total": int(sum(counts_map.values())),
        "deliveryCount": int(counts_map.get("delivery_execution", 0)),
        "closureCount": int(counts_map.get("project_closure", 0)),
        "estimatedAmount": _as_float(
            summary_query.with_entities(func.coalesce(func.sum(Project.estimated_amount), 0)).scalar()
        )
        or 0,
    }
    return items, total, stats, stage_summary


def create_project(db: Session, payload: ProjectCreateRequest, current_user: UnifiedUser) -> Project:
    """Create one project and bind it to the selected source opportunities."""
    enterprise = _get_enterprise_or_404(db, payload.enterprise_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["project"],
        owner_id=enterprise.owner_id,
        fallback_user_id=enterprise.created_by,
    )
    _validate_opportunity_relations(db, payload.enterprise_id, payload.opportunity_ids)
    project_code = _normalize_text(payload.project_code) or _generate_project_code(db)
    exists = db.query(Project.id).filter(Project.project_code == project_code).first()
    if exists is not None:
        raise AppError("CRM-PROJECT-CODE-001", "项目编号已存在", 409)
    item = Project(
        project_name=payload.project_name.strip(),
        project_code=project_code,
        enterprise_id=payload.enterprise_id,
        owner_id=payload.owner_id,
        project_type=payload.project_type.strip(),
        project_stage="project_init",
        stage_status="ACTIVE",
        current_stage_entered_at=_now_iso(),
        status="ACTIVE",
        estimated_amount=payload.estimated_amount,
        actual_amount=payload.actual_amount,
        service_types=payload.service_types,
        estimated_people=payload.estimated_people,
        actual_people=payload.actual_people,
        estimated_period=_normalize_text(payload.estimated_period),
        start_date=_normalize_text(payload.start_date),
        planned_end_date=_normalize_text(payload.planned_end_date),
        actual_end_date=_normalize_text(payload.actual_end_date),
        progress_percentage=payload.progress_percentage,
        budget=payload.budget,
        actual_cost=payload.actual_cost,
        profit=payload.profit,
        profit_rate=payload.profit_rate,
        team_members=payload.team_members,
        milestones=payload.milestones,
        deliverables=payload.deliverables,
        closure_summary=_normalize_text(payload.closure_summary),
        description=_normalize_text(payload.description),
        remark=_normalize_text(payload.remark),
        created_by=current_user.id,
        updated_by=current_user.id,
    )
    db.add(item)
    db.flush()
    _replace_project_relations(db, item.id, payload.opportunity_ids, current_user)
    db.commit()
    db.refresh(item)
    return item


def update_project(
    db: Session,
    project_id: int,
    payload: ProjectUpdateRequest,
    current_user: UnifiedUser,
) -> Project:
    """Update one project and refresh its related opportunities."""
    item = _get_project_or_404(db, project_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["project"],
        owner_id=item.owner_id,
        fallback_user_id=item.created_by,
    )
    target_enterprise = _get_enterprise_or_404(db, payload.enterprise_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["enterprise"],
        owner_id=target_enterprise.owner_id,
        fallback_user_id=target_enterprise.created_by,
    )
    _validate_opportunity_relations(db, payload.enterprise_id, payload.opportunity_ids)
    project_code = _normalize_text(payload.project_code) or item.project_code or _generate_project_code(db)
    code_exists = (
        db.query(Project.id)
        .filter(Project.project_code == project_code, Project.id != project_id)
        .first()
    )
    if code_exists is not None:
        raise AppError("CRM-PROJECT-CODE-002", "项目编号已存在", 409)
    item.project_name = payload.project_name.strip()
    item.project_code = project_code
    item.enterprise_id = payload.enterprise_id
    item.owner_id = payload.owner_id
    item.project_type = payload.project_type.strip()
    item.estimated_amount = payload.estimated_amount
    item.actual_amount = payload.actual_amount
    item.service_types = payload.service_types
    item.estimated_people = payload.estimated_people
    item.actual_people = payload.actual_people
    item.estimated_period = _normalize_text(payload.estimated_period)
    item.start_date = _normalize_text(payload.start_date)
    item.planned_end_date = _normalize_text(payload.planned_end_date)
    item.actual_end_date = _normalize_text(payload.actual_end_date)
    item.progress_percentage = payload.progress_percentage
    item.budget = payload.budget
    item.actual_cost = payload.actual_cost
    item.profit = payload.profit
    item.profit_rate = payload.profit_rate
    item.team_members = payload.team_members
    item.milestones = payload.milestones
    item.deliverables = payload.deliverables
    item.closure_summary = _normalize_text(payload.closure_summary)
    item.description = _normalize_text(payload.description)
    item.remark = _normalize_text(payload.remark)
    item.updated_by = current_user.id
    db.add(item)
    _replace_project_relations(db, item.id, payload.opportunity_ids, current_user)
    db.commit()
    db.refresh(item)
    return item


def get_project_detail(db: Session, project_id: int, current_user: UnifiedUser) -> dict:
    """Return one project detail with related opportunities and stage follow records."""
    item = _get_project_or_404(db, project_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["project"],
        owner_id=item.owner_id,
        fallback_user_id=item.created_by,
    )
    enterprise = _get_enterprise_or_404(db, item.enterprise_id)
    owner_map = _get_user_profile_map(db, {item.owner_id})
    relation_rows = (
        db.query(OpportunityProjectRelation, Opportunity)
        .join(Opportunity, Opportunity.id == OpportunityProjectRelation.opportunity_id)
        .filter(
            OpportunityProjectRelation.project_id == project_id,
            Opportunity.is_deleted.is_(False),
        )
        .order_by(Opportunity.updated_at.desc(), Opportunity.id.desc())
        .all()
    )
    related_opportunities = [
        serialize_opportunity(opportunity, enterprise.enterprise_name)
        for _, opportunity in relation_rows
    ]
    follow_records = (
        db.query(FollowRecord)
        .filter(FollowRecord.biz_type == "project", FollowRecord.biz_id == project_id)
        .order_by(FollowRecord.created_at.desc(), FollowRecord.id.desc())
        .all()
    )
    follow_creator_map = _get_user_profile_map(db, {record.created_by for record in follow_records})
    follow_count_map = defaultdict(int)
    for record in follow_records:
        if record.stage_code:
            follow_count_map[record.stage_code] += 1
    return {
        "project": serialize_project(
            item,
            enterprise.enterprise_name,
            owner_map.get(item.owner_id, {}).get("name"),
        ),
        "enterprise": serialize_enterprise(enterprise),
        "relatedOpportunities": related_opportunities,
        "followRecords": [
            serialize_follow_record(
                record,
                follow_creator_map.get(record.created_by, {}).get("name"),
                follow_creator_map.get(record.created_by, {}).get("avatar"),
            )
            for record in follow_records
        ],
        "followSummary": [
            {
                "stageCode": stage_item["code"],
                "label": stage_item["label"],
                "count": int(follow_count_map.get(stage_item["code"], 0)),
            }
            for stage_item in PROJECT_STAGE_OPTIONS
        ],
    }


def change_project_stage(
    db: Session,
    project_id: int,
    payload: ProjectStageChangeRequest,
    current_user: UnifiedUser,
) -> Project:
    """Advance a project to the next allowed stage and write a stage log."""
    item = _get_project_or_404(db, project_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["project"],
        owner_id=item.owner_id,
        fallback_user_id=item.created_by,
    )
    to_stage = payload.to_stage.strip()
    _validate_project_stage_transition(item, to_stage)
    previous_stage = item.project_stage
    item.project_stage = to_stage
    item.current_stage_entered_at = _now_iso()
    item.stage_status = "CLOSED" if to_stage in {"project_closure", "terminated"} else "ACTIVE"
    item.status = "CLOSED" if to_stage == "project_closure" else ("TERMINATED" if to_stage == "terminated" else "ACTIVE")
    item.updated_by = current_user.id
    if to_stage == "project_closure":
        item.actual_end_date = item.actual_end_date or datetime.now(UTC).date().isoformat()
    db.add(item)
    _upsert_stage_change_record(
        db,
        biz_type="project",
        biz_id=item.id,
        from_stage=previous_stage,
        to_stage=to_stage,
        change_reason=_normalize_text(payload.change_reason),
        current_user=current_user,
    )
    db.commit()
    db.refresh(item)
    return item


def create_project_follow_record(
    db: Session,
    project_id: int,
    payload: FollowRecordCreateRequest,
    current_user: UnifiedUser,
) -> FollowRecord:
    """Create one project follow record under the current project stage."""
    project = _get_project_or_404(db, project_id)
    _assert_record_access(
        db=db,
        current_user=current_user,
        module=CRM_SCOPE_MODULES["project"],
        owner_id=project.owner_id,
        fallback_user_id=project.created_by,
    )
    record = FollowRecord(
        biz_type="project",
        biz_id=project_id,
        stage_code=project.project_stage,
        record_type="normal",
        follow_way=_normalize_text(payload.follow_way),
        content=payload.content.strip(),
        next_action=_normalize_text(payload.next_action),
        next_follow_time=_normalize_text(payload.next_follow_time),
        attachments=payload.attachments,
        created_by=current_user.id,
    )
    project.last_follow_time = _now_iso()
    project.next_follow_time = _normalize_text(payload.next_follow_time)
    project.updated_by = current_user.id
    db.add(record)
    db.add(project)
    db.commit()
    db.refresh(record)
    return record
