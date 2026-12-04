"""Properties 5 to 9 and 11 of the coordinator-permission-overrides design, as
exercised through `OverrideDeniedPermissionsUseCase`.

This file is extended by later tasks (9.5-9.9); shared fixtures and helpers
live at the top so each property test below only needs to draw inputs and
assert.
"""

import pytest
from hypothesis import given, strategies as st

from src.application.employee.permission.override.override_command import (
    OverrideDeniedPermissionsCommand,
)
from src.application.employee.permission.override.override_usecase import (
    OverrideDeniedPermissionsUseCase,
)
from src.application.errors import (
    PermissionNotDeniableError,
    SelfPermissionChangeError,
    TargetRoleNotSupportedError,
    UnknownPermissionError,
)
from src.domain.errors import AccessDeniedError
from src.domain.models.access import ALL_PERMISSIONS
from src.domain.models.principal import Principal
from src.domain.models.role_name import RoleName
from tests.fakes import (
    DEFAULT_OVERRIDABLE_PERMISSIONS,
    DEFAULT_PERMISSIONS,
    ROLE_IDS,
    FakeDeniedPermissionRepository,
    FakeEmployeeRepository,
    FakeRoleRepository,
    make_employee,
    make_principal,
)

# --- Shared fixtures and helpers -------------------------------------------
#
# A single Coordinator ("the target") and a single Manager ("the caller")
# with global write scope, so the site check never interferes with the
# properties below. `DENIABLE_PERMISSIONS` is the Coordinator role's
# Overridable permissions (requirement 12), and `NON_OVERRIDABLE_PERMISSIONS`
# is the rest of the Coordinator's Role_Permissions.

TARGET_ID = 10
CALLER_ID = 99

DENIABLE_PERMISSIONS: list[str] = sorted(
    DEFAULT_OVERRIDABLE_PERMISSIONS[RoleName.COORDINATOR]
)

NON_OVERRIDABLE_PERMISSIONS: list[str] = sorted(
    DEFAULT_PERMISSIONS[RoleName.COORDINATOR]
    - DEFAULT_OVERRIDABLE_PERMISSIONS[RoleName.COORDINATOR]
)


def make_target(employee_id: int = TARGET_ID, subsidiary_id: int = 1):
    """A Coordinator employee, usable as the Target of an override."""
    return make_employee(
        id=employee_id,
        email=f"target{employee_id}@example.com",
        role_id=ROLE_IDS[RoleName.COORDINATOR],
        subsidiary_id=subsidiary_id,
    )


def make_caller(
    employee_id: int = CALLER_ID, subsidiary_id: int = 1, role: RoleName = RoleName.MANAGER
) -> Principal:
    """A Manager holding both the additional write gate and global write
    scope, so authorization and site checks always pass and only the
    override logic under test can fail."""
    return make_principal(
        role,
        {"write.employee_permission", "write.employee.global"},
        subsidiary_id=subsidiary_id,
        employee_id=employee_id,
    )


def build_usecase(
    target, denied: dict[int, frozenset[str]] | None = None
) -> tuple[OverrideDeniedPermissionsUseCase, FakeDeniedPermissionRepository, FakeEmployeeRepository]:
    employees = FakeEmployeeRepository(target)
    denied_repo = FakeDeniedPermissionRepository(denied)
    usecase = OverrideDeniedPermissionsUseCase(employees, FakeRoleRepository(), denied_repo)
    return usecase, denied_repo, employees


deniable_permissions = st.sampled_from(DENIABLE_PERMISSIONS)


# --- Property 5: Override replacement is a round trip ----------------------
#
# **Validates: Requirements 5.2, 5.3, 5.9**


@given(st.lists(deniable_permissions))
def test_replace_round_trip(submitted):
    """For all submissions drawn from the Coordinator's Deniable_Permissions
    and possibly repeating entries, replacing the Denied_Set with the
    submission and immediately reading it back yields exactly the
    deduplicated submitted set, including the empty set."""
    target = make_target()
    usecase, denied_repo, _ = build_usecase(target)
    caller = make_caller()

    command = OverrideDeniedPermissionsCommand(caller, target.id, submitted)
    usecase.execute(command)

    assert denied_repo.denied_for(target.id) == frozenset(submitted)


