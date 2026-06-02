from __future__ import annotations

from html import escape

from fastapi import APIRouter, Depends, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import db_dependency
from app.core.request_context import get_request_id
from app.core.response import error_payload, success_response
from app.core.exceptions import AppError
from app.schemas.booking import EducationPublicScheduleSignRequest
from app.schemas.crm import CContractPublicSignRequest
from app.schemas.chinaums_pay import ChinaumsPaymentNotifyPayload
from app.services.approval_engine import approve_task, get_approval_instance_detail, reject_task
from app.services.chinaums_pay import handle_chinaums_payment_notify
from app.services.crm_c import (
    create_public_c_contract_payment_qrcode,
    create_public_c_contract_signature_upload_credential,
    get_public_c_contract_signing,
    record_c_contract_access,
    submit_public_c_contract_signature,
)
from app.services.booking import get_public_schedule_signing, submit_public_schedule_signing
from app.services.feishu_approval import find_local_user_by_feishu_identity
from app.services.feishu_approval_view import (
    create_feishu_task_action_token,
    decode_feishu_detail_token,
    decode_feishu_task_action_token,
    render_feishu_detail_html,
)

router = APIRouter(prefix="/api/public", tags=["Public"])


class FeishuPublicApprovalActionRequest(BaseModel):
    """Validate one public Feishu approval action request."""

    token: str
    action: str
    comment: str | None = None


class CContractScrollRequest(BaseModel):
    """Validate one public contract scroll-bottom event."""

    token: str


class CContractSignatureUploadCredentialRequest(BaseModel):
    """Validate one public contract signature upload credential request."""

    token: str
    filename: str


class CContractPaymentRequest(BaseModel):
    """Validate one public contract payment request."""

    token: str


def _render_error_html(message: str, status_code: int) -> HTMLResponse:
    """Render one simple public-facing error page."""
    safe_message = escape(message or "页面暂时无法打开")
    html = f"""<!doctype html>
<html lang="zh-CN">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
    <title>审批详情</title>
    <style>
      body {{
        margin: 0;
        min-height: 100vh;
        display: grid;
        place-items: center;
        background: linear-gradient(180deg, #eff6ff, #f8fafc);
        font-family: "PingFang SC", "Microsoft YaHei", sans-serif;
        color: #0f172a;
      }}
      .panel {{
        width: min(92vw, 420px);
        padding: 28px 24px;
        border-radius: 24px;
        background: rgba(255, 255, 255, 0.96);
        border: 1px solid rgba(148, 163, 184, 0.18);
        box-shadow: 0 18px 48px rgba(15, 23, 42, 0.12);
      }}
      .title {{
        margin: 0 0 10px;
        font-size: 22px;
        font-weight: 700;
      }}
      .desc {{
        margin: 0;
        color: #64748b;
        line-height: 1.7;
      }}
    </style>
  </head>
  <body>
    <section class="panel">
      <h1 class="title">审批详情不可用</h1>
      <p class="desc">{safe_message}</p>
    </section>
  </body>
</html>"""
    return HTMLResponse(content=html, status_code=status_code)


@router.get("/approval/feishu/detail")
def get_feishu_approval_detail_page(
    token: str | None = Query(default=None),
    db: Session = Depends(db_dependency),
):
    """Render one public mobile approval detail page for Feishu webview."""
    try:
        if not token:
            return _render_error_html("请从飞书审批待办或消息卡片中打开当前单据。", 400)
        token_payload = decode_feishu_detail_token(token)
        instance_id = token_payload["instanceId"]
        feishu_user_id = token_payload.get("feishuUserId")
        detail = get_approval_instance_detail(db, instance_id)
        current_action = None
        if feishu_user_id:
            operator = find_local_user_by_feishu_identity(db, feishu_user_id)
            if operator is not None:
                tasks = detail.get("tasks") if isinstance(detail.get("tasks"), list) else []
                pending_task = next(
                    (
                        task
                        for task in tasks
                        if task.get("status") == "PENDING" and task.get("assigneeId") == operator.id
                    ),
                    None,
                )
                if pending_task and pending_task.get("id"):
                    current_action = {
                        "taskId": pending_task["id"],
                        "nodeName": pending_task.get("nodeName"),
                        "actionToken": create_feishu_task_action_token(
                            instance_id=instance_id,
                            task_id=int(pending_task["id"]),
                            feishu_user_id=feishu_user_id,
                        ),
                    }
        detail["currentAction"] = current_action
        return HTMLResponse(content=render_feishu_detail_html(detail), status_code=200)
    except AppError as exc:
        return _render_error_html(exc.message, exc.status_code)


@router.post("/approval/feishu/action")
def submit_feishu_public_approval_action(
    payload: FeishuPublicApprovalActionRequest,
    db: Session = Depends(db_dependency),
):
    """Handle one approve/reject action from the Feishu public detail page."""
    try:
        token_payload = decode_feishu_task_action_token(payload.token)
        operator = find_local_user_by_feishu_identity(db, token_payload["feishuUserId"])
        if operator is None:
            raise AppError("FEISHU-APPROVAL-012", "当前飞书账号未绑定系统用户，无法审批", 403)
        action = (payload.action or "").strip().upper()
        comment = (payload.comment or "").strip() or None
        if action == "APPROVE":
            task = approve_task(db, task_id=token_payload["taskId"], comment=comment, operator=operator)
        elif action == "REJECT":
            task = reject_task(db, task_id=token_payload["taskId"], comment=comment, operator=operator)
        else:
            raise AppError("FEISHU-APPROVAL-013", "不支持的审批操作", 400)
        return success_response(
            {
                "taskId": task.id,
                "status": task.status,
                "actedAt": task.acted_at,
            },
            get_request_id(),
        )
    except AppError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content=jsonable_encoder(error_payload(exc.code, exc.message, get_request_id(), exc.details)),
        )


