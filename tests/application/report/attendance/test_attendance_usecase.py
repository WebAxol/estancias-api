from datetime import date

import pytest

from src.application.errors import InvalidCommandError, SubsidiaryNotFoundError
from src.application.report.attendance.attendance_command import AttendanceReportCommand
from src.application.report.attendance.attendance_usecase import AttendanceReportUseCase
from src.domain.errors import AccessDeniedError
from src.domain.models.access import Scope
from src.domain.models.role_name import RoleName
from tests.fakes import FakeReportQuery, FakeSubsidiaryRepository, make_principal

FROM, TO = date(2025, 1, 1), date(2025, 1, 31)
ROWS = ["row-1", "row-2"]


def build():
    query = FakeReportQuery(attendance=ROWS)
    return AttendanceReportUseCase(query, FakeSubsidiaryRepository()), query


def command(principal, **kw):
    return AttendanceReportCommand(principal=principal, date_from=FROM, date_to=TO, **kw)


def test_manager_gets_own_site_rows_lazily():
    use_case, query = build()
    rows = use_case.execute(command(make_principal(RoleName.MANAGER, subsidiary_id=1)))
    assert iter(rows) is rows
    assert list(rows) == ROWS
    assert query.calls[0] == ("attendance", Scope(subsidiary_id=1), FROM, TO)


def test_director_sees_all_sites_or_a_requested_one():
    use_case, query = build()
    p = make_principal(RoleName.DIRECTOR)
    use_case.execute(command(p))
    use_case.execute(command(p, subsidiary_id=2))
    assert query.calls[0][1] == Scope(subsidiary_id=None)
    assert query.calls[1][1] == Scope(subsidiary_id=2)


@pytest.mark.parametrize("role", [RoleName.COORDINATOR, RoleName.EMPLOYEE])
def test_denied_roles_get_403_before_any_read(role):
    use_case, query = build()
    with pytest.raises(AccessDeniedError):
        use_case.execute(command(make_principal(role)))
    assert query.calls == []


def test_manager_cannot_ask_for_another_site():
    use_case, query = build()
    with pytest.raises(AccessDeniedError):
        use_case.execute(command(make_principal(RoleName.MANAGER, subsidiary_id=1), subsidiary_id=2))
    assert query.calls == []


def test_unknown_site_is_not_found():
    use_case, query = build()
    with pytest.raises(SubsidiaryNotFoundError):
        use_case.execute(command(make_principal(RoleName.DIRECTOR), subsidiary_id=99))
    assert query.calls == []


def test_command_rejects_bad_input():
    p = make_principal(RoleName.DIRECTOR)
    with pytest.raises(InvalidCommandError):
        AttendanceReportCommand(principal=None, date_from=FROM, date_to=TO)
    with pytest.raises(InvalidCommandError, match="date_from"):
        AttendanceReportCommand(principal=p, date_from=None, date_to=TO)
    with pytest.raises(InvalidCommandError, match="date_to"):
        AttendanceReportCommand(principal=p, date_from=TO, date_to=FROM)
    with pytest.raises(InvalidCommandError, match="subsidiary_id"):
        command(p, subsidiary_id=0)


def test_command_caps_the_range_at_92_days():
    p = make_principal(RoleName.DIRECTOR)
    AttendanceReportCommand(principal=p, date_from=date(2025, 1, 1), date_to=date(2025, 4, 3))
    with pytest.raises(InvalidCommandError, match="92 days"):
        AttendanceReportCommand(principal=p, date_from=date(2025, 1, 1), date_to=date(2025, 4, 4))