# --- Property 6: Replacing with the current set is a no-op ----------------
#
# **Validates: Requirements 5.4, 8.3**
#
# `PostgresDeniedPermissionRepository.replace` reads the current Denied_Set
# and returns immediately, without writing any RecordMetadata or
# EmployeeChange row, whenever the submitted set already equals the stored
# one (see the `if current_names == permission_names: return` guard in
# src/infrastructure/repository/postgres_denied_permission_repository.py).
# `FakeDeniedPermissionRepository.replace` does not model RecordMetadata or
# EmployeeChange rows at all: it unconditionally overwrites its in-memory
# dict and appends to `replace_calls` every time it is invoked, whether or
# not the submission changes anything. So at this level the repository's
# no-op is observed as: the stored Denied_Set, the returned Permission_Map,
# and the exact arguments passed to `replace` stay identical across the
# repeated call, i.e. the second call carries no new information for the
# repository to act on.


@given(st.lists(deniable_permissions))
def test_replace_with_current_set_is_noop(submitted):
    """Calling execute() a second time with the same denied_permissions that
    are already in effect leaves the Denied_Set and the resulting
    Permission_Map unchanged, and submits the exact same (employee_id,
    permission_names, actor_id) to replace() as the first call."""
    target = make_target()
    usecase, denied_repo, _ = build_usecase(target)
    caller = make_caller()
    command = OverrideDeniedPermissionsCommand(caller, target.id, submitted)

    first_map = usecase.execute(command)
    state_after_first = denied_repo.denied_for(target.id)

    second_map = usecase.execute(command)
    state_after_second = denied_repo.denied_for(target.id)

    assert state_after_second == state_after_first == frozenset(submitted)
    assert second_map == first_map
    assert len(denied_repo.replace_calls) == 2
    assert denied_repo.replace_calls[0] == denied_repo.replace_calls[1]


# --- Property 7: Newly created denies are audited to the caller -----------
#
# **Validates: Requirement 5.6**
#
# Whenever execute() stores a new Denied_Set, the audit trail (the actor_id
# argument passed to DeniedPermissionRepository.replace) must identify the
# calling Principal, never the Target being modified, even though the two
# have different employee ids in every scenario below.


@given(st.lists(deniable_permissions, min_size=1))
def test_new_denies_are_audited_to_caller(submitted):
    """When execute() creates a new, non-empty Denied_Set for the target,
    the actor_id recorded by the single replace() call is the caller's
    employee id, not the target's."""
    target = make_target()
    usecase, denied_repo, _ = build_usecase(target)
    caller = make_caller()
    assert caller.employee_id != target.id

    command = OverrideDeniedPermissionsCommand(caller, target.id, submitted)
    usecase.execute(command)

    assert len(denied_repo.replace_calls) == 1
    employee_id, _permission_names, actor_id = denied_repo.replace_calls[0]
    assert employee_id == target.id
    assert actor_id == caller.employee_id
    assert actor_id != target.id


# --- Property 8: Invalid submissions are rejected and change nothing -----
#
# **Validates: Requirements 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 9.3**
#
# For each category of invalid submission below, execute() must raise the
# corresponding error and the Denied_Set already stored for the target must
# stay exactly as it was before the call: `replace()` must never be invoked
# (requirement 9.3's "no side effect on failure"), so `replace_calls` stays
# empty and `denied_for(target.id)` is unchanged.

OUTSIDE_BASELINE_PERMISSIONS: list[str] = sorted(
    ALL_PERMISSIONS - DEFAULT_PERMISSIONS[RoleName.COORDINATOR]
)

INITIAL_DENIED = frozenset({"write.incident.local"})


def assert_rejected_and_unchanged(error_type, target, submitted, caller=None):
    """Shared assertion: execute() raises `error_type` and leaves the
    target's Denied_Set and the repository's call log untouched."""
    usecase, denied_repo, _ = build_usecase(
        target, denied={target.id: INITIAL_DENIED}
    )
    caller = caller or make_caller()
    command = OverrideDeniedPermissionsCommand(caller, target.id, submitted)

    with pytest.raises(error_type):
        usecase.execute(command)

    assert denied_repo.replace_calls == []
    assert denied_repo.denied_for(target.id) == INITIAL_DENIED