@router.get("/contracts/signing")
def get_public_c_contract_signing_route(
    request: Request,
    token: str = Query(min_length=16),
    db: Session = Depends(db_dependency),
):
    """Return one public C-end contract for signing."""
    try:
        return success_response(
            get_public_c_contract_signing(
                db,
                token,
                ip=request.client.host if request.client else None,
                user_agent=request.headers.get("user-agent"),
            ),
            get_request_id(),
        )
    except AppError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content=jsonable_encoder(error_payload(exc.code, exc.message, get_request_id(), exc.details)),
        )


@router.post("/contracts/signing/scroll-bottom")
def record_public_c_contract_scroll_route(
    request: Request,
    payload: CContractScrollRequest,
    db: Session = Depends(db_dependency),
):
    """Record that a public signer reached the end of the contract."""
    try:
        detail = get_public_c_contract_signing(db, payload.token)
        class _ContractRef:
            id = detail["id"]

        record_c_contract_access(
            db,
            contract=_ContractRef(),
            access_type="SCROLL_BOTTOM",
            ip=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
        )
        return success_response({"ok": True}, get_request_id())
    except AppError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content=jsonable_encoder(error_payload(exc.code, exc.message, get_request_id(), exc.details)),
        )


@router.post("/contracts/signing/upload-credential")
def create_public_c_contract_signature_upload_credential_route(
    payload: CContractSignatureUploadCredentialRequest,
    db: Session = Depends(db_dependency),
):
    """Create one direct-upload credential for a public contract signature image."""
    try:
        return success_response(
            create_public_c_contract_signature_upload_credential(db, payload.token, payload.filename),
            get_request_id(),
        )
    except AppError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content=jsonable_encoder(error_payload(exc.code, exc.message, get_request_id(), exc.details)),
        )


@router.post("/payments/chinaums/notify")
async def chinaums_payment_notify_route(
    request: Request,
    db: Session = Depends(db_dependency),
):
    """Handle one public Chinaums payment notification."""
    try:
        content_type = (request.headers.get("content-type") or "").lower()
        if "application/json" in content_type:
            payload_data = await request.json()
        elif "application/x-www-form-urlencoded" in content_type or "multipart/form-data" in content_type:
            form_data = await request.form()
            payload_data = dict(form_data)
        else:
            body = await request.body()
            if body:
                try:
                    payload_data = await request.json()
                except Exception:
                    payload_data = dict(await request.form())
            else:
                payload_data = {}
        notify_payload = ChinaumsPaymentNotifyPayload.model_validate({**payload_data, "raw": payload_data})
        handle_chinaums_payment_notify(db, notify_payload, payload_data)
        return PlainTextResponse("SUCCESS")
    except AppError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content=jsonable_encoder(error_payload(exc.code, exc.message, get_request_id(), exc.details)),
        )


@router.post("/contracts/signing/submit")
def submit_public_c_contract_signature_route(
    request: Request,
    payload: CContractPublicSignRequest,
    db: Session = Depends(db_dependency),
):
    """Submit one public C-end contract signature."""
    try:
        return success_response(
            submit_public_c_contract_signature(
                db,
                payload,
                ip=request.client.host if request.client else None,
                user_agent=request.headers.get("user-agent"),
            ),
            get_request_id(),
        )
    except AppError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content=jsonable_encoder(error_payload(exc.code, exc.message, get_request_id(), exc.details)),
        )


@router.post("/contracts/signing/payment/qrcode")
def create_public_c_contract_payment_qrcode_route(
    request: Request,
    payload: CContractPaymentRequest,
    db: Session = Depends(db_dependency),
):
    """Create one public payment QR code after contract signing."""
    try:
        return success_response(
            create_public_c_contract_payment_qrcode(
                db,
                payload.token,
                ip=request.client.host if request.client else None,
                user_agent=request.headers.get("user-agent"),
            ),
            get_request_id(),
        )
    except AppError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content=jsonable_encoder(error_payload(exc.code, exc.message, get_request_id(), exc.details)),
        )


@router.get("/education/schedules/{schedule_id}/signing")
def get_public_schedule_signing_route(
    schedule_id: int,
    db: Session = Depends(db_dependency),
):
    """Return public education schedule sign-in information."""
    try:
        return success_response(get_public_schedule_signing(db, schedule_id), get_request_id())
    except AppError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content=jsonable_encoder(error_payload(exc.code, exc.message, get_request_id(), exc.details)),
        )


@router.post("/education/schedules/{schedule_id}/signing/submit")
def submit_public_schedule_signing_route(
    schedule_id: int,
    payload: EducationPublicScheduleSignRequest,
    db: Session = Depends(db_dependency),
):
    """Submit public education schedule sign-in by phone."""
    try:
        return success_response(submit_public_schedule_signing(db, schedule_id, payload), get_request_id())
    except AppError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content=jsonable_encoder(error_payload(exc.code, exc.message, get_request_id(), exc.details)),
        )
