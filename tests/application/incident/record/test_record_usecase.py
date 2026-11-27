from datetime import timedelta
from uuid import uuid4

import pytest

from src.application.errors import (
    ClientUuidConflictError,
    EmployeeNotFoundError,
    IncidentTypeNotFoundError,
    InvalidCommandError,
)
from src.application.incident.record.record_command import RecordIncidentCommand
from src.application.incident.record.record_usecase import RecordIncidentUseCase
from src.domain.errors import AccessDeniedError
from src.domain.models.incident_type import IncidentType
from src.domain.models.role_name import RoleName
from tests.fakes import (
    NOW,
    FakeClock,
    FakeEmployeeRepository,
    FakeIncidentRepository,
    FakeIncidentTypeRepository,
    make_employee,
    make_incident,
    make_principal,
)


class CountingEmployees(FakeEmployeeRepository):
    def __init__(self, *args):
        super().__init__(*args)
        self.list_by_ids_calls = 0
        self.find_by_id_calls = 0

    def list_by_ids(self, employee_ids):
        self.list_by_ids_calls += 1
        return super().list_by_ids(employee_ids)

    def find_by_id(self, employee_id):
        self.find_by_id_calls += 1
        return super().find_by_id(employee_id)


@pytest.fixture
def employees():
    return CountingEmployees(
        make_employee(id=10),
        make_employee(id=11, email="bob@example.com"),
        make_employee(id=12, email="cy@example.com"),
        make_employee(id=13, email="eve@example.com", subsidiary_id=2),
    )


@pytest.fixture
def incidents():
    return FakeIncidentRepository()


@pytest.fixture
def usecase(employees, incidents):
    types = FakeIncidentTypeRepository(IncidentType(name="Late arrival", id=2))
    return RecordIncidentUseCase(employees, types, incidents, FakeClock())


COORDINATOR = make_principal(RoleName.COORDINATOR)


def command(principal=COORDINATOR, incident_type_id=2, employee_ids=(11, 12), **extra):
    return RecordIncidentCommand(
        principal=principal,
        incident_type_id=incident_type_id,
        employee_ids=list(employee_ids),
        **extra,
    )


def test_records_incident_with_audit_trail_and_site(usecase, incidents, employees):
    result = usecase.execute(command(description="Spill"))
    incident = result.incident
    assert result.duplicate is False
    assert incident.id == 900
    assert incident.employee_ids == (11, 12)
    assert incident.description == "Spill"
    assert incident.subsidiary_id == 1
    assert incident.occurred_at == NOW
    assert incident.metadata.created_by == COORDINATOR.employee_id
    assert incident.metadata.created_at == NOW
    assert incidents.saved == [incident]
    assert employees.list_by_ids_calls == 1
    assert employees.find_by_id_calls == 0


def test_keeps_device_occurred_at(usecase):
    when = NOW - timedelta(days=2)
    assert usecase.execute(command(occurred_at=when)).incident.occurred_at == when


def test_caller_can_be_implicated(usecase):
    result = usecase.execute(command(employee_ids=(10,)))
    assert result.incident.employee_ids == (10,)


def test_replay_returns_stored_incident_without_saving(usecase, incidents):
    key = uuid4()
    first = usecase.execute(command(client_uuid=key))
    second = usecase.execute(command(client_uuid=key))
    assert second.duplicate is True
    assert second.incident == first.incident
    assert len(incidents.saved) == 1


def test_client_uuid_of_another_caller_conflicts(usecase, incidents):
    key = uuid4()
    other = make_incident(id=5, created_by=99)
    incidents.existing.append(
        type(other)(
            incident_type_id=2, employee_ids=(11,), metadata=other.metadata, client_uuid=key, id=5
        )
    )
    with pytest.raises(ClientUuidConflictError):
        usecase.execute(command(client_uuid=key))


def test_concurrent_duplicate_is_returned_as_replay(employees):
    key = uuid4()

    class RacingIncidents(FakeIncidentRepository):
        def __init__(self):
            super().__init__()
            self.hidden_first = True

        def find_by_client_uuid(self, client_uuid):
            if self.hidden_first:
                self.hidden_first = False
                return None
            return super().find_by_client_uuid(client_uuid)

        def save(self, incident):
            stored = make_incident(id=77, created_by=COORDINATOR.employee_id)
            self.existing.append(
                type(stored)(
                    incident_type_id=2,
                    employee_ids=(11,),
                    metadata=stored.metadata,
                    client_uuid=key,
                    id=77,
                )
            )
            raise ClientUuidConflictError()

    types = FakeIncidentTypeRepository(IncidentType(name="Late arrival", id=2))
    use_case = RecordIncidentUseCase(employees, types, RacingIncidents(), FakeClock())
    result = use_case.execute(command(client_uuid=key))
    assert result.duplicate is True and result.incident.id == 77


@pytest.mark.parametrize(
    "role", [RoleName.EMPLOYEE, RoleName.MANAGER, RoleName.DIRECTOR]
)
def test_roles_without_write_incident_are_denied(usecase, incidents, role):
    with pytest.raises(AccessDeniedError):
        usecase.execute(command(principal=make_principal(role)))
    assert incidents.saved == []


def test_unknown_incident_type_is_rejected(usecase, incidents):
    with pytest.raises(IncidentTypeNotFoundError):
        usecase.execute(command(incident_type_id=99))
    assert incidents.saved == []


def test_unknown_employee_is_rejected(usecase, incidents):
    with pytest.raises(EmployeeNotFoundError, match="99"):
        usecase.execute(command(employee_ids=(11, 99)))
    assert incidents.saved == []


def test_employee_from_another_site_is_denied(usecase, incidents):
    with pytest.raises(AccessDeniedError):
        usecase.execute(command(employee_ids=(11, 13)))
    assert incidents.saved == []


@pytest.mark.parametrize("delta", [timedelta(days=-8), timedelta(minutes=10)])
def test_occurred_at_outside_window_is_rejected(usecase, incidents, delta):
    with pytest.raises(InvalidCommandError, match="occurred_at"):
        usecase.execute(command(occurred_at=NOW + delta))
    assert incidents.saved == []
