import pytest

from src.application.errors import AuthenticationError, InvalidCommandError
from src.application.session.profile.profile_command import ProfileCommand
from src.application.session.profile.profile_usecase import ProfileUseCase
from src.domain.models.role_name import RoleName
from src.domain.models.subsidiary import Subsidiary
from tests.fakes import (
    FakeEmployeeRepository,
    FakeSubsidiaryRepository,
    make_employee,
    make_principal,
)


def test_returns_profile_of_caller():
    employees = FakeEmployeeRepository(make_employee(id=10, name="Ana", room_id=5))
    principal = make_principal(RoleName.COORDINATOR, room_id=5, employee_id=10)
    profile = ProfileUseCase(employees, FakeSubsidiaryRepository()).execute(ProfileCommand(principal))
    assert profile.employee_id == 10 and profile.name == "Ana"
    assert profile.email == "ana@example.com"
    assert profile.role_name is RoleName.COORDINATOR
    assert profile.subsidiary_id == 1 and profile.room_id == 5
    assert profile.permissions == principal.permissions
    assert profile.privacy_notice_accepted is False
    assert profile.subsidiary == Subsidiary(1, "S1", "America/Mexico_City")


def test_director_has_no_subsidiary():
    employees = FakeEmployeeRepository(make_employee(id=10, role_id=4))
    principal = make_principal(RoleName.DIRECTOR, employee_id=10)
    profile = ProfileUseCase(employees, FakeSubsidiaryRepository()).execute(ProfileCommand(principal))
    assert profile.subsidiary_id is None
    assert profile.subsidiary is None


def test_deleted_employee_is_rejected():
    principal = make_principal(employee_id=99)
    with pytest.raises(AuthenticationError):
        ProfileUseCase(FakeEmployeeRepository(), FakeSubsidiaryRepository()).execute(ProfileCommand(principal))


def test_command_requires_principal():
    with pytest.raises(InvalidCommandError):
        ProfileCommand(None)
