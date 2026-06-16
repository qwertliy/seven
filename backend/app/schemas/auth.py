import re

from pydantic import BaseModel, ConfigDict, Field, field_validator


EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(alias="refreshToken", min_length=1)


class TokenData(BaseModel):
    access_token: str = Field(alias="accessToken")
    refresh_token: str = Field(alias="refreshToken")
    token_type: str = Field(alias="tokenType")
    expires_in: int = Field(alias="expiresIn")
    refresh_expires_in: int = Field(alias="refreshExpiresIn")


class LoginUserInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    real_name: str = Field(alias="realName")
    avatar: str | None = None
    phone: str | None = None
    email: str | None = None
    wechat: str | None = None
    wechat_qr_code_url: str | None = Field(default=None, alias="wechatQrCodeUrl")
    company_id: int | None = Field(default=None, alias="companyId")
    company_name: str | None = Field(default=None, alias="companyName")
    department_id: int | None = Field(default=None, alias="departmentId")
    department_name: str | None = Field(default=None, alias="departmentName")
    post_id: int | None = Field(default=None, alias="postId")
    post_name: str | None = Field(default=None, alias="postName")
    status: str
    last_login_at: str | None = Field(default=None, alias="lastLoginAt")
    role_codes: list[str] = Field(alias="roleCodes")
    role_names: list[str] = Field(default_factory=list, alias="roleNames")
    permission_codes: list[str] = Field(alias="permissionCodes")
    feishu_binding_status: str | None = Field(default=None, alias="feishuBindingStatus")
    feishu_last_synced_at: str | None = Field(default=None, alias="feishuLastSyncedAt")


class LoginResponse(BaseModel):
    token: TokenData
    user: LoginUserInfo


class ProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str | None = Field(default=None, max_length=128)
    wechat: str | None = Field(default=None, max_length=100)
    wechat_qr_code_url: str | None = Field(default=None, alias="wechatQrCodeUrl", max_length=255)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        """Normalize optional email text."""
        if value is None or not value.strip():
            return None
        normalized = value.strip()
        if not EMAIL_PATTERN.match(normalized):
            raise ValueError("邮箱格式不正确")
        return normalized


class PasswordChangeRequest(BaseModel):
    old_password: str = Field(alias="oldPassword", min_length=1, max_length=128)
    new_password: str = Field(alias="newPassword", min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, value: str) -> str:
        """Validate password complexity for self-service password changes."""
        has_letter = any(item.isalpha() for item in value)
        has_digit = any(item.isdigit() for item in value)
        if not has_letter or not has_digit:
            raise ValueError("新密码需至少包含字母和数字")
        return value
