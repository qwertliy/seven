"""Backward-compatible exports for model tests and legacy integrations."""

from app.db.base import Base
from app.db.session import engine

__all__ = ["Base", "engine"]
