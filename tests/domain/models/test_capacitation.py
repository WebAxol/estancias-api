from datetime import date

import pytest

from src.domain.errors import InvalidCapacitationError
from tests.fakes import make_capacitation


def test_dates_and_site_are_optional():
    course = make_capacitation(id=None, subsidiary_id=None)
    assert course.starts_at is None and course.due_at is None
    assert course.subsidiary_id is None


def test_due_date_may_equal_start_date():
    day = date(2025, 5, 1)
    assert make_capacitation(starts_at=day, due_at=day).due_at == day


def test_due_date_before_start_date_is_rejected():
    with pytest.raises(InvalidCapacitationError):
        make_capacitation(starts_at=date(2025, 5, 2), due_at=date(2025, 5, 1))
