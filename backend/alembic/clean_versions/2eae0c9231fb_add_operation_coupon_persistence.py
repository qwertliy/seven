"""add operation coupon persistence

Revision ID: 2eae0c9231fb
Revises: afdc76c37272
Create Date: 2026-07-16 09:42:41.061638
"""
from datetime import datetime

from alembic import op
import sqlalchemy as sa


revision = "2eae0c9231fb"
down_revision = "afdc76c37272"
branch_labels = None
depends_on = None


TABLE_NAME = "operation_coupons"


def _dt(value: str) -> datetime:
    """Parse one seeded Asia/Shanghai datetime."""
    return datetime.fromisoformat(value)


def _permission_id(connection, code: str) -> int | None:
    """Return one permission id by code."""
    return connection.execute(
        sa.text("SELECT id FROM unified_permissions WHERE code = :code LIMIT 1"),
        {"code": code},
    ).scalar_one_or_none()


def _upsert_permission(connection, item: dict) -> int:
    """Create or update one permission node idempotently."""
    parent_id = _permission_id(connection, item["parent_code"]) if item["parent_code"] else None
    permission_id = _permission_id(connection, item["code"])
    payload = {
        "parent_id": parent_id,
        "type": item["type"],
        "code": item["code"],
        "name": item["name"],
        "path": item["path"],
        "component": item["component"],
        "icon": item["icon"],
        "method": item["method"],
        "route_name": item["route_name"],
        "sort": item["sort"],
    }
    if permission_id is None:
        return connection.execute(
            sa.text(
                """
                INSERT INTO unified_permissions (
                    parent_id, type, code, name, path, component, icon, method,
                    route_name, sort, status, is_deleted, created_by, updated_by
                )
                VALUES (
                    :parent_id, :type, :code, :name, :path, :component, :icon, :method,
                    :route_name, :sort, 'ACTIVE', false, 1, 1
                )
                RETURNING id
                """
            ),
            payload,
        ).scalar_one()

    connection.execute(
        sa.text(
            """
            UPDATE unified_permissions
            SET parent_id = :parent_id,
                type = :type,
                name = :name,
                path = :path,
                component = :component,
                icon = :icon,
                method = :method,
                route_name = :route_name,
                sort = :sort,
                status = 'ACTIVE',
                is_deleted = false,
                updated_by = 1
            WHERE id = :permission_id
            """
        ),
        {**payload, "permission_id": permission_id},
    )
    return int(permission_id)


def _grant_from_permission(connection, source_code: str, target_id: int) -> None:
    """Grant target permission to roles that already own the source permission."""
    source_id = _permission_id(connection, source_code)
    if source_id is None:
        return
    connection.execute(
        sa.text(
            """
            INSERT INTO unified_role_permissions (role_id, permission_id, created_by)
            SELECT role_id, :target_id, 1
            FROM unified_role_permissions
            WHERE permission_id = :source_id
            ON CONFLICT (role_id, permission_id) DO NOTHING
            """
        ),
        {"source_id": source_id, "target_id": target_id},
    )


def _coupon_columns() -> tuple[sa.Column, ...]:
    """Return operation coupon column definitions."""
    return (
        sa.Column("coupon_no", sa.String(length=64), nullable=False, comment="优惠券编号"),
        sa.Column("coupon_name", sa.String(length=128), nullable=False, comment="优惠券名称"),
        sa.Column("coupon_type", sa.String(length=32), nullable=False, comment="优惠券类型"),
        sa.Column("discount_type", sa.String(length=32), nullable=False, comment="优惠方式"),
        sa.Column("amount_value", sa.Numeric(12, 2), nullable=False, comment="优惠金额或折扣"),
        sa.Column("threshold_type", sa.String(length=32), nullable=False, comment="使用门槛类型"),
        sa.Column("threshold_amount", sa.Numeric(12, 2), nullable=True, comment="使用门槛金额"),
        sa.Column("issued_quantity", sa.Integer(), server_default=sa.text("0"), nullable=False, comment="发放数量"),
        sa.Column("used_quantity", sa.Integer(), server_default=sa.text("0"), nullable=False, comment="已使用数量"),
        sa.Column("status", sa.String(length=32), server_default=sa.text("'IN_PROGRESS'"), nullable=False, comment="优惠券状态"),
        sa.Column("valid_start", sa.DateTime(timezone=True), nullable=False, comment="有效期开始时间"),
        sa.Column("valid_end", sa.DateTime(timezone=True), nullable=False, comment="有效期结束时间"),
        sa.Column("rule_config", sa.JSON(), nullable=True, comment="优惠券规则配置"),
        sa.Column("description", sa.Text(), nullable=True, comment="优惠券描述"),
        sa.Column("is_deleted", sa.Boolean(), server_default=sa.text("false"), nullable=False, comment="是否删除"),
        sa.Column("created_by", sa.Integer(), nullable=True, comment="创建人ID"),
        sa.Column("updated_by", sa.Integer(), nullable=True, comment="更新人ID"),
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False, comment="主键ID"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="创建时间"),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False, comment="更新时间"),
    )


