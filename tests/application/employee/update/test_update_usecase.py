import pytest
from src.application.employee.update.update_command import UpdateEmployeeCommand
from src.application.employee.update.update_usecase import UpdateEmployeeUseCase
from src.application.errors import (
    EmployeeNotFoundError,
    RoomNotFoundError,
    SubsidiaryNotFoundError,
)
from src.domain.errors import AccessDeniedError
from src.domain.models.role_name import RoleName
from tests.fakes import (
    FakeEmployeeRepository,
    FakeRoleRepository,
    FakeSubsidiaryRepository,
    make_employee,
    make_principal,
)


@pytest.fixture
def usecase():
    employees = FakeEmployeeRepository(
        make_employee(
            id=10,
            email="a@x.com",
            subsidiary_id=1,
            room_id=1,
            role_id=1,
            name="Original Name",
        ),
        make_employee(id=11, email="b@x.com", subsidiary_id=2, role_id=2),
    )
    subsidiaries = FakeSubsidiaryRepository(
        subsidiaries=(1, 2),
        rooms=((1, 1), (2, 1), (5, 2)),  # (room_id, subsidiary_id) pairs
    )
    return UpdateEmployeeUseCase(employees, FakeRoleRepository(), subsidiaries)


def update(usecase, role, employee_id, **kwargs):
    return usecase.execute(
        UpdateEmployeeCommand(
            principal=make_principal(role),
            employee_id=employee_id,
            **kwargs,
        )
    )


def test_manager_updates_name_in_own_site(usecase):
    view = update(usecase, RoleName.MANAGER, 10, name="New Name")
    assert view.employee.name == "New Name"
    assert view.employee.id == 10


def test_manager_updates_room_in_own_site(usecase):
    view = update(usecase, RoleName.MANAGER, 10, room_id=2)
    assert view.employee.room_id == 2


def test_manager_updates_personnel_type_and_schedule(usecase):
    view = update(usecase, RoleName.MANAGER, 10, personnel_type_id=2, schedule_id=3)
    assert view.employee.personnel_type_id == 2
    assert view.employee.schedule_id == 3


def test_manager_updates_role_to_coordinator(usecase):
    view = update(usecase, RoleName.MANAGER, 10, role_id=2)
    assert view.employee.role_id == 2


def test_director_updates_role_to_manager(usecase):
    view = update(usecase, RoleName.DIRECTOR, 10, role_id=3)
    assert view.employee.role_id == 3


def test_director_updates_subsidiary(usecase):
    view = update(usecase, RoleName.DIRECTOR, 10, subsidiary_id=2)
    assert view.employee.subsidiary_id == 2


def test_director_updates_role_and_site_together(usecase):
    view = update(usecase, RoleName.DIRECTOR, 10, role_id=2, subsidiary_id=2)
    assert view.employee.role_id == 2
    assert view.employee.subsidiary_id == 2


def test_manager_cannot_update_manager_or_director_role(usecase):
    with pytest.raises(AccessDeniedError):
        update(usecase, RoleName.MANAGER, 10, role_id=3)
    with pytest.raises(AccessDeniedError):
        update(usecase, RoleName.MANAGER, 10, role_id=4)


def test_manager_cannot_update_another_site(usecase):
    with pytest.raises(AccessDeniedError):
        update(usecase, RoleName.MANAGER, 11, name="New Name")


def test_manager_cannot_change_site(usecase):
    with pytest.raises(AccessDeniedError):
        update(usecase, RoleName.MANAGER, 10, subsidiary_id=2)


def test_coordinator_and_employee_denied(usecase):
    with pytest.raises(AccessDeniedError):
        update(usecase, RoleName.COORDINATOR, 10, name="New Name")
    with pytest.raises(AccessDeniedError):
        update(usecase, RoleName.EMPLOYEE, 10, name="New Name")


def test_missing_employee_is_not_found(usecase):
    with pytest.raises(EmployeeNotFoundError):
        update(usecase, RoleName.MANAGER, 999, name="New Name")


def test_missing_site_is_not_found(usecase):
    with pytest.raises(SubsidiaryNotFoundError):
        update(usecase, RoleName.DIRECTOR, 10, subsidiary_id=99)


def test_missing_room_is_not_found(usecase):
    with pytest.raises(RoomNotFoundError):
        update(usecase, RoleName.MANAGER, 10, room_id=99)


def test_room_of_another_site_is_rejected(usecase):
    with pytest.raises(RoomNotFoundError, match="does not belong"):
        update(usecase, RoleName.MANAGER, 10, room_id=5)


def test_room_of_another_site_when_changing_site(usecase):
    # When changing site, the room must belong to the NEW site
    with pytest.raises(RoomNotFoundError, match="does not belong"):
        update(usecase, RoleName.DIRECTOR, 10, subsidiary_id=2, room_id=1)
