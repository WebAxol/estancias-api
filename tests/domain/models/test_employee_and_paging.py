from datetime import date

import pytest

from src.domain.errors import InvalidEmployeeError, InvalidPageError
from src.domain.models.employee_view import EmployeeView
from src.domain.models.paging import Page, PageResult
from src.domain.models.role_name import RoleName
from tests.fakes import make_employee


def test_new_employee_fields_default():
    e = make_employee()
    assert e.personnel_type_id == 0
    assert e.hired_at is None and e.terminated_at is None
    assert e.termination_reason is None


def test_terminate_returns_copy_and_reinstate_clears():
    e = make_employee(hired_at=date(2024, 1, 1))
    t = e.terminate(date(2024, 6, 1), "resigned")
    assert t.terminated_at == date(2024, 6, 1) and t.termination_reason == "resigned"
    assert e.terminated_at is None
    r = t.reinstate()
    assert r.terminated_at is None and r.termination_reason is None


def test_terminate_invariants():
    e = make_employee(hired_at=date(2024, 1, 1))
    with pytest.raises(InvalidEmployeeError):
        e.terminate(date(2023, 12, 31), "x")
    with pytest.raises(InvalidEmployeeError):
        e.terminate(date(2024, 2, 1), "x").terminate(date(2024, 3, 1), "y")
    with pytest.raises(InvalidEmployeeError):
        e.reinstate()


def test_constructor_rejects_termination_before_hire():
    with pytest.raises(InvalidEmployeeError):
        make_employee(hired_at=date(2024, 5, 1), terminated_at=date(2024, 4, 1))


def test_page_defaults_and_bounds():
    assert Page() == Page(200, 0)
    Page(1, 0)
    Page(1000, 5)


@pytest.mark.parametrize("limit,offset,field", [
    (0, 0, "limit"), (1001, 0, "limit"), (-1, 0, "limit"), (10, -1, "offset"),
])
def test_page_rejects_invalid(limit, offset, field):
    with pytest.raises(InvalidPageError, match=field):
        Page(limit, offset)


def test_employee_view_and_page_result():
    e = make_employee()
    v = EmployeeView(e, RoleName.EMPLOYEE, None, "Assistant")
    r = PageResult((v,), 1, Page())
    assert r.items[0].employee is e and r.total == 1