@given(
    unknown_name=st.text(min_size=1).filter(lambda s: s not in ALL_PERMISSIONS),
    rest=st.lists(deniable_permissions),
)
def test_unknown_permission_name_is_rejected_and_changes_nothing(unknown_name, rest):
    """An unknown permission name raises UnknownPermissionError and does not
    touch the stored Denied_Set, regardless of what else is submitted
    alongside it."""
    target = make_target()
    assert_rejected_and_unchanged(
        UnknownPermissionError, target, [*rest, unknown_name]
    )


@given(
    outside_name=st.sampled_from(OUTSIDE_BASELINE_PERMISSIONS),
    rest=st.lists(deniable_permissions),
)
def test_permission_outside_coordinator_baseline_is_rejected_and_changes_nothing(
    outside_name, rest
):
    """A known permission that is not part of the Coordinator's
    Role_Permissions raises PermissionNotDeniableError and does not touch
    the stored Denied_Set."""
    target = make_target()
    assert_rejected_and_unchanged(
        PermissionNotDeniableError, target, [*rest, outside_name]
    )


@given(
    non_overridable=st.sampled_from(NON_OVERRIDABLE_PERMISSIONS),
    rest=st.lists(deniable_permissions),
)
def test_non_deniable_permission_is_rejected_and_changes_nothing(non_overridable, rest):
    """Submitting a Coordinator permission that is not Overridable raises
    PermissionNotDeniableError and does not touch the stored Denied_Set,
    regardless of what else is submitted alongside it."""
    target = make_target()
    assert_rejected_and_unchanged(
        PermissionNotDeniableError, target, [*rest, non_overridable]
    )


@given(
    role=st.sampled_from([RoleName.EMPLOYEE, RoleName.MANAGER, RoleName.DIRECTOR]),
    submitted=st.lists(deniable_permissions),
)
def test_non_coordinator_target_is_rejected_and_changes_nothing(role, submitted):
    """A target that does not hold the Coordinator role raises
    TargetRoleNotSupportedError and does not touch the stored Denied_Set,
    regardless of the submitted permissions."""
    target = make_employee(
        id=TARGET_ID,
        email="target@example.com",
        role_id=ROLE_IDS[role],
        subsidiary_id=1,
    )
    assert_rejected_and_unchanged(TargetRoleNotSupportedError, target, submitted)


@given(submitted=st.lists(deniable_permissions))
def test_self_target_is_rejected_and_changes_nothing(submitted):
    """A caller attempting to change their own permissions raises
    SelfPermissionChangeError and does not touch the stored Denied_Set,
    regardless of the submitted permissions. The target is made a Manager
    acting on themself, holding every gate so only the self-check can fail."""
    self_caller_id = TARGET_ID
    target = make_target(employee_id=self_caller_id)
    caller = make_principal(
        RoleName.MANAGER,
        {"write.employee_permission", "write.employee.global"},
        subsidiary_id=1,
        employee_id=self_caller_id,
    )
    assert_rejected_and_unchanged(
        SelfPermissionChangeError, target, submitted, caller=caller
    )


# --- Property 9: Only the earliest failing check is ever reported ---------
#
# **Validates: Requirement 7.7**
#
# `OverrideDeniedPermissionsUseCase.execute` validates in four ordered
# stages: (A) caller authorization (write.employee_permission plus a
# matching write.employee.local/.global scope permission), (B) target
# existence/active status and, once the target is known, site match, (C)
# target role is Coordinator and the caller is not the target, (D) the
# submitted permission names are known, in the Coordinator baseline, and
# exclude the Non_Deniable_Permission. Each helper below builds a command
# that violates exactly one stage in isolation; the tests then layer a
# later-stage violation on top of an earlier-stage one and assert only the
# earlier stage's error is raised.

UNKNOWN_PERMISSION_NAME = "write.does_not_exist"
assert UNKNOWN_PERMISSION_NAME not in ALL_PERMISSIONS

