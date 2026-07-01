from sqlalchemy import Boolean, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import AuditMixin, Base, TimestampMixin


class UnifiedCompany(AuditMixin, Base):
    __tablename__ = "unified_companies"

    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    short_name: Mapped[str | None] = mapped_column(String(64))
    credit_code: Mapped[str | None] = mapped_column(String(32))
    legal_person: Mapped[str | None] = mapped_column(String(64))
    contact_phone: Mapped[str | None] = mapped_column(String(20))
    address: Mapped[str | None] = mapped_column(String(255))
    logo_url: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class UnifiedDepartment(AuditMixin, Base):
    __tablename__ = "unified_departments"

    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("unified_companies.id"), nullable=False)
    site_id: Mapped[int | None] = mapped_column(ForeignKey("education_sites.id"), index=True, comment="所属站点ID")
    site_name_snapshot: Mapped[str | None] = mapped_column(String(128), comment="所属站点名称快照")
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("unified_departments.id"))
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    leader: Mapped[str | None] = mapped_column(String(64))
    leader_user_id: Mapped[int | None] = mapped_column(ForeignKey("unified_users.id"))
    phone: Mapped[str | None] = mapped_column(String(32))
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class UnifiedPost(AuditMixin, Base):
    __tablename__ = "unified_posts"

    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class UnifiedUser(AuditMixin, Base):
    __tablename__ = "unified_users"

    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    real_name: Mapped[str] = mapped_column(String(64), nullable=False)
    avatar: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(128))
    department_id: Mapped[int | None] = mapped_column(ForeignKey("unified_departments.id"))
    post_id: Mapped[int | None] = mapped_column(ForeignKey("unified_posts.id"))
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    token_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_login_at: Mapped[str | None] = mapped_column(String(64))
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)

    roles: Mapped[list["UnifiedRole"]] = relationship(
        secondary="unified_user_roles",
        back_populates="users",
    )
    wechat_profile: Mapped["UnifiedUserWechatProfile | None"] = relationship(
        back_populates="user",
        uselist=False,
    )


class UnifiedUserWechatProfile(AuditMixin, Base):
    __tablename__ = "unified_user_wechat_profiles"
    __table_args__ = (UniqueConstraint("user_id", name="uq_unified_user_wechat_profiles_user"),)

    user_id: Mapped[int] = mapped_column(ForeignKey("unified_users.id"), nullable=False, index=True)
    wechat: Mapped[str | None] = mapped_column(String(100))
    wechat_qr_code_url: Mapped[str | None] = mapped_column(String(255))
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)

    user: Mapped[UnifiedUser] = relationship(back_populates="wechat_profile")


class UnifiedRole(AuditMixin, Base):
    __tablename__ = "unified_roles"

    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    data_scope: Mapped[str] = mapped_column(String(32), default="ALL", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)

    users: Mapped[list[UnifiedUser]] = relationship(secondary="unified_user_roles", back_populates="roles")
    permissions: Mapped[list["UnifiedPermission"]] = relationship(
        secondary="unified_role_permissions",
        back_populates="roles",
    )


class UnifiedPermission(AuditMixin, Base):
    __tablename__ = "unified_permissions"

    legacy_id: Mapped[int | None] = mapped_column(Integer, index=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("unified_permissions.id"))
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    code: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    path: Mapped[str | None] = mapped_column(String(255))
    component: Mapped[str | None] = mapped_column(String(255))
    icon: Mapped[str | None] = mapped_column(String(128))
    method: Mapped[str | None] = mapped_column(String(16))
    route_name: Mapped[str | None] = mapped_column(String(128))
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)

    roles: Mapped[list[UnifiedRole]] = relationship(
        secondary="unified_role_permissions",
        back_populates="permissions",
    )


