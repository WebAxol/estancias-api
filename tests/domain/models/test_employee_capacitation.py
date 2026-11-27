import pytest

from src.domain.errors import InvalidCapacitationError
from tests.application.capacitation.assign.test_assign_usecase import make_assignment
from tests.fakes import NOW


def test_new_assignment_is_pending_and_not_accredited():
    assignment = make_assignment()
    assert assignment.is_pending
    assert assignment.accredited_at is None and assignment.id is None


def test_pending_assignment_cannot_be_accredited():
    with pytest.raises(InvalidCapacitationError):
        make_assignment(accredited_at=NOW)


def test_overdue_uses_assignment_deadline_before_course_deadline():
    from datetime import date

    today = date(2025, 3, 10)
    assert make_assignment(due_at=date(2025, 3, 1)).overdue(today, date(2025, 4, 1))
    assert not make_assignment(due_at=date(2025, 4, 1)).overdue(today, date(2025, 3, 1))
    assert make_assignment().overdue(today, date(2025, 3, 1))


def test_not_overdue_without_deadline_on_the_deadline_day_or_when_completed():
    from datetime import date

    today = date(2025, 3, 10)
    assert not make_assignment().overdue(today)
    assert not make_assignment(due_at=today).overdue(today)
    done = make_assignment(is_pending=False, accredited_at=NOW, due_at=date(2025, 1, 1))
    assert not done.overdue(today)
