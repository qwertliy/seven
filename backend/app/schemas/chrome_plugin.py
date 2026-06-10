from pydantic import BaseModel, Field


class ChromePluginLoginRequest(BaseModel):
    """Login payload used by the Chrome extension."""

    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class FireSignupFillLogRequest(BaseModel):
    """Record one Chrome extension fire signup autofill result."""

    target_url: str = Field(alias="targetUrl", min_length=1, max_length=500)
    success_fields: list[str] = Field(default_factory=list, alias="successFields")
    skipped_fields: list[str] = Field(default_factory=list, alias="skippedFields")
    failed_fields: list[dict[str, str]] = Field(default_factory=list, alias="failedFields")
    client_version: str | None = Field(default=None, alias="clientVersion", max_length=32)

