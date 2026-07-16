"""add ai intent knowledge config

Revision ID: d908289a5575
Revises: 4b96458278f8
Create Date: 2026-07-16 10:13:52.827022
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "d908289a5575"
down_revision = "4b96458278f8"
branch_labels = None
depends_on = None


TABLE_COMMENTS = {
    "ai_intent_configs": "AI助理意图配置表",
    "ai_action_whitelists": "AI助理动作白名单表",
    "ai_knowledge_sources": "AI助理知识源范围配置表",
}


def _audit_columns() -> list[sa.Column]:
    """Return common primary key and audit columns for new configuration tables."""
    return [
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, comment="主键ID"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="创建时间"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="更新时间"),
    ]


def _intent_columns() -> list[sa.Column]:
    """Return intent table columns."""
    return _audit_columns() + [
        sa.Column("intent_code", sa.String(128), nullable=False, comment="意图编码"),
        sa.Column("intent_name", sa.String(128), nullable=False, comment="意图名称"),
        sa.Column("applicable_line", sa.String(16), nullable=False, comment="适用线路"),
        sa.Column("risk_level", sa.String(16), nullable=False, comment="风险等级"),
        sa.Column("requires_confirmation", sa.Boolean(), server_default=sa.false(), nullable=False, comment="是否需要人工确认"),
        sa.Column("force_escalate", sa.Boolean(), server_default=sa.false(), nullable=False, comment="是否强制转人工"),
        sa.Column("auto_threshold", sa.Integer(), server_default="80", nullable=False, comment="自动执行置信度阈值"),
        sa.Column("human_threshold", sa.Integer(), server_default="60", nullable=False, comment="转人工置信度阈值"),
        sa.Column("escalation_group", sa.String(32), nullable=False, comment="转人工目标组"),
        sa.Column("bound_actions", sa.JSON(), server_default=sa.text("'[]'::json"), nullable=False, comment="绑定动作编码列表"),
        sa.Column("knowledge_scopes", sa.JSON(), server_default=sa.text("'[]'::json"), nullable=False, comment="知识库范围列表"),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False, comment="是否启用"),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False, comment="排序值"),
        sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
        sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
        sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
    ]


def _action_columns() -> list[sa.Column]:
    """Return action whitelist table columns."""
    return _audit_columns() + [
        sa.Column("action_code", sa.String(128), nullable=False, comment="动作编码"),
        sa.Column("action_name", sa.String(128), nullable=False, comment="动作名称"),
        sa.Column("target_type", sa.String(64), nullable=False, comment="目标对象类型"),
        sa.Column("action_type", sa.String(32), nullable=False, comment="动作类型"),
        sa.Column("risk_level", sa.String(16), nullable=False, comment="风险等级"),
        sa.Column("requires_confirmation", sa.Boolean(), server_default=sa.false(), nullable=False, comment="是否需要人工确认"),
        sa.Column("direct_execute", sa.Boolean(), server_default=sa.false(), nullable=False, comment="是否允许直接执行"),
        sa.Column("execution_role", sa.String(255), nullable=False, comment="可执行或确认角色"),
        sa.Column("endpoint", sa.String(500), nullable=True, comment="底层接口或执行说明"),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False, comment="是否启用"),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False, comment="排序值"),
        sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
        sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
        sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
    ]


def _knowledge_columns() -> list[sa.Column]:
    """Return knowledge source table columns."""
    return _audit_columns() + [
        sa.Column("biz_category", sa.String(128), nullable=False, comment="知识业务分类"),
        sa.Column("scope_description", sa.Text(), nullable=False, comment="知识范围说明"),
        sa.Column("isolation_mode", sa.String(32), nullable=False, comment="主体隔离模式"),
        sa.Column("hard_rule_first", sa.Boolean(), server_default=sa.true(), nullable=False, comment="是否硬规则优先"),
        sa.Column("match_score_threshold", sa.Integer(), server_default="60", nullable=False, comment="知识匹配最低分"),
        sa.Column("top_k", sa.Integer(), server_default="3", nullable=False, comment="默认检索条数"),
        sa.Column("escalation_group", sa.String(32), nullable=False, comment="低置信转人工目标组"),
        sa.Column("related_intents", sa.JSON(), server_default=sa.text("'[]'::json"), nullable=False, comment="关联意图编码列表"),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False, comment="是否启用"),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False, comment="排序值"),
        sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
        sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
        sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
    ]


def _ensure_table(table_name: str, columns: list[sa.Column], unique_name: str, unique_column: str) -> None:
    """Create or idempotently complete one AI configuration table."""
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    if table_name not in inspector.get_table_names():
        op.create_table(
            table_name,
            *columns,
            sa.UniqueConstraint(unique_column, name=unique_name),
            comment=TABLE_COMMENTS[table_name],
        )
    else:
        existing_columns = {column["name"] for column in inspector.get_columns(table_name)}
        for column in columns:
            if column.name not in existing_columns:
                op.add_column(table_name, column)
        inspector = sa.inspect(connection)
        unique_names = {item.get("name") for item in inspector.get_unique_constraints(table_name)}
        if unique_name not in unique_names:
            op.create_unique_constraint(unique_name, table_name, [unique_column])
    table_comment = TABLE_COMMENTS[table_name].replace("'", "''")
    connection.exec_driver_sql(f'COMMENT ON TABLE "{table_name}" IS \'{table_comment}\'')
    for column in columns:
        column_comment = str(column.comment or column.name).replace("'", "''")
        connection.exec_driver_sql(f'COMMENT ON COLUMN "{table_name}"."{column.name}" IS \'{column_comment}\'')


def _ensure_index(table_name: str, index_name: str, columns: list[str]) -> None:
    """Create one index when it does not already exist."""
    inspector = sa.inspect(op.get_bind())
    if index_name not in {item["name"] for item in inspector.get_indexes(table_name)}:
        op.create_index(index_name, table_name, columns, unique=False)


def _seed_actions(connection) -> None:
    """Seed the approved initial action whitelist without overwriting later edits."""
    rows = [
        ("query_progress", "查进度", "lifecycle", "READ", "LOW", False, True, "学员本人 / edu", "/ai/query/progress"),
        ("query_material", "查缺料", "material", "READ", "LOW", False, True, "学员本人 / edu", "/ai/query/material"),
        ("query_order", "查订单收款", "order", "READ", "LOW", False, True, "学员本人 / fin / edu(只读)", "/ai/query/order"),
        ("query_invoice", "查发票", "invoice", "READ", "LOW", False, True, "学员本人 / fin", "/ai/query/invoice"),
        ("query_class", "查班级签到", "class", "READ", "LOW", False, True, "edu", "/ai/query/class"),
        ("query_booking", "查可约课节", "booking", "READ", "LOW", False, True, "学员本人 / edu", "/ai/query/booking"),
        ("gen_summary", "生成成交/交付摘要", "report", "DRAFT", "LOW", False, True, "edu / admin", "/ai/action/gen-draft"),
        ("create_material_supplement", "创建资料补交单", "material", "WRITE", "MEDIUM", True, False, "edu 确认", "/ai/action/material-supplement→confirm"),
        ("create_booking", "创建约课", "booking", "WRITE", "MEDIUM", True, False, "edu 确认", "/ai/action/booking-request→confirm"),
        ("create_invoice_request", "创建开票申请", "invoice", "WRITE", "MEDIUM", True, False, "fin 确认", "/ai/action/invoice-request→confirm"),
        ("batch_remind", "批量催办", "todo", "WRITE", "MEDIUM", True, False, "edu 确认", "/ai/action/batch-remind→confirm"),
        ("create_order", "建订单", "order", "HIGH_RISK", "HIGH", True, False, "sales 发起 + 人工确认", "不由 AI 落库，仅建议"),
        ("confirm_payment", "确认收款", "order", "HIGH_RISK", "HIGH", True, False, "fin（审批流）", "不由 AI 落库"),
        ("issue_invoice", "开票落库", "invoice", "HIGH_RISK", "HIGH", True, False, "fin（超额进审批流）", "不由 AI 落库"),
        ("refund", "退款", "order", "HIGH_RISK", "HIGH", True, False, "fin 发起 → 审批流", "硬编码转人工"),
        ("change_student_key", "改学员关键字段", "student", "HIGH_RISK", "HIGH", True, False, "edu 发起 → 审批流", "不由 AI 落库"),
        ("force_node_jump", "生命周期节点强制跳转", "lifecycle", "HIGH_RISK", "HIGH", True, False, "edu 发起 → 审批流", "不由 AI 落库"),
    ]
    table = sa.table(
        "ai_action_whitelists",
        sa.column("action_code"), sa.column("action_name"), sa.column("target_type"), sa.column("action_type"),
        sa.column("risk_level"), sa.column("requires_confirmation"), sa.column("direct_execute"), sa.column("execution_role"),
        sa.column("endpoint"), sa.column("enabled"), sa.column("sort_order"), sa.column("created_by"), sa.column("updated_by"),
    )
    values = [
        dict(action_code=row[0], action_name=row[1], target_type=row[2], action_type=row[3], risk_level=row[4],
             requires_confirmation=row[5], direct_execute=row[6], execution_role=row[7], endpoint=row[8], enabled=True,
             sort_order=index, created_by=1, updated_by=1)
        for index, row in enumerate(rows, 1)
    ]
    connection.execute(postgresql.insert(table).values(values).on_conflict_do_nothing(index_elements=["action_code"]))


def _seed_intents(connection) -> None:
    """Seed the approved initial intent configurations without overwriting later edits."""
    rows = [
        ("toc_query_progress", "报名/考试进度查询", "TOC", "LOW", False, False, "edu", ["query_progress"], ["进度流程"]),
        ("toc_query_material", "缺哪些资料 + 资料补交", "TOC", "MEDIUM", True, False, "edu", ["query_material", "create_material_supplement"], ["报名材料", "进度流程"]),
        ("toc_booking", "约课查询 + 约课请求", "TOC", "MEDIUM", True, False, "edu", ["query_booking", "create_booking"], ["约课排课"]),
        ("toc_invoice", "发票怎么开 + 开票请求", "TOC", "MEDIUM", True, False, "fin", ["query_invoice", "create_invoice_request"], ["发票开票"]),
        ("toc_faq", "课程/考试 FAQ", "TOC", "LOW", False, False, "edu", [], ["课程FAQ", "考试政策"]),
        ("tob_query_student_progress", "查学员当前进度/待办", "TOB", "LOW", False, False, "edu", ["query_progress"], ["进度流程"]),
        ("tob_query_missing_batch", "查缺失材料 + 生成批量催办", "TOB", "MEDIUM", True, False, "edu", ["query_material", "batch_remind"], ["报名材料"]),
        ("tob_query_checkin", "查班级签到 / 待复核", "TOB", "LOW", False, False, "edu", ["query_class"], ["约课排课"]),
        ("tob_query_finance", "查订单收款与开票（只读）", "TOB", "LOW", False, False, "fin", ["query_order", "query_invoice"], ["发票开票", "订单财务"]),
        ("tob_gen_summary", "生成本周成交/交付摘要", "TOB", "LOW", False, False, "edu", ["gen_summary"], ["订单财务"]),
        ("escalate_refund_contract", "退款/费用/合同/退费", "BOTH", "HIGH", True, True, "fin", [], ["退款政策"]),
    ]
    table = sa.table(
        "ai_intent_configs",
        sa.column("intent_code"), sa.column("intent_name"), sa.column("applicable_line"), sa.column("risk_level"),
        sa.column("requires_confirmation"), sa.column("force_escalate"), sa.column("auto_threshold"), sa.column("human_threshold"),
        sa.column("escalation_group"), sa.column("bound_actions", sa.JSON()), sa.column("knowledge_scopes", sa.JSON()),
        sa.column("enabled"), sa.column("sort_order"), sa.column("created_by"), sa.column("updated_by"),
    )
    values = [
        dict(intent_code=row[0], intent_name=row[1], applicable_line=row[2], risk_level=row[3], requires_confirmation=row[4],
             force_escalate=row[5], auto_threshold=80, human_threshold=60, escalation_group=row[6], bound_actions=row[7],
             knowledge_scopes=row[8], enabled=True, sort_order=index, created_by=1, updated_by=1)
        for index, row in enumerate(rows, 1)
    ]
    connection.execute(postgresql.insert(table).values(values).on_conflict_do_nothing(index_elements=["intent_code"]))


def _seed_knowledge_sources(connection) -> None:
    """Seed the initial knowledge categories without overwriting later edits."""
    rows = [
        ("进度流程", "报名/考试流程节点说明、鉴定站进度口径（映射 17 态至 6 段）", "edu", ["toc_query_progress", "tob_query_student_progress"]),
        ("报名材料", "消操中级/注安等工种报名材料清单、审核要点、补交规则", "edu", ["toc_query_material", "tob_query_missing_batch"]),
        ("约课排课", "课程预约、排课、签到和待复核规则", "edu", ["toc_booking", "tob_query_checkin"]),
        ("发票开票", "发票申请、抬头、税号与开票流程规则", "fin", ["toc_invoice", "tob_query_finance"]),
        ("订单财务", "订单、收款、交付与财务只读查询口径", "fin", ["tob_query_finance", "tob_gen_summary"]),
        ("课程FAQ", "课程学习、服务范围和常见问题知识", "edu", ["toc_faq"]),
        ("考试政策", "考试报名、准考、成绩与证书政策", "edu", ["toc_faq"]),
        ("退款政策", "退款、退费、费用与合同规则，仅供人工处理参考", "fin", ["escalate_refund_contract"]),
    ]
    table = sa.table(
        "ai_knowledge_sources",
        sa.column("biz_category"), sa.column("scope_description"), sa.column("isolation_mode"), sa.column("hard_rule_first"),
        sa.column("match_score_threshold"), sa.column("top_k"), sa.column("escalation_group"), sa.column("related_intents", sa.JSON()),
        sa.column("enabled"), sa.column("sort_order"), sa.column("created_by"), sa.column("updated_by"),
    )
    values = [
        dict(biz_category=row[0], scope_description=row[1], isolation_mode="SUBJECT", hard_rule_first=True,
             match_score_threshold=60, top_k=3, escalation_group=row[2], related_intents=row[3], enabled=True,
             sort_order=index, created_by=1, updated_by=1)
        for index, row in enumerate(rows, 1)
    ]
    connection.execute(postgresql.insert(table).values(values).on_conflict_do_nothing(index_elements=["biz_category"]))


def _permission_id(connection, code: str) -> int | None:
    """Return one active permission id by code."""
    return connection.execute(sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"), {"code": code}).scalar_one_or_none()


def _seed_permissions(connection) -> None:
    """Align the permission tree with the new AI assistant sidebar menu."""
    rows = [
        ("ai-assistant:menu", "AI 助理", "MENU", None, "AiAssistant", None, 60),
        ("ai-assistant:config:menu", "意图与知识配置", "MENU", "/ai-assistant/config", "AiAssistantConfig", "ai-assistant:menu", 1),
        ("ai-assistant:config:view", "查看意图与知识配置", "BUTTON", None, None, "ai-assistant:config:menu", 1),
        ("ai-assistant:config:create", "新增AI意图", "BUTTON", None, None, "ai-assistant:config:menu", 2),
        ("ai-assistant:config:update", "修改意图与知识配置", "BUTTON", None, None, "ai-assistant:config:menu", 3),
    ]
    for code, name, permission_type, path, route_name, parent_code, sort in rows:
        parent_id = _permission_id(connection, parent_code) if parent_code else None
        permission_id = _permission_id(connection, code)
        if permission_id is None:
            permission_id = connection.execute(
                sa.text("""
                    INSERT INTO unified_permissions (
                        parent_id, type, code, name, path, route_name, sort, status,
                        is_deleted, created_by, updated_by
                    ) VALUES (
                        :parent_id, :type, :code, :name, :path, :route_name, :sort,
                        'ACTIVE', false, 1, 1
                    ) RETURNING id
                """),
                {"parent_id": parent_id, "type": permission_type, "code": code, "name": name, "path": path, "route_name": route_name, "sort": sort},
            ).scalar_one()
        else:
            connection.execute(
                sa.text("""
                    UPDATE unified_permissions
                    SET parent_id=:parent_id, type=:type, name=:name, path=:path,
                        route_name=:route_name, sort=:sort, status='ACTIVE',
                        is_deleted=false, updated_by=1
                    WHERE id=:permission_id
                """),
                {"parent_id": parent_id, "type": permission_type, "name": name, "path": path, "route_name": route_name, "sort": sort, "permission_id": permission_id},
            )

    source_id = _permission_id(connection, "auth:permission")
    if source_id is None:
        return
    for code, *_ in rows:
        permission_id = _permission_id(connection, code)
        connection.execute(
            sa.text("""
                INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                SELECT role_id, :permission_id, 1
                FROM unified_role_permissions
                WHERE permission_id = :source_id
                ON CONFLICT (role_id, permission_id) DO NOTHING
            """),
            {"permission_id": permission_id, "source_id": source_id},
        )


def upgrade() -> None:
    """Create AI assistant configuration structures, seeds, and permissions idempotently."""
    _ensure_table("ai_intent_configs", _intent_columns(), "uq_ai_intent_configs_intent_code", "intent_code")
    _ensure_table("ai_action_whitelists", _action_columns(), "uq_ai_action_whitelists_action_code", "action_code")
    _ensure_table("ai_knowledge_sources", _knowledge_columns(), "uq_ai_knowledge_sources_biz_category", "biz_category")
    for table_name, indexes in {
        "ai_intent_configs": [("ix_ai_intent_configs_applicable_line", ["applicable_line"]), ("ix_ai_intent_configs_risk_level", ["risk_level"]), ("ix_ai_intent_configs_enabled", ["enabled"])],
        "ai_action_whitelists": [("ix_ai_action_whitelists_action_type", ["action_type"]), ("ix_ai_action_whitelists_risk_level", ["risk_level"]), ("ix_ai_action_whitelists_enabled", ["enabled"])],
        "ai_knowledge_sources": [("ix_ai_knowledge_sources_enabled", ["enabled"])],
    }.items():
        for index_name, columns in indexes:
            _ensure_index(table_name, index_name, columns)
    connection = op.get_bind()
    _seed_actions(connection)
    _seed_intents(connection)
    _seed_knowledge_sources(connection)
    connection.execute(
        sa.text("""
            INSERT INTO system_configs (
                config_key, config_value, config_name, status, is_encrypted,
                created_by, updated_by, remark
            ) VALUES (
                'ai_assistant.global_thresholds',
                :config_value,
                'AI助理全局阈值', 'ACTIVE', false, 1, 1, '意图与知识配置页维护'
            ) ON CONFLICT (config_key) DO NOTHING
        """),
        {
            "config_value": '{"autoThreshold":80,"humanThreshold":60,"matchScoreThreshold":60,"topK":3,"disclaimer":"AI 回复仅供参考，涉及退款/费用等会转人工客服处理。"}'
        },
    )
    _seed_permissions(connection)


def downgrade() -> None:
    """Remove the AI assistant configuration tables and disable seeded permissions."""
    connection = op.get_bind()
    permission_ids = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code LIKE 'ai-assistant:%'")
    ).scalars().all()
    if permission_ids:
        connection.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id = ANY(:ids)"), {"ids": permission_ids})
        connection.execute(sa.text("UPDATE unified_permissions SET status='DISABLED', is_deleted=true WHERE id = ANY(:ids)"), {"ids": permission_ids})
    connection.execute(sa.text("DELETE FROM system_configs WHERE config_key = 'ai_assistant.global_thresholds'"))
    inspector = sa.inspect(connection)
    for table_name in ["ai_knowledge_sources", "ai_intent_configs", "ai_action_whitelists"]:
        if table_name in inspector.get_table_names():
            op.drop_table(table_name)
