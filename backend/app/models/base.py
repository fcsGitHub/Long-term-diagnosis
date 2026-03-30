"""SQLAlchemy declarative base with UUID helper for all models."""

import uuid
from datetime import datetime

from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.dialects.postgresql import UUID


class Base(AsyncAttrs, DeclarativeBase):
    """Base class for all ORM models."""
    pass


def uuid_pk() -> Mapped[uuid.UUID]:
    """Standard UUID primary key column."""
    return mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )


def created_at_col() -> Mapped[datetime]:
    """Standard created_at timestamp column."""
    return mapped_column(default=func.now())


def updated_at_col() -> Mapped[datetime]:
    """Standard updated_at timestamp column."""
    return mapped_column(default=func.now(), onupdate=func.now())
