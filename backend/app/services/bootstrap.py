import logging

from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.base import Base
from app.services.approval_definition import seed_builtin_approval_definitions
from app.models.auth import (
    SystemConfig,
    UnifiedCompany,
    UnifiedDepartment,
    UnifiedPermission,
    UnifiedRole,
    UnifiedRolePermission,
    UnifiedUser,
    UnifiedUserRole,
)
from app.models.business import FieldDefinition, FieldOption
from app.models.certificate import WorkType
from app.models.education_lifecycle import (
    StudentMaterialField,
    WorkMaterialTemplate,
    WorkMaterialTemplateField,
)
from app.models.scheduled_job import ScheduledJob
from app.models.business import SystemOrderChannel
from app.services.true_exam_samples import seed_true_exam_samples


logger = logging.getLogger(__name__)


LEGACY_PERMISSION_CODE_MAPPING = {
    "auth:dashboard": "dashboard:view",
    "crm:lead:create": "crm:c-lead:create",
    "crm:lead:update": "crm:c-lead:update",
    "crm:lead:assign": "crm:c-lead:assign",
    "crm:lead:import": "crm:c-lead:import",
    "crm:lead:export": "crm:c-lead:export",
    "crm:lead:list": "crm:c-lead:list",
    "crm:lead:pool": "crm:c-lead:pool",
    "crm:lead:assign-manage": "crm:c-lead:assign-manage",
    "crm:lead:sync-ai-phone": "crm:c-lead:sync-ai-phone",
    "crm:lead:claim": "crm:c-lead:claim",
    "crm:lead:release": "crm:c-lead:release",
    "crm:lead:follow": "crm:c-lead:follow",
    "crm:lead:reminder": "crm:c-lead:reminder",
    "crm:lead": "crm:c-lead",
    "crm:ai-phone-customer-lead:menu": "crm:ai-customer-lead:menu",
    "crm:ai-phone-customer-lead:pool": "crm:ai-customer-lead:pool",
    "crm:ai-phone-customer-lead:list": "crm:ai-customer-lead:list",
    "crm:ai-phone-customer-lead:detail": "crm:ai-customer-lead:detail",
    "crm:ai-phone-customer-lead:assign": "crm:ai-customer-lead:assign",
    "crm:ai-phone-customer-lead:recycle": "crm:ai-customer-lead:recycle",
    "crm:ai-phone-customer-lead:claim": "crm:ai-customer-lead:claim",
    "crm:ai-phone-customer-lead:sync": "crm:ai-customer-lead:sync",
    "crm:ai-phone-customer-lead:sync-repair": "crm:ai-customer-lead:sync-repair",
    "crm:ai-phone-customer-lead:sync-detail": "crm:ai-customer-lead:sync-detail",
    "crm:ai-phone-customer-lead:sync-log": "crm:ai-customer-lead:sync-log",
    "crm:ai-phone-customer-lead:create": "crm:ai-customer-lead:create",
    "crm:ai-phone-customer-lead:import": "crm:ai-customer-lead:import",
    "crm:ai-phone-customer-lead:import-history": "crm:ai-customer-lead:import-history",
    "crm:ai-phone-customer-lead:update": "crm:ai-customer-lead:update",
    "crm:ai-phone-customer-lead:delete": "crm:ai-customer-lead:delete",
}

VIEW_PERMISSION_COMPAT_CODES = {
    "approval:instance": "approval:instance:view",
    "finance:fund-ledger:menu": "finance:fund-ledger:view",
    "finance:receivable:menu": "finance:receivable:view",
    "finance:refund-application:menu": "finance:refund-application:view",
    "finance:rebate-application:menu": "finance:rebate-application:view",
    "finance:appraisal-fee-application:menu": "finance:appraisal-fee-application:view",
    "finance:supplier-expense:menu": "finance:supplier-expense:view",
    "finance:supplier-expense-application:menu": "finance:supplier-expense-application:view",
    "finance:invoice-application:menu": "finance:invoice-application:view",
    "invoice:my-invoice:menu": "invoice:my-invoice:view",
    "system:order-channel:menu": "system:order-channel:view",
    "system:supplier:menu": "system:supplier:view",
    "settings:site:menu": "settings:site:view",
    "ai-phone:customer-field:menu": "ai-phone:customer-field:view",
    "ai-phone:customer-lifecycle:menu": "ai-phone:customer-lifecycle:view",
    "ai-phone:customer-group:menu": "ai-phone:customer-group:view",
    "ai-phone:customer-channel:menu": "ai-phone:customer-channel:view",
    "ai-phone:customer-tag:menu": "ai-phone:customer-tag:view",
    "ai-phone:message:menu": "ai-phone:message:view",
    "product:sku:menu": "product:sku:view",
    "product:package:menu": "product:package:view",
    "education:course-system:menu": "education:course-system:view",
    "education:course:menu": "education:course:view",
    "education:course-category:menu": "education:course-category:view",
    "education:teacher:menu": "education:teacher:view",
    "education:student:menu": "education:student:view",
    "education:student-order:menu": "education:student-order:view",
    "education:student-learning-record:menu": "education:student-learning-record:view",
    "education:student-material-review:menu": "education:student-material-review:view",
    "education:schedule:menu": "education:schedule:view",
    "education:auto-schedule:menu": "education:auto-schedule:view",
    "education:teaching-plan:menu": "education:teaching-plan:view",
    "education:checkin:menu": "education:checkin:view",
    "education:booking-record:menu": "education:booking-record:view",
    "education:teaching-service-plan:menu": "education:teaching-service-plan:view",
    "education:teaching-service-checkin:menu": "education:teaching-service-checkin:view",
    "education:class:menu": "education:class:view",
    "education:class-rule:menu": "education:class-rule:view",
    "education:class-assignment:menu": "education:class-assignment:view",
    "education:lifecycle:menu": "education:lifecycle:view",
    "education:lifecycle:fire-operator:menu": "education:lifecycle:fire-operator:view",
    "education:question-bank:menu": "education:question-bank:view",
    "education:question-bank-subject:menu": "education:question-bank-subject:view",
    "education:question-bank-chapter:menu": "education:question-bank-chapter:view",
    "education:question-bank:exam-rule:menu": "education:question-bank:exam-rule:view",
    "education:mock-exam-score:menu": "education:mock-exam-score:view",
    "education:mock-exam-review:menu": "education:mock-exam-review:view",
    "education:mock-exam-wrong-question:menu": "education:mock-exam-wrong-question:view",
    "education:exam-paper:menu": "education:exam-paper:view",
    "education:mock-exam-task:menu": "education:mock-exam-task:view",
    "education:mock-exam-scene:menu": "education:mock-exam-scene:view",
    "education:true-exam-task:menu": "education:true-exam-task:view",
    "education:exam-score:menu": "education:exam-score:view",
    "education:exam-rule:menu": "education:exam-rule:view",
    "education:mock-exam:ai-grading-rule:menu": "education:mock-exam:ai-grading-rule:view",
    "education:student-material:menu": "education:student-material:view",
    "education:course-study-record:menu": "education:course-study-record:view",
}

CLASS_ASSIGNMENT_VIEW_PERMISSION_CODES = (
    "education:class-assignment:pending:view",
    "education:class-assignment:pending-confirm:view",
    "education:class-assignment:assigned:view",
)

VIEW_PERMISSION_DISPLAY_NAMES = {
    "education:exam-rule:view": "查看考试规则",
    "education:mock-exam-wrong-question:view": "查看全体学生错题汇总",
}

MATERIAL_PERMISSION_COMPAT_CODES = {
    "education:student:material:update": "crm:c-deal:material:update",
}

OPERATION_NOTIFICATION_PERMISSION_COMPAT_CODES = {
    "operation:notification:update": "operation:notification:delete",
}

MOCK_EXAM_PAD_PERMISSION_COMPAT_CODES = {
    "education:exam:menu": "education:mock-exam:group",
    "education:mock-exam:group": "education:mock-exam-pad:menu",
    "education:mock-exam-pad:menu": "education:mock-exam-pad:view",
    "education:mock-exam-pad:view": "education:mock-exam-pad:student-view",
    "education:exam-score:update": "education:mock-exam-pad:score",
}

AI_GRADING_RULE_PERMISSION_COMPAT_CODES = {
    "education:mock-exam:group": "education:mock-exam:ai-grading-rule:menu",
    "education:mock-exam:ai-grading-rule:menu": "education:mock-exam:ai-grading-rule:view",
    "education:exam-rule:update": "education:mock-exam:ai-grading-rule:update",
}

TRUE_EXAM_PERMISSION_COMPAT_CODES = {
    "education:exam-paper:menu": "education:true-exam:group",
    "education:true-exam:group": "education:true-exam-task:menu",
    "education:true-exam-task:menu": "education:true-exam-task:view",
}

MOCK_EXAM_WRONG_QUESTION_PERMISSION_COMPAT_CODES = {
    "education:mock-exam:group": "education:mock-exam-wrong-question:menu",
}

OBSOLETE_PERMISSION_CODES = {
    "crm:lead:delete",
    "settings:invoice-subject",
    "settings:invoice-subject:update",
}


def _grant_view_permission_compat(db: Session) -> None:
    """Grant view permissions to roles that already own the related menu permission."""
    for source_code, target_code in VIEW_PERMISSION_COMPAT_CODES.items():
        source_permission = db.query(UnifiedPermission).filter(UnifiedPermission.code == source_code).first()
        target_permission = db.query(UnifiedPermission).filter(UnifiedPermission.code == target_code).first()
        if source_permission is None or target_permission is None:
            continue
        existing_role_ids = {
            item.role_id
            for item in db.query(UnifiedRolePermission)
            .filter(UnifiedRolePermission.permission_id == source_permission.id)
            .all()
        }
        target_role_ids = {
            item.role_id
            for item in db.query(UnifiedRolePermission)
            .filter(UnifiedRolePermission.permission_id == target_permission.id)
            .all()
        }
        for role_id in existing_role_ids - target_role_ids:
            db.add(UnifiedRolePermission(role_id=role_id, permission_id=target_permission.id, created_by=1))


def _grant_permission_compat(db: Session, compat_map: dict[str, str]) -> None:
    """Grant one target permission to roles that already own the source permission."""
    for source_code, target_code in compat_map.items():
        source_permission = db.query(UnifiedPermission).filter(UnifiedPermission.code == source_code).first()
        target_permission = db.query(UnifiedPermission).filter(UnifiedPermission.code == target_code).first()
        if source_permission is None or target_permission is None:
            continue
        existing_role_ids = {
            item.role_id
            for item in db.query(UnifiedRolePermission)
            .filter(UnifiedRolePermission.permission_id == source_permission.id)
            .all()
        }
        target_role_ids = {
            item.role_id
            for item in db.query(UnifiedRolePermission)
            .filter(UnifiedRolePermission.permission_id == target_permission.id)
            .all()
        }
        for role_id in existing_role_ids - target_role_ids:
            db.add(UnifiedRolePermission(role_id=role_id, permission_id=target_permission.id, created_by=1))


def _grant_class_assignment_view_permissions(db: Session) -> None:
    """Grant all class-assignment views to roles that already own its menu."""
    source_permission = db.query(UnifiedPermission).filter(UnifiedPermission.code == "education:class-assignment:menu").first()
    if source_permission is None:
        return
    role_ids = {item.role_id for item in db.query(UnifiedRolePermission).filter(UnifiedRolePermission.permission_id == source_permission.id).all()}
    if not role_ids:
        return
    for code in CLASS_ASSIGNMENT_VIEW_PERMISSION_CODES:
        permission = db.query(UnifiedPermission).filter(UnifiedPermission.code == code).first()
        if permission is None:
            continue
        assigned_role_ids = {item.role_id for item in db.query(UnifiedRolePermission).filter(UnifiedRolePermission.permission_id == permission.id).all()}
        for role_id in role_ids - assigned_role_ids:
            db.add(UnifiedRolePermission(role_id=role_id, permission_id=permission.id, created_by=1))


def _ensure_view_permissions(db: Session) -> None:
    """Create button-level view permissions below their existing menu permissions."""
    for source_code, target_code in VIEW_PERMISSION_COMPAT_CODES.items():
        source_permission = db.query(UnifiedPermission).filter(UnifiedPermission.code == source_code).first()
        if source_permission is None:
            continue
        target_name = VIEW_PERMISSION_DISPLAY_NAMES.get(target_code, f"查看{source_permission.name}")
        target_permission = db.query(UnifiedPermission).filter(UnifiedPermission.code == target_code).first()
        if target_permission is None:
            target_permission = UnifiedPermission(
                code=target_code,
                name=target_name,
                type="BUTTON",
                path=None,
                route_name=None,
                parent_id=source_permission.id,
                sort=0,
                status="ACTIVE",
                created_by=1,
                updated_by=1,
            )
            db.add(target_permission)
            continue
        target_permission.name = target_name
        target_permission.type = "BUTTON"
        target_permission.path = None
        target_permission.route_name = None
        target_permission.parent_id = source_permission.id
        target_permission.status = "ACTIVE"
        target_permission.is_deleted = False
        target_permission.updated_by = 1
        db.add(target_permission)


FIRE_SIGNUP_MATERIAL_FIELDS = [
    {
        "code": "fire_signup_person_type",
        "name": "人员类型",
        "type": "SELECT",
        "source": "MATERIAL",
        "placeholder": "请选择人员类型",
        "group": "基础信息",
        "sort": 70,
        "required": True,
        "sensitive": False,
        "options": [
            {"label": "社会人员", "value": "社会人员"},
            {"label": "消防文员", "value": "消防文员"},
            {"label": "专职消防人员", "value": "专职消防人员"},
            {"label": "国家综合性消防救援队伍干部", "value": "国家综合性消防救援队伍干部"},
            {"label": "国家综合性消防救援队伍消防员", "value": "国家综合性消防救援队伍消防员"},
        ],
        "help": "消防报名基础信息页字段：人员类型，按鉴定站下拉选项维护。",
    },
    {
        "code": "fire_signup_political_status",
        "name": "政治面貌",
        "type": "SELECT",
        "source": "MATERIAL",
        "placeholder": "请选择政治面貌",
        "group": "户籍信息",
        "sort": 90,
        "required": False,
        "sensitive": False,
        "options": [
            {"label": "中国共产党党员", "value": "中国共产党党员"},
            {"label": "民主党派人士", "value": "民主党派人士"},
            {"label": "群众", "value": "群众"},
        ],
        "help": "消防报名基础信息页字段：政治面貌。",
    },
    {
        "code": "fire_signup_candidate_identity",
        "name": "报考身份",
        "type": "RADIO",
        "source": "MATERIAL",
        "placeholder": None,
        "group": "身份与工作",
        "sort": 110,
        "required": True,
        "sensitive": False,
        "options": [
            {"label": "在职人员", "value": "EMPLOYED"},
            {"label": "待业人员", "value": "UNEMPLOYED"},
            {"label": "应届毕业生", "value": "FRESH_GRADUATE"},
        ],
        "help": "消防报名基础信息页单选项：在职人员、待业人员、应届毕业生。",
    },
    {
        "code": "fire_signup_work_unit",
        "name": "工作单位",
        "type": "TEXT",
        "source": "MATERIAL",
        "placeholder": "请输入工作单位",
        "group": "身份与工作",
        "sort": 120,
        "required": False,
        "sensitive": False,
        "help": "在职人员填写。",
    },
    {
        "code": "fire_signup_work_start_date",
        "name": "参加工作时间",
        "type": "DATE",
        "source": "MATERIAL",
        "placeholder": "请选择参加工作时间",
        "group": "身份与工作",
        "sort": 130,
        "required": False,
        "sensitive": False,
        "help": "在职人员填写。",
    },
    {
        "code": "fire_signup_school_name",
        "name": "所在学校",
        "type": "TEXT",
        "source": "MATERIAL",
        "placeholder": "请输入所在学校",
        "group": "学校信息",
        "sort": 150,
        "required": False,
        "sensitive": False,
        "help": "应届毕业生填写。",
    },
    {
        "code": "fire_signup_major_name",
        "name": "专业名称",
        "type": "TEXT",
        "source": "MATERIAL",
        "placeholder": "请输入专业名称",
        "group": "学校信息",
        "sort": 168,
        "required": False,
        "sensitive": False,
        "help": "学历选择后消防报名页展示专业名称下拉，本系统按文本维护专业名称，插件按文本匹配页面选项。",
    },
    {
        "code": "fire_signup_graduation_date",
        "name": "毕业时间",
        "type": "DATE",
        "source": "MATERIAL",
        "placeholder": "请选择毕业时间",
        "group": "学校信息",
        "sort": 170,
        "required": False,
        "sensitive": False,
        "help": "应届毕业生填写。",
    },
    {
        "code": "fire_signup_contact_region",
        "name": "联系省市区",
        "type": "ADDRESS",
        "source": "MATERIAL",
        "placeholder": "请选择省市区",
        "group": "证书收件信息",
        "sort": 190,
        "required": True,
        "sensitive": True,
        "help": "详细地址对应省市区级联字段。",
    },
    {
        "code": "fire_signup_contact_address",
        "name": "详细地址",
        "type": "TEXTAREA",
        "source": "MATERIAL",
        "placeholder": "请输入详细地址",
        "group": "证书收件信息",
        "sort": 200,
        "required": True,
        "sensitive": True,
        "help": "消防报名基础信息页字段：详细地址。",
    },
    {
        "code": "fire_signup_photo",
        "name": "考生照片",
        "type": "IMAGE",
        "source": "MATERIAL",
        "placeholder": None,
        "group": "附件",
        "sort": 210,
        "required": True,
        "sensitive": True,
        "is_file": True,
        "help": "消防报名基础信息页字段：上传考生照片。",
    },
    {
        "code": "fire_signup_qualification",
        "name": "申报资格",
        "type": "RADIO",
        "source": "MATERIAL",
        "placeholder": "请选择申报资格",
        "group": "报名资料",
        "sort": 220,
        "required": True,
        "sensitive": False,
        "options": [
            {"label": "累计从事本职业或相关职业工作满5年", "value": "WORK_5_YEARS"},
            {"label": "取得五级/初级工证书后累计工作满3年", "value": "CERT_AND_WORK_3_YEARS"},
            {"label": "取得技工院校/中专及以上毕业证书", "value": "SCHOOL_CERTIFICATE"},
        ],
        "help": "消防报名资料上传页字段：申报资格，满足一项即可报名。",
    },
    {
        "code": "fire_signup_education_certificate",
        "name": "学历证明",
        "type": "IMAGE",
        "source": "MATERIAL",
        "placeholder": None,
        "group": "报名资料",
        "sort": 230,
        "required": True,
        "sensitive": True,
        "is_file": True,
        "help": "消防报名资料上传页字段：上传学历证明。",
    },
    {
        "code": "fire_signup_candidate_commitment",
        "name": "考生承诺书",
        "type": "IMAGE",
        "source": "MATERIAL",
        "placeholder": None,
        "group": "报名资料",
        "sort": 240,
        "required": True,
        "sensitive": True,
        "is_file": True,
        "help": "消防报名资料上传页字段：上传考生承诺书。",
    },
    {
        "code": "fire_signup_other_attachments",
        "name": "其他报名附件",
        "type": "FILE",
        "source": "MATERIAL",
        "placeholder": None,
        "group": "报名资料",
        "sort": 250,
        "required": False,
        "sensitive": True,
        "is_file": True,
        "help": "消防报名资料上传页字段：其他补充资料。",
    },
]

