"""add c-end crm lead customer follow modules

Revision ID: 20260427_0015
Revises: 20260426_0014
Create Date: 2026-04-27 10:00:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260427_0015"
down_revision = "20260426_0014"
branch_labels = None
depends_on = None


C_CRM_PERMISSIONS = [
    ("crm:c-lead", "C端线索", "MENU", None, None, None, 11),
    ("crm:c-lead:list", "线索列表", "MENU", "/crm/leads", "CrmCLeadList", "crm:c-lead", 1),
    ("crm:c-lead:pool", "公海池", "MENU", "/crm/lead-pool", "CrmCLeadPool", "crm:c-lead", 2),
    (
        "crm:c-lead:assign-manage",
        "分配管理",
        "MENU",
        "/crm/lead-assignments",
        "CrmCLeadAssignments",
        "crm:c-lead",
        3,
    ),
    ("crm:c-customer", "客户跟进", "MENU", None, None, None, 12),
    ("crm:c-customer:list", "客户列表", "MENU", "/crm/customers", "CrmCCustomerList", "crm:c-customer", 1),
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
    ("crm:c-deal:list", "成交列表", "MENU", "/crm/deals", "CrmCDealList", "crm:c-deal", 1),
    ("crm:c-contract:list", "合同管理", "MENU", "/crm/c-contracts", "CrmCContractList", "crm:c-deal", 2),
    ("crm:c-payment:list", "收款记录", "MENU", "/crm/c-payments", "CrmCPaymentList", "crm:c-deal", 3),
    ("settings:crm-lead-rule", "系统设置", "MENU", "/settings", "SystemSettings", None, 52),
    ("settings:field", "数据字典", "MENU", "/settings?tab=dictionary", "SystemDictionary", "settings:crm-lead-rule", 53),
    ("crm:c-lead:create", "新建线索", "BUTTON", None, None, "crm:c-lead:list", 1),
    ("crm:c-lead:update", "编辑线索", "BUTTON", None, None, "crm:c-lead:list", 2),
    ("crm:c-lead:import", "导入线索", "BUTTON", None, None, "crm:c-lead:list", 3),
    ("crm:c-lead:export", "导出线索", "BUTTON", None, None, "crm:c-lead:list", 4),
    ("crm:c-lead:assign", "分配线索", "BUTTON", None, None, "crm:c-lead:assign-manage", 1),
    ("crm:c-lead:claim", "领取线索", "BUTTON", None, None, "crm:c-lead:pool", 1),
    ("crm:c-lead:release", "退回公海", "BUTTON", None, None, "crm:c-lead:list", 5),
    ("crm:c-lead:follow", "新增跟进", "BUTTON", None, None, "crm:c-lead:list", 6),
    ("crm:c-customer:create", "新建客户", "BUTTON", None, None, "crm:c-customer:list", 1),
    ("crm:c-customer:update", "编辑客户", "BUTTON", None, None, "crm:c-customer:list", 2),
    ("crm:c-customer:import", "导入客户", "BUTTON", None, None, "crm:c-customer:list", 3),
    ("crm:c-customer:export", "导出客户", "BUTTON", None, None, "crm:c-customer:list", 4),
    ("crm:c-customer:follow", "新增跟进", "BUTTON", None, None, "crm:c-customer:list", 5),
    ("crm:c-deal:create", "确认成交", "BUTTON", None, None, "crm:c-deal:list", 1),
    ("crm:c-deal:export", "导出成交", "BUTTON", None, None, "crm:c-deal:list", 2),
    ("crm:c-contract:submit-approval", "提交审批", "BUTTON", None, None, "crm:c-contract:list", 1),
    ("crm:c-contract:sign", "电子签署", "BUTTON", None, None, "crm:c-contract:list", 2),
    ("crm:c-contract:template", "查看合同模板", "BUTTON", None, None, "crm:c-contract:list", 3),
    ("crm:c-contract:template:update", "编辑合同模板", "BUTTON", None, None, "crm:c-contract:list", 4),
    ("crm:c-payment:create", "登记收款", "BUTTON", None, None, "crm:c-payment:list", 1),
    ("crm:c-payment:export", "导出收款", "BUTTON", None, None, "crm:c-payment:list", 2),
    ("settings:crm-lead-rule:update", "编辑线索规则", "BUTTON", None, None, "settings:crm-lead-rule", 1),
    ("settings:field:create", "新增字段", "BUTTON", None, None, "settings:field", 1),
    ("settings:field:update", "编辑字段", "BUTTON", None, None, "settings:field", 2),
    ("settings:field-option:create", "新增字段选项", "BUTTON", None, None, "settings:field", 3),
    ("settings:field-option:update", "编辑字段选项", "BUTTON", None, None, "settings:field", 4),
]


def _table_exists(connection, table_name: str) -> bool:
    """Return whether the target table exists."""
    inspector = sa.inspect(connection)
    return table_name in inspector.get_table_names(schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether the target column exists."""
    inspector = sa.inspect(connection)
    return column_name in {
        column["name"] for column in inspector.get_columns(table_name, schema="public")
    }


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether the target index exists."""
    inspector = sa.inspect(connection)
    return index_name in {
        index["name"] for index in inspector.get_indexes(table_name, schema="public")
    }


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Fetch a non-deleted permission id by code."""
    if code is None:
        return None
    return connection.execute(
        sa.text(
            """
            SELECT id
            FROM unified_permissions
            WHERE code = :code AND is_deleted = FALSE
            """
        ),
        {"code": code},
    ).scalar_one_or_none()


