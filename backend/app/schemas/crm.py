from pydantic import BaseModel, Field


class EnterpriseCreateRequest(BaseModel):
    enterprise_name: str = Field(alias="enterpriseName", min_length=1, max_length=128)
    unified_social_credit_code: str | None = Field(
        default=None,
        alias="unifiedSocialCreditCode",
        max_length=50,
    )
    industry: str | None = Field(default=None, max_length=100)
    company_size: str | None = Field(default=None, alias="companySize", max_length=50)
    province: str | None = Field(default=None, max_length=50)
    city: str | None = Field(default=None, max_length=50)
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


class OpportunityContactCreateRequest(BaseModel):
    contact_id: int = Field(alias="contactId")
    role_type: str | None = Field(default=None, alias="roleType", max_length=50)
    influence_level: str | None = Field(default=None, alias="influenceLevel", max_length=20)
    attitude: str | None = Field(default=None, max_length=20)
    relationship_level: str | None = Field(default=None, alias="relationshipLevel", max_length=20)
    is_key_person: bool = Field(default=False, alias="isKeyPerson")
    is_inside_source: bool = Field(default=False, alias="isInsideSource")
    intelligence_note: str | None = Field(default=None, alias="intelligenceNote")


class OpportunityContactUpdateRequest(BaseModel):
    role_type: str | None = Field(default=None, alias="roleType", max_length=50)
    influence_level: str | None = Field(default=None, alias="influenceLevel", max_length=20)
    attitude: str | None = Field(default=None, max_length=20)
    relationship_level: str | None = Field(default=None, alias="relationshipLevel", max_length=20)
    is_key_person: bool = Field(default=False, alias="isKeyPerson")
    is_inside_source: bool = Field(default=False, alias="isInsideSource")
    intelligence_note: str | None = Field(default=None, alias="intelligenceNote")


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


class ContractCreateRequest(BaseModel):
    contract_no: str = Field(alias="contractNo", min_length=1, max_length=128)
    contract_name: str = Field(alias="contractName", min_length=1, max_length=200)
    contract_type: str = Field(alias="contractType", min_length=1, max_length=50)
    enterprise_id: int | None = Field(default=None, alias="enterpriseId")
    project_id: int | None = Field(default=None, alias="projectId")
    amount: float | None = Field(default=None, ge=0)
    paid_amount: float | None = Field(default=0, alias="paidAmount", ge=0)
    currency: str = Field(default="CNY", max_length=10)
    sign_method: str | None = Field(default=None, alias="signMethod", max_length=32)
    status: str = Field(default="DRAFT", max_length=32)
    sign_date: str | None = Field(default=None, alias="signDate", max_length=32)
    start_date: str | None = Field(default=None, alias="startDate", max_length=32)
    end_date: str | None = Field(default=None, alias="endDate", max_length=32)
    auto_renew: bool = Field(default=False, alias="autoRenew")
    owner_id: int | None = Field(default=None, alias="ownerId")
    attachments: list[dict] = Field(default_factory=list)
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
