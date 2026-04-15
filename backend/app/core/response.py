from datetime import UTC, datetime
from typing import Any

from fastapi.responses import ORJSONResponse


def success_response(data: Any, request_id: str, message: str = "ok", status_code: int = 200) -> ORJSONResponse:
    return ORJSONResponse(
        status_code=status_code,
        content={
            "code": "SUCCESS",
            "message": message,
            "data": data,
            "requestId": request_id,
            "timestamp": datetime.now(UTC).isoformat(),
        },
    )


def error_payload(code: str, message: str, request_id: str, details: Any = None) -> dict[str, Any]:
    return {
        "code": code,
        "message": message,
        "data": None,
        "requestId": request_id,
        "timestamp": datetime.now(UTC).isoformat(),
        "details": details,
    }
