from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import ORJSONResponse

from app.api.routes_admin import router as admin_router
from app.api.routes_auth import router as auth_router
from app.api.routes_public import router as public_router
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.core.request_context import set_request_id
from app.core.response import error_payload, success_response
from app.db.base import Base
from app.db.session import engine, SessionLocal
from app.models import *  # noqa: F401,F403
from app.services.bootstrap import seed_initial_data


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

    @app.middleware("http")
    async def attach_request_id(request: Request, call_next):
        request_id = set_request_id(request.headers.get(settings.request_id_header))
        response = await call_next(request)
        response.headers[settings.request_id_header] = request_id
        return response

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError):
        return ORJSONResponse(
            status_code=exc.status_code,
            content=error_payload(exc.code, exc.message, set_request_id(request.headers.get(settings.request_id_header)), exc.details),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError):
        details = {"errors": exc.errors()}
        return ORJSONResponse(
            status_code=400,
            content=error_payload("COMMON-VALIDATION-001", "请求参数校验失败", set_request_id(request.headers.get(settings.request_id_header)), details),
        )

    @app.on_event("startup")
    def on_startup() -> None:
        Base.metadata.create_all(bind=engine)
        db = SessionLocal()
        try:
            seed_initial_data(db)
        finally:
            db.close()

    @app.get("/health")
    def health():
        return success_response({"status": "ok"}, set_request_id())

    app.include_router(auth_router)
    app.include_router(public_router)
    app.include_router(admin_router)
    return app
