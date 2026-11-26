from dataclasses import dataclass
from typing import Generic, TypeVar

from src.domain.errors import InvalidPageError

T = TypeVar("T")

MAX_LIMIT = 1000


@dataclass(frozen=True)
class Page:
    """Pagination request: `limit` from 1 to 1000, `offset` 0 or more."""

    limit: int = 200
    offset: int = 0

    def __post_init__(self) -> None:
        if isinstance(self.limit, bool) or not isinstance(self.limit, int) \
                or not 1 <= self.limit <= MAX_LIMIT:
            raise InvalidPageError(f"limit must be an integer from 1 to {MAX_LIMIT}")
        if isinstance(self.offset, bool) or not isinstance(self.offset, int) \
                or self.offset < 0:
            raise InvalidPageError("offset must be an integer of 0 or more")


@dataclass(frozen=True)
class PageResult(Generic[T]):
    """One page of items plus the total number of matching rows."""

    items: tuple[T, ...]
    total: int
    page: Page
