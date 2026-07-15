from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models.approval  # noqa: F401
from app.db.base import Base
from app.models.approval import ApprovalActionLog, ApprovalDefinition, ApprovalDefinitionVersion, ApprovalInstance, ApprovalSyncLog, ApprovalTask
from app.models.auth import DataPermissionRule, OperationPermissionRule, UnifiedCompany, UnifiedDepartment, UnifiedPermission, UnifiedRole, UnifiedRolePermission, UnifiedUser, UnifiedUserRole
from app.models.business import COrder, Contract, ContractProduct, Customer, FinanceFundLedger, FinanceFundLedgerAllocation, Notification, COrderRefundApplication
from app.services import feishu_approval
from app.services.approval_engine import (
    approve_task,
    cancel_approval_instance,
    get_approval_instance_detail,
    get_approval_instance_stats,
    list_approval_instances,
    publish_approval_definition_version,
    reject_task,
    submit_c_order_fund_ledger_for_approval,
    submit_contract_for_approval,
)
from app.core.exceptions import AppError
from app.services.feishu_approval import _looks_like_feishu_not_found, resolve_feishu_approval_group


def _db_session():
    """Create an isolated in-memory database session for approval tests."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    return SessionLocal()


def _seed_approval_contract_flow(db):
    """Seed a contract approval flow with a conditional amount branch."""
    company = UnifiedCompany(id=1, code="C001", name="测试公司", status="ACTIVE", is_deleted=False)
    department = UnifiedDepartment(
        id=1,
        company_id=1,
        code="D001",
        name="测试部门",
        leader_user_id=2,
        status="ACTIVE",
        is_deleted=False,
    )
    applicant = UnifiedUser(
        id=1,
        username="applicant",
        password_hash="hashed",
        real_name="申请人",
        department_id=1,
        status="ACTIVE",
        token_version=0,
        is_deleted=False,
    )
    manager = UnifiedUser(
        id=2,
        username="manager",
        password_hash="hashed",
        real_name="审批人",
        status="ACTIVE",
        token_version=0,
        is_deleted=False,
    )
    general_manager = UnifiedUser(
        id=3,
        username="general",
        password_hash="hashed",
        real_name="总经理",
        status="ACTIVE",
        token_version=0,
        is_deleted=False,
    )
    definition = ApprovalDefinition(
        id=1,
        code="CONTRACT_APPROVAL",
        name="合同审批",
        biz_type="crm_contract",
        category="crm",
        status="ACTIVE",
        current_version_id=1,
        feishu_approval_code="CONTRACT_APPROVAL",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    dsl_json = {
        "meta": {"definitionCode": "CONTRACT_APPROVAL", "version": 1, "bizType": "crm_contract"},
        "nodes": [
            {"key": "start_1", "type": "start", "name": "开始"},
            {
                "key": "approve_manager",
                "type": "approval",
                "name": "直属上级审批",
                "assigneeRule": {"type": "DIRECT_MANAGER"},
            },
            {
                "key": "condition_amount",
                "type": "condition",
                "name": "金额判断",
                "branches": [
                    {
                        "branchKey": "gt_50000",
                        "name": "金额大于5万",
                        "conditionGroup": {
                            "logic": "AND",
                            "items": [{"field": "amount", "operator": "GT", "value": 50000}],
                        },
                        "targetNodeKey": "approve_general_manager",
                    },
                    {"branchKey": "default", "name": "其他情况", "isDefault": True, "targetNodeKey": "end_1"},
                ],
            },
            {
                "key": "approve_general_manager",
                "type": "approval",
                "name": "总经理审批",
                "assigneeRule": {"type": "USER", "userIds": [3]},
            },
            {"key": "end_1", "type": "end", "name": "结束"},
        ],
        "edges": [
            {"source": "start_1", "target": "approve_manager"},
            {"source": "approve_manager", "target": "condition_amount"},
            {"source": "approve_general_manager", "target": "end_1"},
        ],
        "variables": [{"field": "amount", "label": "合同金额", "type": "number", "required": True}],
        "settings": {"allowCancelByApplicant": True, "rejectToApplicantOnly": True},
    }
    version = ApprovalDefinitionVersion(
        id=1,
        definition_id=1,
        version_no=1,
        status="PUBLISHED",
        dsl_json=dsl_json,
        variables_schema=dsl_json["variables"],
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    contract = Contract(
        id=1,
        contract_no="HT-2026-001",
        contract_name="测试合同",
        contract_type="培训合同",
        amount=60000,
        status="ACTIVE",
        owner_id=1,
        is_deleted=False,
    )
    contract_product = ContractProduct(
        id=1,
        contract_id=1,
        product_id=1,
        product_name_snapshot="测试产品",
        contract_price=60000,
        channel_base_price=50000,
        is_deleted=False,
    )
    db.add_all([company, department, applicant, manager, general_manager, definition, version, contract, contract_product])
    db.commit()
    return applicant, manager, general_manager


def _seed_submitter_auto_approval_flow(db, *, approval_mode: str = "ANY_ONE"):
    """Seed a flow whose first approver list includes the submitter."""
    company = UnifiedCompany(id=1, code="C001", name="测试公司", status="ACTIVE", is_deleted=False)
    department = UnifiedDepartment(
        id=1,
        company_id=1,
        code="D001",
        name="测试部门",
        leader_user_id=1,
        status="ACTIVE",
        is_deleted=False,
    )
    applicant = UnifiedUser(
        id=1,
        username="applicant",
        password_hash="hashed",
        real_name="申请人",
        department_id=1,
        status="ACTIVE",
        token_version=0,
        is_deleted=False,
    )
    reviewer = UnifiedUser(
        id=2,
        username="reviewer",
        password_hash="hashed",
        real_name="复核人",
        status="ACTIVE",
        token_version=0,
        is_deleted=False,
    )
    definition = ApprovalDefinition(
        id=1,
        code="CONTRACT_APPROVAL",
        name="合同审批",
        biz_type="crm_contract",
        category="crm",
        status="ACTIVE",
        current_version_id=1,
        feishu_approval_code="CONTRACT_APPROVAL",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    dsl_json = {
        "meta": {"definitionCode": "CONTRACT_APPROVAL", "version": 1, "bizType": "crm_contract"},
        "nodes": [
            {"key": "start_1", "type": "start", "name": "开始"},
            {
                "key": "approve_submitter",
                "type": "approval",
                "name": "提交人审批",
                "approvalMode": approval_mode,
                "assigneeRule": {"type": "USER", "userIds": [1, 2]},
                "actions": {
                    "allowTransfer": True,
                    "allowReject": True,
                    "autoApproveWhenSubmitterIsApprover": True,
                },
            },
            {"key": "end_1", "type": "end", "name": "结束"},
        ],
        "edges": [
            {"source": "start_1", "target": "approve_submitter"},
            {"source": "approve_submitter", "target": "end_1"},
        ],
        "variables": [{"field": "amount", "label": "合同金额", "type": "number", "required": True}],
        "settings": {"allowCancelByApplicant": True, "rejectToApplicantOnly": True},
    }
    version = ApprovalDefinitionVersion(
        id=1,
        definition_id=1,
        version_no=1,
        status="PUBLISHED",
        dsl_json=dsl_json,
        variables_schema=dsl_json["variables"],
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    contract = Contract(
        id=1,
        contract_no="HT-2026-001",
        contract_name="测试合同",
        contract_type="培训合同",
        amount=60000,
        status="ACTIVE",
        owner_id=1,
        is_deleted=False,
    )
    contract_product = ContractProduct(
        id=1,
        contract_id=1,
        product_id=1,
        product_name_snapshot="测试产品",
        contract_price=60000,
        channel_base_price=50000,
        is_deleted=False,
    )
    db.add_all([company, department, applicant, reviewer, definition, version, contract, contract_product])
    db.commit()
    return applicant, reviewer


def _seed_duplicate_approval_flow(db, *, same_node_duplicate: bool = False):
    """Seed a contract approval flow with duplicate approver candidates."""
    company = UnifiedCompany(id=1, code="C001", name="测试公司", status="ACTIVE", is_deleted=False)
    department = UnifiedDepartment(
        id=1,
        company_id=1,
        code="D001",
        name="测试部门",
        leader_user_id=2,
        status="ACTIVE",
        is_deleted=False,
    )
    applicant = UnifiedUser(
        id=1,
        username="applicant",
        password_hash="hashed",
        real_name="申请人",
        department_id=1,
        status="ACTIVE",
        token_version=0,
        is_deleted=False,
    )
    reviewer = UnifiedUser(
        id=2,
        username="reviewer",
        password_hash="hashed",
        real_name="审批人",
        status="ACTIVE",
        token_version=0,
        is_deleted=False,
    )
    definition = ApprovalDefinition(
        id=1,
        code="CONTRACT_APPROVAL",
        name="合同审批",
        biz_type="crm_contract",
        category="crm",
        status="ACTIVE",
        current_version_id=1,
        feishu_approval_code="CONTRACT_APPROVAL",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    first_rule = {"type": "USER", "userIds": [2, 2]} if same_node_duplicate else {"type": "DEPT_LEADER"}
    nodes = [
        {"key": "start_1", "type": "start", "name": "开始"},
        {
            "key": "approve_department",
            "type": "approval",
            "name": "部门负责人审批",
            "approvalMode": "ANY_ONE",
            "assigneeRule": first_rule,
            "actions": {"allowTransfer": True, "allowReject": True},
        },
    ]
    edges = [
        {"source": "start_1", "target": "approve_department"},
    ]
    if same_node_duplicate:
        nodes.append({"key": "end_1", "type": "end", "name": "结束"})
        edges.append({"source": "approve_department", "target": "end_1"})
    else:
        nodes.extend(
            [
                {
                    "key": "approve_member",
                    "type": "approval",
                    "name": "指定成员审批",
                    "approvalMode": "ANY_ONE",
                    "assigneeRule": {"type": "USER", "userIds": [2]},
                    "actions": {"allowTransfer": True, "allowReject": True},
                },
                {"key": "end_1", "type": "end", "name": "结束"},
            ]
        )
        edges.extend(
            [
                {"source": "approve_department", "target": "approve_member"},
                {"source": "approve_member", "target": "end_1"},
            ]
        )
    dsl_json = {
        "meta": {"definitionCode": "CONTRACT_APPROVAL", "version": 1, "bizType": "crm_contract"},
        "nodes": nodes,
        "edges": edges,
        "variables": [{"field": "amount", "label": "合同金额", "type": "number", "required": True}],
        "settings": {"allowCancelByApplicant": True, "rejectToApplicantOnly": True},
    }
    version = ApprovalDefinitionVersion(
        id=1,
        definition_id=1,
        version_no=1,
        status="PUBLISHED",
        dsl_json=dsl_json,
        variables_schema=dsl_json["variables"],
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    contract = Contract(
        id=1,
        contract_no="HT-2026-001",
        contract_name="测试合同",
        contract_type="培训合同",
        amount=60000,
        status="ACTIVE",
        owner_id=1,
        is_deleted=False,
    )
    contract_product = ContractProduct(
        id=1,
        contract_id=1,
        product_id=1,
        product_name_snapshot="测试产品",
        contract_price=60000,
        channel_base_price=50000,
        is_deleted=False,
    )
    db.add_all([company, department, applicant, reviewer, definition, version, contract, contract_product])
    db.commit()
    return applicant, reviewer


def _seed_running_refund_approval(db):
    """Seed a running refund approval instance with business rows in approving state."""
    company = UnifiedCompany(id=1, code="C001", name="测试公司", status="ACTIVE", is_deleted=False)
    department = UnifiedDepartment(
        id=1,
        company_id=1,
        code="D001",
        name="测试部门",
        leader_user_id=2,
        status="ACTIVE",
        is_deleted=False,
    )
    applicant = UnifiedUser(
        id=1,
        username="applicant",
        password_hash="hashed",
        real_name="申请人",
        department_id=1,
        status="ACTIVE",
        token_version=0,
        is_deleted=False,
    )
    reviewer = UnifiedUser(
        id=2,
        username="reviewer",
        password_hash="hashed",
        real_name="审批人",
        department_id=1,
        status="ACTIVE",
        token_version=0,
        is_deleted=False,
    )
    definition = ApprovalDefinition(
        id=1,
        code="FINANCE_REFUND_APPROVAL",
        name="退费审批",
        biz_type="finance_refund",
        category="finance",
        status="ACTIVE",
        current_version_id=1,
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    version = ApprovalDefinitionVersion(
        id=1,
        definition_id=1,
        version_no=1,
        status="PUBLISHED",
        dsl_json={
            "meta": {"definitionCode": "FINANCE_REFUND_APPROVAL", "version": 1, "bizType": "finance_refund"},
            "nodes": [
                {"key": "start_1", "type": "start", "name": "开始"},
                {
                    "key": "approve_refund",
                    "type": "approval",
                    "name": "退费审核",
                    "approvalMode": "ANY_ONE",
                    "assigneeRule": {"type": "USER", "userIds": [2]},
                },
                {"key": "end_1", "type": "end", "name": "结束"},
            ],
            "edges": [
                {"source": "start_1", "target": "approve_refund"},
                {"source": "approve_refund", "target": "end_1"},
            ],
            "variables": [],
        },
        variables_schema=[],
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    order = COrder(
        id=1,
        order_no="CO202607100001",
        customer_id=1,
        owner_id=1,
        customer_name="张三",
        phone="13800138000",
        product_name="测试产品",
        amount=1000,
        paid_amount=1000,
        refunded_amount=0,
        payment_status="PAID",
        status="PAID",
        refund_status="APPROVING",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    refund = COrderRefundApplication(
        id=1,
        application_no="RA202607100001",
        order_id=1,
        order_no=order.order_no,
        customer_id=1,
        owner_id=1,
        refund_source_type="C_ORDER",
        refund_method="ORIGINAL_ROUTE",
        refund_amount=1000,
        refundable_amount=1000,
        paid_amount=1000,
        refund_reason="测试退费",
        approval_status="APPROVING",
        refund_status="APPROVING",
        payment_status="PENDING_PAYMENT",
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    instance = ApprovalInstance(
        id=1,
        instance_no="AP202607100001",
        definition_id=1,
        version_id=1,
        biz_type="finance_refund",
        biz_id=1,
        biz_code=refund.application_no,
        title="退费审批 - CO202607100001 - RA202607100001",
        status="RUNNING",
        current_node_key="approve_refund",
        current_node_name="退费审核",
        applicant_id=1,
        applicant_department_id=1,
        submit_source="MANUAL",
        snapshot_json={},
        variables_json={},
        latest_action="SUBMIT",
        submitted_at="2026-07-10T00:00:00+00:00",
        created_by=1,
        updated_by=1,
    )
    refund.approval_instance_id = instance.id
    task = ApprovalTask(
        id=1,
        instance_id=1,
        node_key="approve_refund",
        node_name="退费审核",
        assignee_type="USER",
        assignee_id=2,
        status="PENDING",
        sequence_no=1,
        created_by=1,
        updated_by=1,
    )
    db.add_all([company, department, applicant, reviewer, definition, version, order, refund, instance, task])
    db.commit()
    return applicant, order, refund, instance


def _seed_c_order_fund_ledger_auto_approval_flow(db):
    """Seed a C-end order fund-ledger flow that auto approves the submitter."""
    company = UnifiedCompany(id=1, code="C001", name="测试公司", status="ACTIVE", is_deleted=False)
    department = UnifiedDepartment(
        id=1,
        company_id=1,
        code="D001",
        name="测试部门",
        leader_user_id=1,
        status="ACTIVE",
        is_deleted=False,
    )
    applicant = UnifiedUser(
        id=1,
        username="applicant",
        password_hash="hashed",
        real_name="申请人",
        department_id=1,
        status="ACTIVE",
        token_version=0,
        is_deleted=False,
    )
    role = UnifiedRole(id=1, code="admin", name="管理员", data_scope="ALL", status="ACTIVE", is_deleted=False)
    user_role = UnifiedUserRole(user_id=1, role_id=1)
    definition = ApprovalDefinition(
        id=1,
        code="CRM_C_ORDER_FUND_LEDGER_APPROVAL",
        name="订单流水确认审批",
        biz_type="crm_c_order_fund_ledger",
        category="crm",
        status="ACTIVE",
        current_version_id=1,
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    dsl_json = {
        "meta": {"definitionCode": "CRM_C_ORDER_FUND_LEDGER_APPROVAL", "version": 1, "bizType": "crm_c_order_fund_ledger"},
        "nodes": [
            {"key": "start_1", "type": "start", "name": "开始"},
            {
                "key": "approve_finance",
                "type": "approval",
                "name": "财务确认",
                "assigneeRule": {"type": "USER", "userIds": [1]},
                "actions": {"autoApproveWhenSubmitterIsApprover": True},
            },
            {"key": "end_1", "type": "end", "name": "结束"},
        ],
        "edges": [
            {"source": "start_1", "target": "approve_finance"},
            {"source": "approve_finance", "target": "end_1"},
        ],
        "variables": [{"field": "amount", "label": "订单金额", "type": "number", "required": True}],
        "settings": {"allowCancelByApplicant": True, "rejectToApplicantOnly": True},
    }
    version = ApprovalDefinitionVersion(
        id=1,
        definition_id=1,
        version_no=1,
        status="PUBLISHED",
        dsl_json=dsl_json,
        variables_schema=dsl_json["variables"],
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    customer = Customer(id=1, customer_name="张三", owner_id=1, phone="13800138000", status="ACTIVE", is_deleted=False)
    order = COrder(
        id=1,
        order_no="CO202605280001",
        customer_id=1,
        owner_id=1,
        customer_name="张三",
        phone="13800138000",
        product_id=1,
        product_name="测试产品",
        amount=1000,
        paid_amount=0,
        unpaid_amount=1000,
        payment_status="UNPAID",
        status="PENDING_PAY",
        deal_pay_method="BANK_TRANSFER",
        fund_ledger_id=1,
        fund_ledger_approval_status="PENDING_APPROVAL",
        student_material_snapshot={"idCardNo": "110101199001011234", "sex": "1"},
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    ledger = FinanceFundLedger(
        id=1,
        ledger_no="FL202605280001",
        direction="INCOME",
        amount=1000,
        settled_amount=0,
        unsettled_amount=1000,
        match_status="UNMATCHED",
        confirm_status="CONFIRMED",
        account_name="测试收款账户",
        counterparty_name="张三",
        owner_id=1,
        is_deleted=False,
        created_by=1,
        updated_by=1,
    )
    db.add_all([company, department, applicant, role, user_role, definition, version, customer, order, ledger])
    db.commit()
    return applicant


def test_submit_contract_creates_site_notification_for_pending_approver(monkeypatch) -> None:
    """Verify submitting a contract creates a site notification for the approver."""
    db = _db_session()
    try:
        monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: False)
        applicant, manager, _general_manager = _seed_approval_contract_flow(db)

        instance = submit_contract_for_approval(
            db,
            contract_id=1,
            operator=applicant,
            submit_source="MANUAL",
            comment="提交审批",
        )

        notification = db.query(Notification).filter(Notification.receiver_id == manager.id).one()
        assert notification.message_type == "APPROVAL"
        assert notification.biz_type == "approval_task"
        assert notification.link_url == f"/approval/todo?instanceId={instance.id}"
        assert db.query(ApprovalTask).filter(ApprovalTask.assignee_id == manager.id).count() == 1
    finally:
        db.close()


def test_approval_instance_list_keyword_matches_instance_no(monkeypatch) -> None:
    """Verify approval instance list keyword search supports approval instance numbers."""
    db = _db_session()
    try:
        monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: False)
        applicant, _manager, _general_manager = _seed_approval_contract_flow(db)
        instance = submit_contract_for_approval(
            db,
            contract_id=1,
            operator=applicant,
            submit_source="MANUAL",
            comment="提交审批",
        )

        items, total = list_approval_instances(
            db,
            biz_type=None,
            status=None,
            applicant_id=None,
            keyword=instance.instance_no,
            page=1,
            page_size=10,
            current_user=None,
        )

        assert total == 1
        assert [item["id"] for item in items] == [instance.id]
    finally:
        db.close()


def test_approval_detail_includes_not_yet_created_approval_nodes(monkeypatch) -> None:
    """Verify approval detail previews downstream approval nodes before runtime tasks are created."""
    db = _db_session()
    try:
        monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: False)
        applicant, _manager, _general_manager = _seed_approval_contract_flow(db)

        instance = submit_contract_for_approval(
            db,
            contract_id=1,
            operator=applicant,
            submit_source="MANUAL",
            comment="提交审批",
        )

        detail = get_approval_instance_detail(db, instance.id, applicant)
        tasks = detail["tasks"]

        assert [task["nodeName"] for task in tasks] == ["直属上级审批", "总经理审批"]
        assert tasks[0].get("previewOnly") is not True
        assert tasks[0]["status"] == "PENDING"
        assert tasks[0]["assigneeName"] == "审批人"
        assert tasks[1]["previewOnly"] is True
        assert tasks[1]["status"] == "PENDING"
        assert tasks[1]["assigneeId"] == 3
        assert tasks[1]["assigneeName"] == "总经理"
    finally:
        db.close()


def test_c_order_fund_ledger_auto_approval_marks_order_paid(monkeypatch) -> None:
    """Verify auto-approved fund-ledger approval applies the payment effects."""
    db = _db_session()
    try:
        monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: False)
        applicant = _seed_c_order_fund_ledger_auto_approval_flow(db)

        instance = submit_c_order_fund_ledger_for_approval(
            db,
            order_id=1,
            operator=applicant,
            submit_source="AUTO",
            comment="自动提交流水确认",
        )

        task = db.query(ApprovalTask).filter(ApprovalTask.instance_id == instance.id).one()
        order = db.query(COrder).filter(COrder.id == 1).one()
        ledger = db.query(FinanceFundLedger).filter(FinanceFundLedger.id == 1).one()
        allocation = db.query(FinanceFundLedgerAllocation).filter(FinanceFundLedgerAllocation.target_id == order.id).one()

        assert task.status == "APPROVED"
        assert instance.status == "APPROVED"
        assert order.fund_ledger_approval_status == "APPROVED"
        assert order.payment_status == "PAID"
        assert order.status == "PAID"
        assert float(order.paid_amount) == 1000
        assert float(order.unpaid_amount) == 0
        assert ledger.match_status == "MATCHED"
        assert float(ledger.unsettled_amount) == 0
        assert float(allocation.allocated_amount) == 1000
        assert db.query(Notification).count() == 0
    finally:
        db.close()


def test_auto_submitted_approval_detail_uses_chinese_action_labels(monkeypatch) -> None:
    """Verify auto-submitted approval detail exposes Chinese labels for display."""
    db = _db_session()
    try:
        monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: False)
        applicant, _manager, _general_manager = _seed_approval_contract_flow(db)

        instance = submit_contract_for_approval(
            db,
            contract_id=1,
            operator=applicant,
            submit_source="AUTO",
            comment="合同创建后自动提交审批",
            trigger_type="ON_CREATE",
        )

        detail = get_approval_instance_detail(db, instance.id, applicant)

        assert detail["instance"]["submitSourceLabel"] == "自动提交"
        assert detail["instance"]["latestActionLabel"] == "自动提交审批"
        assert detail["logs"][0]["actionLabel"] == "自动提交审批"
        assert detail["logs"][0]["extraJson"]["submitSourceLabel"] == "自动提交"
        assert detail["logs"][0]["extraJson"]["triggerTypeLabel"] == "创建时触发"
    finally:
        db.close()


def test_submitter_auto_approval_finishes_any_one_node(monkeypatch) -> None:
    """Verify submitter-as-approver can auto approve an any-one node."""
    db = _db_session()
    try:
        monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: False)
        applicant, reviewer = _seed_submitter_auto_approval_flow(db)

        instance = submit_contract_for_approval(
            db,
            contract_id=1,
            operator=applicant,
            submit_source="MANUAL",
            comment="提交审批",
        )

        applicant_task = db.query(ApprovalTask).filter(ApprovalTask.assignee_id == applicant.id).one()
        reviewer_task = db.query(ApprovalTask).filter(ApprovalTask.assignee_id == reviewer.id).one()
        db.refresh(instance)
        contract = db.query(Contract).filter(Contract.id == 1).one()

        assert applicant_task.status == "APPROVED"
        assert applicant_task.action_comment == "提交人与审批人相同，系统自动通过"
        assert reviewer_task.status == "SKIPPED"
        assert instance.status == "APPROVED"
        assert contract.status == "APPROVED"
        assert db.query(Notification).count() == 0
    finally:
        db.close()


def test_submitter_auto_approval_keeps_other_all_approver_pending(monkeypatch) -> None:
    """Verify all-approver nodes keep non-submitter tasks pending after auto approval."""
    db = _db_session()
    try:
        monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: False)
        applicant, reviewer = _seed_submitter_auto_approval_flow(db, approval_mode="ALL")

        instance = submit_contract_for_approval(
            db,
            contract_id=1,
            operator=applicant,
            submit_source="MANUAL",
            comment="提交审批",
        )

        applicant_task = db.query(ApprovalTask).filter(ApprovalTask.assignee_id == applicant.id).one()
        reviewer_task = db.query(ApprovalTask).filter(ApprovalTask.assignee_id == reviewer.id).one()
        db.refresh(instance)

        assert applicant_task.status == "APPROVED"
        assert reviewer_task.status == "PENDING"
        assert instance.status == "RUNNING"
        assert instance.current_node_key == "approve_submitter"
        assert db.query(Notification).filter(Notification.receiver_id == reviewer.id).count() == 1
    finally:
        db.close()


def test_duplicate_assignees_in_same_node_create_one_task(monkeypatch) -> None:
    """Verify duplicate assignees in one approval node only create one runtime task."""
    db = _db_session()
    try:
        monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: False)
        applicant, reviewer = _seed_duplicate_approval_flow(db, same_node_duplicate=True)

        instance = submit_contract_for_approval(
            db,
            contract_id=1,
            operator=applicant,
            submit_source="MANUAL",
            comment="提交审批",
        )

        tasks = db.query(ApprovalTask).filter(ApprovalTask.instance_id == instance.id).all()
        assert len(tasks) == 1
        assert tasks[0].assignee_id == reviewer.id
        assert tasks[0].status == "PENDING"
        assert db.query(Notification).filter(Notification.receiver_id == reviewer.id).count() == 1
    finally:
        db.close()


def test_repeated_approver_in_later_node_auto_approves(monkeypatch) -> None:
    """Verify a user who approved an earlier node does not need to approve again."""
    db = _db_session()
    try:
        monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: False)
        applicant, reviewer = _seed_duplicate_approval_flow(db)

        instance = submit_contract_for_approval(
            db,
            contract_id=1,
            operator=applicant,
            submit_source="MANUAL",
            comment="提交审批",
        )
        first_task = (
            db.query(ApprovalTask)
            .filter(ApprovalTask.instance_id == instance.id, ApprovalTask.node_key == "approve_department")
            .one()
        )

        approve_task(db, task_id=first_task.id, comment="同意", operator=reviewer)

        repeated_task = (
            db.query(ApprovalTask)
            .filter(ApprovalTask.instance_id == instance.id, ApprovalTask.node_key == "approve_member")
            .one()
        )
        db.refresh(instance)
        assert repeated_task.assignee_id == reviewer.id
        assert repeated_task.status == "APPROVED"
        assert repeated_task.action_comment == "审批人已在前序节点审批通过，系统自动通过"
        assert instance.status == "APPROVED"
        assert db.query(Notification).filter(Notification.biz_id == repeated_task.id).count() == 0
    finally:
        db.close()


def test_cancel_approval_instance_requires_reason(monkeypatch) -> None:
    """Verify canceling an approval instance requires a non-empty reason."""
    db = _db_session()
    try:
        monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: False)
        applicant, _manager, _general_manager = _seed_approval_contract_flow(db)
        instance = submit_contract_for_approval(
            db,
            contract_id=1,
            operator=applicant,
            submit_source="MANUAL",
            comment="提交审批",
        )

        try:
            cancel_approval_instance(db, instance_id=instance.id, comment="  ", operator=applicant)
            assert False, "Expected empty cancel reason to be rejected"
        except AppError as exc:
            assert exc.code == "APPROVAL-INSTANCE-CANCEL-001"
    finally:
        db.close()


def test_cancel_approval_instance_records_reason(monkeypatch) -> None:
    """Verify canceling an approval instance stores the reason on tasks and logs."""
    db = _db_session()
    try:
        monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: False)
        applicant, manager, _general_manager = _seed_approval_contract_flow(db)
        instance = submit_contract_for_approval(
            db,
            contract_id=1,
            operator=applicant,
            submit_source="MANUAL",
            comment="提交审批",
        )

        canceled = cancel_approval_instance(db, instance_id=instance.id, comment="资料填写有误", operator=applicant)

        task = db.query(ApprovalTask).filter(ApprovalTask.assignee_id == manager.id).one()
        cancel_log = db.query(ApprovalActionLog).filter(ApprovalActionLog.instance_id == instance.id, ApprovalActionLog.action == "CANCEL").one()
        assert canceled.status == "CANCELED"
        assert task.status == "CANCELED"
        assert task.action_comment == "资料填写有误"
        assert cancel_log.comment == "资料填写有误"
    finally:
        db.close()


def test_cancel_refund_approval_restores_business_status(monkeypatch) -> None:
    """Verify canceling a refund approval also updates refund application and order status."""
    db = _db_session()
    try:
        monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: False)
        applicant, order, refund, instance = _seed_running_refund_approval(db)

        cancel_approval_instance(db, instance_id=instance.id, comment="退费信息填写有误", operator=applicant)

        db.refresh(order)
        db.refresh(refund)
        db.refresh(instance)
        assert instance.status == "CANCELED"
        assert refund.approval_status == "CANCELLED"
        assert refund.refund_status == "CANCELLED"
        assert order.refund_status == "CANCELLED"
    finally:
        db.close()


def test_condition_branch_without_edge_can_continue_after_approval(monkeypatch) -> None:
    """Verify legacy condition branches without explicit edges still advance correctly."""
    db = _db_session()
    try:
        monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: False)
        applicant, manager, general_manager = _seed_approval_contract_flow(db)
        instance = submit_contract_for_approval(
            db,
            contract_id=1,
            operator=applicant,
            submit_source="MANUAL",
            comment="提交审批",
        )
        first_task = db.query(ApprovalTask).filter(ApprovalTask.assignee_id == manager.id).one()

        approve_task(db, task_id=first_task.id, comment="同意", operator=manager)

        next_task = db.query(ApprovalTask).filter(ApprovalTask.assignee_id == general_manager.id).one()
        db.refresh(instance)
        assert next_task.node_key == "approve_general_manager"
        assert instance.current_node_key == "approve_general_manager"
        assert db.query(Notification).filter(Notification.biz_id == next_task.id).count() == 1
    finally:
        db.close()


def test_reject_task_notifies_applicant_with_reason(monkeypatch) -> None:
    """Verify rejecting an approval sends site and Feishu notifications to the applicant."""
    db = _db_session()
    sent_notifications: list[int] = []
    try:
        monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: False)
        monkeypatch.setattr(
            "app.services.approval_engine.send_feishu_notification",
            lambda _db, notification: sent_notifications.append(notification.id) or {"sent": True},
        )
        applicant, manager, _general_manager = _seed_approval_contract_flow(db)
        instance = submit_contract_for_approval(
            db,
            contract_id=1,
            operator=applicant,
            submit_source="MANUAL",
            comment="提交审批",
        )
        task = db.query(ApprovalTask).filter(ApprovalTask.assignee_id == manager.id).one()

        reject_task(db, task_id=task.id, comment="资料不完整", operator=manager)

        notification = (
            db.query(Notification)
            .filter(
                Notification.receiver_id == applicant.id,
                Notification.biz_type == "approval_instance",
                Notification.biz_id == instance.id,
            )
            .one()
        )
        assert notification.title == f"审批被驳回：{instance.title}"
        assert "资料不完整" in notification.content
        assert notification.sender_id == manager.id
        assert notification.link_url == f"/approval/instances?instanceId={instance.id}"
        assert sent_notifications == [notification.id]
    finally:
        db.close()


def test_approval_instance_data_scope_filters_related_records(monkeypatch) -> None:
    """Verify approval instance data permission includes applicant and approver relations."""
    db = _db_session()
    try:
        monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: False)
        applicant, manager, _general_manager = _seed_approval_contract_flow(db)
        other_department = UnifiedDepartment(
            id=2,
            company_id=1,
            code="D002",
            name="其他部门",
            leader_user_id=3,
            status="ACTIVE",
            is_deleted=False,
        )
        other_applicant = UnifiedUser(
            id=4,
            username="other_applicant",
            password_hash="hashed",
            real_name="其他申请人",
            department_id=2,
            status="ACTIVE",
            token_version=0,
            is_deleted=False,
        )
        role = UnifiedRole(
            id=10,
            code="APPROVAL_SELF",
            name="审批本人相关角色",
            data_scope="ALL",
            status="ACTIVE",
            is_system=False,
            is_deleted=False,
        )
        db.add_all(
            [
                other_department,
                other_applicant,
                role,
                UnifiedUserRole(user_id=manager.id, role_id=role.id),
                DataPermissionRule(
                    role_id=role.id,
                    module="approval:instance",
                    scope_type="SELF",
                    status="ACTIVE",
                ),
                Contract(
                    id=2,
                    contract_no="HT-2026-002",
                    contract_name="其他合同",
                    contract_type="培训合同",
                    amount=30000,
                    status="ACTIVE",
                    owner_id=4,
                    is_deleted=False,
                ),
                ContractProduct(
                    id=2,
                    contract_id=2,
                    product_id=1,
                    product_name_snapshot="测试产品",
                    contract_price=30000,
                    channel_base_price=20000,
                    is_deleted=False,
                ),
            ]
        )
        db.commit()

        visible_instance = submit_contract_for_approval(
            db,
            contract_id=1,
            operator=applicant,
            submit_source="MANUAL",
            comment="提交审批",
        )
        hidden_instance = submit_contract_for_approval(
            db,
            contract_id=2,
            operator=other_applicant,
            submit_source="MANUAL",
            comment="提交审批",
        )

        items, total = list_approval_instances(
            db,
            biz_type=None,
            status=None,
            applicant_id=None,
            keyword=None,
            page=1,
            page_size=10,
            current_user=manager,
        )
        stats = get_approval_instance_stats(db, manager)
        detail = get_approval_instance_detail(db, visible_instance.id, manager)

        assert total == 1
        assert [item["id"] for item in items] == [visible_instance.id]
        assert stats["total"] == 1
        assert detail["instance"]["id"] == visible_instance.id
        try:
            get_approval_instance_detail(db, hidden_instance.id, manager)
            assert False, "Expected hidden approval instance to be rejected"
        except AppError as exc:
            assert exc.status_code == 403
    finally:
        db.close()


def test_approval_instance_view_scope_does_not_leak_legacy_unowned_instances(monkeypatch) -> None:
    """Verify approval instance view scope still hides historical records without applicants."""
    db = _db_session()
    try:
        monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: False)
        applicant, manager, _general_manager = _seed_approval_contract_flow(db)
        role = UnifiedRole(
            id=10,
            code="APPROVAL_SELF_VIEW",
            name="审批实例查看角色",
            data_scope="ALL",
            status="ACTIVE",
            is_system=False,
            is_deleted=False,
        )
        db.add_all(
            [
                UnifiedPermission(
                    id=10,
                    code="approval:instance:view",
                    name="审批实例查看",
                    type="BUTTON",
                    status="ACTIVE",
                    is_deleted=False,
                ),
                role,
                UnifiedUserRole(user_id=manager.id, role_id=role.id),
                UnifiedRolePermission(role_id=role.id, permission_id=10),
                DataPermissionRule(
                    role_id=role.id,
                    module="approval:instance:view",
                    scope_type="SELF",
                    status="ACTIVE",
                ),
                OperationPermissionRule(
                    role_id=role.id,
                    permission_id=10,
                    scope_type="SELF",
                    status="ACTIVE",
                ),
                ApprovalDefinition(
                    id=2,
                    code="LEGACY_APPROVAL",
                    name="历史审批",
                    biz_type="crm_contract",
                    category="crm",
                    status="ACTIVE",
                    current_version_id=1,
                    is_deleted=False,
                    created_by=1,
                    updated_by=1,
                ),
                ApprovalDefinitionVersion(
                    id=2,
                    definition_id=2,
                    version_no=1,
                    status="PUBLISHED",
                    dsl_json={"meta": {}, "nodes": [], "edges": [], "variables": [], "settings": {}},
                    variables_schema=[],
                    is_deleted=False,
                    created_by=1,
                    updated_by=1,
                ),
                ApprovalInstance(
                    id=2,
                    instance_no="AP202606300002",
                    definition_id=2,
                    version_id=2,
                    biz_type="crm_contract",
                    biz_id=2,
                    biz_code="HT-2026-002",
                    title="历史审批实例",
                    status="RUNNING",
                    applicant_id=1,
                    applicant_department_id=1,
                    submit_source="MANUAL",
                    snapshot_json={},
                    variables_json={},
                    is_deleted=False,
                    created_by=1,
                    updated_by=1,
                ),
            ]
        )
        db.commit()
        visible_instance = submit_contract_for_approval(
            db,
            contract_id=1,
            operator=applicant,
            submit_source="MANUAL",
            comment="提交审批",
        )

        items, total = list_approval_instances(
            db,
            biz_type=None,
            status=None,
            applicant_id=None,
            keyword=None,
            page=1,
            page_size=10,
            current_user=manager,
        )

        assert total == 1
        assert [item["id"] for item in items] == [visible_instance.id]
        assert all(item["id"] != 2 for item in items)
    finally:
        db.close()


def test_feishu_definition_publish_reuses_existing_remote_definition(monkeypatch) -> None:
    """Verify publishing an already-synced definition does not create another Feishu approval."""
    db = _db_session()
    try:
        applicant, _manager, _general_manager = _seed_approval_contract_flow(db)

        monkeypatch.setattr("app.services.approval_engine.is_feishu_approval_enabled", lambda: True)
        monkeypatch.setattr(feishu_approval, "is_feishu_approval_sync_enabled", lambda: True)
        monkeypatch.setattr(feishu_approval, "require_feishu_enabled", lambda: None)
        monkeypatch.setattr(feishu_approval, "_check_feishu_external_approval_exists", lambda _code: True)

        publish_approval_definition_version(db, 1, remark="重新发布", operator=applicant)

        sync_log = db.query(ApprovalSyncLog).one()
        assert sync_log.response_payload["reused"] is True
        assert sync_log.response_payload["approval_code"] == "CONTRACT_APPROVAL"
    finally:
        db.close()


def test_feishu_definitions_use_shared_custom_group() -> None:
    """Verify approval definitions sync into the shared Feishu custom group."""
    definition = ApprovalDefinition(
        code="CRM_C_FREE_SERVICE_APPROVAL",
        name="免费服务审批",
        biz_type="crm_c_free_service",
        category="crm",
        status="ACTIVE",
    )

    assert resolve_feishu_approval_group(definition) == ("system_custom_approval", "系统自定义审批")


def test_feishu_approval_sync_disabled_outside_prod(monkeypatch) -> None:
    """Verify local approval definitions and instances do not sync to Feishu outside prod."""
    monkeypatch.setattr(
        feishu_approval,
        "get_settings",
        lambda: SimpleNamespace(app_env="test", feishu_app_id="cli_xxx", feishu_app_secret="secret"),
    )

    assert feishu_approval.is_feishu_approval_sync_enabled() is False


def test_feishu_approval_sync_enabled_only_for_prod(monkeypatch) -> None:
    """Verify approval sync to Feishu is available only when prod credentials are configured."""
    monkeypatch.setattr(
        feishu_approval,
        "get_settings",
        lambda: SimpleNamespace(app_env="prod", feishu_app_id="cli_xxx", feishu_app_secret="secret"),
    )

    assert feishu_approval.is_feishu_approval_sync_enabled() is True


def test_feishu_external_approval_65001_is_treated_as_missing() -> None:
    """Verify deleted Feishu external approvals can be recreated after Feishu returns 65001."""
    response = SimpleNamespace(
        code=65001,
        msg="服务内部错误，如超时、出现错误码",
        error=SimpleNamespace(message=""),
        raw=SimpleNamespace(status_code=200),
    )

    assert _looks_like_feishu_not_found(response) is True
