from sqlalchemy.orm import Session

from app.models.approval import ApprovalDefinition, ApprovalDefinitionVersion, ApprovalTrigger


def _seed_default_definition(
    db: Session,
    *,
    code: str,
    name: str,
    biz_type: str,
    remark: str,
    category: str = "crm",
) -> None:
    """Seed one default approval definition and publish the first version."""
    definition = (
        db.query(ApprovalDefinition)
        .filter(
            ApprovalDefinition.code == code,
            ApprovalDefinition.is_deleted.is_(False),
        )
        .first()
    )
    if definition is None:
        definition = ApprovalDefinition(
            code=code,
            name=name,
            biz_type=biz_type,
            category=category,
            status="ACTIVE",
            created_by=1,
            updated_by=1,
        )
        db.add(definition)
        db.flush()

    existing_versions = (
        db.query(ApprovalDefinitionVersion)
        .filter(
            ApprovalDefinitionVersion.definition_id == definition.id,
            ApprovalDefinitionVersion.is_deleted.is_(False),
        )
        .order_by(ApprovalDefinitionVersion.version_no.desc(), ApprovalDefinitionVersion.id.desc())
        .all()
    )
    version = (
        db.query(ApprovalDefinitionVersion)
        .filter(
            ApprovalDefinitionVersion.definition_id == definition.id,
            ApprovalDefinitionVersion.version_no == 1,
            ApprovalDefinitionVersion.is_deleted.is_(False),
        )
        .first()
    )
    dsl_json = {
        "meta": {
            "definitionCode": code,
            "version": 1,
            "bizType": biz_type,
        },
        "nodes": [
            {"key": "start_1", "type": "start", "name": "开始", "x": 80, "y": 120},
            {
                "key": "approve_manager",
                "type": "approval",
                "name": "直属上级审批",
                "x": 260,
                "y": 120,
                "approvalMode": "ANY_ONE",
                "assigneeRule": {"type": "DIRECT_MANAGER"},
                "actions": {"allowTransfer": True, "allowReject": True},
            },
            {
                "key": "condition_amount",
                "type": "condition",
                "name": "金额判断",
                "x": 470,
                "y": 120,
                "branches": [
                    {
                        "branchKey": "branch_gt_50000",
                        "name": "金额大于5万",
                        "conditionGroup": {
                            "logic": "AND",
                            "items": [{"field": "amount", "operator": "GT", "value": 50000}],
                        },
                        "targetNodeKey": "approve_general_manager",
                    },
                    {
                        "branchKey": "branch_default",
                        "name": "默认分支",
                        "isDefault": True,
                        "targetNodeKey": "cc_finance",
                    },
                ],
            },
            {
                "key": "approve_general_manager",
                "type": "approval",
                "name": "总经理审批",
                "x": 700,
                "y": 40,
                "approvalMode": "ANY_ONE",
                "assigneeRule": {"type": "ROLE", "roleCodes": ["SUPER_ADMIN"]},
                "actions": {"allowTransfer": True, "allowReject": True},
            },
            {
                "key": "cc_finance",
                "type": "cc",
                "name": "抄送管理员",
                "x": 700,
                "y": 220,
                "ccRule": {"type": "ROLE", "roleCodes": ["SUPER_ADMIN"]},
            },
            {"key": "end_1", "type": "end", "name": "结束", "x": 910, "y": 120},
        ],
        "edges": [
            {"source": "start_1", "target": "approve_manager"},
            {"source": "approve_manager", "target": "condition_amount"},
            {"source": "condition_amount", "target": "approve_general_manager"},
            {"source": "condition_amount", "target": "cc_finance"},
            {"source": "approve_general_manager", "target": "cc_finance"},
            {"source": "cc_finance", "target": "end_1"},
        ],
        "variables": [
            {"field": "amount", "label": "合同金额", "type": "number", "required": True},
            {"field": "contractType", "label": "合同类型", "type": "string", "required": True},
            {
                "field": "applicantDepartmentId",
                "label": "提交部门ID",
                "type": "number",
                "required": False,
            },
        ],
        "settings": {
            "allowCancelByApplicant": True,
            "rejectToApplicantOnly": True,
        },
    }
    if biz_type in {"education_student_basic_change", "education_student_replacement"}:
        dsl_json = {
            "meta": {
                "definitionCode": code,
                "version": 1,
                "bizType": biz_type,
            },
            "nodes": [
                {"key": "start_1", "type": "start", "name": "开始", "x": 80, "y": 120},
                {
                    "key": "approve_admin",
                    "type": "approval",
                    "name": "管理员审批",
                    "x": 300,
                    "y": 120,
                    "approvalMode": "ANY_ONE",
                    "assigneeRule": {"type": "ROLE", "roleCodes": ["SUPER_ADMIN"]},
                    "actions": {"allowTransfer": True, "allowReject": True},
                },
                {"key": "end_1", "type": "end", "name": "结束", "x": 520, "y": 120},
            ],
            "edges": [
                {"source": "start_1", "target": "approve_admin"},
                {"source": "approve_admin", "target": "end_1"},
            ],
            "variables": [
                {"field": "applicationType", "label": "申请类型", "type": "string", "required": True},
                {"field": "changedFieldCount", "label": "变更字段数", "type": "number", "required": True},
                {"field": "identityChanged", "label": "是否换人", "type": "boolean", "required": False},
                {
                    "field": "applicantDepartmentId",
                    "label": "提交部门ID",
                    "type": "number",
                    "required": False,
                },
            ],
            "settings": {
                "allowCancelByApplicant": True,
                "rejectToApplicantOnly": True,
            },
        }
    is_first_bootstrap = not existing_versions
    if version is None:
        version = ApprovalDefinitionVersion(
            definition_id=definition.id,
            version_no=1,
            status="PUBLISHED" if is_first_bootstrap else "DISABLED",
            dsl_json=dsl_json,
            variables_schema=dsl_json["variables"],
            published_at="2026-04-22T00:00:00+00:00" if is_first_bootstrap else None,
            published_by=1 if is_first_bootstrap else None,
            created_by=1,
            updated_by=1,
        )
        db.add(version)
        db.flush()
    elif is_first_bootstrap:
        version.status = "PUBLISHED"
        version.dsl_json = dsl_json
        version.variables_schema = dsl_json["variables"]
        version.updated_by = 1
        db.add(version)

    if is_first_bootstrap:
        definition.current_version_id = version.id
        definition.status = "ACTIVE"
        definition.updated_by = 1
        db.add(definition)

    trigger = (
        db.query(ApprovalTrigger)
        .filter(
            ApprovalTrigger.definition_id == definition.id,
            ApprovalTrigger.trigger_type == "ON_CREATE",
            ApprovalTrigger.is_deleted.is_(False),
        )
        .order_by(ApprovalTrigger.id.asc())
        .first()
    )
    default_condition = {
        "logic": "AND",
        "items": [
            {"field": "amount", "operator": "GT", "value": 0},
        ],
    }
    if trigger is None:
        trigger = ApprovalTrigger(
            definition_id=definition.id,
            trigger_type="ON_CREATE",
            condition_group=default_condition,
            enabled=True,
            sort=1,
            remark=remark,
            created_by=1,
            updated_by=1,
        )
        db.add(trigger)
    else:
        trigger.condition_group = default_condition
        trigger.enabled = True
        trigger.sort = 1
        trigger.remark = remark
        trigger.updated_by = 1
        db.add(trigger)