def _add_columns(connection, table_name: str, columns: list[tuple[str, sa.Column]]) -> None:
    """Add missing columns to one table."""
    for column_name, column in columns:
        if not _column_exists(connection, table_name, column_name):
            op.add_column(table_name, column)


def _seed_permissions(connection) -> None:
    """Seed C-end CRM and settings permissions."""
    super_admin_role_id = connection.execute(
        sa.text(
            """
            SELECT id
            FROM unified_roles
            WHERE code = 'SUPER_ADMIN' AND is_deleted = FALSE
            LIMIT 1
            """
        )
    ).scalar_one_or_none()

    for code, name, permission_type, path, route_name, parent_code, sort in C_CRM_PERMISSIONS:
        parent_id = _permission_id_by_code(connection, parent_code)
        existing_id = _permission_id_by_code(connection, code)
        payload = {
            "code": code,
            "name": name,
            "type": permission_type,
            "path": path,
            "route_name": route_name,
            "parent_id": parent_id,
            "sort": sort,
        }
        if existing_id is None:
            permission_id = connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_permissions (
                        parent_id, type, code, name, path, route_name, sort,
                        status, is_deleted, created_by, updated_by
                    )
                    VALUES (
                        :parent_id, :type, :code, :name, :path, :route_name, :sort,
                        'ACTIVE', FALSE, 1, 1
                    )
                    RETURNING id
                    """
                ),
                payload,
            ).scalar_one()
        else:
            payload["id"] = existing_id
            connection.execute(
                sa.text(
                    """
                    UPDATE unified_permissions
                    SET parent_id = :parent_id,
                        type = :type,
                        name = :name,
                        path = :path,
                        route_name = :route_name,
                        sort = :sort,
                        status = 'ACTIVE',
                        is_deleted = FALSE,
                        updated_by = 1
                    WHERE id = :id
                    """
                ),
                payload,
            )
            permission_id = existing_id

        if super_admin_role_id is not None:
            connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                    VALUES (:role_id, :permission_id, 1)
                    ON CONFLICT (role_id, permission_id) DO NOTHING
                    """
                ),
                {"role_id": super_admin_role_id, "permission_id": permission_id},
            )


