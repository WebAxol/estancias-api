"""Property 9 of the design: pagination."""

from hypothesis import given, strategies as st

from src.domain.models.access import Scope
from src.domain.models.employee_view import EmployeeFilter
from src.domain.models.paging import Page
from tests.fakes import FakeEmployeeRepository, make_employee


def _repo(count: int) -> FakeEmployeeRepository:
    return FakeEmployeeRepository(
        *(
            make_employee(id=i + 1, email=f"e{i}@example.com", name=f"E{i}")
            for i in range(count)
        )
    )


# Feature: api-gap-closure, Property 9: Pagination
@given(count=st.integers(0, 40), limit=st.integers(1, 50))
def test_concatenated_pages_equal_full_list(count, limit):
    """**Validates: Requirements 21.1, 21.3**"""
    repo = _repo(count)
    flt = EmployeeFilter(scope=Scope(subsidiary_id=None))
    full = repo.list_views(flt, Page(limit=1000))

    collected, totals, offset = [], set(), 0
    while True:
        result = repo.list_views(flt, Page(limit=limit, offset=offset))
        totals.add(result.total)
        assert len(result.items) <= limit
        collected.extend(result.items)
        offset += limit
        if offset >= result.total:
            break

    assert collected == list(full.items)
    assert totals == {full.total} == {count}


# Feature: api-gap-closure, Property 9: Pagination
@given(count=st.integers(0, 20), limit=st.integers(1, 30), offset=st.integers(0, 60))
def test_any_page_keeps_total_and_is_a_slice_of_full_list(count, limit, offset):
    """**Validates: Requirements 21.1, 21.3**"""
    repo = _repo(count)
    flt = EmployeeFilter(scope=Scope(subsidiary_id=None))
    full = repo.list_views(flt, Page(limit=1000))
    page = repo.list_views(flt, Page(limit=limit, offset=offset))

    assert page.total == full.total
    assert page.items == full.items[offset:offset + limit]
