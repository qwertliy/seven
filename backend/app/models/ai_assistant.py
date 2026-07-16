from sqlalchemy import Boolean, Integer, JSON, String, Text, UniqueConstraint, false, true
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import AuditMixin, Base


class AiIntentConfig(AuditMixin, Base):
    """Store one AI assistant intent routing configuration."""

    __tablename__ = "ai_intent_configs"
    __table_args__ = (
        UniqueConstraint("intent_code", name="uq_ai_intent_configs_intent_code"),
        {"comment": "AI助理意图配置表"},
    )

    intent_code: Mapped[str] = mapped_column(String(128), nullable=False, comment="意图编码")
    intent_name: Mapped[str] = mapped_column(String(128), nullable=False, comment="意图名称")
    applicable_line: Mapped[str] = mapped_column(String(16), nullable=False, index=True, comment="适用线路")
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False, index=True, comment="风险等级")
    requires_confirmation: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False, comment="是否需要人工确认")
    force_escalate: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False, comment="是否强制转人工")
    auto_threshold: Mapped[int] = mapped_column(Integer, default=80, nullable=False, comment="自动执行置信度阈值")
    human_threshold: Mapped[int] = mapped_column(Integer, default=60, nullable=False, comment="转人工置信度阈值")
    escalation_group: Mapped[str] = mapped_column(String(32), nullable=False, comment="转人工目标组")
    bound_actions: Mapped[list] = mapped_column(JSON, default=list, nullable=False, comment="绑定动作编码列表")
    knowledge_scopes: Mapped[list] = mapped_column(JSON, default=list, nullable=False, comment="知识库范围列表")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False, index=True, comment="是否启用")
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="排序值")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")


class AiActionWhitelist(AuditMixin, Base):
    """Store one action that the AI assistant may propose or execute."""

    __tablename__ = "ai_action_whitelists"
    __table_args__ = (
        UniqueConstraint("action_code", name="uq_ai_action_whitelists_action_code"),
        {"comment": "AI助理动作白名单表"},
    )

    action_code: Mapped[str] = mapped_column(String(128), nullable=False, comment="动作编码")
    action_name: Mapped[str] = mapped_column(String(128), nullable=False, comment="动作名称")
    target_type: Mapped[str] = mapped_column(String(64), nullable=False, comment="目标对象类型")
    action_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True, comment="动作类型")
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False, index=True, comment="风险等级")
    requires_confirmation: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False, comment="是否需要人工确认")
    direct_execute: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False, comment="是否允许直接执行")
    execution_role: Mapped[str] = mapped_column(String(255), nullable=False, comment="可执行或确认角色")
    endpoint: Mapped[str | None] = mapped_column(String(500), comment="底层接口或执行说明")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False, index=True, comment="是否启用")
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="排序值")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")


class AiKnowledgeSource(AuditMixin, Base):
    """Store one searchable AI assistant knowledge category."""

    __tablename__ = "ai_knowledge_sources"
    __table_args__ = (
        UniqueConstraint("biz_category", name="uq_ai_knowledge_sources_biz_category"),
        {"comment": "AI助理知识源范围配置表"},
    )

    biz_category: Mapped[str] = mapped_column(String(128), nullable=False, comment="知识业务分类")
    scope_description: Mapped[str] = mapped_column(Text, nullable=False, comment="知识范围说明")
    isolation_mode: Mapped[str] = mapped_column(String(32), nullable=False, comment="主体隔离模式")
    hard_rule_first: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False, comment="是否硬规则优先")
    match_score_threshold: Mapped[int] = mapped_column(Integer, default=60, nullable=False, comment="知识匹配最低分")
    top_k: Mapped[int] = mapped_column(Integer, default=3, nullable=False, comment="默认检索条数")
    escalation_group: Mapped[str] = mapped_column(String(32), nullable=False, comment="低置信转人工目标组")
    related_intents: Mapped[list] = mapped_column(JSON, default=list, nullable=False, comment="关联意图编码列表")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true(), nullable=False, index=True, comment="是否启用")
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False, comment="排序值")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")
