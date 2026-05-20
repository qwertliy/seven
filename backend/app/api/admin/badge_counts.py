from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedUser
from app.services.badge_counts import get_admin_badge_counts

router = APIRouter()


@router.get("/badge-counts")
def get_admin_badge_counts_route(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    """Return all global badge counts for the current admin user."""
    return success_response(get_admin_badge_counts(db, current_user), get_request_id())
