from sqlalchemy import Boolean, Date, ForeignKey, Integer, JSON, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import AuditMixin, Base


class Customer(AuditMixin, Base):
    __tablename__ = "customers"

    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    customer_name: Mapped[str] = mapped_column(String(128), nullable=False)
    customer_type: Mapped[str | None] = mapped_column(String(64))
    owner_id: Mapped[int | None] = mapped_column(Integer)
    phone: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    source_code: Mapped[str | None] = mapped_column(String(64))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class Lead(AuditMixin, Base):
    __tablename__ = "leads"

    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    lead_name: Mapped[str] = mapped_column(String(128), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32))
    source_code: Mapped[str | None] = mapped_column(String(64))
    owner_id: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    follow_status: Mapped[str | None] = mapped_column(String(32))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class EnterpriseCustomer(AuditMixin, Base):
    __tablename__ = "enterprise_customers"

    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    enterprise_name: Mapped[str] = mapped_column(String(128), nullable=False)
    unified_social_credit_code: Mapped[str | None] = mapped_column(String(50))
    industry: Mapped[str | None] = mapped_column(String(100))
    company_size: Mapped[str | None] = mapped_column(String(50))
    annual_revenue: Mapped[float | None] = mapped_column(Numeric(15, 2))
    province: Mapped[str | None] = mapped_column(String(50))
    city: Mapped[str | None] = mapped_column(String(50))
    address: Mapped[str | None] = mapped_column(String(500))
    website: Mapped[str | None] = mapped_column(String(200))
    customer_level: Mapped[str | None] = mapped_column(String(20))
    lifecycle_stage: Mapped[str | None] = mapped_column(String(50))
    contact_name: Mapped[str | None] = mapped_column(String(64))
    contact_phone: Mapped[str | None] = mapped_column(String(32))
    owner_id: Mapped[int | None] = mapped_column(Integer)
    primary_contact_id: Mapped[int | None] = mapped_column(Integer)
    certifications: Mapped[list[dict] | None] = mapped_column(JSON)
    service_demands: Mapped[list[dict] | None] = mapped_column(JSON)
    outsourcing_needs: Mapped[list[dict] | None] = mapped_column(JSON)
    customer_value_score: Mapped[float | None] = mapped_column(Numeric(5, 2))
    potential_value_score: Mapped[float | None] = mapped_column(Numeric(5, 2))
    active_contracts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_contract_value: Mapped[float] = mapped_column(Numeric(15, 2), default=0, nullable=False)
    active_projects: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_trainees: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class EnterpriseContact(AuditMixin, Base):
    __tablename__ = "contacts"

    enterprise_id: Mapped[int] = mapped_column(ForeignKey("enterprise_customers.id"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    position: Mapped[str | None] = mapped_column(String(100))
    department: Mapped[str | None] = mapped_column(String(100))
    phone: Mapped[str | None] = mapped_column(String(50))
    email: Mapped[str | None] = mapped_column(String(100))
    wechat: Mapped[str | None] = mapped_column(String(100))
    communication_preference: Mapped[str | None] = mapped_column(String(50))
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_contact_time: Mapped[str | None] = mapped_column(String(64))
    contact_frequency: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class Opportunity(AuditMixin, Base):
    __tablename__ = "opportunities"

    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    opportunity_name: Mapped[str] = mapped_column(String(200), nullable=False)
    enterprise_id: Mapped[int] = mapped_column(ForeignKey("enterprise_customers.id"), index=True, nullable=False)
    customer_id: Mapped[int | None] = mapped_column(Integer)
    owner_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    source: Mapped[str | None] = mapped_column(String(100))
    opportunity_type: Mapped[str | None] = mapped_column(String(50))
    certificate_type: Mapped[str | None] = mapped_column(String(100))
    estimated_amount: Mapped[float | None] = mapped_column(Numeric(15, 2))
    quote_amount: Mapped[float | None] = mapped_column(Numeric(15, 2))
    estimated_people: Mapped[int | None] = mapped_column(Integer)
    probability: Mapped[int | None] = mapped_column(Integer)
    stage: Mapped[str] = mapped_column(String(50), index=True, default="initial_contact", nullable=False)
    stage_status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    current_stage_entered_at: Mapped[str | None] = mapped_column(String(64))
    expected_close_date: Mapped[str | None] = mapped_column(String(32))
    need_bidding: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    bidding_status: Mapped[str | None] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(50), default="ACTIVE", nullable=False)
    win_at: Mapped[str | None] = mapped_column(String(64))
    lost_at: Mapped[str | None] = mapped_column(String(64))
    lost_reason: Mapped[str | None] = mapped_column(Text)
    competitor_name: Mapped[str | None] = mapped_column(String(200))
    reactivatable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_follow_time: Mapped[str | None] = mapped_column(String(64))
    next_follow_time: Mapped[str | None] = mapped_column(String(64))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class Project(AuditMixin, Base):
    __tablename__ = "projects"

    project_name: Mapped[str] = mapped_column(String(200), nullable=False)
    project_code: Mapped[str | None] = mapped_column(String(50), unique=True)
    enterprise_id: Mapped[int] = mapped_column(ForeignKey("enterprise_customers.id"), index=True, nullable=False)
    owner_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    project_type: Mapped[str] = mapped_column(String(50), nullable=False)
    project_stage: Mapped[str] = mapped_column(String(50), index=True, default="project_init", nullable=False)
    stage_status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    current_stage_entered_at: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(50), default="ACTIVE", nullable=False)
    estimated_amount: Mapped[float | None] = mapped_column(Numeric(15, 2))
    actual_amount: Mapped[float | None] = mapped_column(Numeric(15, 2))
    service_types: Mapped[list[str] | None] = mapped_column(JSON)
    estimated_people: Mapped[int | None] = mapped_column(Integer)
    actual_people: Mapped[int | None] = mapped_column(Integer)
    estimated_period: Mapped[str | None] = mapped_column(String(100))
    start_date: Mapped[str | None] = mapped_column(String(32))
    planned_end_date: Mapped[str | None] = mapped_column(String(32))
    actual_end_date: Mapped[str | None] = mapped_column(String(32))
    progress_percentage: Mapped[float] = mapped_column(Numeric(5, 2), default=0, nullable=False)
    budget: Mapped[float | None] = mapped_column(Numeric(15, 2))
    actual_cost: Mapped[float | None] = mapped_column(Numeric(15, 2))
    profit: Mapped[float | None] = mapped_column(Numeric(15, 2))
    profit_rate: Mapped[float | None] = mapped_column(Numeric(5, 2))
    team_members: Mapped[list[int] | None] = mapped_column(JSON)
    milestones: Mapped[list[dict] | None] = mapped_column(JSON)
    deliverables: Mapped[list[dict] | None] = mapped_column(JSON)
    closure_summary: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    last_follow_time: Mapped[str | None] = mapped_column(String(64))
    next_follow_time: Mapped[str | None] = mapped_column(String(64))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class Contract(AuditMixin, Base):
    __tablename__ = "contracts"

    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    contract_no: Mapped[str] = mapped_column(String(128), nullable=False)
    contract_name: Mapped[str | None] = mapped_column(String(200))
    contract_type: Mapped[str | None] = mapped_column(String(50))
    customer_id: Mapped[int | None] = mapped_column(Integer)
    enterprise_id: Mapped[int | None] = mapped_column(Integer, index=True)
    project_id: Mapped[int | None] = mapped_column(Integer, index=True)
    amount: Mapped[float | None] = mapped_column(Numeric(18, 2))
    paid_amount: Mapped[float | None] = mapped_column(Numeric(18, 2))
    currency: Mapped[str | None] = mapped_column(String(10))
    sign_method: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    sign_date: Mapped[str | None] = mapped_column(String(32))
    start_date: Mapped[str | None] = mapped_column(String(32))
    end_date: Mapped[str | None] = mapped_column(String(32))
    auto_renew: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    owner_id: Mapped[int | None] = mapped_column(Integer)
    attachments: Mapped[list[dict] | None] = mapped_column(JSON)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class FollowRecord(AuditMixin, Base):
    __tablename__ = "follow_records"

    biz_type: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    biz_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    stage_code: Mapped[str | None] = mapped_column(String(50), index=True)
    record_type: Mapped[str] = mapped_column(String(20), default="normal", nullable=False)
    follow_way: Mapped[str | None] = mapped_column(String(50))
    content: Mapped[str] = mapped_column(Text, nullable=False)
    next_action: Mapped[str | None] = mapped_column(Text)
    next_follow_time: Mapped[str | None] = mapped_column(String(64))
    attachments: Mapped[list[dict] | None] = mapped_column(JSON)
    from_stage: Mapped[str | None] = mapped_column(String(50))
    to_stage: Mapped[str | None] = mapped_column(String(50))
    created_by: Mapped[int] = mapped_column(Integer, nullable=False)


