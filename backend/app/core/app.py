import asyncio
from contextlib import suppress

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes_admin import router as admin_router
from app.api.routes_auth import router as auth_router
from app.api.routes_public import legacy_router as legacy_public_router
from app.api.routes_public import router as public_router
from app.api.routes_student import router as student_router
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.operation_audit import OperationAuditMiddleware
from app.core.request_context import set_request_id
from app.core.response import error_payload, success_response
from app.db.base import Base
from app.db.session import engine, SessionLocal
from app.models import *  # noqa: F401,F403
from app.services.bootstrap import seed_initial_data
from app.services.reminder_scheduler import dispatch_due_reminder_schedules
from app.services.scheduled_job_scheduler import dispatch_due_scheduled_jobs_with_new_session
from app.services.station_sync.runner import stop_station_sync_async_runner


async def _run_reminder_scheduler(app: FastAPI) -> None:
    """Run the lightweight reminder schedule dispatcher loop."""
    settings = get_settings()
    interval = max(10, settings.reminder_scheduler_interval_seconds)
    while True:
        await asyncio.sleep(interval)
        db = SessionLocal()
        try:
            dispatch_due_reminder_schedules(
                db,
                batch_size=settings.reminder_scheduler_batch_size,
            )
        except Exception as exc:  # pragma: no cover - runtime safety guard.
            app.state.reminder_scheduler_last_error = str(exc)
        finally:
            db.close()


async def _run_scheduled_job_scheduler(app: FastAPI) -> None:
    """Run the global scheduled job dispatcher loop."""
    settings = get_settings()
    interval = max(5, getattr(settings, "scheduled_job_scheduler_interval_seconds", 30))
    while True:
        await asyncio.sleep(interval)
        try:
            dispatch_due_scheduled_jobs_with_new_session(
                batch_size=getattr(settings, "scheduled_job_scheduler_batch_size", 10),
            )
        except Exception as exc:  # pragma: no cover - runtime safety guard.
            app.state.scheduled_job_scheduler_last_error = str(exc)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(OperationAuditMiddleware)

    @app.middleware("http")
    async def attach_request_id(request: Request, call_next):
        request_id = set_request_id(request.headers.get(settings.request_id_header))
        response = await call_next(request)
        response.headers[settings.request_id_header] = request_id
        return response

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError):
        return JSONResponse(
            status_code=exc.status_code,
            content=jsonable_encoder(
                error_payload(exc.code, exc.message, set_request_id(request.headers.get(settings.request_id_header)), exc.details)
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError):
        details = {"errors": exc.errors()}
        return JSONResponse(
            status_code=400,
            content=jsonable_encoder(
                error_payload(
                    "COMMON-VALIDATION-001",
                    "请求参数校验失败",
                    set_request_id(request.headers.get(settings.request_id_header)),
                    details,
                )
            ),
        )

    @app.on_event("startup")
    async def on_startup() -> None:
        if settings.auto_create_tables_on_startup:
            Base.metadata.create_all(bind=engine)
        if settings.bootstrap_on_startup:
            db = SessionLocal()
            try:
                seed_initial_data(db)
            finally:
                db.close()
        if settings.reminder_scheduler_enabled:
            app.state.reminder_scheduler_task = asyncio.create_task(
                _run_reminder_scheduler(app)
            )
        if getattr(settings, "scheduled_job_scheduler_enabled", True):
            app.state.scheduled_job_scheduler_task = asyncio.create_task(
                _run_scheduled_job_scheduler(app)
            )

    @app.on_event("shutdown")
    async def on_shutdown() -> None:
        task = getattr(app.state, "reminder_scheduler_task", None)
        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        task = getattr(app.state, "scheduled_job_scheduler_task", None)
        if task is not None:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        with suppress(Exception):
            stop_station_sync_async_runner()

    @app.get("/health")
    def health():
        return success_response({"status": "ok"}, set_request_id())

    app.include_router(auth_router)
    app.include_router(legacy_public_router)
    app.include_router(public_router)
    app.include_router(student_router)
    app.include_router(admin_router)
    return app
