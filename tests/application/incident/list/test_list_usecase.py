from datetime import date

import pytest

from src.application.errors import SubsidiaryNotFoundError
from src.application.incident.list.list_command import ListIncidentsCommand
from src.application.incident.list.list_usecase import ListIncidentsUseCase
from src.domain.errors import AccessDeniedError
from src.domain.models.access import Scope
from src.domain.models.incident_view import IncidentView
from src.domain.models.role_name import RoleName
from tests.fakes import (
    FakeIncidentQuery,
    FakeSubsidiaryRepository,
    make_incident,
    make_principal,
)

VIEWS = [
    IncidentView(make_incident(id=i), incident_type_name="Late", registered_by_name="Ana")
    for i in range(1, 6)
]


def build():
    query = FakeIncidentQuery(VIEWS)
    return ListIncidentsUseCase(query, FakeSubsidiaryRepository()), query


@pytest.mark.parametrize("role", [RoleName.COORDINATOR, RoleName.MANAGER])
def test_local_roles_are_scoped_to_their_site(role):
    use_case, query = build()
    use_case.execute(ListIncidentsCommand(principal=make_principal(role, subsidiary_id=1)))
    assert query.calls[0][0].scope == Scope(subsidiary_id=1)


def test_director_sees_all_sites_or_a_requested_one():
    use_case, query = build()
    p = make_principal(RoleName.DIRECTOR)
    use_case.execute(ListIncidentsCommand(principal=p))
    use_case.execute(ListIncidentsCommand(principal=p, subsidiary_id=2))
    assert query.calls[0][0].scope == Scope(subsidiary_id=None)
    assert query.calls[1][0].scope == Scope(subsidiary_id=2)


def test_filters_and_page_reach_the_query():
    use_case, query = build()
    p = make_principal(RoleName.MANAGER)
    result = use_case.execute(
        ListIncidentsCommand(
            principal=p, registered_by=10, employee_id=11, incident_type_id=2,
            date_from=date(2025, 1, 1), date_to=date(2025, 1, 31), limit=2, offset=1,
        )
    )
    filter_, page = query.calls[0]
    assert (filter_.registered_by, filter_.employee_id, filter_.incident_type_id) == (10, 11, 2)
    assert (filter_.date_from, filter_.date_to) == (date(2025, 1, 1), date(2025, 1, 31))
    assert (page.limit, page.offset) == (2, 1)
    assert result.total == 5 and [v.incident.id for v in result.items] == [2, 3]


def test_employee_is_denied():
    use_case, query = build()
    with pytest.raises(AccessDeniedError):
        use_case.execute(ListIncidentsCommand(principal=make_principal(RoleName.EMPLOYEE)))
    assert query.calls == []


@pytest.mark.parametrize("role", [RoleName.COORDINATOR, RoleName.MANAGER])
def test_local_role_cannot_ask_for_another_site(role):
    use_case, _ = build()
    with pytest.raises(AccessDeniedError):
        use_case.execute(
            ListIncidentsCommand(principal=make_principal(role, subsidiary_id=1), subsidiary_id=2)
        )


def test_unknown_site_is_not_found():
    use_case, _ = build()
    with pytest.raises(SubsidiaryNotFoundError):
        use_case.execute(
            ListIncidentsCommand(principal=make_principal(RoleName.DIRECTOR), subsidiary_id=99)
        )
