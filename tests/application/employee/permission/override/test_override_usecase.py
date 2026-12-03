"""Fixed-scenario unit tests for `OverrideDeniedPermissionsUseCase`.

Property-based tests for this use case live in the sibling
`test_override_properties.py`; this file only covers the fixed scenarios of
task 9.10 (requirements 6.7, 6.8, 7.1).
"""

from datetime import date

import pytest

from src.application.employee.permission.override.override_command import (
    OverrideDeniedPermissionsCommand,
)
from src.application.employee.permission.override.override_usecase import (
    OverrideDeniedPermissionsUseCase,
)
from src.application.errors import EmployeeNotFoundError, TargetRoleNotSupportedError
from src.domain.models.role_name import RoleName
from tests.fakes import (
    ROLE_IDS,
    FakeDeniedPermissionRepository,
    FakeEmployeeRepository,
    FakeRoleRepository,
    make_employee,
    make_principal,
)

CALLER_ID = 99


def make_caller(subsidiary_id: int = 1):
    """A Manager with the additional write gate and global write scope, so
    authorization and site checks always pass."""
    return make_principal(
        RoleName.MANAGER,
        {"write.employee_permission", "write.employee.global"},
        subsidiary_id=subsidiary_id,
        employee_id=CALLER_ID,
    )


def build_usecase(*employees):
    employee_repo = FakeEmployeeRepository(*employees)
    denied_repo = FakeDeniedPermissionRepository()
    usecase = OverrideDeniedPermissionsUseCase(
        employee_repo, FakeRoleRepository(), denied_repo
    )
    return usecase, denied_repo, employee_repo


# --- Nonexistent or terminated target (6.7, 6.8) ----------------------------


def test_nonexistent_target_raises_employee_not_found_and_does_not_write():
    usecase, denied_repo, _ = build_usecase()
    caller = make_caller()
    command = OverrideDeniedPermissionsCommand(caller, 404, ["read.incident.local"])

    with pytest.raises(EmployeeNotFoundError):
        usecase.execute(command)

    assert denied_repo.replace_calls == []


def test_terminated_target_raises_employee_not_found_and_does_not_write():
    target = make_employee(
        id=10,
        email="target@example.com",
        role_id=ROLE_IDS[RoleName.COORDINATOR],
        subsidiary_id=1,
        terminated_at=date(2024, 1, 1),
        termination_reason="resigned",
    )
    usecase, denied_repo, _ = build_usecase(target)
    caller = make_caller()
    command = OverrideDeniedPermissionsCommand(caller, target.id, ["read.incident.local"])

    with pytest.raises(EmployeeNotFoundError):
        usecase.execute(command)

    assert denied_repo.replace_calls == []


# --- Target role must be Coordinator (7.1) ----------------------------------


@pytest.mark.parametrize(
    "role", [RoleName.EMPLOYEE, RoleName.MANAGER, RoleName.DIRECTOR]
)
def test_non_coordinator_target_raises_target_role_not_supported(role):
    target = make_employee(
        id=10,
        email="target@example.com",
        role_id=ROLE_IDS[role],
        subsidiary_id=1,
    )
    usecase, denied_repo, _ = build_usecase(target)
    caller = make_caller()
    command = OverrideDeniedPermissionsCommand(caller, target.id, [])

    with pytest.raises(TargetRoleNotSupportedError):
        usecase.execute(command)

    assert denied_repo.replace_calls == []
