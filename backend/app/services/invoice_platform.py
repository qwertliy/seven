from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from app.core.config import get_settings


class InvoicePlatformAdapter(Protocol):
    """Define the common invoice platform capabilities."""

    def issue_invoice(self, payload: dict[str, Any], request_id: str | None = None) -> dict[str, Any]:
        """Submit one blue invoice request."""

    def query_invoice(self, payload: dict[str, Any], request_id: str | None = None) -> dict[str, Any]:
        """Query one invoice request result."""

    def red_flush_invoice(self, payload: dict[str, Any], request_id: str | None = None) -> dict[str, Any]:
        """Submit one red-flush request."""

    def void_invoice(self, payload: dict[str, Any], request_id: str | None = None) -> dict[str, Any]:
        """Submit one void request."""

    def withdraw_invoice(self, payload: dict[str, Any], request_id: str | None = None) -> dict[str, Any]:
        """Withdraw one submitted invoice request."""

    def handle_callback(self, payload: dict[str, Any], verify_token: str | None = None) -> dict[str, Any]:
        """Handle one platform callback payload."""


@dataclass(frozen=True)
class InvoicePlatformName:
    """Hold supported invoice platform names."""

    BAIWANG: str = "BAIWANG"
    FAPIAOYUN: str = "FAPIAOYUN"


def get_invoice_platform_name() -> str:
    """Return the configured invoice platform name."""
    platform = (get_settings().invoice_platform or InvoicePlatformName.BAIWANG).strip().upper()
    return platform or InvoicePlatformName.BAIWANG


def get_invoice_platform_adapter() -> InvoicePlatformAdapter:
    """Return the active invoice platform adapter."""
    platform = get_invoice_platform_name()
    if platform == InvoicePlatformName.FAPIAOYUN:
        from app.services.fapiaoyun_invoice_client import FapiaoyunInvoiceClient

        return FapiaoyunInvoiceClient()
    from app.services.baiwang_invoice_client import BaiwangInvoiceClient

    return BaiwangInvoiceClient()

