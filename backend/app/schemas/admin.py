from pydantic import BaseModel, ConfigDict, Field


class DepartmentItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    company_id: int = Field(alias="companyId")
    parent_id: int | None = Field(default=None, alias="parentId")
    status: str


class PostItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    status: str


class PermissionItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    type: str
    path: str | None = None
    route_name: str | None = Field(default=None, alias="routeName")
    status: str


class RoleItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    data_scope: str = Field(alias="dataScope")
    status: str
    is_system: bool = Field(alias="isSystem")


class UserItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    real_name: str = Field(alias="realName")
    avatar: str | None = None
    phone: str | None = None
    email: str | None = None
    status: str
    token_version: int = Field(alias="tokenVersion")


class CompanyItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    short_name: str | None = Field(default=None, alias="shortName")
    credit_code: str | None = Field(default=None, alias="creditCode")
    legal_person: str | None = Field(default=None, alias="legalPerson")
    contact_phone: str | None = Field(default=None, alias="contactPhone")
    address: str | None = None
    logo_url: str | None = Field(default=None, alias="logoUrl")
    status: str
    remark: str | None = None
