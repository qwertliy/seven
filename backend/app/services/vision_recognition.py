from __future__ import annotations

import json
import re
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError


VISION_MODEL = "doubao-seed-2-0-pro-260215"
DATE_PATTERN = re.compile(r"(\d{4})[.\-/年]?\s*(\d{1,2})?[.\-/月]?\s*(\d{1,2})?日?")


def trim_error_body(value: bytes | str | None) -> str:
    """Return a short upstream error body for diagnostics."""
    if value is None:
        return ""
    text = value.decode("utf-8", errors="replace") if isinstance(value, bytes) else value
    return text.strip()[:500]


def decode_json_or_sse(raw_body: str, *, error_code: str = "VISION-RECOGNITION-RESPONSE-INVALID") -> dict:
    """Decode a normal JSON response or a streaming chat completion response."""
    text = raw_body.strip()
    if not text:
        raise AppError(error_code, "视觉识别服务返回为空", 502)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        chunks: list[str] = []
        for line in text.splitlines():
            line = line.strip()
            if not line.startswith("data:"):
                continue
            payload = line.removeprefix("data:").strip()
            if not payload or payload == "[DONE]":
                continue
            try:
                event = json.loads(payload)
            except json.JSONDecodeError:
                continue
            choices = event.get("choices") if isinstance(event, dict) else None
            if not isinstance(choices, list):
                continue
            for choice in choices:
                if not isinstance(choice, dict):
                    continue
                delta = choice.get("delta")
                message = choice.get("message")
                content = None
                if isinstance(delta, dict):
                    content = delta.get("content")
                if content is None and isinstance(message, dict):
                    content = message.get("content")
                if content:
                    chunks.append(str(content))
        if chunks:
            return {"content": "".join(chunks)}
        raise AppError(error_code, f"视觉识别服务返回格式异常：{text[:500]}", 502)
    if isinstance(data, dict):
        return data
    raise AppError(error_code, "视觉识别服务返回格式异常", 502)


def post_json(url: str, token: str, payload: dict, *, timeout: int, error_code: str = "VISION-RECOGNITION-RESPONSE-INVALID") -> dict:
    """POST JSON and return decoded JSON."""
    request = Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
    )
    with urlopen(request, timeout=timeout) as response:
        return decode_json_or_sse(response.read().decode("utf-8", errors="replace"), error_code=error_code)


def extract_message_text(data: object) -> str | None:
    """Extract text from known workflow or model response shapes."""
    if not isinstance(data, dict):
        return None
    result = data.get("data")
    if isinstance(result, dict):
        for key in ("text", "captcha_text", "result", "code", "captchaText", "content"):
            if result.get(key):
                return str(result[key]).strip()
    if isinstance(result, str) and result.strip():
        return result.strip()
    for key in ("text", "result", "code", "captchaText", "content"):
        if data.get(key):
            return str(data[key]).strip()
    choices = data.get("choices")
    if isinstance(choices, list) and choices:
        message = (choices[0] or {}).get("message") if isinstance(choices[0], dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if content:
            return str(content).strip()
    return None


def _chat_completion_text(
    settings: Settings,
    *,
    system_prompt: str,
    user_prompt: str,
    image_urls: list[str],
    error_prefix: str,
    temperature: float = 0.1,
) -> tuple[str, dict[str, Any]]:
    """Call the configured vision model and return text plus raw response."""
    if not settings.station_sync_coze_api_key:
        raise AppError(f"{error_prefix}-NOT-CONFIGURED", "视觉识别模型未配置", 501)
    if not image_urls:
        raise AppError(f"{error_prefix}-FILE-MISSING", "识别图片地址为空", 400)
    content: list[dict[str, Any]] = [{"type": "text", "text": user_prompt}]
    content.extend({"type": "image_url", "image_url": {"url": image_url}} for image_url in image_urls if image_url)
    url = settings.station_sync_coze_model_base_url.rstrip("/") + "/chat/completions"
    try:
        data = post_json(
            url,
            settings.station_sync_coze_api_key,
            {
                "model": VISION_MODEL,
                "stream": True,
                "temperature": temperature,
                "thinking": {"type": "disabled"},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": content},
                ],
            },
            timeout=max(10, settings.station_sync_request_timeout_seconds),
            error_code=f"{error_prefix}-RESPONSE-INVALID",
        )
    except HTTPError as exc:
        body = trim_error_body(exc.read())
        raise AppError(f"{error_prefix}-HTTP-FAILED", f"视觉识别模型请求失败：HTTP {exc.code}{f'，{body}' if body else ''}", 502) from exc
    except URLError as exc:
        raise AppError(f"{error_prefix}-NETWORK-FAILED", f"视觉识别模型连接失败：{exc.reason}", 502) from exc
    text = extract_message_text(data)
    if not text:
        raise AppError(f"{error_prefix}-EMPTY", "视觉识别结果为空", 502)
    return text, data