REMOVED_FIRE_SIGNUP_MATERIAL_FIELD_CODES = {
    "fire_signup_name",
    "fire_signup_gender",
    "fire_signup_id_card_no",
    "fire_signup_birth_date",
    "fire_signup_age",
    "fire_signup_mobile",
    "fire_signup_nation",
    "fire_signup_id_card_region",
    "fire_signup_id_card_address",
    "fire_signup_id_card_front",
    "fire_signup_id_card_back",
    "fire_signup_school_name",
    "fire_signup_major_name",
    "fire_signup_graduation_date",
    "fire_signup_education_certificate",
    "fire_signup_occupation",
    "fire_signup_school_type",
    "fire_signup_education_level",
}


def align_postgres_sequences(db: Session) -> None:
    """Align PostgreSQL autoincrement sequences to the current max primary key values."""
    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    if dialect_name != "postgresql":
        return

    db.execute(text("SET LOCAL statement_timeout = '3000ms'"))
    db.execute(text("SET LOCAL lock_timeout = '1000ms'"))
    tables = sorted(
        Base.metadata.tables.values(),
        key=lambda table: (table.schema or "", table.name),
    )
    for table in tables:
        id_column = table.columns.get("id")
        if id_column is None:
            continue

        schema_name = table.schema or "public"
        qualified_table_name = f"{schema_name}.{table.name}"
        sequence_name = db.execute(
            text("SELECT pg_get_serial_sequence(:table_name, 'id')"),
            {"table_name": qualified_table_name},
        ).scalar_one_or_none()
        if not sequence_name:
            continue

        max_id = db.execute(select(func.max(id_column))).scalar_one_or_none() or 0
        sequence_state = db.execute(
            text(
                """
                SELECT last_value
                FROM pg_sequences
                WHERE schemaname = split_part(:sequence_name, '.', 1)
                  AND sequencename = split_part(:sequence_name, '.', 2)
                """
            ),
            {"sequence_name": sequence_name},
        ).mappings().first()
        if sequence_state is None:
            continue
        last_value = int(sequence_state["last_value"] or 0)
        if last_value < max_id:
            db.execute(
                text("SELECT setval(CAST(:sequence_name AS regclass), :next_value, true)"),
                {"sequence_name": sequence_name, "next_value": max_id},
            )


def _reset_postgres_startup_timeouts(db: Session) -> None:
    """Reset startup-only PostgreSQL timeout settings for the current transaction."""
    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    if dialect_name != "postgresql":
        return

    db.execute(text("SET LOCAL statement_timeout = DEFAULT"))
    db.execute(text("SET LOCAL lock_timeout = DEFAULT"))


def _is_lock_timeout_error(exc: SQLAlchemyError) -> bool:
    """Return whether a SQLAlchemy error was raised by PostgreSQL lock timeout."""
    orig = getattr(exc, "orig", None)
    sqlstate = getattr(orig, "sqlstate", None)
    if sqlstate == "55P03":
        return True
    return "due to lock timeout" in str(exc)


def _seed_fire_signup_material_template_with_lock_guard(db: Session) -> None:
    """Seed fire signup material template without letting a transient row lock break startup."""
    db.flush()
    try:
        with db.begin_nested():
            dialect_name = db.bind.dialect.name if db.bind is not None else ""
            if dialect_name == "postgresql":
                db.execute(text("SET LOCAL lock_timeout = '5000ms'"))
            seed_fire_signup_material_template(db)
            if dialect_name == "postgresql":
                db.execute(text("SET LOCAL lock_timeout = DEFAULT"))
    except SQLAlchemyError as exc:
        if not _is_lock_timeout_error(exc):
            raise
        logger.warning("跳过消防报名资料模板初始化，数据库行锁暂不可用：%s", exc)


def seed_fire_signup_material_template(db: Session) -> None:
    """Seed fire-operator signup material fields and bind them to the work template."""
    work_type = (
        db.query(WorkType)
        .filter(
            WorkType.is_deleted.is_(False),
            WorkType.status == "ACTIVE",
            WorkType.name.in_(["消防设施操作员", "消防设施操作员证", "消操"]),
        )
        .order_by(WorkType.id.asc())
        .first()
    )
    if work_type is None:
        return

    field_by_code = {
        item.field_code: item
        for item in db.query(StudentMaterialField)
        .filter(
            StudentMaterialField.field_code.in_([field["code"] for field in FIRE_SIGNUP_MATERIAL_FIELDS]),
            StudentMaterialField.is_deleted.is_(False),
        )
        .all()
    }
    for field_seed in FIRE_SIGNUP_MATERIAL_FIELDS:
        if field_seed["code"] in REMOVED_FIRE_SIGNUP_MATERIAL_FIELD_CODES:
            continue
        field = field_by_code.get(field_seed["code"])
        if field is None:
            field = StudentMaterialField(
                field_code=field_seed["code"],
                field_name=field_seed["name"],
                field_type=field_seed["type"],
                value_source=field_seed["source"],
                status="ACTIVE",
                created_by=1,
            )
            db.add(field)
            db.flush()
            field_by_code[field.field_code] = field
        field.field_name = field_seed["name"]
        field.field_type = field_seed["type"]
        field.value_source = field_seed["source"]
        field.option_source = field_seed.get("option_source")
        if not field_seed.get("preserve_options") or not field.options_json:
            field.options_json = field_seed.get("options")
        field.validation_rules = field_seed.get("validation_rules")
        field.placeholder = field_seed.get("placeholder")
        field.help_text = field_seed.get("help")
        field.example_file_url = field_seed.get("example_file_url")
        field.is_sensitive = bool(field_seed.get("sensitive", False))
        field.is_file = bool(field_seed.get("is_file", False)) or field.field_type in {"FILE", "IMAGE"}
        field.status = "ACTIVE"
        field.is_deleted = False
        field.updated_by = 1
        field.remark = "系统内置消防设施操作员报名资料字段"
        db.add(field)

    template = (
        db.query(WorkMaterialTemplate)
        .filter(WorkMaterialTemplate.work_type_id == work_type.id, WorkMaterialTemplate.is_deleted.is_(False))
        .first()
    )
    if template is None:
        template = WorkMaterialTemplate(
            work_type_id=work_type.id,
            template_name="消防设施操作员报名资料模板",
            status="ACTIVE",
            description="根据消防职业技能鉴定考试网报名基础信息页生成的系统内置资料模板。",
            created_by=1,
            updated_by=1,
            remark="系统内置消防设施操作员报名资料模板",
        )
        db.add(template)
        db.flush()
    else:
        template.template_name = "消防设施操作员报名资料模板"
        template.status = "ACTIVE"
        template.description = template.description or "根据消防职业技能鉴定考试网报名基础信息页生成的系统内置资料模板。"
        template.updated_by = 1
        db.add(template)

    existing_relations = {
        item.field_id: item
        for item in db.query(WorkMaterialTemplateField)
        .filter(WorkMaterialTemplateField.template_id == template.id)
        .all()
    }
    removed_fields = (
        db.query(StudentMaterialField.id, StudentMaterialField.status, StudentMaterialField.is_deleted)
        .filter(StudentMaterialField.field_code.in_(REMOVED_FIRE_SIGNUP_MATERIAL_FIELD_CODES))
        .all()
    )
    removed_field_ids = [item.id for item in removed_fields]
    if removed_field_ids:
        (
            db.query(WorkMaterialTemplateField)
            .filter(
                WorkMaterialTemplateField.template_id == template.id,
                WorkMaterialTemplateField.field_id.in_(removed_field_ids),
            )
            .delete(synchronize_session=False)
        )
        removed_field_ids_needing_update = [
            item.id for item in removed_fields if item.status != "DISABLED" or not item.is_deleted
        ]
    else:
        removed_field_ids_needing_update = []
    if removed_field_ids_needing_update:
        (
            db.query(StudentMaterialField)
            .filter(
                StudentMaterialField.id.in_(removed_field_ids_needing_update),
                or_(
                    StudentMaterialField.status != "DISABLED",
                    StudentMaterialField.status.is_(None),
                    StudentMaterialField.is_deleted.is_(False),
                ),
            )
            .update(
                {
                    StudentMaterialField.status: "DISABLED",
                    StudentMaterialField.is_deleted: True,
                    StudentMaterialField.updated_by: 1,
                    StudentMaterialField.remark: "基础身份信息已改由学员主档维护，消防报名资料模板不再单独配置",
                },
                synchronize_session=False,
            )
        )
    for field_seed in FIRE_SIGNUP_MATERIAL_FIELDS:
        if field_seed["code"] in REMOVED_FIRE_SIGNUP_MATERIAL_FIELD_CODES:
            continue
        field = field_by_code[field_seed["code"]]
        relation = existing_relations.get(field.id)
        if relation is None:
            relation = WorkMaterialTemplateField(template_id=template.id, field_id=field.id, created_by=1)
            db.add(relation)
        relation.group_name = field_seed["group"]
        relation.sort = int(field_seed["sort"])
        relation.is_required = bool(field_seed["required"])
        relation.allow_student_fill = field.value_source == "MATERIAL"
        relation.allow_admin_fill = True
        relation.need_review = bool(field.is_sensitive or field.is_file)
        relation.include_in_official_submit = True
        relation.custom_label = field.field_name
        relation.custom_placeholder = field.placeholder
        relation.custom_help_text = field.help_text
        relation.validation_override = field_seed.get("validation_rules")
        relation.updated_by = 1
        relation.remark = "系统内置消防报名模板字段绑定"
        db.add(relation)


