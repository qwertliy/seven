"""extend crm contracts and add bidding/contract permissions

Revision ID: 20260421_0008
Revises: 20260420_0007
Create Date: 2026-04-21 14:30:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260421_0008"
down_revision = "20260420_0007"
branch_labels = None
depends_on = None


CRM_EXTRA_PERMISSIONS = [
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
    ("crm:bidding:create", "新建招投标", "BUTTON", None, None, "crm:bidding", 1),
    ("crm:bidding:update", "编辑招投标", "BUTTON", None, None, "crm:bidding", 2),
    ("crm:bidding-library:create", "新增招标库", "BUTTON", None, None, "crm:bidding-library", 1),
    ("crm:bidding-library:update", "编辑招标库", "BUTTON", None, None, "crm:bidding-library", 2),
    ("crm:contract:create", "新建合同", "BUTTON", None, None, "crm:contract", 1),
    ("crm:contract:update", "编辑合同", "BUTTON", None, None, "crm:contract", 2),
    ("crm:contract:review", "审批合同", "BUTTON", None, None, "crm:contract", 3),
    ("crm:contract:download", "下载合同", "BUTTON", None, None, "crm:contract", 4),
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
    """Extend contracts and biddings, then seed permissions."""
    connection = op.get_bind()

    contract_columns = [
        ("contract_name", sa.Column("contract_name", sa.String(length=200), nullable=True)),
        ("contract_type", sa.Column("contract_type", sa.String(length=50), nullable=True)),
        ("enterprise_id", sa.Column("enterprise_id", sa.Integer(), nullable=True)),
        ("project_id", sa.Column("project_id", sa.Integer(), nullable=True)),
        ("paid_amount", sa.Column("paid_amount", sa.Numeric(18, 2), nullable=True)),
        ("currency", sa.Column("currency", sa.String(length=10), nullable=True, server_default="CNY")),
        ("sign_method", sa.Column("sign_method", sa.String(length=32), nullable=True)),
        ("start_date", sa.Column("start_date", sa.String(length=32), nullable=True)),
        ("end_date", sa.Column("end_date", sa.String(length=32), nullable=True)),
        ("auto_renew", sa.Column("auto_renew", sa.Boolean(), nullable=False, server_default=sa.false())),
        ("attachments", sa.Column("attachments", sa.JSON(), nullable=True)),
    ]
    for column_name, column in contract_columns:
        if not _column_exists(connection, "contracts", column_name):
            op.add_column("contracts", column)

    if _column_exists(connection, "contracts", "enterprise_id") and not _index_exists(
        connection, "contracts", op.f("ix_contracts_enterprise_id")
    ):
        op.create_index(op.f("ix_contracts_enterprise_id"), "contracts", ["enterprise_id"], unique=False)
    if _column_exists(connection, "contracts", "project_id") and not _index_exists(
        connection, "contracts", op.f("ix_contracts_project_id")
    ):
        op.create_index(op.f("ix_contracts_project_id"), "contracts", ["project_id"], unique=False)

    bidding_columns = [
        ("tender_company", sa.Column("tender_company", sa.String(length=200), nullable=True)),
        ("bidding_type", sa.Column("bidding_type", sa.String(length=50), nullable=True)),
        ("budget_amount", sa.Column("budget_amount", sa.Numeric(15, 2), nullable=True)),
    ]
    for column_name, column in bidding_columns:
        if not _column_exists(connection, "opportunity_biddings", column_name):
            op.add_column("opportunity_biddings", column)

    if "bidding_library" not in sa.inspect(connection).get_table_names(schema="public"):
        op.create_table(
            "bidding_library",
            sa.Column("enterprise_id", sa.Integer(), nullable=False),
            sa.Column("project_type", sa.String(length=50), nullable=False),
            sa.Column("bidding_cycle", sa.String(length=50), nullable=True),
            sa.Column("historical_bidding_months", sa.JSON(), nullable=True),
            sa.Column("last_bidding_date", sa.String(length=32), nullable=True),
            sa.Column("last_winner", sa.String(length=200), nullable=True),
            sa.Column("estimated_amount_range", sa.String(length=100), nullable=True),
            sa.Column("reminder_days_advance", sa.Integer(), nullable=False, server_default="30"),
            sa.Column("reminder_recipients", sa.JSON(), nullable=True),
            sa.Column("related_bids", sa.JSON(), nullable=True),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("updated_by", sa.Integer(), nullable=True),
            sa.Column("remark", sa.Text(), nullable=True),
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["enterprise_id"], ["enterprise_customers.id"]),
        )
        op.create_index("ix_bidding_library_enterprise_id", "bidding_library", ["enterprise_id"])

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

    for code, name, permission_type, path, route_name, parent_code, sort in CRM_EXTRA_PERMISSIONS:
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
    """Remove contract and bidding extensions."""
    connection = op.get_bind()
    for code, *_ in reversed(CRM_EXTRA_PERMISSIONS):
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

    if "bidding_library" in sa.inspect(connection).get_table_names(schema="public"):
        if _index_exists(connection, "bidding_library", "ix_bidding_library_enterprise_id"):
            op.drop_index("ix_bidding_library_enterprise_id", table_name="bidding_library")
        op.drop_table("bidding_library")

    if _column_exists(connection, "opportunity_biddings", "budget_amount"):
        op.drop_column("opportunity_biddings", "budget_amount")
    if _column_exists(connection, "opportunity_biddings", "bidding_type"):
        op.drop_column("opportunity_biddings", "bidding_type")
    if _column_exists(connection, "opportunity_biddings", "tender_company"):
        op.drop_column("opportunity_biddings", "tender_company")

    if _column_exists(connection, "contracts", "attachments"):
        op.drop_column("contracts", "attachments")
    if _column_exists(connection, "contracts", "auto_renew"):
        op.drop_column("contracts", "auto_renew")
    if _column_exists(connection, "contracts", "end_date"):
        op.drop_column("contracts", "end_date")
    if _column_exists(connection, "contracts", "start_date"):
        op.drop_column("contracts", "start_date")
    if _column_exists(connection, "contracts", "sign_method"):
        op.drop_column("contracts", "sign_method")
    if _column_exists(connection, "contracts", "currency"):
        op.drop_column("contracts", "currency")
    if _column_exists(connection, "contracts", "paid_amount"):
        op.drop_column("contracts", "paid_amount")
    if _column_exists(connection, "contracts", "project_id"):
        if _index_exists(connection, "contracts", op.f("ix_contracts_project_id")):
            op.drop_index(op.f("ix_contracts_project_id"), table_name="contracts")
        op.drop_column("contracts", "project_id")
    if _column_exists(connection, "contracts", "enterprise_id"):
        if _index_exists(connection, "contracts", op.f("ix_contracts_enterprise_id")):
            op.drop_index(op.f("ix_contracts_enterprise_id"), table_name="contracts")
        op.drop_column("contracts", "enterprise_id")
    if _column_exists(connection, "contracts", "contract_type"):
        op.drop_column("contracts", "contract_type")
    if _column_exists(connection, "contracts", "contract_name"):
        op.drop_column("contracts", "contract_name")
