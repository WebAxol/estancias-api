from datetime import date

import pytest

from src.application.errors import InvalidCommandError, SubsidiaryNotFoundError
from src.application.report.personnel_changes.personnel_changes_command import PersonnelChangesReportCommand
from src.application.report.personnel_changes.personnel_changes_usecase import PersonnelChangesReportUseCase
from src.domain.errors import AccessDeniedError
from src.domain.models.access import Scope
from src.domain.models.role_name import RoleName
from tests.fakes import FakeReportQuery, FakeSubsidiaryRepository, make_principal

FROM, TO = date(2025, 1, 1), date(2025, 1, 31)
ROWS = ["row-1", "row-2"]


def build():
    query = FakeReportQuery(personnel_changes=ROWS)
    return PersonnelChangesReportUseCase(query, FakeSubsidiaryRepository()), query


def command(principal, **kw):
    return PersonnelChangesReportCommand(principal=principal, date_from=FROM, date_to=TO, **kw)


def test_manager_gets_own_site_rows_lazily():
    use_case, query = build()
    rows = use_case.execute(command(make_principal(RoleName.MANAGER, subsidiary_id=1)))
    assert iter(rows) is rows
    assert list(rows) == ROWS
    assert query.calls[0] == ("personnel_changes", Scope(subsidiary_id=1), FROM, TO)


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
        PersonnelChangesReportCommand(principal=None, date_from=FROM, date_to=TO)
    with pytest.raises(InvalidCommandError, match="date_from"):
        PersonnelChangesReportCommand(principal=p, date_from=None, date_to=TO)
    with pytest.raises(InvalidCommandError, match="date_to"):
        PersonnelChangesReportCommand(principal=p, date_from=TO, date_to=FROM)
    with pytest.raises(InvalidCommandError, match="subsidiary_id"):
        command(p, subsidiary_id=0)


def test_command_has_no_day_cap():
    PersonnelChangesReportCommand(
        principal=make_principal(RoleName.DIRECTOR), date_from=date(2024, 1, 1), date_to=date(2025, 6, 1)
    )