def _create_or_align_coupon_table(connection) -> None:
    """Create the coupon table or add missing columns when the table already exists."""
    inspector = sa.inspect(connection)
    if TABLE_NAME not in inspector.get_table_names():
        op.create_table(
            TABLE_NAME,
            *_coupon_columns(),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("coupon_no", name="uq_operation_coupons_coupon_no"),
            comment="运营优惠券表",
        )
    else:
        existing_columns = {item["name"] for item in inspector.get_columns(TABLE_NAME)}
        for column in _coupon_columns():
            if column.name not in existing_columns:
                op.add_column(TABLE_NAME, column)
        if connection.dialect.name == "postgresql":
            op.execute(sa.text("COMMENT ON TABLE operation_coupons IS '运营优惠券表'"))
            for column_name, comment in (
                ("coupon_no", "优惠券编号"),
                ("coupon_name", "优惠券名称"),
                ("coupon_type", "优惠券类型"),
                ("discount_type", "优惠方式"),
                ("amount_value", "优惠金额或折扣"),
                ("threshold_type", "使用门槛类型"),
                ("threshold_amount", "使用门槛金额"),
                ("issued_quantity", "发放数量"),
                ("used_quantity", "已使用数量"),
                ("status", "优惠券状态"),
                ("valid_start", "有效期开始时间"),
                ("valid_end", "有效期结束时间"),
                ("rule_config", "优惠券规则配置"),
                ("description", "优惠券描述"),
                ("is_deleted", "是否删除"),
                ("created_by", "创建人ID"),
                ("updated_by", "更新人ID"),
                ("id", "主键ID"),
                ("created_at", "创建时间"),
                ("updated_at", "更新时间"),
            ):
                op.execute(sa.text(f"COMMENT ON COLUMN operation_coupons.{column_name} IS '{comment}'"))

    inspector = sa.inspect(connection)
    unique_constraints = {item["name"] for item in inspector.get_unique_constraints(TABLE_NAME)}
    if "uq_operation_coupons_coupon_no" not in unique_constraints:
        op.create_unique_constraint("uq_operation_coupons_coupon_no", TABLE_NAME, ["coupon_no"])

    inspector = sa.inspect(connection)
    existing_indexes = {item["name"] for item in inspector.get_indexes(TABLE_NAME)}
    for index_name, columns in (
        ("ix_operation_coupons_coupon_name", ["coupon_name"]),
        ("ix_operation_coupons_coupon_type", ["coupon_type"]),
        ("ix_operation_coupons_status", ["status"]),
        ("ix_operation_coupons_valid_start", ["valid_start"]),
        ("ix_operation_coupons_valid_end", ["valid_end"]),
    ):
        if index_name not in existing_indexes:
            op.create_index(index_name, TABLE_NAME, columns, unique=False)


