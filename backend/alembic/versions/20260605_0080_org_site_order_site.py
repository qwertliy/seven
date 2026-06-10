"""add organization site hierarchy and order site attribution

Revision ID: 20260605_0080
Revises: 20260603_0079
Create Date: 2026-06-05
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import Base
from app.db.comments import apply_model_comments
from app.models import *  # noqa: F401,F403


revision = "20260605_0080"
down_revision = "20260603_0079"
branch_labels = None
depends_on = None

DEFAULT_COMPANY_NAME = "重庆锦辉职业培训学校"
DEFAULT_SITE_CODE = "SITECQAT000001"
DEFAULT_SITE_NAME = "重庆奥体中心"

SITE_PERMISSIONS = [
    ("auth:site", "站点管理", "MENU", "/auth/departments", "OrganizationSiteManagement", "auth:department", 2),
    ("auth:site:create", "新增站点", "BUTTON", None, None, "auth:site", 1),
    ("auth:site:update", "编辑站点", "BUTTON", None, None, "auth:site", 2),
    ("auth:site:delete", "删除站点", "BUTTON", None, None, "auth:site", 3),
]


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one table column exists."""
    if not _table_exists(connection, table_name):
        return False
    return column_name in {column["name"] for column in sa.inspect(connection).get_columns(table_name, schema="public")}


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one index exists."""
    if not _table_exists(connection, table_name):
        return False
    return index_name in {index["name"] for index in sa.inspect(connection).get_indexes(table_name, schema="public")}


def _sql_literal(value: str) -> str:
    """Return one SQL literal."""
    return "'" + value.replace("'", "''") + "'"


def _apply_comments(connection, table_names: list[str]) -> None:
    """Apply centralized comments for changed tables."""
    apply_model_comments(Base.metadata)
    if connection.dialect.name != "postgresql":
        return
    preparer = connection.dialect.identifier_preparer
    for table_name in table_names:
        if not _table_exists(connection, table_name) or table_name not in Base.metadata.tables:
            continue
        table = Base.metadata.tables[table_name]
        quoted_table = preparer.quote(table_name)
        if table.comment:
            connection.exec_driver_sql(f"COMMENT ON TABLE {quoted_table} IS {_sql_literal(table.comment)}")
        for column in table.columns:
            if column.comment and _column_exists(connection, table_name, column.name):
                connection.exec_driver_sql(
                    f"COMMENT ON COLUMN {quoted_table}.{preparer.quote(column.name)} IS {_sql_literal(column.comment)}"
                )


def _add_column_if_missing(connection, table_name: str, column: sa.Column) -> None:
    """Add one column when it does not exist."""
    if _table_exists(connection, table_name) and not _column_exists(connection, table_name, column.name):
        op.add_column(table_name, column)


def _create_index_if_missing(connection, table_name: str, index_name: str, columns: list[str]) -> None:
    """Create one index when it does not exist."""
    if _table_exists(connection, table_name) and not _index_exists(connection, table_name, index_name):
        op.create_index(index_name, table_name, columns)


def _seed_site_permissions(connection) -> None:
    """Seed organization site permissions and map legacy site role permissions."""
    for code, name, perm_type, path, component, parent_code, sort in SITE_PERMISSIONS:
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    code, name, type, path, component, parent_id, sort, status, is_deleted,
                    created_by, updated_by, created_at, updated_at
                )
                SELECT
                    CAST(:code AS varchar), CAST(:name AS varchar), CAST(:type AS varchar),
                    CAST(:path AS varchar), CAST(:component AS varchar), parent.id, :sort, 'ACTIVE', false,
                    1, 1, now(), now()
                FROM (SELECT id FROM unified_permissions WHERE code = CAST(:parent_code AS varchar) AND is_deleted = false LIMIT 1) parent
                WHERE NOT EXISTS (SELECT 1 FROM unified_permissions WHERE code = CAST(:code AS varchar))
                """
            ),
            {
                "code": code,
                "name": name,
                "type": perm_type,
                "path": path,
                "component": component,
                "parent_code": parent_code,
                "sort": sort,
            },
        )

    legacy_pairs = [
        ("settings:site:menu", "auth:site"),
        ("settings:site:create", "auth:site:create"),
        ("settings:site:update", "auth:site:update"),
        ("settings:site:delete", "auth:site:delete"),
    ]
    for legacy_code, new_code in legacy_pairs:
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_role_permissions (role_id, permission_id, created_by, created_at)
                SELECT rp.role_id, new_perm.id, 1, now()
                FROM unified_role_permissions rp
                JOIN unified_permissions legacy_perm ON legacy_perm.id = rp.permission_id
                JOIN unified_permissions new_perm ON new_perm.code = :new_code
                WHERE legacy_perm.code = :legacy_code
                  AND NOT EXISTS (
                      SELECT 1
                      FROM unified_role_permissions existed
                      WHERE existed.role_id = rp.role_id AND existed.permission_id = new_perm.id
                  )
                """
            ),
            {"legacy_code": legacy_code, "new_code": new_code},
        )


def _backfill_default_organization(connection) -> None:
    """Backfill company, default site, department site, and order site attribution."""
    company_name = DEFAULT_COMPANY_NAME
    site_name = DEFAULT_SITE_NAME
    site_code = DEFAULT_SITE_CODE

    company_id = connection.execute(
        sa.text("SELECT id FROM unified_companies WHERE name = :name AND is_deleted = false ORDER BY id LIMIT 1"),
        {"name": company_name},
    ).scalar()
    if company_id is None:
        company_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_companies (
                    code, name, short_name, status, is_deleted, created_by, updated_by, created_at, updated_at
                )
                VALUES ('COMPANYJH000001', :name, :name, 'ACTIVE', false, 1, 1, now(), now())
                RETURNING id
                """
            ),
            {"name": company_name},
        ).scalar()

    site_id = connection.execute(
        sa.text("SELECT id FROM education_sites WHERE site_name = :name AND is_deleted = false ORDER BY id LIMIT 1"),
        {"name": site_name},
    ).scalar()
    if site_id is None:
        site_id = connection.execute(
            sa.text(
                """
                INSERT INTO education_sites (
                    company_id, company_name_snapshot, site_code, site_name, site_type, sort, status,
                    is_default, is_deleted, created_by, updated_by, created_at, updated_at
                )
                VALUES (
                    :company_id, :company_name, :site_code, :site_name, 'BRANCH', 0, 'ACTIVE',
                    true, false, 1, 1, now(), now()
                )
                RETURNING id
                """
            ),
            {
                "company_id": company_id,
                "company_name": company_name,
                "site_code": site_code,
                "site_name": site_name,
            },
        ).scalar()

    connection.execute(
        sa.text(
            """
            UPDATE education_sites
            SET company_id = :company_id,
                company_name_snapshot = :company_name,
                site_type = COALESCE(site_type, 'BRANCH'),
                is_default = CASE WHEN id = :site_id THEN true ELSE false END,
                updated_at = now()
            WHERE is_deleted = false
            """
        ),
        {"company_id": company_id, "company_name": company_name, "site_id": site_id},
    )
    connection.execute(
        sa.text(
            """
            UPDATE unified_departments
            SET site_id = :site_id,
                site_name_snapshot = :site_name,
                updated_at = now()
            WHERE is_deleted = false
            """
        ),
        {"site_id": site_id, "site_name": site_name},
    )
    connection.execute(
        sa.text(
            """
            UPDATE c_orders
            SET company_id = :company_id,
                company_name_snapshot = :company_name,
                site_id = :site_id,
                site_name_snapshot = :site_name,
                updated_at = now()
            WHERE is_deleted = false
              AND product_id IS NOT NULL
              AND site_id IS NULL
            """
        ),
        {
            "company_id": company_id,
            "company_name": company_name,
            "site_id": site_id,
            "site_name": site_name,
        },
    )


