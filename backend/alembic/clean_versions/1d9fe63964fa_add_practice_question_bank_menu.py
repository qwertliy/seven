"""add practice question bank menu

Revision ID: 1d9fe63964fa
Revises: b13064214eea
Create Date: 2026-07-20 17:03:03.999649
"""
from alembic import op
import sqlalchemy as sa


revision = "1d9fe63964fa"
down_revision = "b13064214eea"
branch_labels = None
depends_on = None


PERMISSIONS = (
    ("education:practice-question-bank:group", "练习题与考试", "MENU", None, None, "product:menu", 21),
    (
        "education:practice-question-bank:menu",
        "练习题库",
        "MENU",
        "/education/practice-question-banks",
        "PracticeQuestionBankList",
        "education:practice-question-bank:group",
        1,
    ),
    ("education:practice-question-bank:create", "新增题库", "BUTTON", None, None, "education:practice-question-bank:menu", 1),
    ("education:practice-question-bank:update", "编辑题库", "BUTTON", None, None, "education:practice-question-bank:menu", 2),
    ("education:practice-question-bank:delete", "删除题库", "BUTTON", None, None, "education:practice-question-bank:menu", 3),
)


def _permission_id(connection, code: str) -> int | None:
    """Return one permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def upgrade() -> None:
    """Add practice question bank menu permissions idempotently."""
    connection = op.get_bind()
    permission_ids: dict[str, int] = {}
    for code, name, permission_type, path, route_name, parent_code, sort in PERMISSIONS:
        parent_id = permission_ids.get(parent_code) if parent_code else None
        existing_id = _permission_id(connection, code)
        values = {
            "parent_id": parent_id,
            "type": permission_type,
            "code": code,
            "name": name,
            "path": path,
            "route_name": route_name,
            "sort": sort,
        }
        if existing_id is None:
            existing_id = connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_permissions (
                        parent_id, type, code, name, path, route_name, sort,
                        status, is_deleted, created_by, updated_by
                    ) VALUES (
                        :parent_id, :type, :code, :name, :path, :route_name, :sort,
                        'ACTIVE', false, 1, 1
                    ) RETURNING id
                    """
                ),
                values,
            ).scalar_one()
        else:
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
                        is_deleted = false,
                        updated_by = 1
                    WHERE code = :code
                    """
                ),
                values,
            )
        permission_ids[code] = int(existing_id)

    source_menu_id = _permission_id(connection, "education:question-bank:menu")
    if source_menu_id is not None:
        for code in (
            "education:practice-question-bank:menu",
            "education:practice-question-bank:create",
            "education:practice-question-bank:update",
            "education:practice-question-bank:delete",
        ):
            permission_id = permission_ids.get(code)
            if permission_id is None:
                continue
            connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                    SELECT role_id, :permission_id, 1
                    FROM unified_role_permissions
                    WHERE permission_id = :source_menu_id
                    ON CONFLICT (role_id, permission_id) DO NOTHING
                    """
                ),
                {"source_menu_id": source_menu_id, "permission_id": permission_id},
            )


def downgrade() -> None:
    """Remove practice question bank menu permissions."""
    connection = op.get_bind()
    for code, *_ in reversed(PERMISSIONS):
        permission_id = _permission_id(connection, code)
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
