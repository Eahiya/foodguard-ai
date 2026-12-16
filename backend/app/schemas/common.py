"""Shared response shapes."""

from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")

MAX_LIMIT = 500


class Page(BaseModel, Generic[T]):
    """A page of a long list: ``items`` plus what is needed to fetch the next page."""

    items: list[T]
    total: int
    limit: int
    offset: int


class PageParams(BaseModel):
    """Query parameters for paginated endpoints."""

    limit: int = Field(default=50, ge=1, le=MAX_LIMIT)
    offset: int = Field(default=0, ge=0)


class Message(BaseModel):
    """A plain acknowledgement."""

    message: str
