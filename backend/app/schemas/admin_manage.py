from pydantic import BaseModel, Field


class ResetPasswordRequest(BaseModel):
    new_password: str = Field(alias="newPassword", min_length=6, max_length=128)


class AssignRolePermissionsRequest(BaseModel):
    permission_ids: list[int] = Field(default_factory=list, alias="permissionIds")


class SetDataPermissionRequest(BaseModel):
    module: str = Field(default="*", max_length=128)
    scope_type: str = Field(alias="scopeType")
    scope_value: str | None = Field(default=None, alias="scopeValue")


class BatchSetDataPermissionsRequest(BaseModel):
    rules: list[SetDataPermissionRequest] = Field(default_factory=list)


class CompanyCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    short_name: str | None = Field(default=None, alias="shortName", max_length=64)
    credit_code: str | None = Field(default=None, alias="creditCode", max_length=32)
    legal_person: str | None = Field(default=None, alias="legalPerson", max_length=64)
    contact_phone: str | None = Field(default=None, alias="contactPhone", max_length=20)
    address: str | None = Field(default=None, max_length=255)
    logo_url: str | None = Field(default=None, alias="logoUrl", max_length=255)
    status: str = "ACTIVE"
    remark: str | None = None


class CompanyUpdateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    short_name: str | None = Field(default=None, alias="shortName", max_length=64)
    credit_code: str | None = Field(default=None, alias="creditCode", max_length=32)
    legal_person: str | None = Field(default=None, alias="legalPerson", max_length=64)
    contact_phone: str | None = Field(default=None, alias="contactPhone", max_length=20)
    address: str | None = Field(default=None, max_length=255)
    logo_url: str | None = Field(default=None, alias="logoUrl", max_length=255)
    status: str = "ACTIVE"
    remark: str | None = None


class DepartmentCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    company_id: int = Field(alias="companyId")
    parent_id: int | None = Field(default=None, alias="parentId")
    leader: str | None = None
    leader_id: int | None = Field(default=None, alias="leaderId")
    phone: str | None = None
    sort: int = 0
    status: str = "ACTIVE"
    remark: str | None = None


class DepartmentUpdateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    company_id: int = Field(alias="companyId")
    parent_id: int | None = Field(default=None, alias="parentId")
    leader: str | None = None
    leader_id: int | None = Field(default=None, alias="leaderId")
    phone: str | None = None
    sort: int = 0
    status: str = "ACTIVE"
    remark: str | None = None


class UserCreateRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=6, max_length=128)
    real_name: str = Field(alias="realName", min_length=1, max_length=64)
    avatar: str | None = None
    phone: str | None = None
    email: str | None = None
    department_id: int | None = Field(default=None, alias="departmentId")
    post_id: int | None = Field(default=None, alias="postId")
    status: str = "ACTIVE"
    role_ids: list[int] = Field(default_factory=list, alias="roleIds")


class UserUpdateRequest(BaseModel):
    real_name: str = Field(alias="realName", min_length=1, max_length=64)
    avatar: str | None = None
    phone: str | None = None
    email: str | None = None
    department_id: int | None = Field(default=None, alias="departmentId")
    post_id: int | None = Field(default=None, alias="postId")
    status: str = "ACTIVE"
    role_ids: list[int] = Field(default_factory=list, alias="roleIds")


class RoleCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    data_scope: str = Field(default="ALL", alias="dataScope")
    status: str = "ACTIVE"
    is_system: bool = Field(default=False, alias="isSystem")
    permission_ids: list[int] = Field(default_factory=list, alias="permissionIds")
    remark: str | None = None


class RoleUpdateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    data_scope: str = Field(default="ALL", alias="dataScope")
    status: str = "ACTIVE"
    permission_ids: list[int] = Field(default_factory=list, alias="permissionIds")
    remark: str | None = None


class PostCreateRequest(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=128)
    sort: int = 0
    status: str = "ACTIVE"
    remark: str | None = None


class PostUpdateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    sort: int = 0
    status: str = "ACTIVE"
    remark: str | None = None


class PermissionCreateRequest(BaseModel):
    parent_id: int | None = Field(default=None, alias="parentId")
    type: str
    code: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=128)
    path: str | None = None
    component: str | None = None
    icon: str | None = None
    method: str | None = None
    route_name: str | None = Field(default=None, alias="routeName")
    sort: int = 0
    status: str = "ACTIVE"
    remark: str | None = None


class PermissionUpdateRequest(BaseModel):
    parent_id: int | None = Field(default=None, alias="parentId")
    type: str
    name: str = Field(min_length=1, max_length=128)
    path: str | None = None
    component: str | None = None
    icon: str | None = None
    method: str | None = None
    route_name: str | None = Field(default=None, alias="routeName")
    sort: int = 0
    status: str = "ACTIVE"
    remark: str | None = None
