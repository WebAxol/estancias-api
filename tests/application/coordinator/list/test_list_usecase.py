import pytest
from src.application.coordinator.list.list_command import ListCoordinatorsCommand
from src.application.coordinator.list.list_usecase import ListCoordinatorsUseCase
from src.application.errors import InvalidCommandError, SubsidiaryNotFoundError
from src.domain.errors import AccessDeniedError
from src.domain.models.access import Scope
from src.domain.models.coordinator_summary import CoordinatorSummary
from src.domain.models.employee_view import EmployeeView
from src.domain.models.role_name import RoleName
from tests.fakes import (
    NOW,
    FakeCoordinatorQuery,
    FakeSubsidiaryRepository,
    make_employee,
    make_principal,
)
def summary(id, subsidiary_id, count=0):
    employee = make_employee(id=id, subsidiary_id=subsidiary_id, email=f"c{id}@x.com")
    return CoordinatorSummary(
        employee=EmployeeView(
            employee=employee, role_name=RoleName.COORDINATOR,
            role_alias=None, personnel_type_name="Staff",
        ),
        incident_count=count,
        last_incident_at=NOW if count else None,
    )
SUMMARIES = [summary(1, 1, 2), summary(2, 1), summary(3, 2, 1)]
def build():
    query = FakeCoordinatorQuery(SUMMARIES)
    return ListCoordinatorsUseCase(query, FakeSubsidiaryRepository()), query
def test_manager_sees_only_own_site():
    use_case, query = build()
    result = use_case.execute(
        ListCoordinatorsCommand(principal=make_principal(RoleName.MANAGER, subsidiary_id=1))
    )
    assert query.calls[0][0] == Scope(subsidiary_id=1)
    assert [s.employee.employee.id for s in result.items] == [1, 2]
    assert result.items[0].incident_count == 2 and result.items[0].last_incident_at == NOW
    assert result.items[1].last_incident_at is None
def test_director_sees_all_sites_or_a_requested_one():
    use_case, query = build()
    p = make_principal(RoleName.DIRECTOR)
    assert use_case.execute(ListCoordinatorsCommand(principal=p)).total == 3
    assert use_case.execute(ListCoordinatorsCommand(principal=p, subsidiary_id=2)).total == 1
    assert query.calls[0][0] == Scope(subsidiary_id=None)
    assert query.calls[1][0] == Scope(subsidiary_id=2)
def test_page_reaches_the_query():
    use_case, query = build()
    result = use_case.execute(
        ListCoordinatorsCommand(principal=make_principal(RoleName.DIRECTOR), limit=1, offset=1)
    )
    assert (query.calls[0][1].limit, query.calls[0][1].offset) == (1, 1)
    assert result.total == 3 and len(result.items) == 1
@pytest.mark.parametrize("role", [RoleName.COORDINATOR, RoleName.EMPLOYEE])
def test_denied_roles_get_403(role):
    use_case, query = build()
    with pytest.raises(AccessDeniedError):
        use_case.execute(ListCoordinatorsCommand(principal=make_principal(role)))
    assert query.calls == []
def test_manager_cannot_ask_for_another_site():
    use_case, _ = build()
    with pytest.raises(AccessDeniedError):
        use_case.execute(
            ListCoordinatorsCommand(
                principal=make_principal(RoleName.MANAGER, subsidiary_id=1), subsidiary_id=2
            )
        )
def test_unknown_site_is_not_found():
    use_case, _ = build()
    with pytest.raises(SubsidiaryNotFoundError):
        use_case.execute(
            ListCoordinatorsCommand(principal=make_principal(RoleName.DIRECTOR), subsidiary_id=99)
        )
def test_command_rejects_bad_input():
    p = make_principal(RoleName.DIRECTOR)
    with pytest.raises(InvalidCommandError):
        ListCoordinatorsCommand(principal=None)
    with pytest.raises(InvalidCommandError):
        ListCoordinatorsCommand(principal=p, subsidiary_id=0)