def seed_initial_data(db: Session) -> None:
    """Seed system bootstrap data using the connected database as the source of truth."""
    try:
        align_postgres_sequences(db)
    except SQLAlchemyError:
        db.rollback()
    else:
        _reset_postgres_startup_timeouts(db)
    settings = get_settings()

    company = db.query(UnifiedCompany).filter(UnifiedCompany.code == "COMPANY_1").first()
    if company is None:
        company = UnifiedCompany(
            code="COMPANY_1",
            name="默认公司",
            short_name="默认公司",
            status="ACTIVE",
            created_by=1,
            updated_by=1,
        )
        db.add(company)
        db.flush()

    department = db.query(UnifiedDepartment).filter(UnifiedDepartment.code == "ROOT").first()
    if department is None:
        department = UnifiedDepartment(
            company_id=company.id,
            code="ROOT",
            name="总部",
            status="ACTIVE",
            created_by=1,
            updated_by=1,
        )
        db.add(department)
        db.flush()

    role = db.query(UnifiedRole).filter(UnifiedRole.code == settings.default_role_code).first()
    if role is None:
        role = UnifiedRole(
            code=settings.default_role_code,
            name=settings.default_role_name,
            data_scope="ALL",
            status="ACTIVE",
            is_system=True,
            created_by=1,
            updated_by=1,
        )
        db.add(role)
        db.flush()

    # Permission tree:
    # Each tuple: (code, name, type, path, route_name, parent_code, sort)
    permissions = [
        # ── Top-level MENU nodes ──────────────────────────────────────
        ("dashboard:view",     "数据看板",   "MENU",   "/dashboard",          "Dashboard",   None,              0),
        ("ai-assistant:menu", "AI 助理", "MENU", None, "AiAssistant", None, 60),
        (
            "ai-assistant:config:menu",
            "意图与知识配置",
            "MENU",
            "/ai-assistant/config",
            "AiAssistantConfig",
            "ai-assistant:menu",
            1,
        ),
        (
            "ai-assistant:config:view",
            "查看意图与知识配置",
            "BUTTON",
            None,
            None,
            "ai-assistant:config:menu",
            1,
        ),
        (
            "ai-assistant:config:create",
            "新增AI意图",
            "BUTTON",
            None,
            None,
            "ai-assistant:config:menu",
            2,
        ),
        (
            "ai-assistant:config:update",
            "修改意图与知识配置",
            "BUTTON",
            None,
            None,
            "ai-assistant:config:menu",
            3,
        ),
        ("operation:management:menu", "运营管理", "MENU", None, None, None, 70),
        (
            "operation:notification:menu",
            "消息通知",
            "MENU",
            "/operation/notifications",
            "OperationNotifications",
            "operation:management:menu",
            30,
        ),
        ("operation:notification:view", "查看消息通知", "VIEW", None, None, "operation:notification:menu", 0),
        ("crm:c-lead",         "C端线索",    "MENU",   None,                  None,          None,              11),
        (
            "crm:c-lead:list",
            "线索列表",
            "MENU",
            "/crm/leads",
            "CrmCLeadList",
            "crm:c-lead",
            1,
        ),
        (
            "crm:c-lead:pool",
            "公海池",
            "MENU",
            "/crm/lead-pool",
            "CrmCLeadPool",
            "crm:c-lead",
            2,
        ),
        (
            "crm:c-lead:assign-manage",
            "分配管理",
            "MENU",
            "/crm/lead-assignments",
            "CrmCLeadAssignments",
            "crm:c-lead",
            3,
        ),
        (
            "crm:ai-customer-lead:menu",
            "AI客户线索",
            "MENU",
            "/crm/ai-phone/customer-leads",
            "CrmAiPhoneCustomerLeads",
            None,
            12,
        ),
        ("crm:c-customer",     "客户跟进",   "MENU",   None,                  None,          None,              13),
        (
            "crm:c-customer:list",
            "客户列表",
            "MENU",
            "/crm/customers",
            "CrmCCustomerList",
            "crm:c-customer",
            1,
        ),
        (
            "crm:c-customer:follow-record",
            "跟进记录",
            "MENU",
            "/crm/follow-records",
            "CrmCFollowRecords",
            "crm:c-customer",
            2,
        ),
        (
            "crm:c-customer:follow-remind",
            "跟进提醒",
            "MENU",
            "/crm/follow-reminders",
            "CrmCFollowReminders",
            "crm:c-customer",
            3,
        ),
        ("crm:c-deal", "成交管理", "MENU", None, None, None, 13),
        (
            "crm:c-deal:list",
            "成交列表",
            "MENU",
            "/crm/deals",
            "CrmCDealList",
            "crm:c-deal",
            1,
        ),
        (
            "crm:c-contract:list",
            "合同管理",
            "MENU",
            "/crm/c-contracts",
            "CrmCContractList",
            "crm:c-deal",
            2,
        ),
        (
            "crm:c-payment:list",
            "收款记录",
            "MENU",
            "/crm/c-payments",
            "CrmCPaymentList",
            "crm:c-deal",
            3,
        ),
        ("crm:business-report:group", "业务报表", "MENU", None, None, None, 16),
        (
            "crm:business-report:menu",
            "招生看板",
            "MENU",
            "/crm/business-reports",
            "CrmBusinessReport",
            "crm:business-report:group",
            1,
        ),
        (
            "crm:recruitment-target:menu",
            "招生指标",
            "MENU",
            "/crm/recruitment-targets",
            "CrmRecruitmentTarget",
            "crm:business-report:group",
            2,
        ),
        ("crm:b-enterprise",   "B端企业",   "MENU",   None,                  None,          None,              15),
        (
            "crm:enterprise",
            "企业档案",
            "MENU",
            "/crm/enterprises",
            "CrmEnterpriseList",
            "crm:b-enterprise",
            16,
        ),
        (
            "crm:opportunity",
            "商机管理",
            "MENU",
            "/crm/opportunities",
            "CrmOpportunityList",
            "crm:b-enterprise",
            17,
        ),
        (
            "crm:project",
            "项目管理",
            "MENU",
            "/crm/projects",
            "CrmProjectList",
            "crm:b-enterprise",
            18,
        ),
        (
            "crm:bidding",
            "招投标管理",
            "MENU",
            "/crm/biddings",
            "CrmBiddingList",
            "crm:b-enterprise",
            19,
        ),
        (
            "crm:bidding-library",
            "招标库",
            "MENU",
            "/crm/bidding-library",
            "CrmBiddingLibrary",
            "crm:b-enterprise",
            20,
        ),
        (
            "crm:contract",
            "合同管理",
            "MENU",
            "/crm/contracts",
            "CrmContractList",
            "crm:b-enterprise",
            21,
        ),
        ("finance:menu", "财务管理", "MENU", "/finance", None, None, 32),
        ("finance:fund:menu", "资金管理", "MENU", "/finance/funds", None, "finance:menu", 10),
        (
            "finance:fund-ledger:menu",
            "资金流水",
            "MENU",
            "/finance/funds/ledgers",
            "FinanceFundLedgers",
            "finance:fund:menu",
            1,
        ),
        ("finance:fund-ledger:view", "查看资金流水", "BUTTON", None, None, "finance:fund-ledger:menu", 1),
        ("finance:fund-ledger:detail", "查看资金流水详情", "BUTTON", None, None, "finance:fund-ledger:menu", 1),
        ("finance:fund-ledger:create-income", "添加收款流水", "BUTTON", None, None, "finance:fund-ledger:menu", 2),
        ("finance:fund-ledger:allocate", "分配资金流水", "BUTTON", None, None, "finance:fund-ledger:menu", 3),
        (
            "finance:receivable:menu",
            "应收账款",
            "MENU",
            "/finance/funds/receivables",
            "FinanceReceivables",
            "finance:fund:menu",
            2,
        ),
        ("finance:receivable:view", "查看应收账款", "BUTTON", None, None, "finance:receivable:menu", 1),
        ("finance:receivable:detail", "查看应收详情", "BUTTON", None, None, "finance:receivable:menu", 1),
        ("finance:receivable:confirm-income", "确认应收收入", "BUTTON", None, None, "finance:receivable:menu", 7),
        ("finance:supplier-refund-receivable:confirm", "确认供应商退款", "BUTTON", None, None, "finance:receivable:menu", 8),
        (
            "finance:invoice-application:menu",
            "开票申请",
            "MENU",
            "/finance/invoice-applications",
            "FinanceInvoiceApplications",
            "finance:fund:menu",
            20,
        ),
        ("finance:invoice-application:view", "查看开票申请", "BUTTON", None, None, "finance:invoice-application:menu", 1),
        ("finance:invoice-application:detail", "查看开票申请", "BUTTON", None, None, "finance:invoice-application:menu", 1),
        ("finance:invoice-application:issue", "确认开票", "BUTTON", None, None, "finance:invoice-application:menu", 2),
        ("finance:invoice-application:export", "导出开票台账", "BUTTON", None, None, "finance:invoice-application:menu", 3),
        ("finance:invoice-application:red-flush", "红冲发票", "BUTTON", None, None, "finance:invoice-application:menu", 4),
        ("finance:invoice-application:void", "作废发票", "BUTTON", None, None, "finance:invoice-application:menu", 5),
        ("finance:invoice-application:retry-auto-issue", "重试自动开票", "BUTTON", None, None, "finance:invoice-application:menu", 6),
        ("finance:invoice-application:sync-status", "同步开票状态", "BUTTON", None, None, "finance:invoice-application:menu", 7),
        ("finance:invoice-application:external-record", "查看开票调用记录", "BUTTON", None, None, "finance:invoice-application:menu", 8),
        ("finance:invoice-application:retry-auto-red-flush", "重试自动红冲", "BUTTON", None, None, "finance:invoice-application:menu", 9),
        ("invoice:management:menu", "发票管理", "MENU", None, None, None, 33),
        (
            "invoice:my-invoice:menu",
            "我的发票",
            "MENU",
            "/invoices/my-invoices",
            "FinanceMyInvoices",
            "invoice:management:menu",
            1,
        ),
        ("invoice:my-invoice:view", "查看我的发票", "BUTTON", None, None, "invoice:my-invoice:menu", 1),
        ("invoice:my-invoice:detail", "查看我的发票详情", "BUTTON", None, None, "invoice:my-invoice:menu", 2),
        ("invoice:my-invoice:reissue", "重开发票", "BUTTON", None, None, "invoice:my-invoice:menu", 3),
        ("crm:contract:receive-payment", "合同关联渠道流水", "BUTTON", None, None, "crm:contract", 9),
        ("finance:payable:menu", "应付账款", "MENU", "/finance/payables", None, "finance:menu", 11),
        (
            "finance:refund-application:menu",
            "退费支出",
            "MENU",
            "/finance/payables/refund-applications",
            "FinanceRefundApplications",
            "finance:payable:menu",
            1,
        ),
        ("finance:refund-application:view", "查看退费支出", "BUTTON", None, None, "finance:refund-application:menu", 1),
        ("finance:rebate-application:menu", "返费支出", "MENU", "/finance/payables/rebate-applications", None, "finance:payable:menu", 2),
        ("finance:rebate-application:view", "查看返费支出", "BUTTON", None, None, "finance:rebate-application:menu", 1),
        ("finance:appraisal-fee-application:menu", "鉴定费支出", "MENU", "/finance/payables/appraisal-fee-applications", None, "finance:payable:menu", 3),
        ("finance:appraisal-fee-application:view", "查看鉴定费支出", "BUTTON", None, None, "finance:appraisal-fee-application:menu", 1),
        ("finance:supplier-expense-application:menu", "供应商支出申请", "MENU", "/finance/payables/supplier-expense-applications", "FinanceSupplierExpenseApplications", "finance:payable:menu", 4),
        ("finance:supplier-expense-application:view", "查看供应商支出申请", "BUTTON", None, None, "finance:supplier-expense-application:menu", 1),
        ("finance:supplier-expense-application:detail", "查看供应商支出申请详情", "BUTTON", None, None, "finance:supplier-expense-application:menu", 1),
        ("finance:supplier-expense-application:submit", "提交供应商支出审批", "BUTTON", None, None, "finance:supplier-expense-application:menu", 2),
        ("finance:supplier-expense:menu", "供应商支出", "MENU", "/finance/payables/supplier-expenses", "FinanceSupplierExpenses", "finance:payable:menu", 5),
        ("finance:supplier-expense:view", "查看供应商支出", "BUTTON", None, None, "finance:supplier-expense:menu", 1),
        ("finance:supplier-expense:detail", "查看供应商支出详情", "BUTTON", None, None, "finance:supplier-expense:menu", 1),
        ("finance:supplier-expense:pay", "确认供应商付款", "BUTTON", None, None, "finance:supplier-expense:menu", 2),
        ("finance:supplier-expense:export", "导出供应商支出", "BUTTON", None, None, "finance:supplier-expense:menu", 3),
        ("system:menu", "系统管理", "MENU", None, None, None, 90),
        ("system:order-channel:menu", "渠道管理", "MENU", "/system/order-channels", "SystemOrderChannels", "system:menu", 6),
        ("system:order-channel:create", "新增渠道", "BUTTON", None, None, "system:order-channel:menu", 1),
        ("system:order-channel:update", "编辑渠道", "BUTTON", None, None, "system:order-channel:menu", 2),
        ("system:order-channel:price", "配置渠道底价", "BUTTON", None, None, "system:order-channel:menu", 3),
        ("system:order-channel:disable", "删除渠道", "BUTTON", None, None, "system:order-channel:menu", 4),
        ("system:order-channel:submit-approval", "提交渠道审核", "BUTTON", None, None, "system:order-channel:menu", 5),
        ("system:order-channel:price-approval", "提交底价审核", "BUTTON", None, None, "system:order-channel:menu", 6),
        ("system:order-channel:request-history", "查看渠道审核记录", "BUTTON", None, None, "system:order-channel:menu", 7),
        ("system:order-channel:orders", "查看渠道订单", "BUTTON", None, None, "system:order-channel:menu", 8),
        ("system:order-channel:invoice-apply", "渠道统一开票", "BUTTON", None, None, "system:order-channel:menu", 9),
        ("system:supplier:menu", "供应商管理", "MENU", "/system/suppliers", "SystemSuppliers", "system:menu", 7),
        ("system:supplier:detail", "查看供应商详情", "BUTTON", None, None, "system:supplier:menu", 1),
        ("system:supplier:create", "新增供应商", "BUTTON", None, None, "system:supplier:menu", 2),
        ("system:supplier:update", "编辑供应商", "BUTTON", None, None, "system:supplier:menu", 3),
        ("system:supplier:enable", "启用供应商", "BUTTON", None, None, "system:supplier:menu", 4),
        ("system:supplier:disable", "停用供应商", "BUTTON", None, None, "system:supplier:menu", 5),
        ("system:supplier-product:manage", "管理供应产品价格", "BUTTON", None, None, "system:supplier:menu", 6),
        ("system:supplier:payment-account:manage", "管理供应商收款账户", "BUTTON", None, None, "system:supplier:menu", 7),
        ("system:supplier:orders", "查看供应商关联订单", "BUTTON", None, None, "system:supplier:menu", 8),
        ("finance:rebate-application:detail", "查看返费支出详情", "BUTTON", None, None, "finance:rebate-application:menu", 1),
        ("finance:appraisal-fee-application:detail", "查看鉴定费支出详情", "BUTTON", None, None, "finance:appraisal-fee-application:menu", 1),
        ("finance:appraisal-fee-application:pay", "确认鉴定费付款", "BUTTON", None, None, "finance:appraisal-fee-application:menu", 2),
        ("finance:appraisal-fee-application:export", "导出鉴定费支出", "BUTTON", None, None, "finance:appraisal-fee-application:menu", 3),
        ("approval:center",     "审批中心",   "MENU",   None,                  None,          None,              35),
        (
            "approval:definition",
            "审批定义",
            "MENU",
            "/approval/definitions",
            "ApprovalDefinitions",
            "approval:center",
            36,
        ),
        (
            "approval:instance",
            "我的审批",
            "MENU",
            "/approval/instances",
            "ApprovalInstances",
            "approval:center",
            37,
        ),
        ("approval:instance:view", "查看我的审批", "BUTTON", None, None, "approval:instance", 1),
        (
            "approval:todo",
            "我的待办",
            "MENU",
            "/approval/todo",
            "ApprovalTodo",
            "approval:center",
            38,
        ),
        (
            "approval:done",
            "我的已办",
            "MENU",
            "/approval/done",
            "ApprovalDone",
            "approval:center",
            39,
        ),
        (
            "approval:cc",
            "抄送我的",
            "MENU",
            "/approval/cc",
            "ApprovalCc",
            "approval:center",
            40,
        ),
        ("approval:cc:read", "标记抄送已读", "BUTTON", None, None, "approval:cc", 1),
        ("auth:department",    "组织管理",   "MENU",   "/auth/departments",   "Departments", "system:menu",     1),
        ("auth:post",          "岗位管理",   "MENU",   "/auth/posts",         "Posts",       "system:menu",     2),
        ("auth:user",          "用户管理",   "MENU",   "/auth/users",         "Users",       "system:menu",     3),
        ("auth:permission",    "权限管理",   "MENU",   "/auth/permissions",   "Permissions", "system:menu",     4),
        (
            "system:operation-log",
            "操作日志",
            "MENU",
            "/system/operation-logs",
            "OperationLogs",
            "system:menu",
            9,
        ),
        (
            "settings:crm-lead-rule",
            "系统设置",
            "MENU",
            "/settings",
            "SystemSettings",
            "system:menu",
            8,
        ),
        (
            "settings:field",
            "数据字典",
            "MENU",
            "/settings?tab=dictionary",
            "SystemDictionary",
            "settings:crm-lead-rule",
            53,
        ),
        (
            "settings:site:menu",
            "站点管理",
            "MENU",
            "/settings?tab=site",
            "EducationSiteManagement",
            "settings:crm-lead-rule",
            54,
        ),
        (
            "settings:receipt-account",
            "收款账户",
            "MENU",
            "/settings?tab=receipt-account",
            "SystemReceiptAccount",
            "settings:crm-lead-rule",
            55,
        ),
        (
            "settings:business-subject",
            "主体管理",
            "MENU",
            "/settings?tab=business-subject",
            "SystemBusinessSubject",
            "settings:crm-lead-rule",
            56,
        ),
        (
            "settings:payment-channel-config",
            "在线支付配置",
            "MENU",
            "/settings?tab=payment-channel-config",
            "SystemPaymentChannelConfig",
            "settings:crm-lead-rule",
            57,
        ),
        (
            "settings:tag",
            "标签管理",
            "MENU",
            "/settings?tab=tag",
            "SystemTagManagement",
            "settings:crm-lead-rule",
            57,
        ),
        (
            "settings:course-name",
            "课程名称管理",
            "MENU",
            "/settings?tab=course-name",
            "SystemCourseNameManagement",
            "settings:crm-lead-rule",
            58,
        ),
        ("ai:assistant:menu", "AI助理", "MENU", None, "AiAssistant", None, 31),
        (
            "ai:action-pending:menu",
            "待确认动作",
            "MENU",
            "/ai/action-pending",
            "AiActionPending",
            "ai:assistant:menu",
            1,
        ),
        ("ai:action-pending:view", "查看待确认动作", "VIEW", None, None, "ai:action-pending:menu", 1),
        ("ai:action-pending:confirm", "确认执行待确认动作", "BUTTON", None, None, "ai:action-pending:menu", 2),
        ("ai:action-pending:reject", "驳回待确认动作", "BUTTON", None, None, "ai:action-pending:menu", 3),
        ("ai:action-pending:transfer", "转人工处理待确认动作", "BUTTON", None, None, "ai:action-pending:menu", 4),
        ("ai:action-pending:approve", "发起待确认动作审批", "BUTTON", None, None, "ai:action-pending:menu", 5),
        ("ai-phone:menu", "AI手机管理", "MENU", None, "AiPhone", None, 32),
        (
            "ai-phone:employee:list",
            "AI手机员工",
            "MENU",
            "/ai-phone/employees",
            "AiPhoneEmployees",
            "ai-phone:menu",
            1,
        ),
        (
            "ai-phone:device:list",
            "手机管控",
            "MENU",
            "/ai-phone/devices",
            "AiPhoneDevices",
            "ai-phone:menu",
            2,
        ),
        (
            "ai-phone:device:control",
            "手机管控操作",
            "BUTTON",
            None,
            None,
            "ai-phone:device:list",
            1,
        ),
        (
            "ai-phone:customer-field:menu",
            "AI客户参数配置",
            "MENU",
            "/ai-phone/customer-fields",
            "AiPhoneCustomerFields",
            "ai-phone:menu",
            4,
        ),
        (
            "ai-phone:customer-field:sync",
            "同步AI客户参数配置",
            "BUTTON",
            None,
            None,
            "ai-phone:customer-field:menu",
            1,
        ),
        (
            "ai-phone:customer-field:update",
            "编辑AI客户参数字段",
            "BUTTON",
            None,
            None,
            "ai-phone:customer-field:menu",
            2,
        ),
        (
            "ai-phone:customer-field:delete",
            "删除AI客户参数字段",
            "BUTTON",
            None,
            None,
            "ai-phone:customer-field:menu",
            3,
        ),
        (
            "ai-phone:customer-lifecycle:menu",
            "客户生命周期管理",
            "MENU",
            "/ai-phone/customer-lifecycle",
            "AiPhoneCustomerLifecycle",
            "ai-phone:menu",
            5,
        ),
        (
            "ai-phone:customer-lifecycle:sync",
            "同步客户生命周期",
            "BUTTON",
            None,
            None,
            "ai-phone:customer-lifecycle:menu",
            1,
        ),
        (
            "ai-phone:customer-group:menu",
            "客户分组管理",
            "MENU",
            "/ai-phone/customer-groups",
            "AiPhoneCustomerGroups",
            "ai-phone:menu",
            6,
        ),
        (
            "ai-phone:customer-group:sync",
            "同步客户分组",
            "BUTTON",
            None,
            None,
            "ai-phone:customer-group:menu",
            1,
        ),
        (
            "ai-phone:customer-channel:menu",
            "渠道管理",
            "MENU",
            "/ai-phone/customer-channels",
            "AiPhoneCustomerChannels",
            "ai-phone:menu",
            7,
        ),
        (
            "ai-phone:customer-channel:sync",
            "同步渠道",
            "BUTTON",
            None,
            None,
            "ai-phone:customer-channel:menu",
            1,
        ),
        (
            "ai-phone:customer-tag:menu",
            "标签管理",
            "MENU",
            "/ai-phone/customer-tags",
            "AiPhoneCustomerTags",
            "ai-phone:menu",
            8,
        ),
        (
            "ai-phone:customer-tag:sync",
            "同步标签",
            "BUTTON",
            None,
            None,
            "ai-phone:customer-tag:menu",
            1,
        ),
        (
            "ai-phone:message:menu",
            "AI消息管理",
            "MENU",
            None,
            "AiPhoneMessages",
            "ai-phone:menu",
            9,
        ),
        (
            "ai-phone:message:call:list",
            "手机通话记录",
            "MENU",
            "/ai-phone/messages/calls",
            "AiPhoneCallRecords",
            "ai-phone:message:menu",
            1,
        ),
        (
            "ai-phone:message:sms:list",
            "手机短信记录",
            "MENU",
            "/ai-phone/messages/sms",
            "AiPhoneSmsRecords",
            "ai-phone:message:menu",
            2,
        ),
        (
            "ai-phone:message:wechat-call:list",
            "微信语音记录",
            "MENU",
            "/ai-phone/messages/wechat-calls",
            "AiPhoneWechatCalls",
            "ai-phone:message:menu",
            3,
        ),
        (
            "ai-phone:message:visit:list",
            "面谈拜访记录",
            "MENU",
            "/ai-phone/messages/visits",
            "AiPhoneVisitRecords",
            "ai-phone:message:menu",
            4,
        ),
        (
            "ai-phone:message:sync-job:list",
            "定时任务管理",
            "MENU",
            "/ai-phone/messages/sync-jobs",
            "AiPhoneSyncJobs",
            "ai-phone:message:menu",
            5,
        ),
        (
            "ai-phone:message:call:detail",
            "查看通话详情",
            "BUTTON",
            None,
            None,
            "ai-phone:message:call:list",
            1,
        ),
        (
            "ai-phone:message:visit:detail",
            "查看拜访详情",
            "BUTTON",
            None,
            None,
            "ai-phone:message:visit:list",
            1,
        ),
        (
            "ai-phone:message:export",
            "导出AI消息",
            "BUTTON",
            None,
            None,
            "ai-phone:message:menu",
            6,
        ),
        (
            "ai-phone:message:sync-job:create",
            "新增同步任务",
            "BUTTON",
            None,
            None,
            "ai-phone:message:sync-job:list",
            1,
        ),
        (
            "ai-phone:message:sync-job:update",
            "修改同步任务",
            "BUTTON",
            None,
            None,
            "ai-phone:message:sync-job:list",
            2,
        ),
        (
            "ai-phone:message:sync-job:run",
            "执行同步任务",
            "BUTTON",
            None,
            None,
            "ai-phone:message:sync-job:list",
            3,
        ),
        (
            "ai-phone:message:sync-job:detail",
            "查看任务详情",
            "BUTTON",
            None,
            None,
            "ai-phone:message:sync-job:list",
            4,
        ),
        (
            "ai-phone:message:sync-job:run-log:list",
            "查看执行日志",
            "BUTTON",
            None,
            None,
            "ai-phone:message:sync-job:list",
            5,
        ),
        (
            "ai-assistant:management:menu",
            "AI助理",
            "MENU",
            None,
            None,
            None,
            82,
        ),
        (
            "ai-assistant:request-queue:menu",
            "AI请求队列",
            "MENU",
            "/ai-assistant/request-queue",
            "AiAssistantRequestQueue",
            "ai-assistant:management:menu",
            10,
        ),
        (
            "ai-assistant:request-queue:view",
            "查看AI请求队列",
            "VIEW",
            "/ai-assistant/request-queue",
            None,
            "ai-assistant:request-queue:menu",
            10,
        ),
        (
            "ai-assistant:request-queue:process",
            "处理AI请求",
            "BUTTON",
            None,
            None,
            "ai-assistant:request-queue:menu",
            20,
        ),
        (
            "ai-assistant:request-queue:export",
            "导出AI请求队列",
            "BUTTON",
            None,
            None,
            "ai-assistant:request-queue:menu",
            30,
        ),
        (
            "ai-assistant:request-queue:knowledge-config",
            "配置AI知识源",
            "BUTTON",
            None,
            None,
            "ai-assistant:request-queue:menu",
            40,
        ),
        (
            "system:scheduled-job",
            "定时任务管理",
            "MENU",
            "/system/scheduled-jobs",
            "SystemScheduledJobs",
            "system:menu",
            5,
        ),
        ("system:scheduled-job:detail", "查看任务详情", "BUTTON", None, None, "system:scheduled-job", 1),
        ("system:scheduled-job:create", "新增定时任务", "BUTTON", None, None, "system:scheduled-job", 2),
        ("system:scheduled-job:update", "编辑定时任务", "BUTTON", None, None, "system:scheduled-job", 3),
        ("system:scheduled-job:run", "执行定时任务", "BUTTON", None, None, "system:scheduled-job", 4),
        ("system:scheduled-job:log", "查看执行日志", "BUTTON", None, None, "system:scheduled-job", 5),
        ("product:menu",       "课程与练考",   "MENU",   None,                  None,          None,              40),
        ("education:course-center:group", "课程中心", "MENU", None, None, "product:menu", 10),
        (
            "education:course-system:menu",
            "课程体系",
            "MENU",
            "/education/course-system",
            "EducationCourseSystem",
            "education:course-center:group",
            1,
        ),
        ("education:course-system:subject:create", "新增科目", "BUTTON", None, None, "education:course-system:menu", 1),
        ("education:course-system:subject:update", "编辑科目", "BUTTON", None, None, "education:course-system:menu", 2),
        ("education:course-system:chapter:create", "新增章节", "BUTTON", None, None, "education:course-system:menu", 3),
        ("education:course-system:chapter:update", "编辑章节", "BUTTON", None, None, "education:course-system:menu", 4),
        ("education:course-system:course-bind", "关联课程", "BUTTON", None, None, "education:course-system:menu", 5),
        (
            "education:course:menu",
            "课程列表",
            "MENU",
            "/education/courses",
            "EducationCourseList",
            "education:course-center:group",
            2,
        ),
        (
            "education:course-category:menu",
            "课程分类",
            "MENU",
            "/education/course-categories",
            "EducationCourseCategory",
            "education:course-center:group",
            3,
        ),
        ("education:question-bank:group", "练考基础配置", "MENU", None, None, "product:menu", 20),
        ("new-question-bank:center:menu", "题库中心", "MENU", None, None, "product:menu", 25),
        ("new-question-bank:bank:menu", "题库列表", "MENU", "/education/new-question-bank/banks", "NewQuestionBankList", "new-question-bank:center:menu", 1),
        ("new-question-bank:subject:menu", "科目与章节", "MENU", "/education/new-question-bank/subjects", "NewQuestionBankSubjects", "new-question-bank:center:menu", 2),
        ("new-question-bank:question:menu", "题目管理", "MENU", "/education/new-question-bank/questions", "NewQuestionBankQuestions", "new-question-bank:center:menu", 3),
        ("new-question-bank:rule:menu", "题库规则", "MENU", "/education/new-question-bank/rules", "NewQuestionBankRules", "new-question-bank:center:menu", 4),
        ("new-question-bank:bank:view", "查看题库", "BUTTON", None, None, "new-question-bank:bank:menu", 1),
        ("new-question-bank:bank:create", "新增题库", "BUTTON", None, None, "new-question-bank:bank:menu", 2),
        ("new-question-bank:bank:update", "编辑题库", "BUTTON", None, None, "new-question-bank:bank:menu", 3),
        ("new-question-bank:bank:delete", "删除题库", "BUTTON", None, None, "new-question-bank:bank:menu", 4),
        ("new-question-bank:subject:view", "查看科目与章节", "BUTTON", None, None, "new-question-bank:subject:menu", 1),
        ("new-question-bank:subject:create", "新增科目与章节", "BUTTON", None, None, "new-question-bank:subject:menu", 2),
        ("new-question-bank:subject:update", "编辑科目与章节", "BUTTON", None, None, "new-question-bank:subject:menu", 3),
        ("new-question-bank:subject:delete", "删除科目与章节", "BUTTON", None, None, "new-question-bank:subject:menu", 4),
        ("new-question-bank:question:view", "查看题目", "BUTTON", None, None, "new-question-bank:question:menu", 1),
        ("new-question-bank:question:create", "新增题目", "BUTTON", None, None, "new-question-bank:question:menu", 2),
        ("new-question-bank:question:update", "编辑题目", "BUTTON", None, None, "new-question-bank:question:menu", 3),
        ("new-question-bank:question:delete", "删除题目", "BUTTON", None, None, "new-question-bank:question:menu", 4),
        ("new-question-bank:rule:view", "查看题库规则", "BUTTON", None, None, "new-question-bank:rule:menu", 1),
        ("new-question-bank:rule:create", "新增题库规则", "BUTTON", None, None, "new-question-bank:rule:menu", 2),
        ("new-question-bank:rule:update", "编辑题库规则", "BUTTON", None, None, "new-question-bank:rule:menu", 3),
        ("new-question-bank:rule:delete", "删除题库规则", "BUTTON", None, None, "new-question-bank:rule:menu", 4),
        ("education:true-exam:group", "真题库与考试", "MENU", None, None, "product:menu", 30),
        ("education:mock-exam:group", "模拟考试", "MENU", None, None, "product:menu", 35),
        ("education:menu", "教务管理", "MENU", None, None, None, 46),
        ("education:product:group", "产品管理", "MENU", None, None, "education:menu", 40),
        (
            "certificate:menu",
            "证书管理",
            "MENU",
            "/education/certificates",
            "Certificates",
            "education:product:group",
            1,
        ),
        (
            "certificate-basic-config:menu",
            "证书基础配置",
            "MENU",
            "/education/certificate-basic-config",
            "CertificateBasicConfig",
            "education:product:group",
            2,
        ),
        (
            "product:sku:menu",
            "SKU服务项",
            "MENU",
            "/education/product-skus",
            "ProductSku",
            "education:product:group",
            3,
        ),
        (
            "product:package:menu",
            "产品套餐",
            "MENU",
            "/education/course-products",
            "CourseProduct",
            "education:product:group",
            4,
        ),
        ("education:teaching:group", "教学管理", "MENU", None, None, "product:menu", 40),
        (
            "education:teacher:menu",
            "讲师列表",
            "MENU",
            "/education/teachers",
            "EducationTeacherList",
            "education:teaching:group",
            5,
        ),
        ("education:teacher:create", "新增讲师", "BUTTON", None, None, "education:teacher:menu", 1),
        ("education:teacher:update", "编辑讲师", "BUTTON", None, None, "education:teacher:menu", 2),
        ("education:teacher:delete", "删除讲师", "BUTTON", None, None, "education:teacher:menu", 3),
        ("notification:view", "通知中心", "MENU", "/notifications", "Notifications", None, 1),
        ("edu:chrome_plugin", "Chrome插件", "BUTTON", None, None, "education:menu", 1),
        ("education:student:group", "学员管理", "MENU", None, None, "education:menu", 10),
        (
            "education:student:menu",
            "学员列表",
            "MENU",
            "/education/students",
            "StudentList",
            "education:student:group",
            1,
        ),
        (
            "education:student-order:menu",
            "学员订单",
            "MENU",
            "/education/student-orders",
            "StudentOrderList",
            "education:student:group",
            2,
        ),
        (
            "education:student-learning-record:menu",
            "学习记录",
            "MENU",
            "/education/student-learning-records",
            "StudentLearningRecord",
            "education:student:group",
            3,
        ),
        (
            "education:student-material-review:menu",
            "资料审核",
            "MENU",
            "/education/student-material-reviews",
            "StudentMaterialReview",
            "education:student:group",
            4,
        ),
        (
            "education:student-todo:menu",
            "学员待办",
            "MENU",
            "/education/student-todos",
            "StudentTodoTask",
            "education:student:group",
            5,
        ),
        (
            "education:schedule:menu",
            "排课管理",
            "MENU",
            "/education/schedules",
            "EducationScheduleList",
            "education:teaching:group",
            1,
        ),
        (
            "education:auto-schedule:menu",
            "自动排课管理",
            "MENU",
            "/education/auto-schedules",
            "EducationAutoScheduleList",
            "education:teaching:group",
            2,
        ),
        (
            "education:teaching-plan:menu",
            "教学计划",
            "MENU",
            "/education/teaching-plans",
            "EducationTeachingPlanList",
            "education:teaching:group",
            3,
        ),
        (
            "education:booking-record:menu",
            "预约记录",
            "MENU",
            "/education/bookings",
            "EducationBookingRecordList",
            "education:teaching:group",
            5,
        ),
        (
            "education:checkin:menu",
            "签到记录",
            "MENU",
            "/education/checkins",
            "EducationCheckinList",
            "education:teaching:group",
            4,
        ),
        ("education:teaching-service:group", "教学服务", "MENU", None, None, "education:menu", 16),
        (
            "education:teaching-service-plan:menu",
            "教学计划",
            "MENU",
            "/education/teaching-service/teaching-plans",
            "EducationTeachingPlanList",
            "education:teaching-service:group",
            1,
        ),
        (
            "education:teaching-service-checkin:menu",
            "签到记录",
            "MENU",
            "/education/teaching-service/checkins",
            "EducationCheckinList",
            "education:teaching-service:group",
            2,
        ),
        ("education:class:group", "班级管理", "MENU", None, None, "education:menu", 17),
        (
            "education:class:menu",
            "班级列表",
            "MENU",
            "/education/classes",
            "EducationClassList",
            "education:class:group",
            1,
        ),
        (
            "education:class-rule:menu",
            "分班规则",
            "MENU",
            "/education/class-rules",
            "EducationClassRuleList",
            "education:class:group",
            2,
        ),
        (
            "education:class-assignment:menu",
            "分班管理",
            "MENU",
            "/education/class-assignments",
            "EducationClassAssignmentList",
            "education:class:group",
            3,
        ),
        ("education:lifecycle:menu", "工种生命周期", "MENU", "/education/lifecycle", "WorkLifecycle", "education:menu", 20),
        (
            "education:lifecycle:fire-operator:menu",
            "消防设施操作员",
            "MENU",
            "/education/lifecycle/fire-operator",
            "FireOperatorLifecycle",
            "education:lifecycle:menu",
            1,
        ),
        ("education:exam:menu", "考试管理", "MENU", None, None, "education:menu", 30),
        (
            "education:mock-exam-pad:menu",
            "老师PAD模考",
            "MENU",
            "/education/mock-exams/teacher-pad",
            "MockExamTeacherPad",
            "education:mock-exam:group",
            5,
        ),
        ("education:mock-exam-pad:view", "查看老师PAD模考", "BUTTON", None, None, "education:mock-exam-pad:menu", 1),
        ("education:mock-exam-pad:score", "保存模考评分", "BUTTON", None, None, "education:mock-exam-pad:menu", 2),
        ("education:mock-exam-pad:student-view", "查看学员PAD模考", "BUTTON", None, None, "education:mock-exam-pad:menu", 3),
        (
            "education:mock-exam:ai-grading-rule:menu",
            "AI评分规则",
            "MENU",
            "/education/mock-exams/ai-grading-rules",
            "MockExamAiGradingRule",
            "education:mock-exam:group",
            6,
        ),
        (
            "education:mock-exam:ai-grading-rule:update",
            "修改AI评分规则",
            "BUTTON",
            None,
            None,
            "education:mock-exam:ai-grading-rule:menu",
            2,
        ),
        (
            "education:mock-exam:ai-grading-rule:view",
            "查看AI评分规则",
            "BUTTON",
            None,
            None,
            "education:mock-exam:ai-grading-rule:menu",
            1,
        ),
        (
            "education:question-bank:menu",
            "题目列表",
            "MENU",
            "/education/question-banks",
            "QuestionBankList",
            "education:question-bank:group",
            1,
        ),
        ("education:question-bank:create", "新增题库", "BUTTON", None, None, "education:question-bank:menu", 1),
        ("education:question-bank:update", "编辑题库", "BUTTON", None, None, "education:question-bank:menu", 2),
        ("education:question-bank:delete", "删除题库", "BUTTON", None, None, "education:question-bank:menu", 3),
        (
            "education:question-bank-subject:menu",
            "科目管理",
            "MENU",
            "/education/question-bank-subjects",
            "QuestionBankSubjectList",
            "education:question-bank:group",
            2,
        ),
        ("education:question-bank:subject:create", "新增科目", "BUTTON", None, None, "education:question-bank-subject:menu", 1),
        ("education:question-bank:subject:update", "编辑科目", "BUTTON", None, None, "education:question-bank-subject:menu", 2),
        ("education:question-bank:subject:delete", "删除科目", "BUTTON", None, None, "education:question-bank-subject:menu", 3),
        (
            "education:question-bank-chapter:menu",
            "章节管理",
            "MENU",
            "/education/question-bank-chapters",
            "QuestionBankChapterList",
            "education:question-bank:group",
            3,
        ),
        ("education:question-bank:chapter:create", "新增章节", "BUTTON", None, None, "education:question-bank-chapter:menu", 1),
        ("education:question-bank:chapter:update", "编辑章节", "BUTTON", None, None, "education:question-bank-chapter:menu", 2),
        ("education:question-bank:chapter:delete", "删除章节", "BUTTON", None, None, "education:question-bank-chapter:menu", 3),
        (
            "education:exam-paper:menu",
            "真题库",
            "MENU",
            "/education/exam-papers",
            "ExamPaperList",
            "education:true-exam:group",
            1,
        ),
        ("education:exam-paper:create", "新增试卷", "BUTTON", None, None, "education:exam-paper:menu", 1),
        ("education:exam-paper:update", "编辑试卷", "BUTTON", None, None, "education:exam-paper:menu", 2),
        ("education:exam-paper:delete", "删除试卷", "BUTTON", None, None, "education:exam-paper:menu", 3),
        ("education:exam-paper:export", "导出真题清单", "BUTTON", None, None, "education:exam-paper:menu", 4),
        ("education:exam-paper:import", "导入真题", "BUTTON", None, None, "education:exam-paper:menu", 5),
        ("education:exam-paper:validate", "校验真题", "BUTTON", None, None, "education:exam-paper:menu", 6),
        ("education:exam-paper:version:create", "创建真题新版本", "BUTTON", None, None, "education:exam-paper:menu", 7),
        ("education:exam-paper:rule:create", "新增组卷规则", "BUTTON", None, None, "education:exam-paper:menu", 8),
        ("education:exam-paper:rule:update", "管理组卷规则", "BUTTON", None, None, "education:exam-paper:menu", 9),
        ("education:exam-paper:rule:delete", "删除组卷规则", "BUTTON", None, None, "education:exam-paper:menu", 10),
        (
            "education:exam-score:menu",
            "成绩管理",
            "MENU",
            "/education/exam-scores",
            "EducationExamScore",
            "education:exam:menu",
            1,
        ),
        (
            "education:mock-exam-task:menu",
            "模考任务",
            "MENU",
            "/education/mock-exams/tasks",
            "MockExamTaskList",
            "education:mock-exam:group",
            1,
        ),
        (
            "education:true-exam-task:menu",
            "真题考试",
            "MENU",
            "/education/true-exams",
            "TrueExamTaskList",
            "education:true-exam:group",
            2,
        ),
        ("education:true-exam-task:view", "查看真题考试", "VIEW", None, None, "education:true-exam-task:menu", 1),
        ("education:true-exam-task:create", "新建真题考试", "BUTTON", None, None, "education:true-exam-task:menu", 2),
        ("education:true-exam-task:update", "编辑真题考试", "BUTTON", None, None, "education:true-exam-task:menu", 3),
        ("education:true-exam-task:delete", "删除真题考试", "BUTTON", None, None, "education:true-exam-task:menu", 4),
        ("education:true-exam-task:export", "导出真题考试", "BUTTON", None, None, "education:true-exam-task:menu", 5),
        ("education:true-exam-task:detail", "查看作答详情", "BUTTON", None, None, "education:true-exam-task:menu", 6),
        (
            "education:mock-exam-scene:menu",
            "场景管理",
            "MENU",
            "/education/mock-exams/scenes",
            "MockExamSceneList",
            "education:mock-exam:group",
            2,
        ),
        (
            "education:mock-exam-score:menu",
            "成绩管理",
            "MENU",
            "/education/mock-exams/scores",
            "MockExamScore",
            "education:mock-exam:group",
            3,
        ),
        (
            "education:mock-exam-review:menu",
            "AI评分复核",
            "MENU",
            "/education/mock-exams/review",
            "MockExamReview",
            "education:mock-exam:group",
            4,
        ),
        (
            "education:mock-exam-wrong-question:menu",
            "全体学生错题汇总",
            "MENU",
            "/education/mock-exams/wrong-questions",
            "WrongQuestionSummary",
            "product:menu",
            36,
        ),
        # ── auth:user button children ─────────────────────────────────
        ("auth:user:create",          "新增用户", "BUTTON", None, None, "auth:user", 1),
        ("auth:user:update",          "编辑用户", "BUTTON", None, None, "auth:user", 2),
        ("auth:user:delete",          "删除用户", "BUTTON", None, None, "auth:user", 3),
        ("auth:user:export",          "导出用户", "BUTTON", None, None, "auth:user", 4),
        ("auth:user:reset-password",  "重置密码", "BUTTON", None, None, "auth:user", 5),
        ("auth:user:sync-feishu",     "同步飞书用户", "BUTTON", None, None, "auth:user", 6),
        ("auth:user:ai-phone",        "AI手机系统管理", "BUTTON", None, None, "auth:user", 7),
        # ── auth:department button children ───────────────────────────
        ("auth:department:create", "新增部门", "BUTTON", None, None, "auth:department", 1),
        ("auth:department:update", "编辑部门", "BUTTON", None, None, "auth:department", 2),
        ("auth:department:delete", "删除部门", "BUTTON", None, None, "auth:department", 3),
        # ── auth:post button children ─────────────────────────────────
        ("auth:post:create", "新增岗位", "BUTTON", None, None, "auth:post", 1),
        ("auth:post:update", "编辑岗位", "BUTTON", None, None, "auth:post", 2),
        ("auth:post:delete", "删除岗位", "BUTTON", None, None, "auth:post", 3),
        # ── auth:permission button children ───────────────────────────
        ("auth:role:create",              "新增角色", "BUTTON", None, None, "auth:permission", 1),
        ("auth:role:update",              "编辑角色", "BUTTON", None, None, "auth:permission", 2),
        ("auth:role:delete",              "删除角色", "BUTTON", None, None, "auth:permission", 3),
        ("auth:role:assign-permissions",  "分配权限", "BUTTON", None, None, "auth:permission", 4),
        ("auth:role:set-data-permission", "配置数据权限", "BUTTON", None, None, "auth:permission", 5),
        ("auth:role:view-users",          "查看角色用户", "BUTTON", None, None, "auth:permission", 6),
        ("auth:role:pull-users",          "拉取用户", "BUTTON", None, None, "auth:permission", 7),
        ("auth:permission:create",        "新增权限",   "BUTTON", None, None, "auth:permission", 8),
        ("auth:permission:update",        "编辑权限",   "BUTTON", None, None, "auth:permission", 9),
        ("auth:permission:delete",        "删除权限",   "BUTTON", None, None, "auth:permission", 10),
        ("system:operation-log:detail", "日志详情", "BUTTON", None, None, "system:operation-log", 1),
        ("system:operation-log:export", "导出日志", "BUTTON", None, None, "system:operation-log", 2),
        ("system:operation-log:sensitive", "敏感详情", "BUTTON", None, None, "system:operation-log", 3),
        ("education:exam-score:detail", "查看成绩详情", "BUTTON", None, None, "education:exam-score:menu", 1),
        ("education:exam-score:update", "编辑考试信息", "BUTTON", None, None, "education:exam-score:menu", 2),
        ("education:exam-score:sync", "同步老系统成绩", "BUTTON", None, None, "education:exam-score:menu", 3),
        ("education:mock-exam-task:detail", "查看模考任务详情", "BUTTON", None, None, "education:mock-exam-task:menu", 1),
        ("education:mock-exam-task:score", "查看模考成绩", "BUTTON", None, None, "education:mock-exam-task:menu", 2),
        ("education:mock-exam-task:review", "复核模考评分", "BUTTON", None, None, "education:mock-exam-task:menu", 3),
        ("education:mock-exam-task:open-pad", "打开PAD模考", "BUTTON", None, None, "education:mock-exam-task:menu", 4),
        ("education:mock-exam-task:create", "新建模考", "BUTTON", None, None, "education:mock-exam-task:menu", 5),
        ("education:mock-exam-scene:detail", "查看场景详情", "BUTTON", None, None, "education:mock-exam-scene:menu", 1),
        ("education:mock-exam-scene:create", "新建场景", "BUTTON", None, None, "education:mock-exam-scene:menu", 2),
        ("education:mock-exam-scene:update", "编辑场景", "BUTTON", None, None, "education:mock-exam-scene:menu", 3),
        ("education:mock-exam-scene:import", "导入场景素材", "BUTTON", None, None, "education:mock-exam-scene:menu", 4),
        ("education:mock-exam-scene:pad-preview", "PAD预览场景", "BUTTON", None, None, "education:mock-exam-scene:menu", 5),
        ("education:mock-exam-score:view", "查看模拟考试成绩", "VIEW", None, None, "education:mock-exam-score:menu", 1),
        ("education:mock-exam-score:export", "导出模拟考试成绩", "BUTTON", None, None, "education:mock-exam-score:menu", 2),
        ("education:mock-exam-review:view", "查看AI评分复核", "VIEW", None, None, "education:mock-exam-review:menu", 1),
        ("education:mock-exam-review:review", "保存AI评分复核", "BUTTON", None, None, "education:mock-exam-review:menu", 2),
        ("education:mock-exam-wrong-question:view", "查看全体学生错题汇总", "VIEW", None, None, "education:mock-exam-wrong-question:menu", 1),
        ("education:question-bank:question:create", "新增题目", "BUTTON", None, None, "education:question-bank:menu", 10),
        ("education:question-bank:question:update", "编辑题目", "BUTTON", None, None, "education:question-bank:menu", 11),
        ("education:question-bank:question:delete", "删除题目", "BUTTON", None, None, "education:question-bank:menu", 12),
        ("education:question-bank:question:import", "批量导入题目", "BUTTON", None, None, "education:question-bank:menu", 13),
        ("education:question-bank:question:export", "导出题目", "BUTTON", None, None, "education:question-bank:menu", 14),
        (
            "education:question-bank:exam-rule:menu",
            "随机组卷规则",
            "MENU",
            "/education/exam-paper-rules",
            "ExamPaperRuleList",
            "education:question-bank:group",
            6,
        ),
        ("education:question-bank:exam-rule:create", "新增随机组卷规则", "BUTTON", None, None, "education:question-bank:exam-rule:menu", 1),
        ("education:question-bank:exam-rule:update", "编辑随机组卷规则", "BUTTON", None, None, "education:question-bank:exam-rule:menu", 2),
        ("education:question-bank:exam-rule:delete", "删除随机组卷规则", "BUTTON", None, None, "education:question-bank:exam-rule:menu", 3),
        ("education:exam-paper:publish", "发布试卷", "BUTTON", None, None, "education:exam-paper:menu", 4),
        # ── C-end CRM button children ────────────────────────────────
        ("crm:c-lead:create", "新建线索", "BUTTON", None, None, "crm:c-lead:list", 1),
        ("crm:c-lead:update", "编辑线索", "BUTTON", None, None, "crm:c-lead:list", 2),
        ("crm:c-lead:import", "导入线索", "BUTTON", None, None, "crm:c-lead:list", 3),
        ("crm:c-lead:export", "导出线索", "BUTTON", None, None, "crm:c-lead:list", 4),
        ("crm:c-lead:sync-ai-phone", "同步AI手机", "BUTTON", None, None, "crm:c-lead:list", 8),
        ("crm:c-lead:assign", "分配线索", "BUTTON", None, None, "crm:c-lead:assign-manage", 1),
        ("crm:c-lead:claim", "领取线索", "BUTTON", None, None, "crm:c-lead:pool", 1),
        ("crm:c-lead:release", "退回公海", "BUTTON", None, None, "crm:c-lead:list", 5),
        ("crm:c-lead:follow", "新增跟进", "BUTTON", None, None, "crm:c-lead:list", 6),
        ("crm:c-lead:reminder", "设置提醒", "BUTTON", None, None, "crm:c-lead:list", 7),
        ("crm:ai-customer-lead:list", "查看客户线索", "BUTTON", None, None, "crm:ai-customer-lead:menu", 1),
        ("crm:ai-customer-lead:detail", "查看客户线索详情", "BUTTON", None, None, "crm:ai-customer-lead:menu", 2),
        ("crm:ai-customer-lead:assign", "分配AI手机客户线索", "BUTTON", None, None, "crm:ai-customer-lead:menu", 3),
        ("crm:ai-customer-lead:recycle", "回收AI手机客户线索", "BUTTON", None, None, "crm:ai-customer-lead:menu", 4),
        ("crm:ai-customer-lead:claim", "领取AI手机客户线索", "BUTTON", None, None, "crm:ai-customer-lead:menu", 5),
        ("crm:ai-customer-lead:sync", "同步AI手机客户", "BUTTON", None, None, "crm:ai-customer-lead:menu", 6),
        ("crm:ai-customer-lead:sync-repair", "历史补齐AI手机客户", "BUTTON", None, None, "crm:ai-customer-lead:menu", 7),
        ("crm:ai-customer-lead:sync-detail", "详情补齐AI手机客户", "BUTTON", None, None, "crm:ai-customer-lead:menu", 8),
        ("crm:ai-customer-lead:sync-log", "查看AI手机客户同步日志", "BUTTON", None, None, "crm:ai-customer-lead:menu", 9),
        ("crm:ai-customer-lead:create", "单个创建AI手机客户", "BUTTON", None, None, "crm:ai-customer-lead:menu", 10),
        ("crm:ai-customer-lead:import", "批量导入AI手机客户", "BUTTON", None, None, "crm:ai-customer-lead:menu", 11),
        ("crm:ai-customer-lead:import-history", "查看AI手机客户导入历史", "BUTTON", None, None, "crm:ai-customer-lead:menu", 12),
        ("crm:ai-customer-lead:update", "编辑AI手机客户", "BUTTON", None, None, "crm:ai-customer-lead:menu", 13),
        ("crm:ai-customer-lead:delete", "删除AI手机客户", "BUTTON", None, None, "crm:ai-customer-lead:menu", 14),
        ("crm:c-customer:create", "新建客户", "BUTTON", None, None, "crm:c-customer:list", 1),
        ("crm:c-customer:update", "编辑客户", "BUTTON", None, None, "crm:c-customer:list", 2),
        ("crm:c-customer:import", "导入客户", "BUTTON", None, None, "crm:c-customer:list", 3),
        ("crm:c-customer:export", "导出客户", "BUTTON", None, None, "crm:c-customer:list", 4),
        ("crm:c-customer:sync-ai-phone", "同步AI手机", "BUTTON", None, None, "crm:c-customer:list", 7),
        ("crm:c-customer:follow", "新增跟进", "BUTTON", None, None, "crm:c-customer:list", 5),
        ("crm:c-customer:reminder", "设置提醒", "BUTTON", None, None, "crm:c-customer:list", 6),
        ("crm:c-deal:create", "确认成交", "BUTTON", None, None, "crm:c-deal:list", 1),
        ("crm:c-deal:import", "导入成交", "BUTTON", None, None, "crm:c-deal:list", 2),
        ("crm:c-deal:export", "导出成交", "BUTTON", None, None, "crm:c-deal:list", 3),
        ("crm:c-deal:pay", "订单支付", "BUTTON", None, None, "crm:c-deal:list", 4),
        ("crm:c-deal:pay-refresh", "刷新支付二维码", "BUTTON", None, None, "crm:c-deal:list", 5),
        ("crm:c-deal:pay-sync", "同步支付状态", "BUTTON", None, None, "crm:c-deal:list", 6),
        ("crm:c-deal:refund-apply", "申请退款", "BUTTON", None, None, "crm:c-deal:list", 7),
        ("crm:c-deal:refund-apply-batch", "批量申请退款", "BUTTON", None, None, "crm:c-deal:list", 8),
        ("crm:c-deal:refund-history", "查看退款记录", "BUTTON", None, None, "crm:c-deal:list", 9),
        ("crm:c-deal:ledger-records", "查看订单流水", "BUTTON", None, None, "crm:c-deal:list", 10),
        ("crm:c-deal:material:update", "填写学员资料", "BUTTON", None, None, "crm:c-deal:list", 11),
        ("crm:c-order:product-change-apply", "申请变更产品", "BUTTON", None, None, "crm:c-deal:list", 11),
        ("crm:c-order:product-change:list", "查看产品变更记录", "BUTTON", None, None, "crm:c-deal:list", 12),
        ("crm:c-order:product-change:detail", "查看产品变更详情", "BUTTON", None, None, "crm:c-deal:list", 13),
        ("crm:c-order:product-change:pay", "产品变更补款", "BUTTON", None, None, "crm:c-deal:list", 14),
        ("crm:c-order:product-change:process", "处理产品变更", "BUTTON", None, None, "crm:c-deal:list", 15),
        ("crm:c-order:student-replacement-apply", "申请订单换人", "BUTTON", None, None, "crm:c-deal:list", 16),
        ("crm:c-order:student-replacement:list", "查看订单换人记录", "BUTTON", None, None, "crm:c-deal:list", 17),
        ("crm:c-deal:hanlian-sync", "推送学员产品信息", "BUTTON", None, None, "crm:c-deal:list", 18),
        ("crm:c-deal:hanlian-sync-log", "查看学苑同步日志", "BUTTON", None, None, "crm:c-deal:list", 19),
        ("crm:c-order:sku-purchase:create", "创建SKU单购订单", "BUTTON", None, None, "crm:c-deal:list", 20),
        ("crm:business-report:sync", "手动统计业务报表", "BUTTON", None, None, "crm:business-report:menu", 1),
        ("crm:business-report:export", "导出招生看板", "BUTTON", None, None, "crm:business-report:menu", 2),
        ("crm:business-report:work-type-setting", "设置统计工种", "BUTTON", None, None, "crm:business-report:menu", 3),
        ("crm:recruitment-target:save", "保存招生指标", "BUTTON", None, None, "crm:recruitment-target:menu", 1),
        ("crm:c-deal:invoice-apply", "成交订单申请开票", "BUTTON", None, None, "crm:c-deal:list", 21),
        ("crm:c-deal:invoice-apply-batch", "成交订单批量开票", "BUTTON", None, None, "crm:c-deal:list", 22),
        ("crm:c-deal:fund-ledger-apply", "关联订单流水", "BUTTON", None, None, "crm:c-deal:list", 23),
        ("crm:c-contract:submit-approval", "提交审批", "BUTTON", None, None, "crm:c-contract:list", 1),
        ("crm:c-contract:sign", "电子签署", "BUTTON", None, None, "crm:c-contract:list", 2),
        ("crm:c-contract:template", "查看合同模板", "BUTTON", None, None, "crm:c-contract:list", 3),
        ("crm:c-contract:template:update", "编辑合同模板", "BUTTON", None, None, "crm:c-contract:list", 4),
        ("crm:c-contract:download", "下载电子合同", "BUTTON", None, None, "crm:c-contract:list", 5),
        ("crm:c-payment:create", "登记收款", "BUTTON", None, None, "crm:c-payment:list", 1),
        ("crm:c-payment:export", "导出收款", "BUTTON", None, None, "crm:c-payment:list", 2),
        ("crm:c-payment:detail", "收款详情", "BUTTON", None, None, "crm:c-payment:list", 3),
        ("crm:c-payment:refund", "退款", "BUTTON", None, None, "crm:c-payment:list", 4),
        ("crm:c-payment:hanlian-sync", "推送学员产品信息", "BUTTON", None, None, "crm:c-payment:list", 5),
        ("crm:c-payment:hanlian-sync-log", "查看学苑同步日志", "BUTTON", None, None, "crm:c-payment:list", 6),
        ("finance:refund-application:detail", "查看退费申请详情", "BUTTON", None, None, "finance:refund-application:menu", 1),
        ("finance:refund-application:process", "处理退费申请", "BUTTON", None, None, "finance:refund-application:menu", 2),
        ("finance:refund-application:export", "导出退费申请", "BUTTON", None, None, "finance:refund-application:menu", 3),
        ("settings:crm-lead-rule:update", "编辑线索规则", "BUTTON", None, None, "settings:crm-lead-rule", 1),
        ("settings:field:create", "新增字段", "BUTTON", None, None, "settings:field", 1),
        ("settings:field:update", "编辑字段", "BUTTON", None, None, "settings:field", 2),
        ("settings:field-option:create", "新增字段选项", "BUTTON", None, None, "settings:field", 3),
        ("settings:field-option:update", "编辑字段选项", "BUTTON", None, None, "settings:field", 4),
        ("settings:field-option:delete", "删除字段选项", "BUTTON", None, None, "settings:field", 5),
        ("settings:field-option:sort", "字段选项排序", "BUTTON", None, None, "settings:field", 6),
        ("settings:site:create", "新增站点", "BUTTON", None, None, "settings:site:menu", 1),
        ("settings:site:update", "编辑站点", "BUTTON", None, None, "settings:site:menu", 2),
        ("settings:site:delete", "删除站点", "BUTTON", None, None, "settings:site:menu", 3),
        ("settings:receipt-account:create", "新增收款账户", "BUTTON", None, None, "settings:receipt-account", 1),
        ("settings:receipt-account:update", "编辑收款账户", "BUTTON", None, None, "settings:receipt-account", 2),
        ("settings:receipt-account:status", "启停收款账户", "BUTTON", None, None, "settings:receipt-account", 3),
        ("settings:business-subject:create", "新增主体", "BUTTON", None, None, "settings:business-subject", 1),
        ("settings:business-subject:update", "编辑主体", "BUTTON", None, None, "settings:business-subject", 2),
        ("settings:business-subject:status", "启停主体", "BUTTON", None, None, "settings:business-subject", 3),
        ("settings:business-subject:default", "设置默认主体", "BUTTON", None, None, "settings:business-subject", 4),
        ("settings:payment-channel-config:create", "新增支付配置", "BUTTON", None, None, "settings:payment-channel-config", 1),
        ("settings:payment-channel-config:update", "编辑支付配置", "BUTTON", None, None, "settings:payment-channel-config", 2),
        ("settings:payment-channel-config:status", "启停支付配置", "BUTTON", None, None, "settings:payment-channel-config", 3),
        ("settings:payment-channel-config:default", "设置默认支付配置", "BUTTON", None, None, "settings:payment-channel-config", 4),
        ("settings:tag-group:create", "新增分组", "BUTTON", None, None, "settings:tag", 1),
        ("settings:tag-group:update", "编辑分组", "BUTTON", None, None, "settings:tag", 2),
        ("settings:tag-group:status", "启停分组", "BUTTON", None, None, "settings:tag", 3),
        ("settings:tag:create", "新增标签", "BUTTON", None, None, "settings:tag", 4),
        ("settings:tag:update", "编辑标签", "BUTTON", None, None, "settings:tag", 5),
        ("settings:course-name:create", "新增课程名称", "BUTTON", None, None, "settings:course-name", 1),
        ("settings:course-name:update", "编辑课程名称", "BUTTON", None, None, "settings:course-name", 2),
        ("settings:course-name:status", "启停课程名称", "BUTTON", None, None, "settings:course-name", 3),
        ("settings:course-name:delete", "删除课程名称", "BUTTON", None, None, "settings:course-name", 4),
        ("reminder:task:list", "查看提醒任务", "BUTTON", None, None, "notification:view", 20),
        ("reminder:task:create", "新建提醒任务", "BUTTON", None, None, "notification:view", 21),
        ("reminder:task:update", "编辑提醒任务", "BUTTON", None, None, "notification:view", 22),
        ("reminder:task:cancel", "取消提醒任务", "BUTTON", None, None, "notification:view", 23),
        ("reminder:task:done", "完成提醒任务", "BUTTON", None, None, "notification:view", 24),
        ("reminder:task:dispatch", "触发提醒扫描", "BUTTON", None, None, "notification:view", 25),
        ("notification:read", "标记消息已读", "BUTTON", None, None, "notification:view", 1),
        ("operation:notification:create", "新建消息通知", "BUTTON", None, None, "operation:notification:menu", 1),
        ("operation:notification:update", "编辑消息通知", "BUTTON", None, None, "operation:notification:menu", 2),
        ("operation:notification:send", "发送消息通知", "BUTTON", None, None, "operation:notification:menu", 3),
        ("operation:notification:delete", "删除消息通知", "BUTTON", None, None, "operation:notification:menu", 4),
        # ── B-end CRM button children ────────────────────────────────
        ("crm:enterprise:create", "新建企业", "BUTTON", None, None, "crm:enterprise", 1),
        ("crm:enterprise:update", "编辑企业", "BUTTON", None, None, "crm:enterprise", 2),
        ("crm:opportunity:create", "新建商机", "BUTTON", None, None, "crm:opportunity", 1),
        ("crm:opportunity:update", "编辑商机", "BUTTON", None, None, "crm:opportunity", 2),
        (
            "crm:opportunity:change-stage",
            "推进商机阶段",
            "BUTTON",
            None,
            None,
            "crm:opportunity",
            3,
        ),
        ("crm:project:create", "新建项目", "BUTTON", None, None, "crm:project", 1),
        ("crm:project:update", "编辑项目", "BUTTON", None, None, "crm:project", 2),
        (
            "crm:project:change-stage",
            "推进项目阶段",
            "BUTTON",
            None,
            None,
            "crm:project",
            3,
        ),
        ("crm:bidding:create", "新建招投标", "BUTTON", None, None, "crm:bidding", 1),
        ("crm:bidding:update", "编辑招投标", "BUTTON", None, None, "crm:bidding", 2),
        ("crm:bidding-library:create", "新增招标库", "BUTTON", None, None, "crm:bidding-library", 1),
        ("crm:bidding-library:update", "编辑招标库", "BUTTON", None, None, "crm:bidding-library", 2),
        ("crm:contract:create", "新建合同", "BUTTON", None, None, "crm:contract", 1),
        ("crm:contract:update", "编辑合同", "BUTTON", None, None, "crm:contract", 2),
        ("crm:contract:review", "审批合同", "BUTTON", None, None, "crm:contract", 3),
        ("crm:contract:download", "下载合同", "BUTTON", None, None, "crm:contract", 4),
        ("crm:contract:submit-approval", "提交审批", "BUTTON", None, None, "crm:contract", 5),
        ("crm:contract:withdraw-approval", "撤回审批", "BUTTON", None, None, "crm:contract", 6),
        ("crm:contract:invoice-apply", "渠道合同统一开票", "BUTTON", None, None, "crm:contract", 20),
        ("crm:follow:create", "新增跟进", "BUTTON", None, None, "crm:b-enterprise", 10),
        ("storage:upload", "文件上传", "BUTTON", None, None, "crm:b-enterprise", 11),
        ("approval:definition:create", "新增审批定义", "BUTTON", None, None, "approval:definition", 1),
        ("approval:definition:update", "编辑审批定义", "BUTTON", None, None, "approval:definition", 2),
        ("approval:definition:publish", "发布审批定义", "BUTTON", None, None, "approval:definition", 3),
        ("approval:task", "查看审批任务", "BUTTON", None, None, "approval:instance", 1),
        ("approval:task:approve", "审批通过", "BUTTON", None, None, "approval:instance", 2),
        ("approval:task:reject", "审批驳回", "BUTTON", None, None, "approval:instance", 3),
        ("approval:task:transfer", "审批转交", "BUTTON", None, None, "approval:instance", 4),
        ("approval:instance:cancel", "撤回我的审批", "BUTTON", None, None, "approval:instance", 5),
        # ── certificate button children ───────────────────────────────
        ("certificate:create", "新增证书", "BUTTON", None, None, "certificate:menu", 1),
        ("certificate:update", "编辑证书", "BUTTON", None, None, "certificate:menu", 2),
        (
            "work-type:create",
            "新增工种",
            "BUTTON",
            None,
            None,
            "certificate-basic-config:menu",
            1,
        ),
        (
            "work-type:update",
            "编辑工种",
            "BUTTON",
            None,
            None,
            "certificate-basic-config:menu",
            2,
        ),
        (
            "work-level:create",
            "新增等级",
            "BUTTON",
            None,
            None,
            "certificate-basic-config:menu",
            3,
        ),
        (
            "work-level:update",
            "编辑等级",
            "BUTTON",
            None,
            None,
            "certificate-basic-config:menu",
            4,
        ),
        (
            "work-direction:create",
            "新增方向",
            "BUTTON",
            None,
            None,
            "certificate-basic-config:menu",
            5,
        ),
        (
            "work-direction:update",
            "编辑方向",
            "BUTTON",
            None,
            None,
            "certificate-basic-config:menu",
            6,
        ),
        ("product:sku:create", "新增SKU", "BUTTON", None, None, "product:sku:menu", 1),
        ("product:sku:update", "编辑SKU", "BUTTON", None, None, "product:sku:menu", 2),
        ("product:sku:disable", "启用/停用SKU", "BUTTON", None, None, "product:sku:menu", 3),
        ("product:package:create", "新增产品", "BUTTON", None, None, "product:package:menu", 1),
        ("product:package:update", "配置产品", "BUTTON", None, None, "product:package:menu", 2),
        ("product:package:question-bank-scope:update", "配置题库权益", "BUTTON", None, None, "product:package:menu", 9),
        ("product:package:on-shelf", "上架产品", "BUTTON", None, None, "product:package:menu", 3),
        ("product:package:off-shelf", "下架产品", "BUTTON", None, None, "product:package:menu", 4),
        ("product:package:copy", "复制产品", "BUTTON", None, None, "product:package:menu", 5),
        ("product:package:export", "导出产品", "BUTTON", None, None, "product:package:menu", 6),
        ("product:package:preview", "交付预览", "BUTTON", None, None, "product:package:menu", 7),
        ("product:package:sort", "产品排序", "BUTTON", None, None, "product:package:menu", 8),
        ("education:course:create", "新增课程", "BUTTON", None, None, "education:course:menu", 1),
        ("education:course:update", "编辑课程", "BUTTON", None, None, "education:course:menu", 2),
        ("education:course:on-shelf", "上架课程", "BUTTON", None, None, "education:course:menu", 3),
        ("education:course:off-shelf", "下架课程", "BUTTON", None, None, "education:course:menu", 4),
        ("education:course:export", "导出课程", "BUTTON", None, None, "education:course:menu", 5),
        ("education:course:chapter:create", "新增课程章节", "BUTTON", None, None, "education:course:menu", 6),
        ("education:course:chapter:update", "编辑课程章节", "BUTTON", None, None, "education:course:menu", 7),
        ("education:course:lesson:create", "新增课程课时", "BUTTON", None, None, "education:course:menu", 8),
        ("education:course:lesson:update", "编辑课程课时", "BUTTON", None, None, "education:course:menu", 9),
        ("education:course-category:create", "新增分类", "BUTTON", None, None, "education:course-category:menu", 1),
        ("education:course-category:update", "编辑分类", "BUTTON", None, None, "education:course-category:menu", 2),
        ("education:course-category:delete", "删除分类", "BUTTON", None, None, "education:course-category:menu", 3),
        ("education:student:create", "新增学员", "BUTTON", None, None, "education:student:menu", 1),
        ("education:student:update", "编辑学员", "BUTTON", None, None, "education:student:menu", 2),
        ("education:student:detail", "学员详情", "BUTTON", None, None, "education:student:menu", 3),
        ("education:student:export", "导出学员", "BUTTON", None, None, "education:student:menu", 4),
        ("education:student:material:update", "填写学员资料", "BUTTON", None, None, "education:student:menu", 5),
        ("education:student:change-apply", "提交学员信息变更审批", "BUTTON", None, None, "education:student:menu", 6),
        ("education:student:replacement-apply", "提交学员换人审批", "BUTTON", None, None, "education:student:menu", 7),
        ("education:student:change-history", "查看学员变更记录", "BUTTON", None, None, "education:student:menu", 8),
        ("education:student:id-card-view", "查看学员身份证附件", "BUTTON", None, None, "education:student:menu", 9),
        ("education:student:id-card-ocr", "触发学员身份证OCR", "BUTTON", None, None, "education:student:menu", 10),
        ("education:student:education-certificate-view", "查看学员学历证明附件", "BUTTON", None, None, "education:student:menu", 11),
        ("education:student:education-certificate-ocr", "触发学员学历证明OCR", "BUTTON", None, None, "education:student:menu", 12),
        ("education:student-material-review:review", "审核报名资料", "BUTTON", None, None, "education:student-material-review:menu", 1),
        ("education:student-material-review:export", "导出资料审核", "BUTTON", None, None, "education:student-material-review:menu", 2),
        ("education:student-todo:view", "查看学员待办", "BUTTON", None, None, "education:student-todo:menu", 1),
        ("education:student-todo:create", "创建学员待办", "BUTTON", None, None, "education:student-todo:menu", 2),
        ("education:student-todo:urge", "催办学员待办", "BUTTON", None, None, "education:student-todo:menu", 3),
        ("education:student-todo:cancel", "取消学员待办", "BUTTON", None, None, "education:student-todo:menu", 4),
        ("education:student-todo:reopen", "重开学员待办", "BUTTON", None, None, "education:student-todo:menu", 5),
        ("education:student-order:detail", "订单详情", "BUTTON", None, None, "education:student-order:menu", 1),
        ("education:student-order:export", "导出订单", "BUTTON", None, None, "education:student-order:menu", 2),
        ("education:student-order:supplier-assign", "分配供应商", "BUTTON", None, None, "education:student-order:menu", 3),
        ("education:student-order:supplier-expense-apply", "申请供应商支出", "BUTTON", None, None, "education:student-order:menu", 4),
        ("education:student-learning-record:detail", "查看学习明细", "BUTTON", None, None, "education:student-learning-record:menu", 1),
        ("education:student-learning-record:template", "下载导入模板", "BUTTON", None, None, "education:student-learning-record:menu", 2),
        ("education:student-learning-record:import", "导入匹配学员", "BUTTON", None, None, "education:student-learning-record:menu", 3),
        ("education:student-learning-record:export", "导出学习统计", "BUTTON", None, None, "education:student-learning-record:menu", 4),
        ("education:schedule:create", "新增排课", "BUTTON", None, None, "education:schedule:menu", 1),
        ("education:schedule:update", "编辑排课", "BUTTON", None, None, "education:schedule:menu", 2),
        ("education:schedule:delete", "删除排课", "BUTTON", None, None, "education:schedule:menu", 3),
        ("education:teaching-plan:pull-students", "拉取上课学员", "BUTTON", None, None, "education:teaching-plan:menu", 1),
        ("education:teaching-plan:import-students", "导入上课学员", "BUTTON", None, None, "education:teaching-plan:menu", 2),
        ("education:teaching-plan:attendance", "登记出勤", "BUTTON", None, None, "education:teaching-plan:menu", 3),
        ("education:teaching-plan:upload-sheet", "上传纸质签到表", "BUTTON", None, None, "education:teaching-plan:menu", 4),
        ("education:teaching-plan:print", "打印签到表", "BUTTON", None, None, "education:teaching-plan:menu", 5),
        ("education:booking-record:create", "学员预约", "BUTTON", None, None, "education:booking-record:menu", 1),
        ("education:booking-record:confirm", "确认预约", "BUTTON", None, None, "education:booking-record:menu", 2),
        ("education:booking-record:cancel", "取消预约", "BUTTON", None, None, "education:booking-record:menu", 3),
        ("education:booking-record:reschedule-notice", "发送改约通知", "BUTTON", None, None, "education:booking-record:menu", 4),
        ("education:teaching-service-plan:pull-students", "拉取上课学员", "BUTTON", None, None, "education:teaching-service-plan:menu", 1),
        ("education:teaching-service-plan:import-students", "导入上课学员", "BUTTON", None, None, "education:teaching-service-plan:menu", 2),
        ("education:teaching-service-plan:attendance", "登记出勤", "BUTTON", None, None, "education:teaching-service-plan:menu", 3),
        ("education:teaching-service-plan:upload-sheet", "上传纸质签到表", "BUTTON", None, None, "education:teaching-service-plan:menu", 4),
        ("education:teaching-service-plan:print", "打印签到表", "BUTTON", None, None, "education:teaching-service-plan:menu", 5),
        ("education:auto-schedule:create", "新增自动排课规则", "BUTTON", None, None, "education:auto-schedule:menu", 1),
        ("education:auto-schedule:update", "编辑自动排课规则", "BUTTON", None, None, "education:auto-schedule:menu", 2),
        ("education:auto-schedule:delete", "删除自动排课规则", "BUTTON", None, None, "education:auto-schedule:menu", 3),
        ("education:auto-schedule:generate", "生成自动排课计划", "BUTTON", None, None, "education:auto-schedule:menu", 4),
        ("education:auto-schedule:confirm", "确认排班", "BUTTON", None, None, "education:auto-schedule:menu", 5),
        ("education:auto-schedule:reset", "重置待确认排课", "BUTTON", None, None, "education:auto-schedule:menu", 6),
        ("education:class:create", "新增班级", "BUTTON", None, None, "education:class:menu", 1),
        ("education:class:update", "编辑班级", "BUTTON", None, None, "education:class:menu", 2),
        ("education:class:student:add", "拉取班级学员", "BUTTON", None, None, "education:class:menu", 3),
        ("education:class:student:remove", "移除班级学员", "BUTTON", None, None, "education:class:menu", 4),
        ("education:class:student:transfer", "转出班级学员", "BUTTON", None, None, "education:class:menu", 5),
        ("education:class:student:import", "导入班级学员", "BUTTON", None, None, "education:class:menu", 6),
        ("education:class:student:export", "导出班级学员", "BUTTON", None, None, "education:class:menu", 7),
        ("education:class-rule:create", "新增分班规则", "BUTTON", None, None, "education:class-rule:menu", 1),
        ("education:class-rule:update", "编辑分班规则", "BUTTON", None, None, "education:class-rule:menu", 2),
        ("education:class-rule:delete", "删除分班规则", "BUTTON", None, None, "education:class-rule:menu", 3),
        ("education:class-assignment:retry", "重试自动分班", "BUTTON", None, None, "education:class-assignment:menu", 1),
        ("education:class-assignment:batch-assign", "班主任分配", "BUTTON", None, None, "education:class-assignment:menu", 2),
        ("education:class-assignment:batch-confirm", "确认接收分班", "BUTTON", None, None, "education:class-assignment:menu", 3),
        ("education:class-assignment:backfill", "补偿未分班订单", "BUTTON", None, None, "education:class-assignment:menu", 4),
        ("education:class-assignment:pending:view", "待分班管理", "VIEW", None, None, "education:class-assignment:menu", 5),
        ("education:class-assignment:pending-confirm:view", "待确认管理", "VIEW", None, None, "education:class-assignment:menu", 6),
        ("education:class-assignment:assigned:view", "已分班记录", "VIEW", None, None, "education:class-assignment:menu", 7),
        ("education:student-material:menu", "学员资料", "MENU", "/settings?tab=student-material", "StudentMaterialSettings", "settings:crm-lead-rule", 20),
        ("education:student-material-field:manage", "资料字段管理", "BUTTON", None, None, "education:student-material:menu", 1),
        ("education:work-material-template:manage", "工种资料模板管理", "BUTTON", None, None, "education:student-material:menu", 2),
        ("education:exam-rule:menu", "考试规则", "MENU", "/settings?tab=exam-rule", "ExamRuleSettings", "settings:crm-lead-rule", 30),
        ("education:exam-rule:view", "查看考试规则", "BUTTON", None, None, "education:exam-rule:menu", 1),
        ("education:exam-rule:detail", "查看考试规则详情", "BUTTON", None, None, "education:exam-rule:menu", 2),
        ("education:exam-rule:create", "新增考试规则", "BUTTON", None, None, "education:exam-rule:menu", 3),
        ("education:exam-rule:update", "编辑考试规则", "BUTTON", None, None, "education:exam-rule:menu", 4),
        ("education:lifecycle:detail", "查看生命周期详情", "BUTTON", None, None, "education:lifecycle:menu", 1),
        ("education:lifecycle:advance", "推进生命周期节点", "BUTTON", None, None, "education:lifecycle:menu", 2),
        ("education:lifecycle:material:update", "编辑生命周期资料", "BUTTON", None, None, "education:lifecycle:menu", 3),
        ("education:lifecycle:exam-time:update", "编辑考试时间", "BUTTON", None, None, "education:lifecycle:menu", 4),
        ("education:lifecycle:score:view", "查看考试成绩", "BUTTON", None, None, "education:lifecycle:menu", 5),
        ("education:lifecycle:score:import", "导入考试成绩", "BUTTON", None, None, "education:lifecycle:menu", 6),
        ("education:lifecycle:fire-operator:detail", "查看详情", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 1),
        ("education:lifecycle:fire-operator:advance", "推进节点", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 2),
        ("education:lifecycle:fire-operator:material:update", "编辑资料", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 3),
        ("education:lifecycle:fire-operator:material:submit", "提交报名", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 4),
        ("education:lifecycle:fire-operator:pre-registration", "登记预报名编号", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 5),
        ("education:lifecycle:fire-operator:audit-sync", "同步审核信息", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 6),
        ("education:lifecycle:fire-operator:exam-time:update", "编辑考试时间", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 7),
        ("education:lifecycle:fire-operator:exam-time:import", "导入鉴定站名单", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 8),
        ("education:lifecycle:fire-operator:exam-time:export", "导出鉴定站名单", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 9),
        ("education:lifecycle:fire-operator:payment:apply", "提交鉴定费申请", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 10),
        ("education:lifecycle:fire-operator:appraisal-fee:apply", "批量发起鉴定费支出申请", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 11),
        ("education:lifecycle:fire-operator:appraisal-fee:advance-payment", "发起代缴鉴定费", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 12),
        ("education:lifecycle:fire-operator:score-sync", "同步成绩", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 13),
        ("education:lifecycle:fire-operator:archive", "归档", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 14),
        ("education:lifecycle:fire-operator:notify", "发送通知", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 15),
        ("education:lifecycle:fire-operator:certificate:receive", "登记领证信息", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 16),
        ("education:lifecycle:fire-operator:sync-history", "查看同步记录", "BUTTON", None, None, "education:lifecycle:fire-operator:menu", 17),
    ]

    for legacy_code, target_code in LEGACY_PERMISSION_CODE_MAPPING.items():
        legacy_permission = db.query(UnifiedPermission).filter(UnifiedPermission.code == legacy_code).first()
        target_permission = db.query(UnifiedPermission).filter(UnifiedPermission.code == target_code).first()

        if legacy_permission is None:
            continue

        if target_permission is None:
            legacy_permission.code = target_code
            legacy_permission.updated_by = 1
            db.add(legacy_permission)
            continue

        db.query(UnifiedPermission).filter(
            UnifiedPermission.parent_id == legacy_permission.id
        ).update(
            {UnifiedPermission.parent_id: target_permission.id},
            synchronize_session=False,
        )

        existing_role_ids = {
            item.role_id
            for item in db.query(UnifiedRolePermission)
            .filter(UnifiedRolePermission.permission_id == legacy_permission.id)
            .all()
        }
        target_role_ids = {
            item.role_id
            for item in db.query(UnifiedRolePermission)
            .filter(UnifiedRolePermission.permission_id == target_permission.id)
            .all()
        }
        for role_id in existing_role_ids - target_role_ids:
            db.add(UnifiedRolePermission(role_id=role_id, permission_id=target_permission.id, created_by=1))

        db.query(UnifiedRolePermission).filter(
            UnifiedRolePermission.permission_id == legacy_permission.id
        ).delete(synchronize_session=False)
        db.delete(legacy_permission)
        db.flush()

    for source_code, target_code in VIEW_PERMISSION_COMPAT_CODES.items():
        source_permission = db.query(UnifiedPermission).filter(UnifiedPermission.code == source_code).first()
        target_permission = db.query(UnifiedPermission).filter(UnifiedPermission.code == target_code).first()
        if source_permission is None or target_permission is None:
            continue
        existing_role_ids = {
            item.role_id
            for item in db.query(UnifiedRolePermission)
            .filter(UnifiedRolePermission.permission_id == source_permission.id)
            .all()
        }
        target_role_ids = {
            item.role_id
            for item in db.query(UnifiedRolePermission)
            .filter(UnifiedRolePermission.permission_id == target_permission.id)
            .all()
        }
        for role_id in existing_role_ids - target_role_ids:
            db.add(UnifiedRolePermission(role_id=role_id, permission_id=target_permission.id, created_by=1))

    for obsolete_code in OBSOLETE_PERMISSION_CODES:
        obsolete_permission = db.query(UnifiedPermission).filter(UnifiedPermission.code == obsolete_code).first()
        if obsolete_permission is None:
            continue
        db.query(UnifiedRolePermission).filter(
            UnifiedRolePermission.permission_id == obsolete_permission.id
        ).delete(synchronize_session=False)
        db.delete(obsolete_permission)
        db.flush()

    permission_by_code = {
        permission.code: permission
        for permission in db.query(UnifiedPermission).all()
    }

    for code, name, permission_type, path, route_name, parent_code, sort in permissions:
        parent_id = None
        if parent_code:
            parent_perm = permission_by_code.get(parent_code)
            if parent_perm:
                parent_id = parent_perm.id

        permission = permission_by_code.get(code)
        if permission is None:
            if parent_code and parent_id is None:
                continue
            permission = UnifiedPermission(
                code=code,
                name=name,
                type=permission_type,
                path=path,
                route_name=route_name,
                parent_id=parent_id,
                sort=sort,
                status="ACTIVE",
                created_by=1,
                updated_by=1,
            )
            db.add(permission)
            db.flush()
            permission_by_code[code] = permission
        else:
            permission.name = name
            permission.type = permission_type
            permission.path = path
            permission.route_name = route_name
            permission.parent_id = parent_id
            permission.sort = sort
            permission.status = "ACTIVE"
            permission.updated_by = 1
            db.add(permission)

    _ensure_view_permissions(db)
    db.flush()
    _grant_view_permission_compat(db)
    _grant_class_assignment_view_permissions(db)
    _grant_permission_compat(db, MATERIAL_PERMISSION_COMPAT_CODES)
    _grant_permission_compat(db, OPERATION_NOTIFICATION_PERMISSION_COMPAT_CODES)
    _grant_permission_compat(db, MOCK_EXAM_PAD_PERMISSION_COMPAT_CODES)
    _grant_permission_compat(db, AI_GRADING_RULE_PERMISSION_COMPAT_CODES)
    _grant_permission_compat(db, TRUE_EXAM_PERMISSION_COMPAT_CODES)
    _grant_permission_compat(db, MOCK_EXAM_WRONG_QUESTION_PERMISSION_COMPAT_CODES)

    obsolete_teacher_group = permission_by_code.get("education:teacher:group")
    obsolete_booking_group = permission_by_code.get("education:booking:group")
    teacher_menu = permission_by_code.get("education:teacher:menu")
    teaching_group = permission_by_code.get("education:teaching:group")
    if obsolete_teacher_group is not None:
        db.query(UnifiedRolePermission).filter(
            UnifiedRolePermission.permission_id == obsolete_teacher_group.id
        ).delete(synchronize_session=False)
        if teacher_menu is not None and teaching_group is not None:
            teacher_menu.parent_id = teaching_group.id
            teacher_menu.sort = 5
            teacher_menu.status = "ACTIVE"
            teacher_menu.is_deleted = False
            teacher_menu.updated_by = 1
            db.add(teacher_menu)
        obsolete_teacher_group.parent_id = None
        obsolete_teacher_group.status = "DISABLED"
        obsolete_teacher_group.is_deleted = True
        obsolete_teacher_group.updated_by = 1
        db.add(obsolete_teacher_group)

    if obsolete_booking_group is not None:
        db.query(UnifiedRolePermission).filter(
            UnifiedRolePermission.permission_id == obsolete_booking_group.id
        ).delete(synchronize_session=False)
        obsolete_booking_group.parent_id = None
        obsolete_booking_group.status = "DISABLED"
        obsolete_booking_group.is_deleted = True
        obsolete_booking_group.updated_by = 1
        db.add(obsolete_booking_group)

    db.flush()

    existing_permission_ids = {
        item.permission_id
        for item in db.query(UnifiedRolePermission).filter(UnifiedRolePermission.role_id == role.id).all()
    }
    permission_rows = db.query(UnifiedPermission).filter(UnifiedPermission.is_deleted.is_(False)).all()
    for permission in permission_rows:
        if permission.id not in existing_permission_ids:
            db.add(UnifiedRolePermission(role_id=role.id, permission_id=permission.id, created_by=1))

    admin_user = db.query(UnifiedUser).filter(UnifiedUser.username == settings.admin_init_username).first()
    if admin_user is None:
        initial_password = settings.admin_init_password
        if initial_password == "CHANGE_ME":
            initial_password = "Admin@123456"

        admin_user = UnifiedUser(
            username=settings.admin_init_username,
            password_hash=hash_password(initial_password),
            real_name=settings.admin_init_real_name,
            department_id=department.id,
            status="ACTIVE",
            created_by=1,
            updated_by=1,
        )
        db.add(admin_user)
        db.flush()

    admin_user.real_name = settings.admin_init_real_name
    admin_user.department_id = department.id
    admin_user.status = "ACTIVE"
    admin_user.updated_by = 1
    db.add(admin_user)

    if db.query(UnifiedUserRole).filter(UnifiedUserRole.user_id == admin_user.id, UnifiedUserRole.role_id == role.id).first() is None:
        db.add(UnifiedUserRole(user_id=admin_user.id, role_id=role.id, created_by=1))

    if db.query(SystemConfig).filter(SystemConfig.config_key == "system.default_password_expire_days").first() is None:
        db.add(
            SystemConfig(
                config_key="system.default_password_expire_days",
                config_value="90",
                config_name="默认密码过期天数",
                status="ACTIVE",
                is_encrypted=False,
                created_by=1,
                updated_by=1,
            )
        )

    seed_builtin_approval_definitions(db)
    seed_ai_phone_field_options(db)
    _seed_fire_signup_material_template_with_lock_guard(db)

    special_channel = db.query(SystemOrderChannel).filter(SystemOrderChannel.channel_code == "SPECIAL", SystemOrderChannel.is_deleted.is_(False)).first()
    if special_channel is None:
        special_channel = SystemOrderChannel(
            channel_code="SPECIAL",
            channel_name="特殊渠道",
            channel_type="SPECIAL",
            source_type="SYSTEM",
            is_system=True,
            approval_status="APPROVED",
            status="ACTIVE",
            remark="系统内置特殊渠道",
            created_by=1,
            updated_by=1,
        )
        db.add(special_channel)
    else:
        special_channel.channel_name = "特殊渠道"
        special_channel.channel_type = "SPECIAL"
        special_channel.source_type = "SYSTEM"
        special_channel.is_system = True
        special_channel.approval_status = "APPROVED"
        special_channel.status = "ACTIVE"
        special_channel.updated_by = 1
        db.add(special_channel)

    default_jobs = [
        {
            "job_code": "AI_PHONE_MESSAGE_SYNC_DEFAULT",
            "job_name": "AI消息增量同步",
            "category": "AI_PHONE",
            "handler_key": "ai_phone_message_sync",
            "interval_minutes": 30,
            "lookback_minutes": 35,
            "enabled": True,
            "settings": {
                "syncType": "CALL",
                "mode": "INCREMENTAL",
                "pageSize": 100,
                "maxPages": 200,
                "detailSyncEnabled": True,
                "detailConcurrency": 5,
                "detailLimit": 200,
            },
        },
        {
            "job_code": "AI_PHONE_EMPLOYEE_SYNC_DAILY",
            "job_name": "AI手机员工同步",
            "category": "AI_PHONE",
            "handler_key": "ai_phone_employee_sync",
            "schedule_type": "DAILY",
            "interval_minutes": 1440,
            "lookback_minutes": 1440,
            "enabled": True,
            "settings": {"runAt": "00:00", "pageSize": 100, "maxPages": 200},
        },
        {
            "job_code": "ai_phone_message_sync",
            "job_name": "AI手机通话一致性补全",
            "category": "AI_PHONE",
            "handler_key": "ai_phone_message_sync",
            "interval_minutes": 1440,
            "lookback_minutes": 2880,
            "enabled": True,
            "settings": {
                "syncType": "VERIFY",
                "mode": "CONSISTENCY",
                "pageSize": 100,
                "maxPages": 500,
                "detailSyncEnabled": True,
                "detailConcurrency": 5,
                "detailLimit": 5000,
            },
        },
        {
            "job_code": "AI_PHONE_SMS_INCREMENTAL",
            "job_name": "AI手机短信增量同步",
            "category": "AI_PHONE",
            "handler_key": "ai_phone_message_sync",
            "interval_minutes": 30,
            "lookback_minutes": 35,
            "enabled": True,
            "settings": {"syncType": "SMS", "mode": "INCREMENTAL", "pageSize": 100, "maxPages": 200},
        },
        {
            "job_code": "AI_PHONE_SMS_CONSISTENCY_DAILY",
            "job_name": "AI手机短信全量补全",
            "category": "AI_PHONE",
            "handler_key": "ai_phone_message_sync",
            "interval_minutes": 1440,
            "lookback_minutes": 2880,
            "enabled": True,
            "settings": {"syncType": "SMS", "mode": "CONSISTENCY", "pageSize": 100, "maxPages": 500},
        },
        {
            "job_code": "AI_PHONE_WECHAT_CALL_INCREMENTAL",
            "job_name": "AI微信语音增量同步",
            "category": "AI_PHONE",
            "handler_key": "ai_phone_message_sync",
            "interval_minutes": 30,
            "lookback_minutes": 35,
            "enabled": True,
            "settings": {"syncType": "WECHAT_CALL", "mode": "INCREMENTAL", "pageSize": 100, "maxPages": 200},
        },
        {
            "job_code": "AI_PHONE_WECHAT_CALL_CONSISTENCY_DAILY",
            "job_name": "AI微信语音全量补全",
            "category": "AI_PHONE",
            "handler_key": "ai_phone_message_sync",
            "interval_minutes": 1440,
            "lookback_minutes": 2880,
            "enabled": True,
            "settings": {"syncType": "WECHAT_CALL", "mode": "CONSISTENCY", "pageSize": 100, "maxPages": 500},
        },
        {
            "job_code": "AI_PHONE_VISIT_INCREMENTAL",
            "job_name": "AI面谈拜访增量同步",
            "category": "AI_PHONE",
            "handler_key": "ai_phone_message_sync",
            "interval_minutes": 30,
            "lookback_minutes": 35,
            "enabled": True,
            "settings": {"syncType": "VISIT", "mode": "INCREMENTAL", "pageSize": 100, "maxPages": 200},
        },
        {
            "job_code": "AI_PHONE_VISIT_CONSISTENCY_DAILY",
            "job_name": "AI面谈拜访全量补全",
            "category": "AI_PHONE",
            "handler_key": "ai_phone_message_sync",
            "interval_minutes": 1440,
            "lookback_minutes": 2880,
            "enabled": True,
            "settings": {"syncType": "VISIT", "mode": "CONSISTENCY", "pageSize": 100, "maxPages": 500},
        },
        {
            "job_code": "AI_PHONE_CUSTOMER_INCREMENTAL",
            "job_name": "AI客户增量同步",
            "category": "AI_PHONE",
            "handler_key": "ai_phone_customer_sync",
            "interval_minutes": 30,
            "lookback_minutes": 35,
            "enabled": True,
            "settings": {
                "mode": "INCREMENTAL",
                "pageSize": 100,
                "maxPages": 200,
                "detailConcurrency": 5,
                "basicDetailLimit": 500,
                "followConcurrency": 5,
                "followDetailLimit": 500,
                "detailTtlHours": 24,
            },
        },
        {
            "job_code": "AI_PHONE_CUSTOMER_CONSISTENCY_DAILY",
            "job_name": "AI客户全量补全",
            "category": "AI_PHONE",
            "handler_key": "ai_phone_customer_sync",
            "interval_minutes": 1440,
            "lookback_minutes": 2880,
            "enabled": True,
            "settings": {
                "mode": "CONSISTENCY",
                "pageSize": 100,
                "maxPages": 1000,
                "detailConcurrency": 5,
                "basicDetailLimit": 500,
                "followConcurrency": 5,
                "followDetailLimit": 500,
                "detailTtlHours": 24,
            },
        },
        {
            "job_code": "fire_operator_audit_status_sync",
            "job_name": "鉴定站报名审核同步",
            "category": "EDUCATION",
            "handler_key": "fire_operator_station_sync",
            "interval_minutes": 1440,
            "lookback_minutes": 43200,
            "enabled": False,
            "max_concurrency": 5,
            "settings": {
                "workType": "FIRE_OPERATOR",
                "syncTaskTypes": ["SUBMITTED_ONLY"],
                "defaultStationPassword": "Gg123456*",
                "workerIntervalSeconds": 5,
                "saveFullSnapshot": True,
            },
        },
        {
            "job_code": "fire_operator_exam_time_sync",
            "job_name": "鉴定站考试时间同步",
            "category": "EDUCATION",
            "handler_key": "fire_operator_station_sync",
            "interval_minutes": 1440,
            "lookback_minutes": 43200,
            "enabled": False,
            "max_concurrency": 5,
            "settings": {
                "workType": "FIRE_OPERATOR",
                "syncTaskTypes": ["EXAM_TIME_SELECTED"],
                "defaultStationPassword": "Gg123456*",
                "workerIntervalSeconds": 5,
                "saveFullSnapshot": True,
            },
        },
        {
            "job_code": "fire_operator_admission_ticket_sync",
            "job_name": "鉴定站准考证同步",
            "category": "EDUCATION",
            "handler_key": "fire_operator_station_sync",
            "interval_minutes": 1440,
            "lookback_minutes": 43200,
            "enabled": False,
            "max_concurrency": 5,
            "settings": {
                "workType": "FIRE_OPERATOR",
                "syncTaskTypes": ["ADMISSION_TICKET"],
                "defaultStationPassword": "Gg123456*",
                "workerIntervalSeconds": 5,
                "saveFullSnapshot": True,
            },
        },
        {
            "job_code": "fire_operator_score_sync",
            "job_name": "鉴定站成绩同步",
            "category": "EDUCATION",
            "handler_key": "fire_operator_station_sync",
            "interval_minutes": 1440,
            "lookback_minutes": 43200,
            "enabled": False,
            "max_concurrency": 5,
            "settings": {
                "workType": "FIRE_OPERATOR",
                "syncTaskTypes": ["SCORE_DUE"],
                "examResultDelayDays": 1,
                "onlyMissingResult": True,
                "defaultStationPassword": "Gg123456*",
                "workerIntervalSeconds": 5,
                "saveFullSnapshot": True,
            },
        },
        {
            "job_code": "INVOICE_COMPENSATION",
            "job_name": "开票结果与PDF补偿",
            "category": "PAYMENT",
            "handler_key": "invoice_compensation",
            "interval_minutes": 10,
            "lookback_minutes": 1440,
            "enabled": False,
            "settings": {
                "queryDocsReady": False,
                "redConfirmDocsReady": False,
                "autoSendPdfReserved": True,
            },
        },
        {
            "job_code": "C_ORDER_EXPIRE_CANCEL_DAILY",
            "job_name": "C端订单超期自动取消",
            "category": "PAYMENT",
            "handler_key": "c_order_expire_cancel",
            "interval_minutes": 1440,
            "lookback_minutes": 1440,
            "enabled": True,
            "settings": {"expireDays": 7},
        },
    ]
    for payload in default_jobs:
        existing = db.query(ScheduledJob).filter(ScheduledJob.job_code == payload["job_code"]).first()
        if existing is not None:
            continue
        db.add(
            ScheduledJob(
                job_code=payload["job_code"],
                job_name=payload["job_name"],
                category=payload["category"],
                handler_key=payload["handler_key"],
                schedule_type=payload.get("schedule_type", "INTERVAL"),
                interval_minutes=payload["interval_minutes"],
                lookback_minutes=payload["lookback_minutes"],
                enabled=payload["enabled"],
                running_status="IDLE",
                next_run_at=None,
                last_run_summary={},
                last_run_snapshot={},
                max_concurrency=payload.get("max_concurrency", 1),
                batch_size=20,
                retry_count=3,
                timeout_seconds=43200 if payload["job_code"] == "fire_operator_audit_status_sync" else 120,
                settings=payload["settings"],
                status="ACTIVE",
                created_by=1,
                updated_by=1,
            )
        )
    legacy_ai_phone_job = db.query(ScheduledJob).filter(ScheduledJob.job_code == "AI_PHONE_MESSAGE_INCREMENTAL").first()
    if legacy_ai_phone_job is not None:
        legacy_ai_phone_job.enabled = False
        legacy_ai_phone_job.updated_by = 1
        legacy_ai_phone_job.remark = "历史兼容任务，已由AI_PHONE_MESSAGE_SYNC_DEFAULT接管"
        db.add(legacy_ai_phone_job)

    legacy_verify_job = db.query(ScheduledJob).filter(ScheduledJob.job_code == "AI_PHONE_MESSAGE_VERIFY_DAILY").first()
    current_verify_job = db.query(ScheduledJob).filter(ScheduledJob.job_code == "ai_phone_message_sync").first()
    if legacy_verify_job is not None and current_verify_job is not None:
        legacy_verify_job.enabled = False
        legacy_verify_job.status = "INACTIVE"
        legacy_verify_job.updated_by = 1
        legacy_verify_job.remark = "历史重复任务，已由ai_phone_message_sync接管"
        db.add(legacy_verify_job)

    seed_true_exam_samples(db)

    db.commit()


