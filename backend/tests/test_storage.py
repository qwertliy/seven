import json
from types import SimpleNamespace
from pathlib import Path
import tempfile
import zipfile
from urllib.parse import parse_qs, urlparse

import pytest

from app.api.admin import storage as storage_api
from app.core.exceptions import AppError
from app.schemas.storage import FileAccessUrlRequest, FilePreviewHtmlRequest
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


def test_private_access_route_accepts_contract_context(monkeypatch) -> None:
    """Verify private access signing accepts contract business context."""
    monkeypatch.setattr(storage, "get_settings", _settings)
    called = {}

    def _assert_contract_file_access(db, contract_id, key, current_user):
        called["db"] = db
        called["contract_id"] = contract_id
        called["key"] = key
        called["current_user"] = current_user

    monkeypatch.setattr(storage_api, "assert_contract_file_access", _assert_contract_file_access)

    response = storage_api.create_file_access_url_route(
        FileAccessUrlRequest.model_validate(
            {
                "key": "jh-edu/crm_contract/2026/05/20/contract.pdf",
                "visibility": "PRIVATE",
                "bizType": "crm_contract",
                "bizId": 1,
            }
        ),
        db=SimpleNamespace(marker="db"),
        current_user=SimpleNamespace(marker="user"),
    )

    payload = json.loads(response.body)

    assert payload["data"]["visibility"] == "PRIVATE"
    assert called["contract_id"] == 1
    assert called["key"] == "jh-edu/crm_contract/2026/05/20/contract.pdf"


def test_docx_preview_html_contains_text(monkeypatch) -> None:
    """Verify DOCX preview renders readable HTML for text content."""
    monkeypatch.setattr(storage, "get_settings", _settings)

    with tempfile.TemporaryDirectory() as tmp_dir:
        docx_path = Path(tmp_dir) / "sample.docx"
        document_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    <w:p>
      <w:r>
        <w:t>Hello DOCX Preview</w:t>
      </w:r>
    </w:p>
    <w:sectPr />
  </w:body>
</w:document>"""
        with zipfile.ZipFile(docx_path, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("[Content_Types].xml", "<?xml version='1.0' encoding='UTF-8'?><Types xmlns='http://schemas.openxmlformats.org/package/2006/content-types'/>")
            archive.writestr("word/document.xml", document_xml)
            archive.writestr(
                "word/_rels/document.xml.rels",
                """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>""",
            )

        html = storage.create_word_preview_html(file_url=docx_path.as_uri(), filename="sample.docx")

    assert "Hello DOCX Preview" in html
    assert "<iframe" not in html


def test_preview_route_rejects_doc_files(monkeypatch) -> None:
    """Verify online preview only accepts DOCX files."""
    monkeypatch.setattr(storage, "get_settings", _settings)

    with pytest.raises(AppError) as error:
        storage_api.create_file_preview_html_route(
            FilePreviewHtmlRequest.model_validate(
                {
                    "key": "jh-edu/crm_contract/2026/05/20/contract.doc",
                    "filename": "contract.doc",
                    "visibility": "PRIVATE",
                    "bizType": "crm_contract",
                    "bizId": 1,
                }
            ),
            db=SimpleNamespace(marker="db"),
            current_user=SimpleNamespace(marker="user"),
        )

    assert error.value.code == "STORAGE-DOC-PREVIEW-004"
