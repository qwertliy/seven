"""add c contract signing

Revision ID: 20260507_0026
Revises: 20260507_0025
Create Date: 2026-05-07
"""

from alembic import op
import sqlalchemy as sa


revision = "20260507_0026"
down_revision = "20260507_0025"
branch_labels = None
depends_on = None


C_CONTRACT_SIGNING_PERMISSIONS = [
    ("crm:c-contract:detail", "查看合同详情", "BUTTON", None, None, "crm:c-contract:list", 5),
    ("crm:c-contract:void", "作废合同", "BUTTON", None, None, "crm:c-contract:list", 6),
    ("crm:c-contract:download", "下载合同", "BUTTON", None, None, "crm:c-contract:list", 7),
    ("crm:c-contract:signature:view", "查看签署记录", "BUTTON", None, None, "crm:c-contract:list", 8),
]


def _table_exists(connection, table_name: str) -> bool:
    """Return whether one table exists in the public schema."""
    return table_name in sa.inspect(connection).get_table_names(schema="public")


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    """Return whether one table column exists in the public schema."""
    inspector = sa.inspect(connection)
    return column_name in {column["name"] for column in inspector.get_columns(table_name, schema="public")}


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    """Return whether one table index exists in the public schema."""
    inspector = sa.inspect(connection)
    return index_name in {index["name"] for index in inspector.get_indexes(table_name, schema="public")}


def _permission_id_by_code(connection, code: str | None) -> int | None:
    """Fetch one non-deleted permission id by code."""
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


def _seed_permissions(connection) -> None:
    """Seed C-end contract signing permissions and grant them to super admin."""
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

    for code, name, permission_type, path, route_name, parent_code, sort in C_CONTRACT_SIGNING_PERMISSIONS:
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


def _add_contract_template_columns(connection) -> None:
    """Add rich-text template metadata columns."""
    columns = [
        ("variables_schema", sa.Column("variables_schema", sa.JSON(), nullable=True)),
        ("version_no", sa.Column("version_no", sa.String(length=32), nullable=True)),
        ("published_at", sa.Column("published_at", sa.String(length=64), nullable=True)),
    ]
    for column_name, column in columns:
        if not _column_exists(connection, "c_contract_templates", column_name):
            op.add_column("c_contract_templates", column)


def _add_contract_columns(connection) -> None:
    """Add public signing columns to C-end contracts."""
    columns = [
        ("content_hash", sa.Column("content_hash", sa.String(length=128), nullable=True)),
        ("sign_token_hash", sa.Column("sign_token_hash", sa.String(length=128), nullable=True)),
        ("sign_url_expires_at", sa.Column("sign_url_expires_at", sa.DateTime(timezone=True), nullable=True)),
        ("sign_initiated_at", sa.Column("sign_initiated_at", sa.DateTime(timezone=True), nullable=True)),
    ]
    for column_name, column in columns:
        if not _column_exists(connection, "c_contracts", column_name):
            op.add_column("c_contracts", column)
    if not _index_exists(connection, "c_contracts", "ix_c_contracts_sign_token_hash"):
        op.create_index("ix_c_contracts_sign_token_hash", "c_contracts", ["sign_token_hash"])


