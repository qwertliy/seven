"""seed certificate permissions

Revision ID: 20260420_0005
Revises: 20260420_0004
Create Date: 2026-04-20 14:05:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260420_0005"
down_revision = "20260420_0004"
branch_labels = None
depends_on = None


PERMISSIONS = [
    ("certificate:menu", "证书管理", "MENU", "/education/certificates", "Certificates", None, 40),
    (
        "certificate-basic-config:menu",
        "证书基础配置",
        "MENU",
        "/education/certificate-basic-config",
        "CertificateBasicConfig",
        None,
        41,
    ),
    ("certificate:create", "新增证书", "BUTTON", None, None, "certificate:menu", 1),
    ("certificate:update", "编辑证书", "BUTTON", None, None, "certificate:menu", 2),
    ("work-type:create", "新增工种", "BUTTON", None, None, "certificate-basic-config:menu", 1),
    ("work-type:update", "编辑工种", "BUTTON", None, None, "certificate-basic-config:menu", 2),
    ("work-level:create", "新增等级", "BUTTON", None, None, "certificate-basic-config:menu", 3),
    ("work-level:update", "编辑等级", "BUTTON", None, None, "certificate-basic-config:menu", 4),
    ("work-direction:create", "新增方向", "BUTTON", None, None, "certificate-basic-config:menu", 5),
    ("work-direction:update", "编辑方向", "BUTTON", None, None, "certificate-basic-config:menu", 6),
]


def _permission_id_by_code(connection, code: str) -> int | None:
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


def upgrade() -> None:
    connection = op.get_bind()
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

    for code, name, permission_type, path, route_name, parent_code, sort in PERMISSIONS:
        parent_id = _permission_id_by_code(connection, parent_code) if parent_code else None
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
    connection = op.get_bind()
    for code, *_ in reversed(PERMISSIONS):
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
