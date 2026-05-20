import base64
import hashlib
import hmac
import html
import io
import posixpath
import time
import uuid
import zipfile
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree as ET
from urllib.request import urlopen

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


def _download_file_from_url(file_url: str) -> bytes:
    """Download one file from a signed or public URL."""
    with urlopen(file_url, timeout=30) as response:
        return response.read()


_WORD_MAIN_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_WORD_NS = f"{{{_WORD_MAIN_NS}}}"
_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
_REL_TAG = f"{{{_REL_NS}}}Relationship"
_DRAWING_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
_A_NS = f"{{{_DRAWING_NS}}}"
_A_BLIP_TAG = f"{{{_DRAWING_NS}}}blip"
_A_FILL_RECT_TAG = f"{{{_DRAWING_NS}}}stretch"
_A_SRC_RECT_TAG = f"{{{_DRAWING_NS}}}srcRect"
_A_BLIP_FILL_TAG = f"{{{_DRAWING_NS}}}blipFill"
_A_USELOCALDPI_TAG = f"{{{_DRAWING_NS}}}useLocalDpi"
_A_EXT_TAG = f"{{{_DRAWING_NS}}}ext"
_A_OFF_TAG = f"{{{_DRAWING_NS}}}off"
_A_SZ_TAG = f"{{{_DRAWING_NS}}}ext"
_A_GRAPHIC_DATA_TAG = f"{{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}}inline"


def _escape_html_text(value: str) -> str:
    """Escape HTML text while preserving manual line breaks."""
    return html.escape(value).replace("\n", "<br />")


def _extract_docx_block_text(node: ET.Element) -> str:
    """Extract readable text from one DOCX paragraph or table cell."""
    pieces: list[str] = []
    for child in node.iter():
        if child.tag == f"{_WORD_NS}t":
            pieces.append(child.text or "")
        elif child.tag == f"{_WORD_NS}tab":
            pieces.append("\t")
        elif child.tag in {f"{_WORD_NS}br", f"{_WORD_NS}cr"}:
            pieces.append("\n")
    return "".join(pieces)


def _render_docx_table(table: ET.Element) -> str:
    """Render one DOCX table into a simple HTML table."""
    rows: list[str] = []
    for row in table.findall(f"{_WORD_NS}tr"):
        cells: list[str] = []
        for cell in row.findall(f"{_WORD_NS}tc"):
            cell_parts: list[str] = []
            for paragraph in cell.findall(f"{_WORD_NS}p"):
                paragraph_text = _extract_docx_block_text(paragraph).strip()
                if paragraph_text:
                    cell_parts.append(_escape_html_text(paragraph_text))
            cell_html = "<br />".join(cell_parts) if cell_parts else "&nbsp;"
            cells.append(f"<td>{cell_html}</td>")
        rows.append(f"<tr>{''.join(cells)}</tr>")
    return "<table class=\"docx-table\">" + "".join(rows) + "</table>"


def _extract_docx_relationships(archive: zipfile.ZipFile) -> dict[str, str]:
    """Extract DOCX relationship targets for media rendering."""
    try:
        relationships_xml = archive.read("word/_rels/document.xml.rels")
    except KeyError:
        return {}
    root = ET.fromstring(relationships_xml)
    return {
        relationship.attrib.get("Id", ""): relationship.attrib.get("Target", "")
        for relationship in root.findall(_REL_TAG)
        if relationship.attrib.get("Id") and relationship.attrib.get("Target")
    }


def _render_docx_image(archive: zipfile.ZipFile, rel_target: str) -> str | None:
    """Render one DOCX media relation as an embedded data URL."""
    normalized_target = rel_target.lstrip("/")
    if normalized_target.startswith("../"):
        normalized_target = normalized_target[3:]
    media_path = normalized_target if normalized_target.startswith("word/") else f"word/{normalized_target}"
    try:
        raw_image = archive.read(media_path)
    except KeyError:
        return None
    suffix = posixpath.splitext(media_path)[1].lower()
    mime_type = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".gif": "image/gif",
        ".bmp": "image/bmp",
        ".webp": "image/webp",
    }.get(suffix, "application/octet-stream")
    encoded = base64.b64encode(raw_image).decode("ascii")
    return f'data:{mime_type};base64,{encoded}'


