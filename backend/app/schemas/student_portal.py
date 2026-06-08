from typing import Any

from pydantic import BaseModel, Field

from app.schemas.education_lifecycle import MaterialSubmissionItemRequest


class StudentSmsCodeRequest(BaseModel):
    """Validate one student SMS-code request."""

    phone: str = Field(min_length=1, max_length=32)


class StudentLoginRequest(BaseModel):
    """Validate one student phone-code login request."""

    phone: str = Field(min_length=1, max_length=32)
    code: str = Field(min_length=4, max_length=12)


class StudentRefreshTokenRequest(BaseModel):
    """Validate one student refresh-token request."""

    refresh_token: str = Field(alias="refreshToken", min_length=1)


class StudentMaterialSaveRequest(BaseModel):
    """Validate one student material save request."""

    items: list[MaterialSubmissionItemRequest] = Field(default_factory=list)


class StudentUploadCredentialRequest(BaseModel):
    """Validate one student material upload credential request."""

    filename: str = Field(min_length=1, max_length=255)
    field_code: str | None = Field(default=None, alias="fieldCode", max_length=64)


class StudentFileAccessUrlRequest(BaseModel):
    """Validate one student material private-file access request."""

    key: str = Field(min_length=1, max_length=512)
    field_code: str | None = Field(default=None, alias="fieldCode", max_length=64)
    expires_seconds: int = Field(default=600, alias="expiresSeconds", ge=60, le=3600)


class StudentOptionRequest(BaseModel):
    """Describe a student option item."""

    label: str
    value: str
    extra: dict[str, Any] | None = None
