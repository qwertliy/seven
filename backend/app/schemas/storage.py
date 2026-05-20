from pydantic import BaseModel, Field


class UploadCredentialRequest(BaseModel):
    filename: str = Field(alias="filename", min_length=1, max_length=255)
    biz_type: str = Field(default="common", alias="bizType", max_length=64)
    visibility: str = Field(default="PRIVATE", max_length=16)


class FileAccessUrlRequest(BaseModel):
    key: str = Field(min_length=1, max_length=512)
    visibility: str = Field(default="PRIVATE", max_length=16)
    expires_seconds: int = Field(default=600, alias="expiresSeconds", ge=60, le=3600)
    biz_type: str | None = Field(default=None, alias="bizType", max_length=64)
    biz_id: int | None = Field(default=None, alias="bizId", ge=1)


class FilePreviewHtmlRequest(FileAccessUrlRequest):
    filename: str | None = Field(default=None, max_length=255)
