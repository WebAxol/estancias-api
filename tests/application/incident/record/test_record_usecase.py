from datetime import timedelta

import pytest

from src.application.errors import (
    AuthenticationError,
    EmployeeNotFoundError,
    ForbiddenError,
    IncidentTypeNotFoundError,
)
from src.application.incident.record.record_command import RecordIncidentCommand
from src.application.incident.record.record_usecase import RecordIncidentUseCase
from src.domain.models.incident_type import IncidentType
from tests.fakes import (
    NOW,
    FakeClock,
    FakeEmployeeRepository,
    FakeIncidentRepository,
    FakeIncidentTypeRepository,
    FakeRevokedTokenCache,
    make_employee,
    make_session,
)


@pytest.fixture
def revoked():
    return FakeRevokedTokenCache()


@pytest.fixture
def incidents():
    return FakeIncidentRepository()


@pytest.fixture
def usecase(revoked, incidents):
    employees = FakeEmployeeRepository(
        make_employee(id=10),
        make_employee(id=11, email="bob@example.com"),
        make_employee(id=12, email="cy@example.com"),
        make_employee(id=13, email="eve@example.com", subsidiary_id=2),
    )
    types = FakeIncidentTypeRepository(IncidentType(name="Late arrival", id=2))
    return RecordIncidentUseCase(employees, types, incidents, revoked, FakeClock())


def command(session=None, incident_type_id=2, employee_ids=(11, 12)):
    return RecordIncidentCommand(
        session=session or make_session(),
        incident_type_id=incident_type_id,
        employee_ids=list(employee_ids),
    )


def test_records_incident_with_employees_type_and_audit_trail(usecase, incidents):
    result = usecase.execute(command())

    assert result.id == 900
    assert result.incident_type_id == 2
    assert result.employee_ids == (11, 12)
    assert result.metadata.created_by == 10
    assert result.metadata.created_at == NOW
    assert incidents.saved == [result]


def test_caller_can_be_implicated(usecase):
    assert usecase.execute(command(employee_ids=(10,))).employee_ids == (10,)


def test_expired_session_is_rejected(usecase, incidents):
    session = make_session(
        issued_at=NOW - timedelta(hours=2), expires_at=NOW - timedelta(hours=1)
    )
    with pytest.raises(AuthenticationError):
        usecase.execute(command(session=session))
    assert incidents.saved == []


def test_revoked_session_is_rejected(usecase, revoked, incidents):
    revoked.revoke("token-1", 1, NOW + timedelta(hours=1))
    with pytest.raises(AuthenticationError):
        usecase.execute(command())
    assert incidents.saved == []


def test_unknown_caller_is_rejected(usecase, incidents):
    with pytest.raises(EmployeeNotFoundError, match="caller"):
        usecase.execute(command(session=make_session(employee_id=99)))
    assert incidents.saved == []


def test_unknown_incident_type_is_rejected(usecase, incidents):
    with pytest.raises(IncidentTypeNotFoundError):
        usecase.execute(command(incident_type_id=99))
    assert incidents.saved == []


def test_unknown_employee_is_rejected(usecase, incidents):
    with pytest.raises(EmployeeNotFoundError, match="99"):
        usecase.execute(command(employee_ids=(11, 99)))
    assert incidents.saved == []


def test_employee_from_another_subsidiary_is_rejected(usecase, incidents):
    with pytest.raises(ForbiddenError, match="13"):
        usecase.execute(command(employee_ids=(11, 13)))
    assert incidents.saved == []
