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