def _strip_json_fence(value: str) -> str:
    """Remove common markdown JSON fences around model output."""
    text = value.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text, flags=re.IGNORECASE).strip()
        text = re.sub(r"```$", "", text).strip()
    return text


def parse_json_object_from_text(value: str) -> dict[str, Any]:
    """Parse the first JSON object from model text."""
    text = _strip_json_fence(value)
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    decoder = json.JSONDecoder()
    for index, char in enumerate(text):
        if char != "{":
            continue
        try:
            data, _ = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            return data
    raise AppError("VISION-RECOGNITION-JSON-INVALID", "视觉识别结果不是有效 JSON", 502)


def recognize_captcha_with_model(captcha_image: str, *, captcha_type: str = "字母验证码") -> str:
    """Recognize one captcha image with the shared vision model client."""
    if not get_settings().station_sync_coze_api_key:
        raise AppError("STATION-SYNC-CAPTCHA-CONFIG-002", "验证码识别模型未配置", 500)
    prompt = (
        "请计算验证码图片中的数学表达式的结果。只返回计算结果，不要包含任何其他文字或解释。"
        if captcha_type == "数学验证码"
        else "请识别这张图片中的验证码。验证码通常由4-6个字母或数字组成。只返回验证码字符，不要包含任何其他文字或解释。"
    )
    text, _ = _chat_completion_text(
        get_settings(),
        system_prompt="你是一个验证码识别助手",
        user_prompt=prompt,
        image_urls=[captcha_image],
        error_prefix="STATION-SYNC-CAPTCHA",
    )
    return text.strip()


def _normalize_text(value: Any) -> str | None:
    """Return trimmed string value."""
    if value in (None, "", [], {}):
        return None
    text = str(value).strip()
    return text or None


def _normalize_date(value: Any, *, allow_long_term: bool = False) -> str | None:
    """Normalize model date value to YYYY-MM-DD or 长期."""
    text = _normalize_text(value)
    if not text:
        return None
    if allow_long_term and "长期" in text:
        return "长期"
    match = DATE_PATTERN.search(text)
    if not match:
        return None
    year, month, day = match.groups()
    if not month or not day:
        return None
    try:
        return f"{int(year):04d}-{int(month):02d}-{int(day):02d}"
    except ValueError:
        return None


def _normalize_household_region(value: Any) -> dict[str, Any] | None:
    """Normalize household region JSON returned by the model."""
    if not isinstance(value, dict):
        return None
    return {
        "codes": value.get("codes") if isinstance(value.get("codes"), list) else [],
        "province": _normalize_text(value.get("province")) or "",
        "city": _normalize_text(value.get("city")) or "",
        "district": _normalize_text(value.get("district")) or "",
        "detail": _normalize_text(value.get("detail")) or "",
    }


