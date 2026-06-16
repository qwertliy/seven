"""add b-end crm core tables and permissions

Revision ID: 20260420_0007
Revises: 20260420_0006
Create Date: 2026-04-20 19:10:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260420_0007"
down_revision = "20260420_0006"
branch_labels = None
depends_on = None


CRM_PERMISSIONS = [
    ("crm:b-enterprise", "B端企业", "MENU", None, None, None, 15),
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
    ("crm:follow:create", "新增跟进", "BUTTON", None, None, "crm:b-enterprise", 10),
]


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


def _table_exists(connection, table_name: str) -> bool:
    """Return whether the target table already exists."""
    inspector = sa.inspect(connection)
    return table_name in inspector.get_table_names(schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether the target column already exists."""
    inspector = sa.inspect(connection)
    return column_name in {
        column["name"] for column in inspector.get_columns(table_name, schema="public")
    }


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether the target index already exists."""
    inspector = sa.inspect(connection)
    return index_name in {
        index["name"] for index in inspector.get_indexes(table_name, schema="public")
    }


def upgrade() -> None:
    """Create B-end CRM tables, extend enterprise fields, and seed permissions."""
    connection = op.get_bind()
    enterprise_columns = [
        ("unified_social_credit_code", sa.Column("unified_social_credit_code", sa.String(length=50), nullable=True)),
        ("industry", sa.Column("industry", sa.String(length=100), nullable=True)),
        ("company_size", sa.Column("company_size", sa.String(length=50), nullable=True)),
        ("annual_revenue", sa.Column("annual_revenue", sa.Numeric(15, 2), nullable=True)),
        ("province", sa.Column("province", sa.String(length=50), nullable=True)),
        ("city", sa.Column("city", sa.String(length=50), nullable=True)),
        ("address", sa.Column("address", sa.String(length=500), nullable=True)),
        ("website", sa.Column("website", sa.String(length=200), nullable=True)),
        ("customer_level", sa.Column("customer_level", sa.String(length=20), nullable=True)),
        ("lifecycle_stage", sa.Column("lifecycle_stage", sa.String(length=50), nullable=True)),
        ("primary_contact_id", sa.Column("primary_contact_id", sa.Integer(), nullable=True)),
        ("certifications", sa.Column("certifications", sa.JSON(), nullable=True)),
        ("service_demands", sa.Column("service_demands", sa.JSON(), nullable=True)),
        ("outsourcing_needs", sa.Column("outsourcing_needs", sa.JSON(), nullable=True)),
        ("customer_value_score", sa.Column("customer_value_score", sa.Numeric(5, 2), nullable=True)),
        ("potential_value_score", sa.Column("potential_value_score", sa.Numeric(5, 2), nullable=True)),
        (
            "active_contracts",
            sa.Column("active_contracts", sa.Integer(), nullable=False, server_default="0"),
        ),
        (
            "total_contract_value",
            sa.Column("total_contract_value", sa.Numeric(15, 2), nullable=False, server_default="0"),
        ),
        (
            "active_projects",
            sa.Column("active_projects", sa.Integer(), nullable=False, server_default="0"),
        ),
        (
            "total_trainees",
            sa.Column("total_trainees", sa.Integer(), nullable=False, server_default="0"),
        ),
    ]
    for column_name, column in enterprise_columns:
        if not _column_exists(connection, "enterprise_customers", column_name):
            op.add_column("enterprise_customers", column)

    if not _table_exists(connection, "contacts"):
        op.create_table(
            "contacts",
            sa.Column("enterprise_id", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(length=100), nullable=False),
            sa.Column("position", sa.String(length=100), nullable=True),
            sa.Column("department", sa.String(length=100), nullable=True),
            sa.Column("phone", sa.String(length=50), nullable=True),
            sa.Column("email", sa.String(length=100), nullable=True),
            sa.Column("wechat", sa.String(length=100), nullable=True),
            sa.Column("communication_preference", sa.String(length=50), nullable=True),
            sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("last_contact_time", sa.String(length=64), nullable=True),
            sa.Column("contact_frequency", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["enterprise_id"], ["enterprise_customers.id"]),
        )
        op.create_index("ix_contacts_enterprise_id", "contacts", ["enterprise_id"])

    if not _table_exists(connection, "opportunities"):
        op.create_table(
            "opportunities",
            sa.Column("legacy_id", sa.Integer(), nullable=True),
            sa.Column("opportunity_name", sa.String(length=200), nullable=False),
            sa.Column("enterprise_id", sa.Integer(), nullable=False),
            sa.Column("customer_id", sa.Integer(), nullable=True),
            sa.Column("owner_id", sa.Integer(), nullable=False),
            sa.Column("source", sa.String(length=100), nullable=True),
            sa.Column("opportunity_type", sa.String(length=50), nullable=True),
            sa.Column("certificate_type", sa.String(length=100), nullable=True),
            sa.Column("estimated_amount", sa.Numeric(15, 2), nullable=True),
            sa.Column("quote_amount", sa.Numeric(15, 2), nullable=True),
            sa.Column("estimated_people", sa.Integer(), nullable=True),
            sa.Column("probability", sa.Integer(), nullable=True),
            sa.Column("stage", sa.String(length=50), nullable=False, server_default="initial_contact"),
            sa.Column("stage_status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
            sa.Column("current_stage_entered_at", sa.String(length=64), nullable=True),
            sa.Column("expected_close_date", sa.String(length=32), nullable=True),
            sa.Column("need_bidding", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("bidding_status", sa.String(length=50), nullable=True),
            sa.Column("status", sa.String(length=50), nullable=False, server_default="ACTIVE"),
            sa.Column("win_at", sa.String(length=64), nullable=True),
            sa.Column("lost_at", sa.String(length=64), nullable=True),
            sa.Column("lost_reason", sa.Text(), nullable=True),
            sa.Column("competitor_name", sa.String(length=200), nullable=True),
            sa.Column("reactivatable", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("last_follow_time", sa.String(length=64), nullable=True),
            sa.Column("next_follow_time", sa.String(length=64), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["enterprise_id"], ["enterprise_customers.id"]),
        )
        op.create_index("ix_opportunities_legacy_id", "opportunities", ["legacy_id"])
        op.create_index("ix_opportunities_enterprise_id", "opportunities", ["enterprise_id"])
        op.create_index("ix_opportunities_owner_id", "opportunities", ["owner_id"])
        op.create_index("ix_opportunities_stage", "opportunities", ["stage"])

    if not _table_exists(connection, "projects"):
        op.create_table(
            "projects",
            sa.Column("project_name", sa.String(length=200), nullable=False),
            sa.Column("project_code", sa.String(length=50), nullable=True),
            sa.Column("enterprise_id", sa.Integer(), nullable=False),
            sa.Column("owner_id", sa.Integer(), nullable=False),
            sa.Column("project_type", sa.String(length=50), nullable=False),
            sa.Column("project_stage", sa.String(length=50), nullable=False, server_default="project_init"),
            sa.Column("stage_status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
            sa.Column("current_stage_entered_at", sa.String(length=64), nullable=True),
            sa.Column("status", sa.String(length=50), nullable=False, server_default="ACTIVE"),
            sa.Column("estimated_amount", sa.Numeric(15, 2), nullable=True),
            sa.Column("actual_amount", sa.Numeric(15, 2), nullable=True),
            sa.Column("service_types", sa.JSON(), nullable=True),
            sa.Column("estimated_people", sa.Integer(), nullable=True),
            sa.Column("actual_people", sa.Integer(), nullable=True),
            sa.Column("estimated_period", sa.String(length=100), nullable=True),
            sa.Column("start_date", sa.String(length=32), nullable=True),
            sa.Column("planned_end_date", sa.String(length=32), nullable=True),
            sa.Column("actual_end_date", sa.String(length=32), nullable=True),
            sa.Column("progress_percentage", sa.Numeric(5, 2), nullable=False, server_default="0"),
            sa.Column("budget", sa.Numeric(15, 2), nullable=True),
            sa.Column("actual_cost", sa.Numeric(15, 2), nullable=True),
            sa.Column("profit", sa.Numeric(15, 2), nullable=True),
            sa.Column("profit_rate", sa.Numeric(5, 2), nullable=True),
            sa.Column("team_members", sa.JSON(), nullable=True),
            sa.Column("milestones", sa.JSON(), nullable=True),
            sa.Column("deliverables", sa.JSON(), nullable=True),
            sa.Column("closure_summary", sa.Text(), nullable=True),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("last_follow_time", sa.String(length=64), nullable=True),
            sa.Column("next_follow_time", sa.String(length=64), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["enterprise_id"], ["enterprise_customers.id"]),
            sa.UniqueConstraint("project_code"),
        )
        op.create_index("ix_projects_enterprise_id", "projects", ["enterprise_id"])
        op.create_index("ix_projects_owner_id", "projects", ["owner_id"])
        op.create_index("ix_projects_project_stage", "projects", ["project_stage"])

    if not _table_exists(connection, "follow_records"):
        op.create_table(
            "follow_records",
            sa.Column("biz_type", sa.String(length=50), nullable=False),
            sa.Column("biz_id", sa.Integer(), nullable=False),
            sa.Column("stage_code", sa.String(length=50), nullable=True),
            sa.Column("record_type", sa.String(length=20), nullable=False, server_default="normal"),
            sa.Column("follow_way", sa.String(length=50), nullable=True),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("next_action", sa.Text(), nullable=True),
            sa.Column("next_follow_time", sa.String(length=64), nullable=True),
            sa.Column("attachments", sa.JSON(), nullable=True),
            sa.Column("from_stage", sa.String(length=50), nullable=True),
            sa.Column("to_stage", sa.String(length=50), nullable=True),
            sa.Column("created_by", sa.Integer(), nullable=False),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
        op.create_index("ix_follow_records_biz_type", "follow_records", ["biz_type"])
        op.create_index("ix_follow_records_biz_id", "follow_records", ["biz_id"])
        op.create_index("ix_follow_records_stage_code", "follow_records", ["stage_code"])

    if not _table_exists(connection, "opportunity_contacts"):
        op.create_table(
            "opportunity_contacts",
            sa.Column("opportunity_id", sa.Integer(), nullable=False),
            sa.Column("contact_id", sa.Integer(), nullable=False),
            sa.Column("role_type", sa.String(length=50), nullable=True),
            sa.Column("influence_level", sa.String(length=20), nullable=True),
            sa.Column("attitude", sa.String(length=20), nullable=True),
            sa.Column("relationship_level", sa.String(length=20), nullable=True),
            sa.Column("is_key_person", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("is_inside_source", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("last_contact_time", sa.String(length=64), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["contact_id"], ["contacts.id"]),
            sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"]),
        )
        op.create_index("ix_opportunity_contacts_opportunity_id", "opportunity_contacts", ["opportunity_id"])
        op.create_index("ix_opportunity_contacts_contact_id", "opportunity_contacts", ["contact_id"])

    if not _table_exists(connection, "opportunity_intelligence_records"):
        op.create_table(
            "opportunity_intelligence_records",
            sa.Column("opportunity_contact_id", sa.Integer(), nullable=False),
            sa.Column("opportunity_id", sa.Integer(), nullable=False),
            sa.Column("contact_id", sa.Integer(), nullable=False),
            sa.Column("intelligence_time", sa.String(length=64), nullable=True),
            sa.Column("intelligence_note", sa.Text(), nullable=False),
            sa.Column("source_type", sa.String(length=20), nullable=False, server_default="manual"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["opportunity_contact_id"], ["opportunity_contacts.id"]),
            sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"]),
            sa.ForeignKeyConstraint(["contact_id"], ["contacts.id"]),
        )
        op.create_index(
            "ix_opportunity_intelligence_records_opportunity_contact_id",
            "opportunity_intelligence_records",
            ["opportunity_contact_id"],
        )
        op.create_index(
            "ix_opportunity_intelligence_records_opportunity_id",
            "opportunity_intelligence_records",
            ["opportunity_id"],
        )
        op.create_index(
            "ix_opportunity_intelligence_records_contact_id",
            "opportunity_intelligence_records",
            ["contact_id"],
        )

    if not _table_exists(connection, "opportunity_project_relations"):
        op.create_table(
            "opportunity_project_relations",
            sa.Column("opportunity_id", sa.Integer(), nullable=False),
            sa.Column("project_id", sa.Integer(), nullable=False),
            sa.Column("relation_type", sa.String(length=20), nullable=False, server_default="derived"),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"]),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
            sa.UniqueConstraint("opportunity_id", "project_id", name="uq_opportunity_project_relations"),
        )
        op.create_index(
            "ix_opportunity_project_relations_opportunity_id",
            "opportunity_project_relations",
            ["opportunity_id"],
        )
        op.create_index(
            "ix_opportunity_project_relations_project_id",
            "opportunity_project_relations",
            ["project_id"],
        )

    if not _table_exists(connection, "opportunity_biddings"):
        op.create_table(
            "opportunity_biddings",
            sa.Column("opportunity_id", sa.Integer(), nullable=False),
            sa.Column("bidding_name", sa.String(length=200), nullable=False),
            sa.Column("tender_no", sa.String(length=100), nullable=True),
            sa.Column("bid_deadline", sa.String(length=32), nullable=True),
            sa.Column("bid_amount", sa.Numeric(15, 2), nullable=True),
            sa.Column("status", sa.String(length=50), nullable=False, server_default="PENDING"),
            sa.Column("result", sa.String(length=50), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"]),
        )
        op.create_index("ix_opportunity_biddings_opportunity_id", "opportunity_biddings", ["opportunity_id"])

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

    for code, name, permission_type, path, route_name, parent_code, sort in CRM_PERMISSIONS:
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


def downgrade() -> None:
    """Remove B-end CRM tables, enterprise extensions, and seeded permissions."""
    connection = op.get_bind()
    for code, *_ in reversed(CRM_PERMISSIONS):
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

    op.drop_index("ix_opportunity_biddings_opportunity_id", table_name="opportunity_biddings")
    op.drop_table("opportunity_biddings")

    op.drop_index("ix_opportunity_project_relations_project_id", table_name="opportunity_project_relations")
    op.drop_index(
        "ix_opportunity_project_relations_opportunity_id",
        table_name="opportunity_project_relations",
    )
    op.drop_table("opportunity_project_relations")

    op.drop_index("ix_opportunity_contacts_contact_id", table_name="opportunity_contacts")
    op.drop_index("ix_opportunity_contacts_opportunity_id", table_name="opportunity_contacts")
    op.drop_table("opportunity_contacts")

    op.drop_index("ix_follow_records_stage_code", table_name="follow_records")
    op.drop_index("ix_follow_records_biz_id", table_name="follow_records")
    op.drop_index("ix_follow_records_biz_type", table_name="follow_records")
    op.drop_table("follow_records")

    op.drop_index("ix_projects_project_stage", table_name="projects")
    op.drop_index("ix_projects_owner_id", table_name="projects")
    op.drop_index("ix_projects_enterprise_id", table_name="projects")
    op.drop_table("projects")

    op.drop_index("ix_opportunities_stage", table_name="opportunities")
    op.drop_index("ix_opportunities_owner_id", table_name="opportunities")
    op.drop_index("ix_opportunities_enterprise_id", table_name="opportunities")
    op.drop_index("ix_opportunities_legacy_id", table_name="opportunities")
    op.drop_table("opportunities")

    op.drop_index("ix_contacts_enterprise_id", table_name="contacts")
    op.drop_table("contacts")

    op.drop_column("enterprise_customers", "total_trainees")
    op.drop_column("enterprise_customers", "active_projects")
    op.drop_column("enterprise_customers", "total_contract_value")
    op.drop_column("enterprise_customers", "active_contracts")
    op.drop_column("enterprise_customers", "potential_value_score")
    op.drop_column("enterprise_customers", "customer_value_score")
    op.drop_column("enterprise_customers", "outsourcing_needs")
    op.drop_column("enterprise_customers", "service_demands")
    op.drop_column("enterprise_customers", "certifications")
    op.drop_column("enterprise_customers", "primary_contact_id")
    op.drop_column("enterprise_customers", "lifecycle_stage")
    op.drop_column("enterprise_customers", "customer_level")
    op.drop_column("enterprise_customers", "website")
    op.drop_column("enterprise_customers", "address")
    op.drop_column("enterprise_customers", "city")
    op.drop_column("enterprise_customers", "province")
    op.drop_column("enterprise_customers", "annual_revenue")
    op.drop_column("enterprise_customers", "company_size")
    op.drop_column("enterprise_customers", "industry")
    op.drop_column("enterprise_customers", "unified_social_credit_code")