NONEXISTENT_TARGET_ID = 404_404
OTHER_SUBSIDIARY_ID = 77


def make_unauthorized_caller(employee_id: int = CALLER_ID) -> Principal:
    """Violates stage A: no write.employee_permission at all."""
    return make_principal(
        RoleName.MANAGER,
        {"write.employee.global"},
        subsidiary_id=1,
        employee_id=employee_id,
    )


def make_wrong_site_caller(employee_id: int = CALLER_ID) -> Principal:
    """Violates stage B's site-match half: local scope only, anchored at a
    different subsidiary than the target."""
    return make_principal(
        RoleName.MANAGER,
        {"write.employee_permission", "write.employee.local"},
        subsidiary_id=OTHER_SUBSIDIARY_ID,
        employee_id=employee_id,
    )


def make_non_coordinator_target(role: RoleName, subsidiary_id: int = 1):
    return make_employee(
        id=TARGET_ID,
        email="non-coordinator-target@example.com",
        role_id=ROLE_IDS[role],
        subsidiary_id=subsidiary_id,
    )


@given(submitted=st.lists(deniable_permissions))
def test_unauthorized_caller_beats_nonexistent_target(submitted):
    """Stage A (no write.employee_permission) wins over stage B (target does
    not exist): AccessDeniedError is raised, never EmployeeNotFoundError."""
    employees = FakeEmployeeRepository()
    denied_repo = FakeDeniedPermissionRepository()
    usecase = OverrideDeniedPermissionsUseCase(
        employees, FakeRoleRepository(), denied_repo
    )
    caller = make_unauthorized_caller()
    command = OverrideDeniedPermissionsCommand(
        caller, NONEXISTENT_TARGET_ID, submitted
    )

    with pytest.raises(AccessDeniedError):
        usecase.execute(command)
    assert denied_repo.replace_calls == []


@given(
    role=st.sampled_from([RoleName.EMPLOYEE, RoleName.MANAGER, RoleName.DIRECTOR]),
    submitted=st.lists(deniable_permissions),
)
def test_unauthorized_caller_beats_non_coordinator_target(role, submitted):
    """Stage A wins over stage C (target is not a Coordinator):
    AccessDeniedError is raised, never TargetRoleNotSupportedError."""
    target = make_non_coordinator_target(role)
    usecase, denied_repo, _ = build_usecase(target)
    caller = make_unauthorized_caller()
    command = OverrideDeniedPermissionsCommand(caller, target.id, submitted)

    with pytest.raises(AccessDeniedError):
        usecase.execute(command)
    assert denied_repo.replace_calls == []


@given(rest=st.lists(deniable_permissions))
def test_unauthorized_caller_beats_invalid_permission(rest):
    """Stage A wins over stage D (invalid submitted permission):
    AccessDeniedError is raised, never UnknownPermissionError."""
    target = make_target()
    usecase, denied_repo, _ = build_usecase(target)
    caller = make_unauthorized_caller()
    command = OverrideDeniedPermissionsCommand(
        caller, target.id, [*rest, UNKNOWN_PERMISSION_NAME]
    )

    with pytest.raises(AccessDeniedError):
        usecase.execute(command)
    assert denied_repo.replace_calls == []


@given(
    role=st.sampled_from([RoleName.EMPLOYEE, RoleName.MANAGER, RoleName.DIRECTOR]),
    submitted=st.lists(deniable_permissions),
)
def test_wrong_site_beats_non_coordinator_target(role, submitted):
    """Stage B's site-match check wins over stage C (target is not a
    Coordinator): AccessDeniedError is raised, never
    TargetRoleNotSupportedError. The target sits at the caller's own
    subsidiary so only the site mismatch introduced by the caller's anchor
    is in play for stage B, together with the stage C violation."""
    target = make_non_coordinator_target(role, subsidiary_id=1)
    usecase, denied_repo, _ = build_usecase(target)
    caller = make_wrong_site_caller()
    command = OverrideDeniedPermissionsCommand(caller, target.id, submitted)

    with pytest.raises(AccessDeniedError):
        usecase.execute(command)
    assert denied_repo.replace_calls == []


