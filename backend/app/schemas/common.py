from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class ResponseMeta(BaseModel):
    code: str
    message: str
    requestId: str
    timestamp: datetime


class ResponseEnvelope(ResponseMeta):
    data: Any


class PaginationResult(BaseModel):
    items: list[Any]
    page: int
    pageSize: int
    total: int


class PageQuery(BaseModel):
    model_config = ConfigDict(extra="ignore")

    page: int = 1
    page_size: int = 20