def _render_docx_paragraph_runs(paragraph: ET.Element, archive: zipfile.ZipFile, relationships: dict[str, str]) -> str:
    """Render one DOCX paragraph with text, tabs, line breaks, and images."""
    pieces: list[str] = []
    for node in paragraph.iter():
        if node.tag == f"{_WORD_NS}t":
            pieces.append(_escape_html_text(node.text or ""))
        elif node.tag == f"{_WORD_NS}tab":
            pieces.append("&emsp;")
        elif node.tag in {f"{_WORD_NS}br", f"{_WORD_NS}cr"}:
            pieces.append("<br />")
        elif node.tag == _A_BLIP_TAG:
            rel_id = node.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
            if rel_id and rel_id in relationships:
                image_src = _render_docx_image(archive, relationships[rel_id])
                if image_src:
                    pieces.append(
                        f'<img class="docx-image" src="{image_src}" alt="Word 图片" />'
                    )
    return "".join(pieces)


def _convert_docx_file_to_html(input_path: Path, *, filename: str | None = None) -> str:
    """Convert one DOCX file to an HTML preview."""
    if input_path.suffix.lower() != ".docx":
        raise AppError("STORAGE-DOC-PREVIEW-003", "当前仅支持DOCX在线预览，请下载DOC文件查看", 400)
    try:
        with zipfile.ZipFile(input_path) as archive:
            document_xml = archive.read("word/document.xml")
            relationships = _extract_docx_relationships(archive)
            root = ET.fromstring(document_xml)
            body = root.find(f"{_WORD_NS}body")
            if body is None:
                raise AppError("STORAGE-DOC-PREVIEW-002", "Word在线预览生成失败，请下载查看", 500)

            blocks: list[str] = []
            for child in body:
                if child.tag == f"{_WORD_NS}p":
                    text = _render_docx_paragraph_runs(child, archive, relationships)
                    blocks.append(f"<p>{text if text else '&nbsp;'}</p>")
                elif child.tag == f"{_WORD_NS}tbl":
                    blocks.append(_render_docx_table(child))
    except KeyError as exc:
        raise AppError("STORAGE-DOC-PREVIEW-002", "Word在线预览生成失败，请下载查看", 500) from exc
    except zipfile.BadZipFile as exc:
        raise AppError("STORAGE-DOC-PREVIEW-002", "Word在线预览生成失败，请下载查看", 500) from exc

    content_html = "".join(blocks)
    if not content_html.strip():
        content_html = (
            '<div class="docx-empty">'
            "该 DOCX 文件暂未解析到可直接显示的文本内容，请下载原件查看。"
            "</div>"
        )

    safe_title = html.escape(filename or "Word 预览")
    return f"""<!doctype html>
<html lang="zh-CN">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>{safe_title}</title>
    <style>
      body {{
        margin: 0;
        background: #f8fafc;
        color: #0f172a;
        font-family: "PingFang SC", "Microsoft YaHei", sans-serif;
      }}
      .page {{
        max-width: 900px;
        margin: 0 auto;
        padding: 32px 24px 48px;
      }}
      .sheet {{
        background: #fff;
        border: 1px solid #e2e8f0;
        border-radius: 12px;
        box-shadow: 0 12px 32px rgba(15, 23, 42, 0.08);
        padding: 32px 36px;
        line-height: 1.8;
        font-size: 14px;
        overflow-wrap: anywhere;
      }}
      .sheet p {{
        margin: 0 0 12px;
        white-space: pre-wrap;
      }}
      .sheet img.docx-image {{
        display: block;
        max-width: 100%;
        height: auto;
        margin: 8px 0;
      }}
      .sheet table.docx-table {{
        width: 100%;
        border-collapse: collapse;
        margin: 0 0 12px;
      }}
      .sheet table.docx-table td {{
        border: 1px solid #cbd5e1;
        padding: 8px 10px;
        vertical-align: top;
      }}
      .docx-empty {{
        color: #64748b;
        padding: 16px 0;
      }}
    </style>
  </head>
  <body>
    <div class="page">
      <div class="sheet">
        {content_html}
      </div>
    </div>
  </body>
</html>"""


def create_word_preview_html(*, file_url: str, filename: str | None = None) -> str:
    """Create a browser-friendly HTML preview for one Word file."""
    suffix = posixpath.splitext(filename or "")[1].lower() or ".docx"
    input_path = Path(f"/tmp/{uuid.uuid4().hex}{suffix}")
    try:
        input_path.write_bytes(_download_file_from_url(file_url))
        return _convert_docx_file_to_html(input_path, filename=filename)
    finally:
        if input_path.exists():
            input_path.unlink(missing_ok=True)
