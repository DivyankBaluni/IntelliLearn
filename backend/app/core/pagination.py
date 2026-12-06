"""Shared pagination schema and query parameter helpers."""

from pydantic import BaseModel


class PageOut[T](BaseModel):
    """Standard paginated list response envelope."""

    items: list[T]
    total: int
    limit: int
    offset: int
