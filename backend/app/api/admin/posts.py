from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import db_dependency, get_current_user, require_permission
from app.core.request_context import get_request_id
from app.core.response import success_response
from app.models.auth import UnifiedPost, UnifiedUser
from app.schemas.admin_manage import PostCreateRequest, PostUpdateRequest
from app.services.admin import create_post, delete_post, update_post

router = APIRouter()


@router.get("/posts")
def list_posts(
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(get_current_user),
):
    posts = (
        db.query(UnifiedPost)
        .filter(UnifiedPost.is_deleted.is_(False))
        .order_by(UnifiedPost.sort.asc(), UnifiedPost.id.asc())
        .all()
    )
    data = [
        {
            "id": item.id,
            "code": item.code,
            "name": item.name,
            "sort": item.sort,
            "status": item.status,
            "remark": item.remark,
        }
        for item in posts
    ]
    return success_response(data, get_request_id())


@router.post("/posts")
def create_post_route(
    payload: PostCreateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:post:create")),
):
    post = create_post(db, payload)
    data = {
        "id": post.id,
        "code": post.code,
        "name": post.name,
        "sort": post.sort,
        "status": post.status,
        "remark": post.remark,
    }
    return success_response(data, get_request_id(), status_code=201)


@router.put("/posts/{post_id}")
def update_post_route(
    post_id: int,
    payload: PostUpdateRequest,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:post:update")),
):
    post = update_post(db, post_id, payload)
    data = {
        "id": post.id,
        "code": post.code,
        "name": post.name,
        "sort": post.sort,
        "status": post.status,
        "remark": post.remark,
    }
    return success_response(data, get_request_id())


@router.delete("/posts/{post_id}")
def delete_post_route(
    post_id: int,
    db: Session = Depends(db_dependency),
    current_user: UnifiedUser = Depends(require_permission("auth:post:delete")),
):
    delete_post(db, post_id)
    return success_response({"deleted": True}, get_request_id())
