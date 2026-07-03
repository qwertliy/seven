"""add education booking records

Revision ID: 20260703_0123
Revises: 20260701_0122
Create Date: 2026-07-03
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "20260703_0123"
down_revision = "20260701_0122"
branch_labels = None
depends_on = None


PERMISSIONS = [
    ("education:booking-record:menu", "预约记录", "MENU", "/education/bookings", "EducationBookingRecordList", "education:teaching:group", 5),
    ("education:booking-record:view", "预约记录查看", "BUTTON", None, None, "education:booking-record:menu", 0),
    ("education:booking-record:create", "学员预约", "BUTTON", None, None, "education:booking-record:menu", 1),
    ("education:booking-record:confirm", "确认预约", "BUTTON", None, None, "education:booking-record:menu", 2),
    ("education:booking-record:cancel", "取消预约", "BUTTON", None, None, "education:booking-record:menu", 3),
    ("education:booking-record:reschedule-notice", "发送改约通知", "BUTTON", None, None, "education:booking-record:menu", 4),
]


def _table_exists(connection, table_name: str) -> bool:
    """Return whether a table exists in the current database."""
    return sa.inspect(connection).has_table(table_name)


def _permission_id(connection, code: str) -> int | None:
    """Return one active permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code AND is_deleted = false LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _upsert_permission(connection, code: str, name: str, type_: str, path: str | None, route_name: str | None, parent_code: str, sort: int) -> int | None:
    """Create or update one permission and return its id."""
    parent_id = _permission_id(connection, parent_code)
    if parent_id is None:
        return None
    permission_id = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()
    if permission_id is None:
        permission_id = connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    code, name, type, path, route_name, parent_id, sort,
                    status, is_deleted, created_by, updated_by
                )
                VALUES (
                    :code, :name, :type, :path, :route_name, :parent_id, :sort,
                    'ACTIVE', false, 1, 1
                )
                RETURNING id
                """
            ),
            {"code": code, "name": name, "type": type_, "path": path, "route_name": route_name, "parent_id": parent_id, "sort": sort},
        ).scalar_one()
    else:
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET name = :name,
                    type = :type,
                    path = :path,
                    route_name = :route_name,
                    parent_id = :parent_id,
                    sort = :sort,
                    status = 'ACTIVE',
                    is_deleted = false,
                    updated_by = 1
                WHERE id = :id
                """
            ),
            {"id": permission_id, "name": name, "type": type_, "path": path, "route_name": route_name, "parent_id": parent_id, "sort": sort},
        )
    connection.execute(
        sa.text(
            """
            INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
            SELECT role_id, :permission_id, 1
            FROM unified_role_permissions
            WHERE permission_id = :parent_id
              AND NOT EXISTS (
                SELECT 1
                FROM unified_role_permissions existing
                WHERE existing.role_id = unified_role_permissions.role_id
                  AND existing.permission_id = :permission_id
              )
            """
        ),
        {"parent_id": parent_id, "permission_id": permission_id},
    )
    return permission_id


