from __future__ import annotations

import time
from urllib.parse import quote

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from pydantic import ValidationError
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import db_dependency
from app.db.session import SessionLocal
from app.core.request_context import get_request_id
from app.core.operation_audit import json_dumps
from app.core.response import error_payload, success_response
from app.core.exceptions import AppError
from app.core.config import get_settings
from app.models.auth import SystemLog
from app.schemas.booking import EducationPublicScheduleSignRequest
from app.schemas.crm import CContractPublicSignRequest
from app.schemas.chinaums_pay import ChinaumsPaymentNotifyPayload
from app.services.approval_engine import approve_task, get_approval_instance_detail, reject_task
from app.services.chinaums_pay import handle_chinaums_payment_notify
from app.services.invoice_platform_service import handle_invoice_callback
from app.services.crm_c import (
    build_public_c_contract_pdf_download,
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
)
from app.services.public_orders import (
    get_hanlian_product_class_sync_data,
    list_public_latest_orders,
    list_public_student_exam_scores,
    list_public_student_teacher_sync,
)

router = APIRouter(prefix="/api/public", tags=["Public"])
legacy_router = APIRouter(tags=["Public"])


def _truncate(value: str | None, limit: int) -> str | None:
    """Return text truncated to the SystemLog column limit."""
    if value is None:
        return None
    return value if len(value) <= limit else value[: limit - 3] + "..."


def _request_ip(request: Request) -> str | None:
    """Return the best-effort client IP for one public callback."""
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        return forwarded_for.split(",", 1)[0].strip()
    return request.client.host if request.client else None


def _write_public_callback_error_log(
    *,
    request: Request,
    module: str,
    module_name: str,
    action: str,
    content: str,
    payload: dict,
    exc: Exception,
    started_at: float,
) -> None:
    """Persist one failed public callback into the system operation log."""
    status_code = getattr(exc, "status_code", 500)
    result_code = getattr(exc, "code", None) or exc.__class__.__name__
    result_message = getattr(exc, "message", None) or str(exc)
    db = SessionLocal()
    try:
        db.add(
            SystemLog(
                request_id=get_request_id(),
                module=module,
                module_name=module_name,
                action=action,
                operation_type="CALLBACK",
                content=_truncate(content, 512),
                operator_id=None,
                operator_name="系统回调",
                target_type=None,
                target_id=None,
                target_name=None,
                request_method=request.method.upper(),
                request_path=_truncate(request.url.path, 255),
                request_params=json_dumps({"query": dict(request.query_params), "body": payload}),
                diff_data=None,
                success=False,
                status_code=status_code,
                result_code=_truncate(result_code, 64),
                result_message=result_message,
                ip=_request_ip(request),
                user_agent=_truncate(request.headers.get("user-agent"), 255),
                duration_ms=int((time.perf_counter() - started_at) * 1000),
                is_sensitive=True,
                source="PUBLIC_CALLBACK",
            )
        )
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()


def _pdf_response(content: bytes, filename: str) -> Response:
    """Build a public downloadable PDF response."""
    encoded_filename = quote(filename)
    return Response(
        content,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded_filename}"},
    )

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


class StudentExamScoreQueryItemRequest(BaseModel):
    """Validate one public student exam score query item."""

    user_id: int | None = Field(default=None, alias="userId")
    tel: str = Field(min_length=1, max_length=32)
    real_name: str = Field(alias="realName", min_length=1, max_length=128)
    id_card: str = Field(alias="idCard", min_length=1, max_length=32)
    word_class_id: int = Field(alias="wordClassId")
    card_level_class_id: int = Field(alias="cardLevelClassId")
    word_direction_class_id: int = Field(alias="wordDirectionClassId")
    class_class_id: int = Field(alias="classClassId")


def _assert_latest_orders_token(token: str | None, authorization: str | None) -> None:
    """Validate the public latest-order API token."""
    configured_token = get_settings().public_latest_orders_token
    if not configured_token:
        raise AppError("PUBLIC-LATEST-ORDERS-TOKEN-NOT-CONFIGURED", "最新订单公共接口未配置访问令牌", 503)
    header_token = None
    if authorization:
        scheme, _, value = authorization.partition(" ")
        header_token = value.strip() if scheme.lower() == "bearer" else authorization.strip()
    request_token = (token or header_token or "").strip()
    if request_token != configured_token:
        raise AppError("PUBLIC-LATEST-ORDERS-TOKEN-INVALID", "最新订单公共接口访问令牌无效", 403)