def seed_ai_phone_field_options(db: Session) -> None:
    """Seed AI phone CRM field options for lead source and channel filters."""
    definitions = {
        item.field_code: item
        for item in db.query(FieldDefinition).filter(
            FieldDefinition.field_code.in_(["CLUE_SOURCE", "CLUE_CHANNEL", "CLUE_CHANNEL_DETAIL"]),
            FieldDefinition.is_deleted.is_(False),
        )
    }
    option_specs = [
        ("CLUE_SOURCE", "ai_phone", "AI手机", "#1677ff", 80),
        ("CLUE_CHANNEL", "ai_phone_call", "AI手机通话", "#1677ff", 80),
        ("CLUE_CHANNEL_DETAIL", "AI手机通话自动创建", "AI手机通话自动创建", "#1677ff", 80),
    ]
    for field_code, value, label, color, sort in option_specs:
        definition = definitions.get(field_code)
        if definition is None:
            continue
        option = (
            db.query(FieldOption)
            .filter(
                FieldOption.field_definition_id == definition.id,
                FieldOption.option_value == value,
                FieldOption.is_deleted.is_(False),
            )
            .first()
        )
        if option is None:
            db.add(
                FieldOption(
                    field_definition_id=definition.id,
                    option_value=value,
                    option_label=label,
                    color=color,
                    sort=sort,
                    status="ACTIVE",
                    created_by=1,
                    updated_by=1,
                )
            )
        else:
            option.option_label = label
            option.color = option.color or color
            option.status = "ACTIVE"
            option.updated_by = 1
            db.add(option)