class DataPermissionRule(AuditMixin, Base):
    __tablename__ = "data_permission_rules"
    __table_args__ = (UniqueConstraint("role_id", "module", name="uq_data_permission_rules_role_module"),)

    role_id: Mapped[int] = mapped_column(ForeignKey("unified_roles.id"), nullable=False)
    module: Mapped[str] = mapped_column(String(128), nullable=False, default="*")
    scope_type: Mapped[str] = mapped_column(String(32), nullable=False)
    scope_value: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class OperationPermissionRule(AuditMixin, Base):
    __tablename__ = "operation_permission_rules"
    __table_args__ = (
        UniqueConstraint("role_id", "permission_id", name="uq_operation_permission_rules_role_permission"),
        {"comment": "操作权限范围规则表"},
    )

    role_id: Mapped[int] = mapped_column(ForeignKey("unified_roles.id"), nullable=False, comment="角色ID")
    permission_id: Mapped[int] = mapped_column(ForeignKey("unified_permissions.id"), nullable=False, comment="权限ID")
    scope_type: Mapped[str] = mapped_column(String(32), nullable=False, comment="权限范围类型")
    scope_value: Mapped[str | None] = mapped_column(String(255), comment="权限范围值")
    related_user_fields: Mapped[list[str] | None] = mapped_column(JSON, comment="相关用户ID字段列表")
    default_user_field: Mapped[str | None] = mapped_column(String(64), comment="默认用户ID字段")
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False, comment="状态")
    created_by: Mapped[int | None] = mapped_column(Integer, comment="创建人ID")
    updated_by: Mapped[int | None] = mapped_column(Integer, comment="更新人ID")
    remark: Mapped[str | None] = mapped_column(Text, comment="备注")

    permission: Mapped["UnifiedPermission"] = relationship("UnifiedPermission", foreign_keys=[permission_id])


class UnifiedUserRole(Base):
    __tablename__ = "unified_user_roles"
    __table_args__ = (UniqueConstraint("user_id", "role_id", name="uq_unified_user_roles_user_role"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("unified_users.id"), nullable=False)
    role_id: Mapped[int] = mapped_column(ForeignKey("unified_roles.id"), nullable=False)
    created_at: Mapped[str | None] = mapped_column(String(64))
    created_by: Mapped[int | None] = mapped_column(Integer)


class UnifiedRolePermission(Base):
    __tablename__ = "unified_role_permissions"
    __table_args__ = (UniqueConstraint("role_id", "permission_id", name="uq_unified_role_permissions_role_permission"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("unified_roles.id"), nullable=False)
    permission_id: Mapped[int] = mapped_column(ForeignKey("unified_permissions.id"), nullable=False)
    created_at: Mapped[str | None] = mapped_column(String(64))
    created_by: Mapped[int | None] = mapped_column(Integer)


class SystemDict(AuditMixin, Base):
    __tablename__ = "system_dicts"

    dict_type: Mapped[str] = mapped_column(String(64), nullable=False)
    dict_code: Mapped[str] = mapped_column(String(64), nullable=False)
    dict_label: Mapped[str] = mapped_column(String(128), nullable=False)
    dict_value: Mapped[str] = mapped_column(String(128), nullable=False)
    sort: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class SystemConfig(AuditMixin, Base):
    __tablename__ = "system_configs"

    config_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    config_value: Mapped[str] = mapped_column(Text, nullable=False)
    config_name: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    is_encrypted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[int | None] = mapped_column(Integer)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(Text)


class SystemLog(TimestampMixin, Base):
    __tablename__ = "system_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    module: Mapped[str] = mapped_column(String(64), nullable=False)
    module_name: Mapped[str | None] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    operation_type: Mapped[str | None] = mapped_column(String(32), index=True)
    content: Mapped[str | None] = mapped_column(String(512))
    operator_id: Mapped[int | None] = mapped_column(Integer)
    operator_name: Mapped[str | None] = mapped_column(String(64))
    target_type: Mapped[str | None] = mapped_column(String(64))
    target_id: Mapped[str | None] = mapped_column(String(64))
    target_name: Mapped[str | None] = mapped_column(String(128))
    request_method: Mapped[str | None] = mapped_column(String(16))
    request_path: Mapped[str | None] = mapped_column(String(255))
    request_params: Mapped[str | None] = mapped_column(Text)
    diff_data: Mapped[str | None] = mapped_column(Text)
    success: Mapped[bool | None] = mapped_column(Boolean, index=True)
    status_code: Mapped[int | None] = mapped_column(Integer)
    result_code: Mapped[str | None] = mapped_column(String(64))
    result_message: Mapped[str | None] = mapped_column(Text, comment="结果消息")
    ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(255))
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    is_sensitive: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    source: Mapped[str | None] = mapped_column(String(32))