def _assert_public_exam_scores_token(token: str | None, authorization: str | None) -> None:
    """Validate the public student exam score API token."""
    settings = get_settings()
    configured_token = settings.hanlian_academy_sync_token or settings.public_exam_scores_token or settings.public_latest_orders_token
    if not configured_token:
        raise AppError("PUBLIC-EXAM-SCORES-TOKEN-NOT-CONFIGURED", "考试成绩提供接口未配置访问令牌", 503)
    header_token = None
    if authorization:
        scheme, _, value = authorization.partition(" ")
        header_token = value.strip() if scheme.lower() == "bearer" else authorization.strip()
    request_token = (token or header_token or "").strip()
    if request_token != configured_token:
        raise AppError("PUBLIC-EXAM-SCORES-TOKEN-INVALID", "考试成绩提供接口访问令牌无效", 403)


def _assert_hanlian_academy_sync_token(token: str | None, authorization: str | None) -> None:
    """Validate the fixed Hanlian Academy sync token."""
    settings = get_settings()
    configured_token = settings.hanlian_academy_sync_token or settings.public_latest_orders_token
    if not configured_token:
        raise AppError("HANLIAN-ACADEMY-TOKEN-NOT-CONFIGURED", "瀚联学苑同步接口未配置访问令牌", 503)
    header_token = None
    if authorization:
        scheme, _, value = authorization.partition(" ")
        header_token = value.strip() if scheme.lower() == "bearer" else authorization.strip()
    request_token = (token or header_token or "").strip()
    if request_token != configured_token:
        raise AppError("HANLIAN-ACADEMY-TOKEN-INVALID", "瀚联学苑同步接口访问令牌无效", 403)


@router.get("/orders/latest")
def list_public_latest_orders_route(
    token: str | None = Query(default=None, min_length=1),
    limit: int = Query(default=1000, ge=1, le=5000),
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_dependency),
):
    """Return latest orders created from yesterday 04:00 to now."""
    try:
        _assert_latest_orders_token(token, authorization)
        return success_response(list_public_latest_orders(db, limit=limit), get_request_id())
    except AppError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content=jsonable_encoder(error_payload(exc.code, exc.message, get_request_id(), exc.details)),
        )


@router.post("/student-exam-scores/latest")
def list_public_student_exam_scores_route(
    payload: list[StudentExamScoreQueryItemRequest],
    token: str | None = Query(default=None, min_length=1),
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_dependency),
):
    """Return the latest exam scores for one batch of student keys."""
    try:
        _assert_public_exam_scores_token(token, authorization)
        items = [item.model_dump(by_alias=True, exclude_none=True) for item in payload]
        return success_response(list_public_student_exam_scores(db, items), get_request_id())
    except AppError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content=jsonable_encoder(error_payload(exc.code, exc.message, get_request_id(), exc.details)),
        )


@legacy_router.post("/api/get_student_exam_score", include_in_schema=False)
def get_student_exam_score_legacy_route(
    payload: list[StudentExamScoreQueryItemRequest],
    token: str | None = Query(default=None, min_length=1),
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_dependency),
):
    """Return latest exam scores with the legacy old-system response shape."""
    _assert_hanlian_academy_sync_token(token, authorization)
    items = [item.model_dump(by_alias=True, exclude_none=True) for item in payload]
    return list_public_student_exam_scores(db, items)


@legacy_router.get("/api/get_class_data_new", include_in_schema=False)
def get_hanlian_product_class_sync_data_legacy_route(
    token: str | None = Query(default=None, min_length=1),
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_dependency),
):
    """Return product class data in the legacy shape consumed by Hanlian Academy."""
    _assert_hanlian_academy_sync_token(token, authorization)
    return get_hanlian_product_class_sync_data(db)