def upgrade() -> None:
    """Add C-end CRM fields, settings tables and permissions."""
    connection = op.get_bind()

    _add_columns(
        connection,
        "customers",
        [
            ("sex", sa.Column("sex", sa.String(length=16), nullable=True)),
            ("age", sa.Column("age", sa.Integer(), nullable=True)),
            ("wechat", sa.Column("wechat", sa.String(length=100), nullable=True)),
            ("city", sa.Column("city", sa.String(length=100), nullable=True)),
            ("phone_location", sa.Column("phone_location", sa.String(length=100), nullable=True)),
            ("address", sa.Column("address", sa.String(length=500), nullable=True)),
            ("qq", sa.Column("qq", sa.String(length=32), nullable=True)),
            ("email", sa.Column("email", sa.String(length=128), nullable=True)),
            ("company_name", sa.Column("company_name", sa.String(length=200), nullable=True)),
            ("education", sa.Column("education", sa.String(length=64), nullable=True)),
            ("lifecycle_stage", sa.Column("lifecycle_stage", sa.String(length=64), nullable=True)),
            ("tags", sa.Column("tags", sa.JSON(), nullable=True)),
            ("last_follow_time", sa.Column("last_follow_time", sa.String(length=64), nullable=True)),
            ("next_follow_time", sa.Column("next_follow_time", sa.String(length=64), nullable=True)),
        ],
    )
    if not _index_exists(connection, "customers", "ix_customers_phone"):
        op.create_index("ix_customers_phone", "customers", ["phone"], unique=False)
    if not _index_exists(connection, "customers", "ix_customers_owner_id"):
        op.create_index("ix_customers_owner_id", "customers", ["owner_id"], unique=False)
    if not _index_exists(connection, "customers", "ix_customers_next_follow_time"):
        op.create_index("ix_customers_next_follow_time", "customers", ["next_follow_time"], unique=False)

    _add_columns(
        connection,
        "leads",
        [
            ("sex", sa.Column("sex", sa.String(length=16), nullable=True)),
            ("age", sa.Column("age", sa.Integer(), nullable=True)),
            ("education", sa.Column("education", sa.String(length=64), nullable=True)),
            ("wechat", sa.Column("wechat", sa.String(length=100), nullable=True)),
            ("customer_type", sa.Column("customer_type", sa.String(length=64), nullable=True)),
            ("city", sa.Column("city", sa.String(length=100), nullable=True)),
            ("phone_location", sa.Column("phone_location", sa.String(length=100), nullable=True)),
            ("address", sa.Column("address", sa.String(length=500), nullable=True)),
            ("qq", sa.Column("qq", sa.String(length=32), nullable=True)),
            ("email", sa.Column("email", sa.String(length=128), nullable=True)),
            ("company_name", sa.Column("company_name", sa.String(length=200), nullable=True)),
            ("profession", sa.Column("profession", sa.String(length=255), nullable=True)),
            ("clue_level", sa.Column("clue_level", sa.String(length=64), nullable=True)),
            ("channel", sa.Column("channel", sa.String(length=64), nullable=True)),
            ("channel_detail", sa.Column("channel_detail", sa.String(length=128), nullable=True)),
            ("stage", sa.Column("stage", sa.String(length=64), nullable=True)),
            ("assign_status", sa.Column("assign_status", sa.String(length=32), nullable=True)),
            ("assign_count", sa.Column("assign_count", sa.Integer(), nullable=False, server_default="0")),
            ("assign_time", sa.Column("assign_time", sa.String(length=64), nullable=True)),
            ("intention_level", sa.Column("intention_level", sa.Integer(), nullable=True)),
            ("in_public_pool", sa.Column("in_public_pool", sa.Boolean(), nullable=False, server_default=sa.false())),
            ("pool_method", sa.Column("pool_method", sa.String(length=64), nullable=True)),
            ("last_pool_time", sa.Column("last_pool_time", sa.String(length=64), nullable=True)),
            ("return_reason", sa.Column("return_reason", sa.Text(), nullable=True)),
            ("receive_count", sa.Column("receive_count", sa.Integer(), nullable=False, server_default="0")),
            ("recycle_count", sa.Column("recycle_count", sa.Integer(), nullable=False, server_default="0")),
            ("conversion_status", sa.Column("conversion_status", sa.String(length=32), nullable=True)),
            ("follow_count", sa.Column("follow_count", sa.Integer(), nullable=False, server_default="0")),
            ("call_status", sa.Column("call_status", sa.String(length=32), nullable=True)),
            ("latest_owner_id", sa.Column("latest_owner_id", sa.Integer(), nullable=True)),
            ("media_source", sa.Column("media_source", sa.String(length=128), nullable=True)),
            ("import_mark", sa.Column("import_mark", sa.String(length=255), nullable=True)),
            ("tags", sa.Column("tags", sa.JSON(), nullable=True)),
            ("ad_info", sa.Column("ad_info", sa.JSON(), nullable=True)),
            ("last_follow_time", sa.Column("last_follow_time", sa.String(length=64), nullable=True)),
            ("next_follow_time", sa.Column("next_follow_time", sa.String(length=64), nullable=True)),
            ("converted_customer_id", sa.Column("converted_customer_id", sa.Integer(), nullable=True)),
            ("converted_at", sa.Column("converted_at", sa.String(length=64), nullable=True)),
        ],
    )
    for index_name, columns in [
        ("ix_leads_owner_id", ["owner_id"]),
        ("ix_leads_channel", ["channel"]),
        ("ix_leads_stage", ["stage"]),
        ("ix_leads_in_public_pool", ["in_public_pool"]),
        ("ix_leads_next_follow_time", ["next_follow_time"]),
    ]:
        if not _index_exists(connection, "leads", index_name):
            op.create_index(index_name, "leads", columns, unique=False)

    if not _table_exists(connection, "lead_assignment_records"):
        op.create_table(
            "lead_assignment_records",
            sa.Column("legacy_id", sa.Integer(), nullable=True),
            sa.Column("lead_id", sa.Integer(), nullable=False),
            sa.Column("action_type", sa.String(length=32), nullable=False),
            sa.Column("from_owner_id", sa.Integer(), nullable=True),
            sa.Column("to_owner_id", sa.Integer(), nullable=True),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column("content", sa.Text(), nullable=True),
            sa.Column("operator_id", sa.Integer(), nullable=True),
            sa.Column("operator_name", sa.String(length=128), nullable=True),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["lead_id"], ["leads.id"]),
        )
        op.create_index("ix_lead_assignment_records_legacy_id", "lead_assignment_records", ["legacy_id"])
        op.create_index("ix_lead_assignment_records_lead_id", "lead_assignment_records", ["lead_id"])
        op.create_index("ix_lead_assignment_records_action_type", "lead_assignment_records", ["action_type"])

    if not _table_exists(connection, "field_definitions"):
        op.create_table(
            "field_definitions",
            sa.Column("field_code", sa.String(length=64), nullable=False),
            sa.Column("field_name", sa.String(length=128), nullable=False),
            sa.Column("biz_type", sa.String(length=64), nullable=False, server_default="crm_c"),
            sa.Column("source_type", sa.String(length=32), nullable=False, server_default="manual"),
            sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("field_code", name="uq_field_definitions_field_code"),
        )

    if not _table_exists(connection, "field_options"):
        op.create_table(
            "field_options",
            sa.Column("field_definition_id", sa.Integer(), nullable=False),
            sa.Column("legacy_id", sa.Integer(), nullable=True),
            sa.Column("option_value", sa.String(length=128), nullable=False),
            sa.Column("option_label", sa.String(length=128), nullable=False),
            sa.Column("color", sa.String(length=32), nullable=True),
            sa.Column("extra", sa.JSON(), nullable=True),
            sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["field_definition_id"], ["field_definitions.id"]),
            sa.UniqueConstraint("field_definition_id", "option_value", name="uq_field_options_definition_value"),
        )
        op.create_index("ix_field_options_field_definition_id", "field_options", ["field_definition_id"])
        op.create_index("ix_field_options_legacy_id", "field_options", ["legacy_id"])

    if not _table_exists(connection, "crm_lead_rules"):
        op.create_table(
            "crm_lead_rules",
            sa.Column("rule_key", sa.String(length=64), nullable=False, server_default="GLOBAL"),
            sa.Column("auto_assign_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("auto_assign_strategy", sa.String(length=32), nullable=False, server_default="ROUND_ROBIN"),
            sa.Column("recycle_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("no_follow_recycle_days", sa.Integer(), nullable=False, server_default="7"),
            sa.Column("no_follow_recycle_reason", sa.String(length=128), nullable=True),
            sa.Column("max_claim_per_day", sa.Integer(), nullable=False, server_default="20"),
            sa.Column("max_owned_leads", sa.Integer(), nullable=False, server_default="200"),
            sa.Column("claim_cooldown_minutes", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("notify_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("notify_before_minutes", sa.Integer(), nullable=False, server_default="30"),
            sa.Column("settings", sa.JSON(), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("rule_key"),
        )
    connection.execute(
        sa.text(
            """
            INSERT INTO crm_lead_rules (
                rule_key, auto_assign_enabled, auto_assign_strategy, recycle_enabled,
                no_follow_recycle_days, no_follow_recycle_reason, max_claim_per_day,
                max_owned_leads, claim_cooldown_minutes, notify_enabled, notify_before_minutes,
                status, created_by, updated_by
            )
            VALUES (
                'GLOBAL', FALSE, 'ROUND_ROBIN', TRUE, 7, '超期未跟进自动回收',
                20, 200, 0, TRUE, 30, 'ACTIVE', 1, 1
            )
            ON CONFLICT (rule_key) DO NOTHING
            """
        )
    )

    if not _table_exists(connection, "c_contract_templates"):
        op.create_table(
            "c_contract_templates",
            sa.Column("template_code", sa.String(length=64), nullable=False),
            sa.Column("template_name", sa.String(length=128), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint("template_code"),
        )

    if not _table_exists(connection, "c_orders"):
        op.create_table(
            "c_orders",
            sa.Column("order_no", sa.String(length=64), nullable=False),
            sa.Column("customer_id", sa.Integer(), nullable=False),
            sa.Column("lead_id", sa.Integer(), nullable=True),
            sa.Column("owner_id", sa.Integer(), nullable=True),
            sa.Column("customer_name", sa.String(length=128), nullable=False),
            sa.Column("phone", sa.String(length=32), nullable=True),
            sa.Column("product_name", sa.String(length=200), nullable=False),
            sa.Column("course_name", sa.String(length=200), nullable=True),
            sa.Column("certificate_type", sa.String(length=128), nullable=True),
            sa.Column("amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("paid_amount", sa.Numeric(18, 2), nullable=False, server_default="0"),
            sa.Column("payment_status", sa.String(length=32), nullable=False, server_default="UNPAID"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="PENDING_PAY"),
            sa.Column("source_type", sa.String(length=32), nullable=True),
            sa.Column("source_id", sa.Integer(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["customer_id"], ["customers.id"]),
            sa.ForeignKeyConstraint(["lead_id"], ["leads.id"]),
            sa.UniqueConstraint("order_no"),
        )
        op.create_index("ix_c_orders_customer_id", "c_orders", ["customer_id"])
        op.create_index("ix_c_orders_lead_id", "c_orders", ["lead_id"])
        op.create_index("ix_c_orders_owner_id", "c_orders", ["owner_id"])
        op.create_index("ix_c_orders_phone", "c_orders", ["phone"])

    if not _table_exists(connection, "c_contracts"):
        op.create_table(
            "c_contracts",
            sa.Column("contract_no", sa.String(length=64), nullable=False),
            sa.Column("contract_name", sa.String(length=200), nullable=False),
            sa.Column("order_id", sa.Integer(), nullable=False),
            sa.Column("customer_id", sa.Integer(), nullable=False),
            sa.Column("lead_id", sa.Integer(), nullable=True),
            sa.Column("template_id", sa.Integer(), nullable=True),
            sa.Column("owner_id", sa.Integer(), nullable=True),
            sa.Column("amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("standard_amount", sa.Numeric(18, 2), nullable=True),
            sa.Column("has_special_terms", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("special_terms", sa.Text(), nullable=True),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("sign_method", sa.String(length=32), nullable=False, server_default="E_SIGN"),
            sa.Column("sign_status", sa.String(length=32), nullable=False, server_default="UNSIGNED"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="DRAFT"),
            sa.Column("approved_at", sa.String(length=64), nullable=True),
            sa.Column("signed_at", sa.String(length=64), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
            sa.ForeignKeyConstraint(["customer_id"], ["customers.id"]),
            sa.ForeignKeyConstraint(["lead_id"], ["leads.id"]),
            sa.ForeignKeyConstraint(["template_id"], ["c_contract_templates.id"]),
            sa.UniqueConstraint("contract_no"),
        )
        op.create_index("ix_c_contracts_order_id", "c_contracts", ["order_id"])
        op.create_index("ix_c_contracts_customer_id", "c_contracts", ["customer_id"])
        op.create_index("ix_c_contracts_lead_id", "c_contracts", ["lead_id"])
        op.create_index("ix_c_contracts_owner_id", "c_contracts", ["owner_id"])

    if not _table_exists(connection, "c_payment_records"):
        op.create_table(
            "c_payment_records",
            sa.Column("payment_no", sa.String(length=64), nullable=False),
            sa.Column("order_id", sa.Integer(), nullable=False),
            sa.Column("customer_id", sa.Integer(), nullable=False),
            sa.Column("contract_id", sa.Integer(), nullable=True),
            sa.Column("owner_id", sa.Integer(), nullable=True),
            sa.Column("amount", sa.Numeric(18, 2), nullable=False),
            sa.Column("pay_method", sa.String(length=32), nullable=True),
            sa.Column("transaction_no", sa.String(length=128), nullable=True),
            sa.Column("paid_at", sa.String(length=64), nullable=True),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="PAID"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["order_id"], ["c_orders.id"]),
            sa.ForeignKeyConstraint(["customer_id"], ["customers.id"]),
            sa.ForeignKeyConstraint(["contract_id"], ["c_contracts.id"]),
            sa.UniqueConstraint("payment_no"),
        )
        op.create_index("ix_c_payment_records_order_id", "c_payment_records", ["order_id"])
        op.create_index("ix_c_payment_records_customer_id", "c_payment_records", ["customer_id"])
        op.create_index("ix_c_payment_records_contract_id", "c_payment_records", ["contract_id"])
        op.create_index("ix_c_payment_records_owner_id", "c_payment_records", ["owner_id"])

    _seed_permissions(connection)


def downgrade() -> None:
    """Remove C-end CRM settings and permissions."""
    connection = op.get_bind()
    for code, *_ in reversed(C_CRM_PERMISSIONS):
        permission_id = _permission_id_by_code(connection, code)
        if permission_id is None:
            continue
        connection.execute(
            sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"),
            {"permission_id": permission_id},
        )
        connection.execute(
            sa.text("DELETE FROM unified_permissions WHERE id = :permission_id"),
            {"permission_id": permission_id},
        )

    for table_name in ["c_payment_records", "c_contracts", "c_orders", "c_contract_templates", "crm_lead_rules", "field_options", "field_definitions", "lead_assignment_records"]:
        if _table_exists(connection, table_name):
            op.drop_table(table_name)
