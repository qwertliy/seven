import base64
import hashlib
import hmac
import posixpath
import time
import uuid

from app.core.config import get_settings
from app.core.exceptions import AppError


def _urlsafe_base64_encode(data: bytes) -> str:
    """Encode bytes with Qiniu URL-safe base64 format."""
    return base64.urlsafe_b64encode(data).decode("utf-8")


def _normalize_object_name(filename: str) -> str:
    """Return a storage-safe object name while preserving the file extension."""
    raw_name = filename.strip() or "file"
    suffix = posixpath.splitext(raw_name)[1][:20]
    digest = hashlib.sha1(raw_name.encode("utf-8")).hexdigest()[:8]
    return f"{uuid.uuid4().hex}-{digest}{suffix}"


def build_storage_key(*, biz_type: str, filename: str) -> str:
    """Build a normalized Qiniu object key for one business file."""
    settings = get_settings()
    base_dir = settings.qiniu_base_dir.strip("/ ") or "jh-edu"
    biz_dir = (biz_type.strip("/ ") or "common").replace("..", "")
    date_dir = time.strftime("%Y/%m/%d", time.localtime())
    return posixpath.join(base_dir, biz_dir, date_dir, _normalize_object_name(filename))


def build_public_url(key: str) -> str:
    """Build the public file URL from Qiniu domain and object key."""
    return build_file_url(key=key, visibility="PUBLIC")


def _normalize_visibility(visibility: str | None) -> str:
    """Return normalized storage visibility."""
    normalized = (visibility or "PRIVATE").strip().upper()
    return "PUBLIC" if normalized == "PUBLIC" else "PRIVATE"


def get_bucket_name(visibility: str | None) -> str:
    """Return the configured bucket name for a visibility mode."""
    settings = get_settings()
    normalized = _normalize_visibility(visibility)
    bucket = (
        settings.qiniu_public_bucket
        if normalized == "PUBLIC"
        else settings.qiniu_private_bucket
    ) or settings.qiniu_default_bucket
    if not bucket:
        raise AppError("STORAGE-QINIU-CONFIG-001", "七牛云存储配置不完整", 500)
    return bucket


def get_bucket_domain(visibility: str | None) -> str:
    """Return the configured CDN domain for a visibility mode."""
    settings = get_settings()
    normalized = _normalize_visibility(visibility)
    domain = (
        settings.qiniu_public_domain
        if normalized == "PUBLIC"
        else settings.qiniu_private_domain
    ) or settings.qiniu_domain
    domain = (domain or "").strip().rstrip("/")
    if not domain:
        raise AppError("STORAGE-QINIU-CONFIG-002", "七牛云访问域名未配置", 500)
    if not domain.startswith(("http://", "https://")):
        domain = f"https://{domain}"
    return domain


def build_file_url(*, key: str, visibility: str | None = "PRIVATE") -> str:
    """Build a base file URL without private download token."""
    domain = get_bucket_domain(visibility)
    return f"{domain}/{key.lstrip('/')}"


def create_qiniu_upload_token(
    *,
    key: str,
    visibility: str | None = "PRIVATE",
    expires_seconds: int = 3600,
) -> str:
    """Create a Qiniu upload token for one object key."""
    settings = get_settings()
    if not settings.qiniu_access_key or not settings.qiniu_secret_key:
        raise AppError("STORAGE-QINIU-CONFIG-001", "七牛云存储配置不完整", 500)
    bucket = get_bucket_name(visibility)
    deadline = int(time.time()) + expires_seconds
    policy = {
        "scope": f"{bucket}:{key}",
        "deadline": deadline,
        "returnBody": (
            '{"key":"$(key)","hash":"$(etag)","name":"$(fname)",'
            '"size":$(fsize),"mimeType":"$(mimeType)"}'
        ),
    }
    encoded_policy = _urlsafe_base64_encode(
        __import__("json").dumps(policy, separators=(",", ":")).encode("utf-8")
    )
    sign = hmac.new(
        settings.qiniu_secret_key.encode("utf-8"),
        encoded_policy.encode("utf-8"),
        hashlib.sha1,
    ).digest()
    encoded_sign = _urlsafe_base64_encode(sign)
    return f"{settings.qiniu_access_key}:{encoded_sign}:{encoded_policy}"


def create_private_access_url(
    *,
    key: str,
    visibility: str | None = "PRIVATE",
    expires_seconds: int = 600,
) -> dict:
    """Create one short-lived URL for reading a stored file."""
    settings = get_settings()
    if not settings.qiniu_access_key or not settings.qiniu_secret_key:
        raise AppError("STORAGE-QINIU-CONFIG-001", "七牛云存储配置不完整", 500)
    normalized = _normalize_visibility(visibility)
    base_url = build_file_url(key=key, visibility=normalized)
    deadline = int(time.time()) + expires_seconds
    if normalized == "PUBLIC":
        return {
            "url": base_url,
            "expiresAt": None,
            "visibility": normalized,
        }
    url_to_sign = f"{base_url}?e={deadline}"
    sign = hmac.new(
        settings.qiniu_secret_key.encode("utf-8"),
        url_to_sign.encode("utf-8"),
        hashlib.sha1,
    ).digest()
    encoded_sign = _urlsafe_base64_encode(sign)
    token = f"{settings.qiniu_access_key}:{encoded_sign}"
    return {
        "url": f"{url_to_sign}&token={token}",
        "expiresAt": deadline,
        "visibility": normalized,
    }


def create_upload_credential(*, filename: str, biz_type: str, visibility: str = "PRIVATE") -> dict:
    """Create one upload credential response for frontend direct upload."""
    settings = get_settings()
    normalized = _normalize_visibility(visibility)
    key = build_storage_key(biz_type=biz_type, filename=filename)
    bucket = get_bucket_name(normalized)
    token = create_qiniu_upload_token(key=key, visibility=normalized)
    return {
        "provider": "qiniu",
        "bucket": bucket,
        "visibility": normalized,
        "uploadUrl": settings.qiniu_upload_url,
        "token": token,
        "key": key,
        "url": build_file_url(key=key, visibility=normalized) if normalized == "PUBLIC" else None,
        "expiresIn": 3600,
    }