def _seed_coupon_rows(connection) -> None:
    """Seed the existing prototype coupon rows when the table is empty."""
    existing_count = connection.execute(sa.text(f"SELECT COUNT(*) FROM {TABLE_NAME}")).scalar() or 0
    if existing_count:
        return
    coupon_table = sa.table(
        TABLE_NAME,
        sa.column("coupon_no", sa.String),
        sa.column("coupon_name", sa.String),
        sa.column("coupon_type", sa.String),
        sa.column("discount_type", sa.String),
        sa.column("amount_value", sa.Numeric),
        sa.column("threshold_type", sa.String),
        sa.column("threshold_amount", sa.Numeric),
        sa.column("issued_quantity", sa.Integer),
        sa.column("used_quantity", sa.Integer),
        sa.column("status", sa.String),
        sa.column("valid_start", sa.DateTime(timezone=True)),
        sa.column("valid_end", sa.DateTime(timezone=True)),
        sa.column("rule_config", sa.JSON),
        sa.column("description", sa.Text),
        sa.column("is_deleted", sa.Boolean),
        sa.column("created_by", sa.Integer),
        sa.column("updated_by", sa.Integer),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    rows = [
        ("新用户专享券", "FULL_REDUCTION", "AMOUNT", 100, "ORDER_AMOUNT", 1000, 500, 328, "IN_PROGRESS", "2026-01-01T00:00:00+08:00", "2026-06-30T23:59:59+08:00", "新用户报名满1000减100"),
        ("消课课程专享", "DISCOUNT", "PERCENT", 9, "NO_THRESHOLD", None, 200, 156, "IN_PROGRESS", "2026-03-01T00:00:00+08:00", "2026-04-30T23:59:59+08:00", "消课课程专享9折"),
        ("春节特惠券", "CASH", "AMOUNT", 200, "ORDER_AMOUNT", 2000, 100, 100, "EXPIRED", "2026-01-20T00:00:00+08:00", "2026-02-20T23:59:59+08:00", "春节报名抵扣200元"),
        ("暑期冲刺满减券", "FULL_REDUCTION", "AMOUNT", 150, "ORDER_AMOUNT", 1500, 360, 188, "IN_PROGRESS", "2026-06-01T00:00:00+08:00", "2026-08-31T23:59:59+08:00", "暑期冲刺班满1500减150"),
        ("老学员续费券", "CASH", "AMOUNT", 80, "ORDER_AMOUNT", 800, 280, 96, "ISSUED", "2026-04-15T00:00:00+08:00", "2026-07-31T23:59:59+08:00", "老学员续费抵扣80元"),
        ("企业团报折扣券", "DISCOUNT", "PERCENT", 8.8, "ORDER_AMOUNT", 3000, 120, 54, "IN_PROGRESS", "2026-05-01T00:00:00+08:00", "2026-08-30T23:59:59+08:00", "企业团报8.8折"),
        ("报名立减券", "FULL_REDUCTION", "AMOUNT", 50, "ORDER_AMOUNT", 500, 800, 420, "IN_PROGRESS", "2026-05-05T00:00:00+08:00", "2026-07-30T23:59:59+08:00", "报名订单满500减50"),
        ("就业班专属券", "CASH", "AMOUNT", 300, "ORDER_AMOUNT", 3500, 90, 36, "ISSUED", "2026-04-20T00:00:00+08:00", "2026-09-15T23:59:59+08:00", "就业班专属抵扣300元"),
        ("技能提升折扣券", "DISCOUNT", "PERCENT", 9.5, "NO_THRESHOLD", None, 260, 88, "IN_PROGRESS", "2026-05-18T00:00:00+08:00", "2026-08-18T23:59:59+08:00", "技能提升课程9.5折"),
        ("认证考试报名券", "FULL_REDUCTION", "AMOUNT", 120, "ORDER_AMOUNT", 1200, 180, 61, "ISSUED", "2026-06-10T00:00:00+08:00", "2026-10-10T23:59:59+08:00", "认证考试报名满1200减120"),
        ("会员日满减券", "FULL_REDUCTION", "AMOUNT", 60, "ORDER_AMOUNT", 600, 420, 140, "IN_PROGRESS", "2026-06-18T00:00:00+08:00", "2026-07-18T23:59:59+08:00", "会员日满600减60"),
        ("开班福利券", "CASH", "AMOUNT", 180, "ORDER_AMOUNT", 1800, 160, 77, "IN_PROGRESS", "2026-06-01T00:00:00+08:00", "2026-09-01T23:59:59+08:00", "开班福利抵扣180元"),
        ("线上课程折扣券", "DISCOUNT", "PERCENT", 9.2, "NO_THRESHOLD", None, 320, 126, "ISSUED", "2026-05-25T00:00:00+08:00", "2026-08-25T23:59:59+08:00", "线上课程9.2折"),
        ("复购专享券", "FULL_REDUCTION", "AMOUNT", 90, "ORDER_AMOUNT", 900, 240, 68, "IN_PROGRESS", "2026-06-05T00:00:00+08:00", "2026-09-05T23:59:59+08:00", "复购订单满900减90"),
        ("校区拉新券", "CASH", "AMOUNT", 70, "ORDER_AMOUNT", 700, 500, 203, "ISSUED", "2026-04-01T00:00:00+08:00", "2026-07-20T23:59:59+08:00", "校区拉新抵扣70元"),
        ("高阶班满减券", "FULL_REDUCTION", "AMOUNT", 260, "ORDER_AMOUNT", 3200, 100, 34, "IN_PROGRESS", "2026-05-10T00:00:00+08:00", "2026-08-10T23:59:59+08:00", "高阶班满3200减260"),
        ("周末体验券", "DISCOUNT", "PERCENT", 8.5, "NO_THRESHOLD", None, 300, 98, "EXPIRED", "2026-02-01T00:00:00+08:00", "2026-03-01T23:59:59+08:00", "周末体验课程8.5折"),
        ("二建冲刺券", "CASH", "AMOUNT", 220, "ORDER_AMOUNT", 2500, 140, 49, "ISSUED", "2026-05-15T00:00:00+08:00", "2026-08-15T23:59:59+08:00", "二建冲刺抵扣220元"),
        ("消防专场券", "FULL_REDUCTION", "AMOUNT", 130, "ORDER_AMOUNT", 1600, 210, 72, "IN_PROGRESS", "2026-06-12T00:00:00+08:00", "2026-09-12T23:59:59+08:00", "消防专场满1600减130"),
        ("资料包抵扣券", "CASH", "AMOUNT", 30, "ORDER_AMOUNT", 300, 600, 260, "ISSUED", "2026-04-10T00:00:00+08:00", "2026-07-10T23:59:59+08:00", "资料包抵扣30元"),
        ("社群转介绍券", "FULL_REDUCTION", "AMOUNT", 110, "ORDER_AMOUNT", 1100, 260, 93, "IN_PROGRESS", "2026-06-20T00:00:00+08:00", "2026-09-20T23:59:59+08:00", "社群转介绍满1100减110"),
        ("老带新折扣券", "DISCOUNT", "PERCENT", 9, "ORDER_AMOUNT", 1000, 220, 75, "ISSUED", "2026-05-01T00:00:00+08:00", "2026-08-01T23:59:59+08:00", "老带新报名9折"),
        ("春季体验券", "CASH", "AMOUNT", 40, "ORDER_AMOUNT", 400, 380, 380, "EXPIRED", "2026-03-01T00:00:00+08:00", "2026-03-31T23:59:59+08:00", "春季体验抵扣40元"),
        ("女神节折扣券", "DISCOUNT", "PERCENT", 8.8, "NO_THRESHOLD", None, 180, 180, "EXPIRED", "2026-03-05T00:00:00+08:00", "2026-03-12T23:59:59+08:00", "女神节课程8.8折"),
        ("元旦报名券", "FULL_REDUCTION", "AMOUNT", 100, "ORDER_AMOUNT", 1000, 300, 300, "EXPIRED", "2026-01-01T00:00:00+08:00", "2026-01-10T23:59:59+08:00", "元旦报名满1000减100"),
    ]
    seed_rows = []
    for index, row in enumerate(rows, start=1):
        (
            coupon_name,
            coupon_type,
            discount_type,
            amount_value,
            threshold_type,
            threshold_amount,
            issued_quantity,
            used_quantity,
            status,
            valid_start,
            valid_end,
            description,
        ) = row
        created_at = _dt(f"2026-05-{max(1, 22 - index):02d}T09:00:00+08:00")
        seed_rows.append(
            {
                "coupon_no": f"YHQ20260715{index:04d}",
                "coupon_name": coupon_name,
                "coupon_type": coupon_type,
                "discount_type": discount_type,
                "amount_value": amount_value,
                "threshold_type": threshold_type,
                "threshold_amount": threshold_amount,
                "issued_quantity": issued_quantity,
                "used_quantity": used_quantity,
                "status": status,
                "valid_start": _dt(valid_start),
                "valid_end": _dt(valid_end),
                "rule_config": None,
                "description": description,
                "is_deleted": False,
                "created_by": 1,
                "updated_by": 1,
                "created_at": created_at,
                "updated_at": created_at,
            }
        )
    op.bulk_insert(coupon_table, seed_rows)


def _sync_coupon_permissions(connection) -> None:
    """Align coupon menu and operation permissions."""
    permissions = (
        {
            "code": "operation:management:menu",
            "name": "运营管理",
            "type": "MENU",
            "parent_code": None,
            "path": None,
            "component": None,
            "icon": "megaphone",
            "method": None,
            "route_name": None,
            "sort": 70,
        },
        {
            "code": "operation:coupon:menu",
            "name": "优惠券",
            "type": "MENU",
            "parent_code": "operation:management:menu",
            "path": "/operation/coupons",
            "component": "operation/CouponManagementPage",
            "icon": "ticket",
            "method": None,
            "route_name": "OperationCouponManagement",
            "sort": 20,
        },
        {
            "code": "operation:coupon:list",
            "name": "查看优惠券列表",
            "type": "VIEW",
            "parent_code": "operation:coupon:menu",
            "path": "/api/admin/operation/coupons",
            "component": None,
            "icon": None,
            "method": "GET",
            "route_name": None,
            "sort": 0,
        },
        {
            "code": "operation:coupon:create",
            "name": "新增优惠券",
            "type": "BUTTON",
            "parent_code": "operation:coupon:menu",
            "path": "/api/admin/operation/coupons",
            "component": None,
            "icon": None,
            "method": "POST",
            "route_name": None,
            "sort": 10,
        },
        {
            "code": "operation:coupon:update",
            "name": "编辑优惠券",
            "type": "BUTTON",
            "parent_code": "operation:coupon:menu",
            "path": "/api/admin/operation/coupons/{coupon_id}",
            "component": None,
            "icon": None,
            "method": "PUT",
            "route_name": None,
            "sort": 20,
        },
    )
    ids_by_code: dict[str, int] = {}
    for item in permissions:
        permission_id = _upsert_permission(connection, item)
        ids_by_code[item["code"]] = permission_id
        if item["parent_code"]:
            _grant_from_permission(connection, item["parent_code"], permission_id)
    super_admin_role_id = connection.execute(
        sa.text("SELECT id FROM unified_roles WHERE code = 'SUPER_ADMIN' AND is_deleted = false")
    ).scalar()
    if super_admin_role_id is not None:
        for permission_id in ids_by_code.values():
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
    """Create coupon persistence and align coupon permissions."""
    connection = op.get_bind()
    _create_or_align_coupon_table(connection)
    _seed_coupon_rows(connection)
    _sync_coupon_permissions(connection)


def downgrade() -> None:
    """Remove coupon create/edit permissions and coupon persistence."""
    connection = op.get_bind()
    for code in ("operation:coupon:update", "operation:coupon:create"):
        permission_id = _permission_id(connection, code)
        if permission_id is None:
            continue
        connection.execute(
            sa.text("DELETE FROM unified_role_permissions WHERE permission_id = :permission_id"),
            {"permission_id": permission_id},
        )
        connection.execute(
            sa.text(
                """
                UPDATE unified_permissions
                SET is_deleted = true,
                    status = 'DISABLED',
                    updated_by = 1
                WHERE id = :permission_id
                """
            ),
            {"permission_id": permission_id},
        )
    if TABLE_NAME in sa.inspect(connection).get_table_names():
        op.drop_table(TABLE_NAME)