@given(rest=st.lists(deniable_permissions))
def test_wrong_site_beats_invalid_permission(rest):
    """Stage B's site-match check wins over stage D (invalid submitted
    permission): AccessDeniedError is raised, never
    UnknownPermissionError."""
    target = make_target(subsidiary_id=1)
    usecase, denied_repo, _ = build_usecase(target)
    caller = make_wrong_site_caller()
    command = OverrideDeniedPermissionsCommand(
        caller, target.id, [*rest, UNKNOWN_PERMISSION_NAME]
    )

    with pytest.raises(AccessDeniedError):
        usecase.execute(command)
    assert denied_repo.replace_calls == []


@given(
    role=st.sampled_from([RoleName.EMPLOYEE, RoleName.MANAGER, RoleName.DIRECTOR]),
    rest=st.lists(deniable_permissions),
)
def test_non_coordinator_target_beats_invalid_permission(role, rest):
    """Stage C (target is not a Coordinator) wins over stage D (invalid
    submitted permission): TargetRoleNotSupportedError is raised, never
    UnknownPermissionError."""
    target = make_non_coordinator_target(role)
    usecase, denied_repo, _ = build_usecase(target)
    caller = make_caller()
    command = OverrideDeniedPermissionsCommand(
        caller, target.id, [*rest, UNKNOWN_PERMISSION_NAME]
    )

    with pytest.raises(TargetRoleNotSupportedError):
        usecase.execute(command)
    assert denied_repo.replace_calls == []


@given(rest=st.lists(deniable_permissions))
def test_self_target_beats_invalid_permission(rest):
    """Stage C's self-change check wins over stage D (invalid submitted
    permission): SelfPermissionChangeError is raised, never
    UnknownPermissionError."""
    self_caller_id = TARGET_ID
    target = make_target(employee_id=self_caller_id)
    usecase, denied_repo, _ = build_usecase(target)
    caller = make_principal(
        RoleName.MANAGER,
        {"write.employee_permission", "write.employee.global"},
        subsidiary_id=1,
        employee_id=self_caller_id,
    )
    command = OverrideDeniedPermissionsCommand(
        caller, target.id, [*rest, UNKNOWN_PERMISSION_NAME]
    )

    with pytest.raises(SelfPermissionChangeError):
        usecase.execute(command)
    assert denied_repo.replace_calls == []


# --- Property 11: An override touches only its target ---------------------
#
# **Validates: Requirements 8.6, 8.8**
#
# For any override on the target, no call recorded on the fake repository's
# full call log (`denied_for_calls`, `denied_for_many_calls`,
# `replace_calls`) may reference any employee id other than the target's,
# and the Denied_Set of every other employee already present in the fake's
# backing store must be byte-for-byte identical before and after the call.

OTHER_EMPLOYEE_IDS: list[int] = [1, 2, 3, 4, 5]


@given(
    submitted=st.lists(deniable_permissions),
    other_denied=st.dictionaries(
        keys=st.sampled_from(OTHER_EMPLOYEE_IDS),
        values=st.lists(deniable_permissions),
    ),
)
def test_override_touches_only_its_target(submitted, other_denied):
    """Overriding the target's Denied_Set never reads or writes the Denied_Set
    of any other employee, and leaves every other employee's stored denied
    permissions exactly as they were."""
    target = make_target()
    assert target.id not in OTHER_EMPLOYEE_IDS

    initial_state = {
        employee_id: frozenset(names) for employee_id, names in other_denied.items()
    }
    usecase, denied_repo, _ = build_usecase(target, denied=dict(initial_state))
    caller = make_caller()
    command = OverrideDeniedPermissionsCommand(caller, target.id, submitted)

    usecase.execute(command)

    for employee_id in denied_repo.denied_for_calls:
        assert employee_id == target.id
    for employee_ids in denied_repo.denied_for_many_calls:
        assert all(employee_id == target.id for employee_id in employee_ids)
    for employee_id, _permission_names, _actor_id in denied_repo.replace_calls:
        assert employee_id == target.id

    for employee_id, names in initial_state.items():
        assert denied_repo.denied_for(employee_id) == names

