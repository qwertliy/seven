"""add teaching management permission group

Revision ID: 20260525_0051
Revises: 20260525_0050
Create Date: 2026-05-25
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260525_0051"
down_revision = "20260525_0050"
branch_labels = None
depends_on = None


def _permission_id(connection, code: str) -> int | None:
    """Return one permission ID by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = false"),
        {"code": code},
    ).scalar_one_or_none()


def upgrade() -> None:
    """Create teaching management group and move schedule menus under it."""
    connection = op.get_bind()
    education_menu_id = _permission_id(connection, "education:menu")
    if education_menu_id is None:
        return

    teaching_group_id = _permission_id(connection, "education:teaching:group")
    if teaching_group_id is None:
        teaching_group_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (code, name, type, parent_id, sort, status, is_deleted, created_by, updated_by)
                VALUES ('education:teaching:group', '教学管理', 'MENU', :parent_id, 16, 'ACTIVE', false, 1, 1)
                RETURNING id
                """
            ),
            {"parent_id": education_menu_id},
        ).scalar_one()
    else:
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET name = '教学管理', type = 'MENU', parent_id = :parent_id, path = NULL, route_name = NULL, sort = 16, status = 'ACTIVE', updated_by = 1
                WHERE id = :id
                """
            ),
            {"id": teaching_group_id, "parent_id": education_menu_id},
        )

    for code, sort in [("education:schedule:menu", 1), ("education:auto-schedule:menu", 2)]:
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET parent_id = :parent_id, sort = :sort, updated_by = 1
                WHERE code = :code AND is_deleted = false
                """
            ),
            {"parent_id": teaching_group_id, "sort": sort, "code": code},
        )

    plan_permission_id = _permission_id(connection, "education:teaching-plan:menu")
    if plan_permission_id is None:
        plan_permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (code, name, type, path, route_name, parent_id, sort, status, is_deleted, created_by, updated_by)
                VALUES ('education:teaching-plan:menu', '教学计划', 'MENU', '/education/teaching-plans', 'EducationTeachingPlanList', :parent_id, 3, 'ACTIVE', false, 1, 1)
                RETURNING id
                """
            ),
            {"parent_id": teaching_group_id},
        ).scalar_one()
    else:
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET name = '教学计划', type = 'MENU', path = '/education/teaching-plans', route_name = 'EducationTeachingPlanList', parent_id = :parent_id, sort = 3, status = 'ACTIVE', updated_by = 1
                WHERE id = :id
                """
            ),
            {"id": plan_permission_id, "parent_id": teaching_group_id},
        )

    for code, name, sort in [
        ("education:teaching-plan:pull-students", "拉取上课学员", 1),
        ("education:teaching-plan:attendance", "登记出勤", 2),
        ("education:teaching-plan:upload-sheet", "上传纸质签到表", 3),
        ("education:teaching-plan:print", "打印签到表", 4),
    ]:
        permission_id = _permission_id(connection, code)
        if permission_id is None:
            permission_id = connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_permissions (code, name, type, parent_id, sort, status, is_deleted, created_by, updated_by)
                    VALUES (:code, :name, 'BUTTON', :parent_id, :sort, 'ACTIVE', false, 1, 1)
                    RETURNING id
                    """
                ),
                {"code": code, "name": name, "parent_id": plan_permission_id, "sort": sort},
            ).scalar_one()
        else:
            connection.execute(
                sa.text(
                    """
                    UPDATE unified_permissions
                    SET name = :name, type = 'BUTTON', parent_id = :parent_id, sort = :sort, status = 'ACTIVE', updated_by = 1
                    WHERE id = :id
                    """
                ),
                {"id": permission_id, "name": name, "parent_id": plan_permission_id, "sort": sort},
            )

    super_role_id = connection.execute(sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' LIMIT 1")).scalar_one_or_none()
    if super_role_id is not None:
        connection.execute(
            sa.text(
                """
                INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                SELECT :role_id, :permission_id, 1
                WHERE NOT EXISTS (
                    SELECT 1 FROM unified_role_permissions WHERE role_id = :role_id AND permission_id = :permission_id
                )
                """
            ),
            {"role_id": super_role_id, "permission_id": teaching_group_id},
        )
        permission_ids = connection.execute(
            sa.text("SELECT id FROM unified_permissions WHERE code LIKE 'education:teaching-plan:%' AND is_deleted = false")
        ).scalars().all()
        for permission_id in permission_ids:
            connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
                    SELECT :role_id, :permission_id, 1
                    WHERE NOT EXISTS (
                        SELECT 1 FROM unified_role_permissions WHERE role_id = :role_id AND permission_id = :permission_id
                    )
                    """
                ),
                {"role_id": super_role_id, "permission_id": permission_id},
            )


def downgrade() -> None:
    """Move schedule menus back to booking group."""
    connection = op.get_bind()
    booking_group_id = _permission_id(connection, "education:booking:group")
    if booking_group_id is not None:
        for code, sort in [("education:schedule:menu", 1), ("education:auto-schedule:menu", 4)]:
            connection.execute(
                sa.text(
                    """
                    UPDATE unified_permissions
                    SET parent_id = :parent_id, sort = :sort, updated_by = 1
                    WHERE code = :code AND is_deleted = false
                    """
                ),
                {"parent_id": booking_group_id, "sort": sort, "code": code},
            )
    connection.execute(sa.text("UPDATE unified_permissions SET is_deleted = true WHERE code = 'education:teaching:group'"))
