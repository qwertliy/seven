from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest

from app.api.admin import storage as storage_api
from app.core.exceptions import AppError
from app.schemas.storage import FileAccessUrlRequest
from app.services import storage


def _settings() -> SimpleNamespace:
    """Build test settings for the Qiniu storage service."""
    return SimpleNamespace(
        qiniu_access_key="test-access-key",
        qiniu_secret_key="test-secret-key",
        qiniu_default_bucket=None,
        qiniu_public_bucket="public-bucket",
        qiniu_private_bucket="private-bucket",
        qiniu_domain=None,
        qiniu_public_domain="https://public-cdn.example.com",
        qiniu_private_domain="private-cdn.example.com",
        qiniu_base_dir="jh-edu",
        qiniu_upload_url="https://up-z2.qiniup.com",
    )


def test_upload_credential_uses_public_and_private_bucket_domains(monkeypatch) -> None:
    """Verify upload credentials select bucket and domain by visibility."""
    monkeypatch.setattr(storage, "get_settings", _settings)

    private_credential = storage.create_upload_credential(
        filename="internal.pdf",
        biz_type="crm/bidding",
    )
    public_credential = storage.create_upload_credential(
        filename="poster.png",
        biz_type="portal/banner",
        visibility="PUBLIC",
    )

    assert private_credential["bucket"] == "private-bucket"
    assert private_credential["visibility"] == "PRIVATE"
    assert private_credential["url"] is None
    assert public_credential["bucket"] == "public-bucket"
    assert public_credential["visibility"] == "PUBLIC"
    assert public_credential["url"].startswith("https://public-cdn.example.com/")


def test_access_url_uses_private_domain_and_download_token(monkeypatch) -> None:
    """Verify private reads are signed against the private CDN domain."""
    monkeypatch.setattr(storage, "get_settings", _settings)

    response = storage.create_private_access_url(
        key="jh-edu/crm/bidding/2026/04/27/internal.pdf",
        visibility="PRIVATE",
        expires_seconds=600,
    )
    parsed = urlparse(response["url"])
    query = parse_qs(parsed.query)

    assert response["visibility"] == "PRIVATE"
    assert parsed.netloc == "private-cdn.example.com"
    assert "e" in query
    assert "token" in query


def test_public_access_url_uses_public_domain_without_download_token(monkeypatch) -> None:
    """Verify public reads use the public CDN domain without a private token."""
    monkeypatch.setattr(storage, "get_settings", _settings)

    response = storage.create_private_access_url(
        key="jh-edu/portal/banner/2026/04/27/poster.png",
        visibility="PUBLIC",
    )
    parsed = urlparse(response["url"])

    assert response["visibility"] == "PUBLIC"
    assert response["expiresAt"] is None
    assert parsed.netloc == "public-cdn.example.com"
    assert parsed.query == ""


def test_private_access_route_requires_business_context() -> None:
    """Verify private access signing refuses requests without business context."""
    with pytest.raises(AppError) as error:
        storage_api.create_file_access_url_route(
            FileAccessUrlRequest(
                key="jh-edu/crm/bidding/2026/04/27/internal.pdf",
                visibility="PRIVATE",
            ),
            db=None,
            current_user=None,
        )

    assert error.value.code == "STORAGE-FILE-CONTEXT-001"
