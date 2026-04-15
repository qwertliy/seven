from pydantic import BaseModel, Field


class UserCreateRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=6, max_length=128)
    real_name: str = Field(alias="realName", min_length=1, max_length=64)
    phone: str | None = None
    email: str | None = None
    department_id: int | None = Field(default=None, alias="departmentId")
    post_id: int | None = Field(default=None, alias="postId")
    status: str = "ACTIVE"
    role_ids: list[int] = Field(default_factory=list, alias="roleIds")


class UserUpdateRequest(BaseModel):
    real_name: str = Field(alias="realName", min_length=1, max_length=64)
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
