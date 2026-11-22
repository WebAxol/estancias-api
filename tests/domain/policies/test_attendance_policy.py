import pytest

from src.domain.models.employee_attendance import AttendanceStatus as S
from src.domain.policies.attendance_policy import blocks_new_record, can_record_status


@pytest.mark.parametrize("status", [S.ON_TIME, S.LATE, S.ABSENT])
def test_recordable_statuses(status):
    assert can_record_status(status)


def test_exited_is_not_recordable():
    assert not can_record_status(S.EXITED)


@pytest.mark.parametrize("existing", [[S.ON_TIME], [S.LATE], [S.ABSENT], [S.EXITED, S.ON_TIME]])
def test_non_exited_entry_blocks(existing):
    assert blocks_new_record(existing)


@pytest.mark.parametrize("existing", [[], [S.EXITED]])
def test_no_entry_or_only_exited_does_not_block(existing):
    assert not blocks_new_record(existing)