@legacy_router.post("/api/get_student_teacher", include_in_schema=False)
def get_student_teacher_legacy_route(
    payload: list[StudentExamScoreQueryItemRequest],
    token: str | None = Query(default=None, min_length=1),
    authorization: str | None = Header(default=None),
    db: Session = Depends(db_dependency),
):
    """Return latest matched teacher data in the legacy old-system response shape."""
    _assert_hanlian_academy_sync_token(token, authorization)
    items = [item.model_dump(by_alias=True, exclude_none=True) for item in payload]
    return list_public_student_teacher_sync(db, items)


@router.get("/approval/feishu/detail")
def get_feishu_approval_detail_route(
    token: str | None = Query(default=None),
    db: Session = Depends(db_dependency),
):
    """Return one public mobile approval detail payload for the frontend Feishu page."""
    try:
        if not token:
            raise AppError("FEISHU-APPROVAL-010", "请从飞书审批待办或消息卡片中打开当前单据。", 400)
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
        return success_response(detail, get_request_id())
    except AppError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content=jsonable_encoder(error_payload(exc.code, exc.message, get_request_id(), exc.details)),
        )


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



@router.get("/contracts/signing/download")
def download_public_c_contract_pdf_route(
    request: Request,
    token: str = Query(min_length=16),
    db: Session = Depends(db_dependency),
):
    """Download the signed public C-end contract as a PDF file."""
    try:
        content, filename = build_public_c_contract_pdf_download(
            db,
            token,
            ip=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
        )
        return _pdf_response(content, filename)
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
    started_at = time.perf_counter()
    payload_data = {}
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
        _write_public_callback_error_log(
            request=request,
            module="finance",
            module_name="财务管理",
            action="payment:chinaums:notify",
            content="银联商务支付通知回调失败",
            payload=payload_data,
            exc=exc,
            started_at=started_at,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=jsonable_encoder(error_payload(exc.code, exc.message, get_request_id(), exc.details)),
        )
    except ValidationError as exc:
        app_error = AppError("CHINAUMS-NOTIFY-PAYLOAD-001", "支付通知参数校验失败", 400, {"errors": exc.errors()})
        _write_public_callback_error_log(
            request=request,
            module="finance",
            module_name="财务管理",
            action="payment:chinaums:notify",
            content="银联商务支付通知回调失败",
            payload=payload_data,
            exc=app_error,
            started_at=started_at,
        )
        return JSONResponse(
            status_code=app_error.status_code,
            content=jsonable_encoder(error_payload(app_error.code, app_error.message, get_request_id(), app_error.details)),
        )
    except Exception as exc:
        _write_public_callback_error_log(
            request=request,
            module="finance",
            module_name="财务管理",
            action="payment:chinaums:notify",
            content="银联商务支付通知回调异常",
            payload=payload_data,
            exc=exc,
            started_at=started_at,
        )
        raise


@router.post("/invoices/callback")
@router.post("/invoices/baiwang/callback", include_in_schema=False)
async def invoice_callback_route(
    request: Request,
    db: Session = Depends(db_dependency),
):
    """Handle one public invoice callback."""
    started_at = time.perf_counter()
    payload_data = {}
    try:
        content_type = request.headers.get("content-type", "").lower()
        if "application/json" in content_type:
            payload_data = await request.json()
        elif "application/x-www-form-urlencoded" in content_type or "multipart/form-data" in content_type:
            payload_data = dict(await request.form())
        else:
            body = await request.body()
            if body:
                try:
                    payload_data = await request.json()
                except Exception:
                    payload_data = dict(await request.form())
            else:
                payload_data = {}
        verify_token = request.headers.get("x-invoice-verify-token") or request.headers.get("x-baiwang-verify-token")
        result = handle_invoice_callback(db, payload_data, verify_token)
        return JSONResponse(content=jsonable_encoder(result))
    except AppError as exc:
        _write_public_callback_error_log(
            request=request,
            module="finance",
            module_name="财务管理",
            action="invoice:callback",
            content="发票通知回调失败",
            payload=payload_data,
            exc=exc,
            started_at=started_at,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=jsonable_encoder({"success": False, "code": exc.code, "message": exc.message}),
        )
    except Exception as exc:
        _write_public_callback_error_log(
            request=request,
            module="finance",
            module_name="财务管理",
            action="invoice:callback",
            content="发票通知回调异常",
            payload=payload_data,
            exc=exc,
            started_at=started_at,
        )
        raise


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
