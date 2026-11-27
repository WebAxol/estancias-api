import pytest

from src.application.employee.register.register_command import RegisterEmployeeCommand
from src.application.employee.register.register_usecase import RegisterEmployeeUseCase
from src.application.errors import (
    EmailAlreadyRegisteredError,
    InvalidCommandError,
    RoomNotFoundError,
    SubsidiaryNotFoundError,
)
from src.domain.errors import AccessDeniedError
from src.domain.models.role_name import RoleName
from tests.fakes import (
    FakeEmployeeRepository,
    FakePasswordHasher,
    FakeRoleRepository,
    FakeSubsidiaryRepository,
    ROLE_IDS,
    make_employee,
    make_principal,
)

# Sites 1 and 2 exist. Room 1 is in site 1 and room 2 in site 2.


@pytest.fixture
def employees():
    return FakeEmployeeRepository(make_employee(id=10, subsidiary_id=1))


@pytest.fixture
def usecase(employees):
    return RegisterEmployeeUseCase(
        employees, FakeRoleRepository(), FakeSubsidiaryRepository(), FakePasswordHasher()
    )


def command(role=RoleName.MANAGER, caller_site=1, **overrides):
    data = dict(
        principal=make_principal(role, subsidiary_id=caller_site, employee_id=10),
        name="Luis",
        email="luis@example.com",
        password="pw",
        role_id=ROLE_IDS[RoleName.EMPLOYEE],
        personnel_type_id=1,
    )
    data.update(overrides)
    return RegisterEmployeeCommand(**data)


def test_manager_registers_in_own_site_and_records_actor(usecase, employees):
    view = usecase.execute(command(room_id=1))
    assert view.employee.subsidiary_id == 1
    assert view.employee.room_id == 1
    assert view.employee.personnel_type_id == 1
    assert view.employee.password_hash == "hashed:pw"
    assert view.role_name is RoleName.EMPLOYEE
    assert employees.actors == [10]


def test_manager_can_register_a_coordinator(usecase):
    view = usecase.execute(command(role_id=ROLE_IDS[RoleName.COORDINATOR]))
    assert view.role_name is RoleName.COORDINATOR


def test_director_registers_in_any_site_with_any_role(usecase):
    view = usecase.execute(
        command(
            RoleName.DIRECTOR,
            caller_site=None,
            role_id=ROLE_IDS[RoleName.MANAGER],
            subsidiary_id=2,
            room_id=2,
        )
    )
    assert view.employee.subsidiary_id == 2
    assert view.role_name is RoleName.MANAGER


@pytest.mark.parametrize("role", [RoleName.EMPLOYEE, RoleName.COORDINATOR])
def test_roles_without_write_permission_are_denied(usecase, employees, role):
    with pytest.raises(AccessDeniedError):
        usecase.execute(command(role))
    assert employees.saved == []


@pytest.mark.parametrize("role", [RoleName.MANAGER, RoleName.DIRECTOR])
def test_manager_cannot_assign_manager_or_director(usecase, employees, role):
    with pytest.raises(AccessDeniedError):
        usecase.execute(command(role_id=ROLE_IDS[role]))
    assert employees.saved == []


def test_manager_cannot_register_in_another_site(usecase, employees):
    with pytest.raises(AccessDeniedError):
        usecase.execute(command(subsidiary_id=2))
    assert employees.saved == []


def test_director_must_name_a_site(usecase):
    with pytest.raises(InvalidCommandError, match="subsidiary_id"):
        usecase.execute(command(RoleName.DIRECTOR, caller_site=None))


def test_unknown_role_is_rejected(usecase):
    with pytest.raises(InvalidCommandError, match="role_id"):
        usecase.execute(command(role_id=99))


def test_unknown_site_is_not_found(usecase):
    with pytest.raises(SubsidiaryNotFoundError):
        usecase.execute(command(RoleName.DIRECTOR, caller_site=None, subsidiary_id=9))


def test_room_of_another_site_is_rejected(usecase, employees):
    with pytest.raises(InvalidCommandError, match="room"):
        usecase.execute(command(room_id=2))
    assert employees.saved == []


def test_unknown_room_is_not_found(usecase):
    with pytest.raises(RoomNotFoundError):
        usecase.execute(command(room_id=9))


@pytest.mark.parametrize("email", ["ana@example.com", "ANA@Example.com"])
def test_duplicate_email_is_rejected_ignoring_case(usecase, employees, email):
    with pytest.raises(EmailAlreadyRegisteredError):
        usecase.execute(command(email=email))
    assert employees.saved == []
