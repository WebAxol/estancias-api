from datetime import date

import pytest

from src.application.errors import InvalidCommandError, SubsidiaryNotFoundError
from src.application.report.incidents.incidents_command import IncidentsReportCommand
from src.application.report.incidents.incidents_usecase import IncidentsReportUseCase
from src.domain.errors import AccessDeniedError
from src.domain.models.access import Scope
from src.domain.models.role_name import RoleName
from tests.fakes import FakeReportQuery, FakeSubsidiaryRepository, make_principal

FROM, TO = date(2025, 1, 1), date(2025, 1, 31)
ROWS = ["row-1", "row-2"]


def build():
    query = FakeReportQuery(incidents=ROWS)
    return IncidentsReportUseCase(query, FakeSubsidiaryRepository()), query


def command(principal, **kw):
    return IncidentsReportCommand(principal=principal, date_from=FROM, date_to=TO, **kw)


def test_manager_gets_own_site_rows_lazily():
    use_case, query = build()
    rows = use_case.execute(command(make_principal(RoleName.MANAGER, subsidiary_id=1)))
    assert iter(rows) is rows
    assert list(rows) == ROWS
    assert query.calls[0] == ("incidents", Scope(subsidiary_id=1), FROM, TO)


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
        IncidentsReportCommand(principal=None, date_from=FROM, date_to=TO)
    with pytest.raises(InvalidCommandError, match="date_from"):
        IncidentsReportCommand(principal=p, date_from=None, date_to=TO)
    with pytest.raises(InvalidCommandError, match="date_to"):
        IncidentsReportCommand(principal=p, date_from=TO, date_to=FROM)
    with pytest.raises(InvalidCommandError, match="subsidiary_id"):
        command(p, subsidiary_id=0)


def test_command_has_no_day_cap():
    IncidentsReportCommand(
        principal=make_principal(RoleName.DIRECTOR), date_from=date(2024, 1, 1), date_to=date(2025, 6, 1)
    )
