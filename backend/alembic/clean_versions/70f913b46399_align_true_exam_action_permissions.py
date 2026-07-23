"""align true exam action permissions

Revision ID: 70f913b46399
Revises: c3b59198f903
Create Date: 2026-07-21 14:44:43.451072
"""
from alembic import op
import sqlalchemy as sa



revision = '70f913b46399'
down_revision = 'c3b59198f903'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add button permissions for the reference true-exam workflows idempotently."""
    connection = op.get_bind()
    permission_rows = [
        ("education:exam-paper:export", "导出真题清单", "education:exam-paper:menu", 4),
        ("education:exam-paper:import", "导入真题", "education:exam-paper:menu", 5),
        ("education:exam-paper:validate", "校验真题", "education:exam-paper:menu", 6),
        ("education:exam-paper:version:create", "创建真题新版本", "education:exam-paper:menu", 7),
        ("education:true-exam-task:export", "导出真题考试", "education:true-exam-task:menu", 5),
        ("education:true-exam-task:detail", "查看作答详情", "education:true-exam-task:menu", 6),
    ]
    permission_ids: dict[str, int] = {}
    for code, name, parent_code, sort in permission_rows:
        parent_id = connection.execute(
            sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"),
            {"code": parent_code},
        ).scalar_one_or_none()
        if parent_id is None:
            continue
        permission_id = connection.execute(
            sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"),
            {"code": code},
        ).scalar_one_or_none()
        if permission_id is None:
            permission_id = connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_permissions
                        (parent_id, type, code, name, path, route_name, sort, status, is_deleted, created_by, updated_by)
                    VALUES
                        (:parent_id, 'BUTTON', :code, :name, NULL, NULL, :sort, 'ACTIVE', false, 1, 1)
                    RETURNING id
                    """
                ),
                {"parent_id": parent_id, "code": code, "name": name, "sort": sort},
            ).scalar_one()
        else:
            connection.execute(
                sa.text(
                    """
                    UPDATE unified_permissions
                    SET parent_id = :parent_id, type = 'BUTTON', name = :name, path = NULL,
                        route_name = NULL, sort = :sort, status = 'ACTIVE', is_deleted = false, updated_by = 1
                    WHERE id = :id
                    """
                ),
                {"id": permission_id, "parent_id": parent_id, "name": name, "sort": sort},
            )
        permission_ids[code] = int(permission_id)

    for code, permission_id in permission_ids.items():
        parent_code = next(row[2] for row in permission_rows if row[0] == code)
        parent_id = connection.execute(
            sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"),
            {"code": parent_code},
        ).scalar_one_or_none()
        if parent_id is None:
            continue
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                SELECT role_id, :permission_id, 1
                FROM unified_role_permissions
                WHERE permission_id = :parent_id
                ON CONFLICT (role_id, permission_id) DO NOTHING
                """
            ),
            {"permission_id": permission_id, "parent_id": parent_id},
        )


def downgrade() -> None:
    """Disable only the action permissions introduced by this migration."""
    connection = op.get_bind()
    codes = [
        "education:true-exam-task:detail",
        "education:true-exam-task:export",
        "education:exam-paper:version:create",
        "education:exam-paper:validate",
        "education:exam-paper:import",
        "education:exam-paper:export",
    ]
    connection.execute(
        sa.text(
            """
            DELETE FROM unified_role_permissions
            WHERE permission_id IN (
                SELECT id FROM unified_permissions WHERE code = ANY(:codes)
            )
            """
        ),
        {"codes": codes},
    )
    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET status = 'DISABLED', is_deleted = true, updated_by = 1
            WHERE code = ANY(:codes)
            """
        ),
        {"codes": codes},
    )
