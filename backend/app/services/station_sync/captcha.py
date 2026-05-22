from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError


CAPTCHA_MODEL = "doubao-seed-2-0-pro-260215"


def _trim_error_body(value: bytes | str | None) -> str:
    """Return a short upstream error body for diagnostics."""
    if value is None:
        return ""
    text = value.decode("utf-8", errors="replace") if isinstance(value, bytes) else value
    return text.strip()[:500]


def _extract_captcha_text(data: object) -> str | None:
    """Extract captcha text from known workflow or model response shapes."""
    if not isinstance(data, dict):
        return None
    result = data.get("data")
    if isinstance(result, dict):
        for key in ("text", "captcha_text", "result", "code", "captchaText"):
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


def _decode_json_or_sse(raw_body: str) -> dict:
    """Decode a JSON response or a streaming chat completion response."""
    text = raw_body.strip()
    if not text:
        raise AppError("STATION-SYNC-CAPTCHA-HTTP-003", "验证码识别服务返回为空", 502)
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
        raise AppError("STATION-SYNC-CAPTCHA-HTTP-003", f"验证码识别服务返回格式异常：{text[:500]}", 502)
    if isinstance(data, dict):
        return data
    raise AppError("STATION-SYNC-CAPTCHA-HTTP-003", "验证码识别服务返回格式异常", 502)


def _post_json(url: str, token: str, payload: dict, *, timeout: int) -> dict:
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
        return _decode_json_or_sse(response.read().decode("utf-8", errors="replace"))


def _recognize_with_workflow(settings: Settings, captcha_image: str, captcha_type: str) -> str:
    """Recognize captcha through the configured workflow endpoint."""
    if not settings.station_sync_captcha_base_url or not settings.station_sync_captcha_api_token:
        raise AppError("STATION-SYNC-CAPTCHA-CONFIG-001", "验证码识别工作流未配置", 500)
    data = _post_json(
        settings.station_sync_captcha_base_url,
        settings.station_sync_captcha_api_token,
        {"captcha_base64": captcha_image, "captcha_type": captcha_type},
        timeout=max(10, settings.station_sync_request_timeout_seconds),
    )
    text = _extract_captcha_text(data)
    if text:
        return text
    raise AppError("STATION-SYNC-CAPTCHA-EMPTY", "验证码识别结果为空", 502)


def _recognize_with_model(settings: Settings, captcha_image: str, captcha_type: str) -> str:
    """Recognize captcha through the Coze model-compatible chat endpoint."""
    if not settings.station_sync_coze_api_key:
        raise AppError("STATION-SYNC-CAPTCHA-CONFIG-002", "验证码识别模型未配置", 500)
    prompt = (
        "请计算验证码图片中的数学表达式的结果。只返回计算结果，不要包含任何其他文字或解释。"
        if captcha_type == "数学验证码"
        else "请识别这张图片中的验证码。验证码通常由4-6个字母或数字组成。只返回验证码字符，不要包含任何其他文字或解释。"
    )
    url = settings.station_sync_coze_model_base_url.rstrip("/") + "/chat/completions"
    data = _post_json(
        url,
        settings.station_sync_coze_api_key,
        {
            "model": CAPTCHA_MODEL,
            "stream": True,
            "temperature": 0.1,
            "thinking": {"type": "disabled"},
            "messages": [
                {"role": "system", "content": "你是一个验证码识别助手"},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": captcha_image}},
                    ],
                },
            ],
        },
        timeout=max(10, settings.station_sync_request_timeout_seconds),
    )
    text = _extract_captcha_text(data)
    if text:
        return text
    raise AppError("STATION-SYNC-CAPTCHA-EMPTY", "验证码识别结果为空", 502)


def recognize_captcha(captcha_image: str, *, captcha_type: str = "字母验证码") -> str:
    """Recognize one captcha image through the configured service."""
    settings = get_settings()
    workflow_error: AppError | None = None
    try:
        return _recognize_with_workflow(settings, captcha_image, captcha_type)
    except AppError as exc:
        workflow_error = exc
    except HTTPError as exc:
        body = _trim_error_body(exc.read())
        workflow_error = AppError(
            "STATION-SYNC-CAPTCHA-HTTP-001",
            f"验证码识别工作流请求失败：HTTP {exc.code}{f'，{body}' if body else ''}",
            502,
        )
    except URLError as exc:
        workflow_error = AppError("STATION-SYNC-CAPTCHA-HTTP-002", f"验证码识别工作流连接失败：{exc.reason}", 502)
    except json.JSONDecodeError as exc:
        workflow_error = AppError("STATION-SYNC-CAPTCHA-HTTP-003", "验证码识别工作流返回格式异常", 502)

    try:
        return _recognize_with_model(settings, captcha_image, captcha_type)
    except HTTPError as exc:
        body = _trim_error_body(exc.read())
        raise AppError("STATION-SYNC-CAPTCHA-HTTP-004", f"验证码识别模型请求失败：HTTP {exc.code}{f'，{body}' if body else ''}", 502) from exc
    except URLError as exc:
        raise AppError("STATION-SYNC-CAPTCHA-HTTP-005", f"验证码识别模型连接失败：{exc.reason}", 502) from exc
    except json.JSONDecodeError as exc:
        raise AppError("STATION-SYNC-CAPTCHA-HTTP-006", "验证码识别模型返回格式异常", 502) from exc
    except AppError as exc:
        if workflow_error and exc.code.startswith("STATION-SYNC-CAPTCHA-CONFIG"):
            raise workflow_error
        raise


def calculate_captcha(captcha_image: str) -> str:
    """Calculate one math captcha by delegating to the recognizer."""
    return recognize_captcha(captcha_image, captcha_type="数学验证码")
