from datetime import date

import pytest

from src.application.errors import InvalidCommandError, SubsidiaryNotFoundError
from src.application.report.general.general_command import GeneralReportCommand
from src.application.report.general.general_usecase import GeneralReportUseCase
from src.domain.errors import AccessDeniedError
from src.domain.models.access import Scope
from src.domain.models.report import DailyReportRow
from src.domain.models.role_name import RoleName
from tests.fakes import FakeReportQuery, FakeSubsidiaryRepository, make_principal

FROM, TO = date(2025, 1, 30), date(2025, 2, 2)


def build(rows=()):
    query = FakeReportQuery(daily_counts=rows)
    return GeneralReportUseCase(query, FakeSubsidiaryRepository()), query


def command(principal, **kw):
    return GeneralReportCommand(principal=principal, date_from=FROM, date_to=TO, **kw)


def test_every_day_is_returned_and_missing_days_are_zero():
    use_case, query = build([DailyReportRow(date(2025, 2, 1), 5, 2, 1, 3)])
    days = use_case.execute(command(make_principal(RoleName.MANAGER, subsidiary_id=1)))
    assert [d.work_date for d in days] == [
        date(2025, 1, 30), date(2025, 1, 31), date(2025, 2, 1), date(2025, 2, 2),
    ]
    assert days[2] == DailyReportRow(date(2025, 2, 1), 5, 2, 1, 3)
    assert all((d.present, d.absences, d.additions, d.departures) == (0, 0, 0, 0)
               for d in (days[0], days[1], days[3]))
    assert query.calls[0] == ("daily_counts", Scope(subsidiary_id=1), FROM, TO)


def test_single_day_range():
    use_case, _ = build()
    days = use_case.execute(
        GeneralReportCommand(make_principal(RoleName.DIRECTOR), FROM, FROM)
    )
    assert [d.work_date for d in days] == [FROM]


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
        use_case.execute(command(make_principal(RoleName.DIRECTOR), subsidiary_id=999))
    assert query.calls == []


def test_command_rejects_bad_ranges():
    p = make_principal(RoleName.DIRECTOR)
    with pytest.raises(InvalidCommandError):
        GeneralReportCommand(p, TO, FROM)
    with pytest.raises(InvalidCommandError):
        GeneralReportCommand(p, date(2025, 1, 1), date(2025, 6, 1))
    with pytest.raises(InvalidCommandError):
        GeneralReportCommand(p, FROM, None)
