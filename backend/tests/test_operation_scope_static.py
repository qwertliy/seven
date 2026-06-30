from __future__ import annotations

from pathlib import Path


CRM_ROUTE_SOURCE = Path("app/api/admin/crm.py")

C_ORDER_OPERATION_PERMISSIONS = [
    "crm:c-deal:pay",
    "crm:c-deal:pay-sync",
    "crm:c-deal:cancel",
    "crm:c-deal:hanlian-sync",
    "crm:c-deal:hanlian-sync-log",
    "crm:c-deal:ledger-records",
    "crm:c-deal:refund-apply",
    "crm:c-deal:refund-apply-batch",
    "crm:c-order:product-change-apply",
    "crm:c-order:student-replacement-apply",
]


def _route_function_blocks(source: str) -> list[str]:
    """Split one FastAPI route file into decorated route function blocks."""
    blocks: list[str] = []
    current: list[str] = []
    for line in source.splitlines():
        if line.startswith("@router.") and current:
            blocks.append("\n".join(current))
            current = []
        if line.startswith("@router.") or current:
            current.append(line)
    if current:
        blocks.append("\n".join(current))
    return blocks


def test_c_order_operation_routes_require_operation_data_scope() -> None:
    """Ensure C-order row operation routes enforce operation data scopes."""
    source = CRM_ROUTE_SOURCE.read_text(encoding="utf-8")
    blocks = _route_function_blocks(source)

    missing: list[str] = []
    for permission_code in C_ORDER_OPERATION_PERMISSIONS:
        route_blocks = [
            block
            for block in blocks
            if f'require_permission("{permission_code}")' in block
        ]
        for block in route_blocks:
            if f'require_operation_data_scope(\n            "{permission_code}"' not in block:
                missing.append(permission_code)

    assert missing == []
