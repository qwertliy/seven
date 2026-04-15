from contextvars import ContextVar
from uuid import uuid4

_request_id_context: ContextVar[str] = ContextVar("request_id", default="")


def set_request_id(request_id: str | None = None) -> str:
    value = request_id or str(uuid4())
    _request_id_context.set(value)
    return value


def get_request_id() -> str:
    request_id = _request_id_context.get()
    if request_id:
        return request_id
    return set_request_id()