def _create_contract_signature_tables(connection) -> None:
    """Create C-end contract signature, file and access log tables."""
    if not _table_exists(connection, "c_contract_signatures"):
        op.create_table(
            "c_contract_signatures",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("contract_id", sa.Integer(), nullable=False),
            sa.Column("signer_type", sa.String(length=32), nullable=False, server_default="STUDENT"),
            sa.Column("signer_name", sa.String(length=128), nullable=False),
            sa.Column("signer_phone", sa.String(length=32), nullable=True),
            sa.Column("signature_type", sa.String(length=32), nullable=False, server_default="TEXT"),
            sa.Column("signature_text", sa.String(length=128), nullable=True),
            sa.Column("signature_image_url", sa.String(length=500), nullable=True),
            sa.Column("content_hash", sa.String(length=128), nullable=False),
            sa.Column("read_confirmed", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
            sa.Column("signed_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("sign_ip", sa.String(length=64), nullable=True),
            sa.Column("user_agent", sa.String(length=1000), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["contract_id"], ["c_contracts.id"]),
        )
        op.create_index("ix_c_contract_signatures_contract_id", "c_contract_signatures", ["contract_id"])
        op.create_index("ix_c_contract_signatures_signer_phone", "c_contract_signatures", ["signer_phone"])

    if not _table_exists(connection, "c_contract_access_logs"):
        op.create_table(
            "c_contract_access_logs",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("contract_id", sa.Integer(), nullable=False),
            sa.Column("access_type", sa.String(length=32), nullable=False),
            sa.Column("access_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("ip", sa.String(length=64), nullable=True),
            sa.Column("user_agent", sa.String(length=1000), nullable=True),
            sa.Column("extra", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["contract_id"], ["c_contracts.id"]),
        )
        op.create_index("ix_c_contract_access_logs_contract_id", "c_contract_access_logs", ["contract_id"])
        op.create_index("ix_c_contract_access_logs_access_type", "c_contract_access_logs", ["access_type"])

    if not _table_exists(connection, "c_contract_files"):
        op.create_table(
            "c_contract_files",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("contract_id", sa.Integer(), nullable=False),
            sa.Column("file_type", sa.String(length=32), nullable=False),
            sa.Column("file_name", sa.String(length=255), nullable=False),
            sa.Column("storage_provider", sa.String(length=32), nullable=False, server_default="QINIU"),
            sa.Column("bucket_type", sa.String(length=32), nullable=False, server_default="PRIVATE"),
            sa.Column("file_key", sa.String(length=500), nullable=True),
            sa.Column("file_url", sa.String(length=500), nullable=True),
            sa.Column("file_hash", sa.String(length=128), nullable=True),
            sa.Column("created_by", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.ForeignKeyConstraint(["contract_id"], ["c_contracts.id"]),
        )
        op.create_index("ix_c_contract_files_contract_id", "c_contract_files", ["contract_id"])
        op.create_index("ix_c_contract_files_file_type", "c_contract_files", ["file_type"])


def _create_contract_template_version_table(connection) -> None:
    """Create C-end contract template version table."""
    if _table_exists(connection, "c_contract_template_versions"):
        return
    op.create_table(
        "c_contract_template_versions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("template_id", sa.Integer(), nullable=False),
        sa.Column("version_no", sa.String(length=32), nullable=False),
        sa.Column("template_name", sa.String(length=128), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("variables_schema", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
        sa.Column("published_at", sa.String(length=64), nullable=True),
        sa.Column("published_by", sa.Integer(), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("remark", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["template_id"], ["c_contract_templates.id"]),
    )
    op.create_index("ix_c_contract_template_versions_template_id", "c_contract_template_versions", ["template_id"])


def upgrade() -> None:
    """Add C-end public contract signing support."""
    connection = op.get_bind()
    _add_contract_template_columns(connection)
    _add_contract_columns(connection)
    _create_contract_signature_tables(connection)
    _create_contract_template_version_table(connection)
    _seed_permissions(connection)


def downgrade() -> None:
    """Remove C-end public contract signing support."""
    connection = op.get_bind()
    for code, *_ in reversed(C_CONTRACT_SIGNING_PERMISSIONS):
        permission_id = _permission_id_by_code(connection, code)
        if permission_id is None:
            continue
        connection.execute(
            sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"),
            {"permission_id": permission_id},
        )
        connection.execute(sa.text("DELETE FROM unified_permissions WHERE id = :permission_id"), {"permission_id": permission_id})

    for table_name in ["c_contract_template_versions", "c_contract_files", "c_contract_access_logs", "c_contract_signatures"]:
        if _table_exists(connection, table_name):
            op.drop_table(table_name)

    if _index_exists(connection, "c_contracts", "ix_c_contracts_sign_token_hash"):
        op.drop_index("ix_c_contracts_sign_token_hash", table_name="c_contracts")

    for column_name in ["sign_initiated_at", "sign_url_expires_at", "sign_token_hash", "content_hash"]:
        if _column_exists(connection, "c_contracts", column_name):
            op.drop_column("c_contracts", column_name)

    for column_name in ["published_at", "version_no", "variables_schema"]:
        if _column_exists(connection, "c_contract_templates", column_name):
            op.drop_column("c_contract_templates", column_name)
