import pytest
from src.application.coordinator.incidents.incidents_command import (
    CoordinatorIncidentsCommand,
)
from src.application.coordinator.incidents.incidents_usecase import (
    CoordinatorIncidentsUseCase,
)
from src.application.errors import EmployeeNotFoundError, InvalidCommandError
from src.domain.errors import AccessDeniedError
from src.domain.models.access import Scope
from src.domain.models.incident_view import IncidentView
from src.domain.models.role_name import RoleName
from tests.fakes import (
    FakeEmployeeRepository,
    FakeIncidentQuery,
    make_employee,
    make_incident,
    make_principal,
)
VIEWS = [
    IncidentView(make_incident(id=i), incident_type_name="Late", registered_by_name="Ana")
    for i in range(1, 4)
]
def build():
    employees = FakeEmployeeRepository(
        make_employee(id=10, role_id=2, subsidiary_id=1),
        make_employee(id=20, role_id=2, subsidiary_id=2, email="b@x.com"),
        make_employee(id=30, role_id=1, subsidiary_id=1, email="c@x.com"),
    )
    query = FakeIncidentQuery(VIEWS)
    return CoordinatorIncidentsUseCase(employees, query), query
def test_manager_reads_incidents_of_a_coordinator_of_own_site():
    use_case, query = build()
    result = use_case.execute(
        CoordinatorIncidentsCommand(
            principal=make_principal(RoleName.MANAGER, subsidiary_id=1),
            coordinator_id=10, limit=2,
        )
    )
    filter_, page = query.calls[0]
    assert filter_.registered_by == 10 and filter_.scope == Scope(subsidiary_id=1)
    assert page.limit == 2
    assert result.total == 3 and len(result.items) == 2
def test_director_reads_any_site():
    use_case, query = build()
    use_case.execute(
        CoordinatorIncidentsCommand(principal=make_principal(RoleName.DIRECTOR), coordinator_id=20)
    )
    assert query.calls[0][0].scope == Scope(subsidiary_id=None)
@pytest.mark.parametrize("role", [RoleName.COORDINATOR, RoleName.EMPLOYEE])
def test_denied_roles_get_403(role):
    use_case, query = build()
    with pytest.raises(AccessDeniedError):
        use_case.execute(
            CoordinatorIncidentsCommand(principal=make_principal(role), coordinator_id=10)
        )
    assert query.calls == []
def test_manager_cannot_read_a_coordinator_of_another_site():
    use_case, query = build()
    with pytest.raises(AccessDeniedError):
        use_case.execute(
            CoordinatorIncidentsCommand(
                principal=make_principal(RoleName.MANAGER, subsidiary_id=1), coordinator_id=20
            )
        )
    assert query.calls == []
@pytest.mark.parametrize("coordinator_id", [99, 30])
def test_missing_or_non_coordinator_is_not_found(coordinator_id):
    use_case, _ = build()
    with pytest.raises(EmployeeNotFoundError):
        use_case.execute(
            CoordinatorIncidentsCommand(
                principal=make_principal(RoleName.DIRECTOR), coordinator_id=coordinator_id
            )
        )
def test_command_rejects_bad_input():
    p = make_principal(RoleName.DIRECTOR)
    with pytest.raises(InvalidCommandError):
        CoordinatorIncidentsCommand(principal=p, coordinator_id=0)