def upgrade() -> None:
    """Create education booking records and seed matching permissions."""
    connection = op.get_bind()
    if not _table_exists(connection, "education_booking_records"):
        op.create_table(
            "education_booking_records",
            sa.Column("id", sa.Integer(), nullable=False, comment="ID"),
            sa.Column("schedule_id", sa.Integer(), nullable=False, comment="排课ID"),
            sa.Column("student_id", sa.Integer(), nullable=True, comment="学员ID"),
            sa.Column("student_name", sa.String(length=64), nullable=False, comment="学员姓名"),
            sa.Column("phone", sa.String(length=32), nullable=True, comment="手机号"),
            sa.Column("student_no", sa.String(length=64), nullable=True, comment="学员编号"),
            sa.Column("course_name", sa.String(length=128), nullable=False, comment="预约课程名称"),
            sa.Column("certificate_short_name", sa.String(length=64), nullable=True, comment="证书简称"),
            sa.Column("course_type", sa.String(length=32), nullable=False, comment="预约类型"),
            sa.Column("teacher_id", sa.Integer(), nullable=True, comment="主讲师系统用户ID"),
            sa.Column("teacher_name", sa.String(length=64), nullable=True, comment="主讲师姓名"),
            sa.Column("teacher_ids", sa.JSON(), nullable=True, comment="讲师系统用户ID列表"),
            sa.Column("teacher_names", sa.JSON(), nullable=True, comment="讲师姓名列表"),
            sa.Column("site_id", sa.Integer(), nullable=True, comment="站点ID"),
            sa.Column("site_name", sa.String(length=128), nullable=True, comment="站点名称"),
            sa.Column("start_time", sa.DateTime(timezone=True), nullable=False, comment="预约开始时间"),
            sa.Column("end_time", sa.DateTime(timezone=True), nullable=False, comment="预约结束时间"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="PENDING", comment="预约状态"),
            sa.Column("entitlement_status", sa.String(length=64), nullable=True, comment="权益状态"),
            sa.Column("capacity_status", sa.String(length=64), nullable=True, comment="容量状态"),
            sa.Column("site_status", sa.String(length=64), nullable=True, comment="场地状态"),
            sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False, comment="提交时间"),
            sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True, comment="确认时间"),
            sa.Column("canceled_at", sa.DateTime(timezone=True), nullable=True, comment="取消时间"),
            sa.Column("handled_by", sa.Integer(), nullable=True, comment="处理人ID"),
            sa.Column("handled_at", sa.DateTime(timezone=True), nullable=True, comment="处理时间"),
            sa.Column("reschedule_notice_sent_at", sa.DateTime(timezone=True), nullable=True, comment="改约通知发送时间"),
            sa.Column("handle_remark", sa.Text(), nullable=True, comment="处理备注"),
            sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.false(), comment="是否删除"),
            sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
            sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
            sa.Column("remark", sa.Text(), nullable=True, comment="备注"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), comment="创建时间"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now(), comment="更新时间"),
            sa.ForeignKeyConstraint(["handled_by"], ["unified_users.id"]),
            sa.ForeignKeyConstraint(["schedule_id"], ["education_schedules.id"]),
            sa.ForeignKeyConstraint(["site_id"], ["education_sites.id"]),
            sa.ForeignKeyConstraint(["student_id"], ["students.id"]),
            sa.ForeignKeyConstraint(["teacher_id"], ["unified_users.id"]),
            sa.PrimaryKeyConstraint("id"),
            comment="教务预约记录表",
        )
        op.create_index("ix_education_booking_records_schedule_id", "education_booking_records", ["schedule_id"])
        op.create_index("ix_education_booking_records_student_id", "education_booking_records", ["student_id"])
        op.create_index("ix_education_booking_records_student_name", "education_booking_records", ["student_name"])
        op.create_index("ix_education_booking_records_phone", "education_booking_records", ["phone"])
        op.create_index("ix_education_booking_records_course_type", "education_booking_records", ["course_type"])
        op.create_index("ix_education_booking_records_teacher_id", "education_booking_records", ["teacher_id"])
        op.create_index("ix_education_booking_records_site_id", "education_booking_records", ["site_id"])
        op.create_index("ix_education_booking_records_start_time", "education_booking_records", ["start_time"])
        op.create_index("ix_education_booking_records_status", "education_booking_records", ["status"])
        op.create_index("ix_education_booking_records_submitted_at", "education_booking_records", ["submitted_at"])
        op.create_index("ix_education_booking_records_handled_by", "education_booking_records", ["handled_by"])
        op.create_index("ix_education_booking_records_created_at_id", "education_booking_records", ["created_at", "id"])

    for permission in PERMISSIONS:
        _upsert_permission(connection, *permission)

    booking_group_id = connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = 'education:booking:group' LIMIT 1")
    ).scalar_one_or_none()
    if booking_group_id is not None:
        connection.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"), {"permission_id": booking_group_id})
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET parent_id = NULL,
                    status = 'DISABLED',
                    is_deleted = true,
                    updated_by = 1
                WHERE id = :permission_id
                """
            ),
            {"permission_id": booking_group_id},
        )


def downgrade() -> None:
    """Drop education booking records and soft-delete matching permissions."""
    connection = op.get_bind()
    education_menu_id = _permission_id(connection, "education:menu")
    if education_menu_id is not None:
        booking_group_id = connection.execute(
            sa.text("SELECT id FROM unified_permissions WHERE code = 'education:booking:group' LIMIT 1")
        ).scalar_one_or_none()
        if booking_group_id is None:
            connection.execute(
                sa.text(
                    """
                    INSERT INTO unified_permissions (
                        code, name, type, path, route_name, parent_id, sort,
                        status, is_deleted, created_by, updated_by
                    )
                    VALUES (
                        'education:booking:group', '约课管理', 'MENU', NULL, NULL, :parent_id, 15,
                        'ACTIVE', false, 1, 1
                    )
                    """
                ),
                {"parent_id": education_menu_id},
            )
        else:
            connection.execute(
                sa.text(
                    """
                    UPDATE unified_permissions
                    SET name = '约课管理',
                        type = 'MENU',
                        parent_id = :parent_id,
                        sort = 15,
                        status = 'ACTIVE',
                        is_deleted = false,
                        updated_by = 1
                    WHERE id = :permission_id
                    """
                ),
                {"parent_id": education_menu_id, "permission_id": booking_group_id},
            )
    for code, *_rest in PERMISSIONS:
        permission_id = _permission_id(connection, code)
        if permission_id is not None:
            connection.execute(sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"), {"permission_id": permission_id})
            connection.execute(sa.text("UPDATE unified_permissions SET is_deleted = true, updated_by = 1 WHERE id = :permission_id"), {"permission_id": permission_id})
    if _table_exists(connection, "education_booking_records"):
        op.drop_table("education_booking_records")
