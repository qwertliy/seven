from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.schemas.auth import LoginRequest, RefreshTokenRequest
from app.services.auth import build_login_payload, login, refresh_login

router = APIRouter(prefix="/api/auth", tags=["Auth"])


@router.post("/login")
def login_route(payload: LoginRequest, db: Session = Depends(db_dependency)):
    result = login(db, payload.username, payload.password)
    return success_response(result, get_request_id())


@router.post("/refresh")
def refresh_token(payload: RefreshTokenRequest, db: Session = Depends(db_dependency)):
    result = refresh_login(db, payload.refresh_token)
    return success_response(result, get_request_id())


@router.post("/logout")
def logout(current_user: UnifiedUser = Depends(get_current_user), db: Session = Depends(db_dependency)):
    current_user.token_version += 1
    db.add(current_user)
    db.commit()
    return success_response({"loggedOut": True}, get_request_id())


@router.get("/me")
def get_me(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    return success_response(build_login_payload(db, current_user), get_request_id())