def upgrade() -> None:
    """Add organization site hierarchy fields and seed default attribution."""
    connection = op.get_bind()
    _add_column_if_missing(connection, "education_sites", sa.Column("company_id", sa.Integer(), nullable=True))
    _add_column_if_missing(connection, "education_sites", sa.Column("company_name_snapshot", sa.String(length=128), nullable=True))
    _add_column_if_missing(connection, "education_sites", sa.Column("site_type", sa.String(length=32), nullable=False, server_default="BRANCH"))
    _add_column_if_missing(connection, "education_sites", sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()))
    _add_column_if_missing(connection, "unified_departments", sa.Column("site_id", sa.Integer(), nullable=True))
    _add_column_if_missing(connection, "unified_departments", sa.Column("site_name_snapshot", sa.String(length=128), nullable=True))
    _add_column_if_missing(connection, "c_orders", sa.Column("company_id", sa.Integer(), nullable=True))
    _add_column_if_missing(connection, "c_orders", sa.Column("company_name_snapshot", sa.String(length=128), nullable=True))
    _add_column_if_missing(connection, "c_orders", sa.Column("site_id", sa.Integer(), nullable=True))
    _add_column_if_missing(connection, "c_orders", sa.Column("site_name_snapshot", sa.String(length=128), nullable=True))

    _create_index_if_missing(connection, "education_sites", "ix_education_sites_company_id", ["company_id"])
    _create_index_if_missing(connection, "unified_departments", "ix_unified_departments_site_id", ["site_id"])
    _create_index_if_missing(connection, "c_orders", "ix_c_orders_company_id", ["company_id"])
    _create_index_if_missing(connection, "c_orders", "ix_c_orders_site_id", ["site_id"])
    _create_index_if_missing(connection, "c_orders", "ix_c_orders_site_created_at", ["site_id", "created_at"])
    _create_index_if_missing(connection, "c_orders", "ix_c_orders_site_paid_at", ["site_id", "paid_at"])

    if connection.dialect.name == "postgresql":
        for table_name, column_name, target_table in [
            ("education_sites", "company_id", "unified_companies"),
            ("unified_departments", "site_id", "education_sites"),
            ("c_orders", "company_id", "unified_companies"),
            ("c_orders", "site_id", "education_sites"),
        ]:
            constraint_name = f"fk_{table_name}_{column_name}_{target_table}"
            exists = connection.execute(
                sa.text(
                    """
                    SELECT 1 FROM pg_constraint
                    WHERE conname = :name
                    LIMIT 1
                    """
                ),
                {"name": constraint_name},
            ).scalar()
            if exists is None:
                op.create_foreign_key(constraint_name, table_name, target_table, [column_name], ["id"])

    _seed_site_permissions(connection)
    _backfill_default_organization(connection)
    _apply_comments(connection, ["education_sites", "unified_departments", "c_orders"])


def downgrade() -> None:
    """Remove organization site hierarchy fields."""
    connection = op.get_bind()
    for index_name, table_name in [
        ("ix_c_orders_site_paid_at", "c_orders"),
        ("ix_c_orders_site_created_at", "c_orders"),
        ("ix_c_orders_site_id", "c_orders"),
        ("ix_c_orders_company_id", "c_orders"),
        ("ix_unified_departments_site_id", "unified_departments"),
        ("ix_education_sites_company_id", "education_sites"),
    ]:
        if _index_exists(connection, table_name, index_name):
            op.drop_index(index_name, table_name=table_name)

    for table_name, columns in [
        ("c_orders", ["site_name_snapshot", "site_id", "company_name_snapshot", "company_id"]),
        ("unified_departments", ["site_name_snapshot", "site_id"]),
        ("education_sites", ["is_default", "site_type", "company_name_snapshot", "company_id"]),
    ]:
        for column_name in columns:
            if _column_exists(connection, table_name, column_name):
                op.drop_column(table_name, column_name)