class OpportunityContact(AuditMixin, Base):
    __tablename__ = "opportunity_contacts"

    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id"), index=True, nullable=False)
    contact_id: Mapped[int] = mapped_column(ForeignKey("contacts.id"), index=True, nullable=False)
    role_type: Mapped[str | None] = mapped_column(String(50))
    influence_level: Mapped[str | None] = mapped_column(String(20))
    attitude: Mapped[str | None] = mapped_column(String(20))
    relationship_level: Mapped[str | None] = mapped_column(String(20))
    is_key_person: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_inside_source: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    intelligence_note: Mapped[str | None] = mapped_column(Text)
    last_contact_time: Mapped[str | None] = mapped_column(String(64))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class OpportunityProjectRelation(AuditMixin, Base):
    __tablename__ = "opportunity_project_relations"
    __table_args__ = (
        UniqueConstraint("opportunity_id", "project_id", name="uq_opportunity_project_relations"),
    )

    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id"), index=True, nullable=False)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True, nullable=False)
    relation_type: Mapped[str] = mapped_column(String(20), default="derived", nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class OpportunityBidding(AuditMixin, Base):
    __tablename__ = "opportunity_biddings"

    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id"), index=True, nullable=False)
    bidding_name: Mapped[str] = mapped_column(String(200), nullable=False)
    tender_no: Mapped[str | None] = mapped_column(String(100))
    tender_company: Mapped[str | None] = mapped_column(String(200))
    bidding_type: Mapped[str | None] = mapped_column(String(50))
    budget_amount: Mapped[float | None] = mapped_column(Numeric(15, 2))
    bid_deadline: Mapped[str | None] = mapped_column(String(32))
    bid_amount: Mapped[float | None] = mapped_column(Numeric(15, 2))
    status: Mapped[str] = mapped_column(String(50), default="PENDING", nullable=False)
    result: Mapped[str | None] = mapped_column(String(50))
    remark: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)


class BiddingLibrary(AuditMixin, Base):
    __tablename__ = "bidding_library"

    enterprise_id: Mapped[int] = mapped_column(ForeignKey("enterprise_customers.id"), index=True, nullable=False)
    project_type: Mapped[str] = mapped_column(String(50), nullable=False)
    bidding_cycle: Mapped[str | None] = mapped_column(String(50))
    historical_bidding_months: Mapped[list[int] | None] = mapped_column(JSON)
    last_bidding_date: Mapped[str | None] = mapped_column(String(32))
    last_winner: Mapped[str | None] = mapped_column(String(200))
    estimated_amount_range: Mapped[str | None] = mapped_column(String(100))
    reminder_days_advance: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    reminder_recipients: Mapped[list[int] | None] = mapped_column(JSON)
    related_bids: Mapped[list[int] | None] = mapped_column(JSON)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)
