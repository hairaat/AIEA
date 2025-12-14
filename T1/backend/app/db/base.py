"""Database base module to import all models for Alembic and metadata generation."""

from app.models import Base  # noqa: F401

__all__ = ["Base"]
