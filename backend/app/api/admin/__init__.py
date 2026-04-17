from fastapi import APIRouter

from app.api.admin.departments import router as departments_router
from app.api.admin.permissions import router as permissions_router
from app.api.admin.posts import router as posts_router
from app.api.admin.roles import router as roles_router
from app.api.admin.users import router as users_router

router = APIRouter(prefix="/api/auth")

router.include_router(users_router, tags=["Admin"])
router.include_router(roles_router, tags=["Admin"])
router.include_router(permissions_router, tags=["Admin"])
router.include_router(departments_router, tags=["Admin"])
router.include_router(posts_router, tags=["Admin"])