def seed_builtin_approval_definitions(db: Session) -> None:
    """Seed default business approval definitions."""
    _seed_default_definition(
        db,
        code="CONTRACT_APPROVAL",
        name="合同审批",
        biz_type="crm_contract",
        remark="默认创建后自动提交合同审批",
    )
    _seed_default_definition(
        db,
        code="C_CONTRACT_APPROVAL",
        name="C端合同审批",
        biz_type="crm_c_contract",
        remark="C端电子合同存在特殊条款或价格变更时提交审批",
    )
    _seed_default_definition(
        db,
        code="FINANCE_REFUND_APPROVAL",
        name="退费审批",
        biz_type="finance_refund",
        remark="订单退费申请默认提交审批",
        category="finance",
    )
    _seed_default_definition(
        db,
        code="FINANCE_APPRAISAL_FEE_APPROVAL",
        name="鉴定费支出审批",
        biz_type="finance_appraisal_fee",
        remark="消防设施操作员鉴定费支出申请默认提交审批",
        category="finance",
    )
    _seed_default_definition(
        db,
        code="SYSTEM_ORDER_CHANNEL_APPROVAL",
        name="渠道审核",
        biz_type="system_order_channel",
        remark="渠道新增和渠道底价变更提交审批",
        category="system",
    )
    _seed_default_definition(
        db,
        code="CRM_C_FREE_SERVICE_APPROVAL",
        name="免费服务审批",
        biz_type="crm_c_free_service",
        remark="免费服务订单创建后提交审批",
    )
    _seed_default_definition(
        db,
        code="CRM_C_ORDER_LOW_PRICE_APPROVAL",
        name="成交低价审批",
        biz_type="crm_c_order_low_price",
        remark="成交金额低于产品底价或渠道底价时提交审批",
    )
    _seed_default_definition(
        db,
        code="CRM_C_ORDER_FUND_LEDGER_APPROVAL",
        name="订单流水确认审批",
        biz_type="crm_c_order_fund_ledger",
        remark="订单关联收款流水后提交财务确认审批",
        category="finance",
    )
    _seed_default_definition(
        db,
        code="CRM_C_ORDER_PRODUCT_CHANGE_APPROVAL",
        name="产品变更审批",
        biz_type="crm_c_order_product_change",
        remark="已购订单变更产品默认提交审批",
    )
    _seed_default_definition(
        db,
        code="CRM_C_ORDER_STUDENT_REPLACEMENT_APPROVAL",
        name="订单换人审批",
        biz_type="crm_c_order_student_replacement",
        remark="渠道成交订单换人默认提交审批",
        category="crm",
    )
    _seed_default_definition(
        db,
        code="EDUCATION_STUDENT_BASIC_CHANGE_APPROVAL",
        name="学员基础信息变更审批",
        biz_type="education_student_basic_change",
        remark="编辑学员基础信息后提交审批",
        category="education",
    )
    _seed_default_definition(
        db,
        code="EDUCATION_STUDENT_REPLACEMENT_APPROVAL",
        name="学员换人审批",
        biz_type="education_student_replacement",
        remark="联系电话和身份证号同时变更时提交换人审批",
        category="education",
    )
    _seed_default_definition(
        db,
        code="FINANCE_SUPPLIER_EXPENSE_APPROVAL",
        name="供应商支出审批",
        biz_type="finance_supplier_expense",
        remark="成交订单供应商支出申请默认提交审批",
        category="finance",
    )