def recognize_id_card(front_url: str | None = None, back_url: str | None = None) -> dict[str, Any]:
    """Recognize ID-card profile fields with the shared vision model."""
    image_urls = [item for item in (front_url, back_url) if item]
    if not image_urls:
        raise AppError("ID-CARD-OCR-FILE-MISSING", "请先上传身份证图片", 400)
    prompt = """
请识别图片中的中华人民共和国居民身份证信息，并只返回一个 JSON 对象，不要包含 Markdown 或解释。
如果某个字段图片中不存在或无法确认，请返回 null。
字段要求：
{
  "name": "姓名",
  "gender": "男或女",
  "nation": "民族，不带族字也可以",
  "birthDate": "YYYY-MM-DD",
  "idCardNo": "身份证号码",
  "idCardAddress": "身份证住址完整文本",
  "householdRegion": {"province": "省/直辖市", "city": "市", "district": "区县", "detail": "原始地址"},
  "authority": "签发机关",
  "validFrom": "YYYY-MM-DD",
  "validTo": "YYYY-MM-DD 或 长期"
}
""".strip()
    text, raw_response = _chat_completion_text(
        get_settings(),
        system_prompt="你是一个严格的证件图片结构化识别助手，只输出 JSON。",
        user_prompt=prompt,
        image_urls=image_urls,
        error_prefix="ID-CARD-OCR",
    )
    data = parse_json_object_from_text(text)
    result = {
        "name": _normalize_text(data.get("name")),
        "gender": _normalize_text(data.get("gender")),
        "nation": _normalize_text(data.get("nation")),
        "birthDate": _normalize_date(data.get("birthDate")),
        "idCardNo": _normalize_text(data.get("idCardNo")),
        "idCardAddress": _normalize_text(data.get("idCardAddress")),
        "householdRegion": _normalize_household_region(data.get("householdRegion")),
        "authority": _normalize_text(data.get("authority")),
        "validFrom": _normalize_date(data.get("validFrom")),
        "validTo": _normalize_date(data.get("validTo"), allow_long_term=True),
        "raw": {
            "provider": "COZE_VISION_MODEL",
            "model": VISION_MODEL,
            "content": text,
            "response": raw_response,
        },
    }
    if not any(result.get(key) for key in ("name", "idCardNo", "idCardAddress", "authority", "validFrom", "validTo")):
        raise AppError("ID-CARD-OCR-NO-TEXT", "未识别到有效身份证信息，请重新上传清晰图片", 422, details=result.get("raw"))
    return result


def recognize_education_certificate(file_url: str | None = None) -> dict[str, Any]:
    """Recognize education certificate fields with the shared vision model."""
    if not file_url:
        raise AppError("EDUCATION-CERTIFICATE-OCR-FILE-MISSING", "请先上传学历证明附件", 400)
    prompt = """
请识别图片中的学历证明、毕业证书、学籍证明或相关学校证明信息，并只返回一个 JSON 对象，不要包含 Markdown 或解释。
如果某个字段图片中不存在或无法确认，请返回 null。
字段要求：
{
  "schoolName": "所在学校或毕业学校名称",
  "graduationDate": "毕业时间，格式 YYYY-MM-DD"
}
不要返回专业名称。
""".strip()
    text, raw_response = _chat_completion_text(
        get_settings(),
        system_prompt="你是一个严格的学历证明结构化识别助手，只输出 JSON。",
        user_prompt=prompt,
        image_urls=[file_url],
        error_prefix="EDUCATION-CERTIFICATE-OCR",
    )
    data = parse_json_object_from_text(text)
    result = {
        "schoolName": _normalize_text(data.get("schoolName")),
        "graduationDate": _normalize_date(data.get("graduationDate")),
        "raw": {
            "provider": "COZE_VISION_MODEL",
            "model": VISION_MODEL,
            "content": text,
            "response": raw_response,
        },
    }
    if not any(result.get(key) for key in ("schoolName", "graduationDate")):
        raise AppError("EDUCATION-CERTIFICATE-OCR-NO-TEXT", "未识别到有效学历证明信息，请手动填写学校和毕业时间", 422, details=result.get("raw"))
    return result
