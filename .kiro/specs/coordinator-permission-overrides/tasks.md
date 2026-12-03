# Implementation Plan: Coordinator Permission Overrides

## Overview

Implement deny-only per-Coordinator permission overrides across the hexagonal API: a new migration (table, triggers, enum value, permission seed), a `DeniedPermissionRepository` domain port and Postgres adapter, `access_policy.py` gating helpers, extensions to `LoginUseCase` and `ListEmployeesUseCase`, a new `OverrideDeniedPermissionsUseCase`, the HTTP route/controller/DTOs, composition-root wiring, documentation updates, and the property-based and unit tests defined in design.md. Tasks are ordered so each step builds on code that already exists, with database and domain primitives first, then the use cases that consume them, then HTTP wiring, then documentation.

## Tasks

- [ ] 1. Write migration 018: table, triggers, enum value, new permissions
  - [ ] 1.1 Create `db/migrations/018-employee-permission-overrides.sql`
    - `CREATE TABLE EmployeeDeniedPermission` with `id`, `employee_id` (FK `Employee.id ON DELETE CASCADE`), `permission_id` (FK `Permission.uniqueId`), `record_meta_id` (FK `RecordMetadata.id`, UNIQUE), and `UNIQUE (employee_id, permission_id)`
    - Trigger function `check_employee_denied_permission()` (`BEFORE INSERT OR UPDATE OF employee_id, permission_id`) rejecting rows whose employee is not Coordinator, whose permission is outside the Coordinator role's `RolePermission` set, or whose permission is `write.attendance.local`
    - Trigger `trg_employee_denied_permission_role_change` (`AFTER UPDATE OF roleId ON Employee`) deleting `EmployeeDeniedPermission` rows when the role changes away from Coordinator
    - In a separate transaction block, `ALTER TYPE employee_change_type ADD VALUE 'PERMISSIONS_OVERRIDDEN'`
    - Insert the two new permissions (`read.employee_permission`, `write.employee_permission`) and their `RolePermission` rows for Manager and Director
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 2.1, 2.2, 2.3, 2.4, 2.5_

- [ ] 2. Add the `PermissionMap` domain model and `DeniedPermissionRepository` port
  - [ ] 2.1 Create `src/domain/models/permission_map.py` with the `PermissionMap = dict[str, bool]` type alias
    - _Requirements: 4.10, 4.11, 4.12, 5.5_

  - [ ] 2.2 Create `src/domain/ports/denied_permission_repository.py` with the abstract `DeniedPermissionRepository` (`denied_for`, `denied_for_many`, `replace`) as specified in design.md
    - _Requirements: 3.7, 4.14, 5.2, 5.3, 5.4, 5.6, 5.7, 5.9, 5.10, 8.1, 8.3, 9.4_

  - [ ]* 2.3 Add `FakeDeniedPermissionRepository` to `tests/fakes.py`
    - Backing store plus a recorded call log for `denied_for`, `denied_for_many`, and `replace`, following the existing fake conventions (e.g. `FakeManagerQuery`)
    - _Requirements: 3.7, 4.14, 5.6, 8.1_

- [ ] 3. Add the two new access-gating helpers to `access_policy.py`
  - [ ] 3.1 Add `require_permission_read(principal)` and `require_permission_write(principal, target_subsidiary_id)` to `src/domain/policies/access_policy.py`, composing the existing `require` and `require_site`
    - _Requirements: 2.6, 4.3, 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 6.9, 6.10_

  - [ ]* 3.2 Write property test for the two new gates
    - **Property 2: The two new permissions never substitute for the matching scope permission**
    - **Validates: Requirements 2.6, 4.3, 4.4, 4.5, 6.1, 6.2, 6.3, 6.4, 6.5, 6.6**
    - Extend `tests/domain/policies/test_access_policy_properties.py`
    - _Requirements: 2.6, 4.3, 4.4, 4.5, 6.1, 6.2, 6.3, 6.4, 6.5, 6.6_

- [ ] 4. Implement `PostgresDeniedPermissionRepository`
  - [ ] 4.1 Create `src/infrastructure/repository/postgres_denied_permission_repository.py` implementing `denied_for`, `denied_for_many` (single query, grouped into a dict), and `replace` (read-then-diff, insert/delete `EmployeeDeniedPermission` rows with `RecordMetadata`, write one `EmployeeChange` row of type `PERMISSIONS_OVERRIDDEN`, no-op when the set is unchanged) in one transaction, with `IntegrityError` translation for the new trigger
    - Follow the shape of `PostgresEmployeeCapacitationRepository`
    - _Requirements: 1.1, 3.7, 4.14, 5.2, 5.3, 5.4, 5.6, 5.7, 5.9, 5.10, 8.1, 8.2, 8.3_

  - [ ] 4.2 Add the `check_violation` message fragment for `check_employee_denied_permission()` to `pg_errors.py`'s `_TRIGGER_MESSAGES`
    - _Requirements: 1.3, 1.4, 1.6_

- [ ] 5. Checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 6. Extend `LoginUseCase` with effective permissions
  - [ ] 6.1 Add a `denied_permissions: DeniedPermissionRepository` constructor argument to `src/application/session/login/login_usecase.py`; compute `permissions = role_permissions - denied_permissions.denied_for(employee.id)` and use `permissions` for both `TokenClaims.permissions` and `Profile.permissions`; let any exception from `denied_for` propagate uncaught
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 9.1_

  - [ ]* 6.2 Write property test for effective permissions at login
    - **Property 1: Effective permissions and the Permission_Map agree with Role_Permissions minus Denied_Set**
    - **Validates: Requirements 3.1, 3.2, 3.3, 3.4, 4.10, 4.11, 4.12, 5.5, 9.1, 9.3**
    - Create `tests/application/session/login/test_effective_permissions_properties.py`
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 9.1_

  - [ ]* 6.3 Write unit test: `denied_for` raising during login propagates and does not fall back or issue a token
    - **Validates: Requirement 3.6**
    - _Requirements: 3.6_

- [ ] 7. Extend `ListEmployeesUseCase` with `withPermissions`
  - [ ] 7.1 Add `with_permissions: bool = False` to `src/application/employee/list/list_command.py`
    - _Requirements: 4.1_

  - [ ] 7.2 Add `EmployeeListResult` (`page: PageResult[EmployeeView]`, `permissions: dict[int, PermissionMap | None]`) to a suitable domain/application module and change `ListEmployeesUseCase.execute`'s return type to it in `src/application/employee/list/list_usecase.py`
    - When `with_permissions` is false: unchanged behavior, `permissions` empty
    - When `with_permissions` is true: call `require(principal, "read.employee_permission")` before `resolve_scope`; after fetching the page, call `denied_permissions.denied_for_many(...)` once for the Coordinator ids in the page, build each Coordinator's `PermissionMap` from the Coordinator role's baseline `Role_Permissions`, and set `permissions=None` for non-Coordinator rows
    - Inject `DeniedPermissionRepository` and (if not already available) the Coordinator role's `Role_Permissions` lookup by constructor
    - _Requirements: 3.7, 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8, 4.9, 4.10, 4.11, 4.12, 4.13, 4.14, 9.4_

  - [ ]* 7.3 Write property test: turning `withPermissions` on never changes which employees are returned
    - **Property 3: Turning `withPermissions` on never changes which employees are returned**
    - **Validates: Requirements 4.2, 4.8, 4.9, 4.13**
    - Create `tests/application/employee/list/test_list_with_permissions_properties.py`
    - _Requirements: 4.2, 4.8, 4.9, 4.13_

  - [ ]* 7.4 Write property test: denied sets for a page are loaded with exactly one query
    - **Property 4: Denied sets for a page are loaded with exactly one query**
    - **Validates: Requirement 4.14**
    - Same file as 7.3, asserting on the fake repository's call count
    - _Requirements: 4.14_

  - [ ]* 7.5 Write unit tests for the `withPermissions` access gates
    - `withPermissions=true` without `read.employee_permission` → access denied, no `Denied_Set` query (4.3)
    - `withPermissions=true` with `read.employee_permission` but no `read.employee.*` → access denied (4.4)
    - Local vs. global scope filtering under `withPermissions=true` (4.6, 4.7)
    - _Requirements: 4.3, 4.4, 4.6, 4.7_

- [ ] 8. Checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 9. Implement `OverrideDeniedPermissionsUseCase`
  - [ ] 9.1 Create `src/application/employee/permission/override/override_command.py` with the frozen `OverrideDeniedPermissionsCommand` dataclass (`principal`, `target_employee_id`, `denied_permissions: list[str]`)
    - _Requirements: 5.1, 5.9_

  - [ ] 9.2 Add the four new `ApplicationError` subclasses (`TargetRoleNotSupportedError`, `UnknownPermissionError`, `PermissionNotDeniableError`, `SelfPermissionChangeError`, each extending `InvalidCommandError`) to `src/application/errors.py`
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5_

  - [ ] 9.3 Create `src/application/employee/permission/override/override_usecase.py` implementing `OverrideDeniedPermissionsUseCase.execute`, validating in order: caller authorization via `require_permission_write` without the subsidiary check (6.1, 6.2), target existence/active status (6.7, 6.8), site match once target is known (6.3, 6.4, 6.5, 6.6, 6.10), target role is Coordinator and caller is not the target (7.1, 7.5), submitted permission names exist/belong to the Coordinator baseline/exclude `write.attendance.local` (7.2, 7.3, 7.4), deduplicate (7.9), then call `denied_permissions.replace(...)` and return the resulting `PermissionMap` (5.5)
    - Only the first failing check across the four ordered stages is raised (7.7)
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5, 5.6, 5.7, 5.8, 5.9, 5.10, 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 6.7, 6.8, 6.9, 6.10, 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7_

  - [ ]* 9.4 Write property test: override replacement is a round trip
    - **Property 5: Override replacement is a round trip**
    - **Validates: Requirements 5.2, 5.3, 5.9**
    - Create `tests/application/employee/permission/override/test_override_properties.py`
    - _Requirements: 5.2, 5.3, 5.9_

  - [ ]* 9.5 Write property test: replacing with the current set is a no-op
    - **Property 6: Replacing with the current set is a no-op**
    - **Validates: Requirements 5.4, 8.3**
    - Same file as 9.4
    - _Requirements: 5.4, 8.3_

  - [ ]* 9.6 Write property test: newly created denies are audited to the caller
    - **Property 7: Newly created denies are audited to the caller**
    - **Validates: Requirement 5.6**
    - Same file as 9.4
    - _Requirements: 5.6_

  - [ ]* 9.7 Write property test: invalid submissions are rejected and change nothing
    - **Property 8: Invalid submissions are rejected and change nothing**
    - **Validates: Requirements 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 9.3**
    - Same file as 9.4
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 9.3_

  - [ ]* 9.8 Write property test: only the earliest failing check is ever reported
    - **Property 9: Only the earliest failing check is ever reported**
    - **Validates: Requirement 7.7**
    - Same file as 9.4
    - _Requirements: 7.7_

  - [ ]* 9.9 Write property test: an override touches only its target
    - **Property 11: An override touches only its target**
    - **Validates: Requirements 8.6, 8.8**
    - Same file as 9.4, asserting on the fake repository's full call log
    - _Requirements: 8.6, 8.8_

  - [ ]* 9.10 Write unit tests for `OverrideDeniedPermissionsUseCase` fixed scenarios
    - Nonexistent or terminated target raises `EmployeeNotFoundError`, no repository write occurs (6.7, 6.8)
    - Target role parametrized over Employee, Manager, Director roles (7.1)
    - _Requirements: 6.7, 6.8, 7.1_

- [ ] 10. Checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 11. Add the token invalidation property test for `AuthenticateUseCase`
  - [ ]* 11.1 Write property test for truncated-second comparison
    - **Property 10: Token invalidation matches truncated-second comparison exactly**
    - **Validates: Requirements 8.4, 8.5, 8.10**
    - Create `tests/application/session/authenticate/test_invalidation_properties.py`, exercising the existing `find_session_state` / token-issue-time comparison with no production code change expected
    - _Requirements: 8.4, 8.5, 8.10_

- [ ] 12. Add the HTTP route, controller method, and request/response DTOs
  - [ ] 12.1 Add `PUT /employee/{employee_id}/permissions` to `src/infrastructure/routes/employee.py` guarded by `x-permission: write.employee_permission`
    - _Requirements: 5.1, 6.1_

  - [ ] 12.2 Add the controller method in `src/infrastructure/controllers/employee_http.py` (or the employee controller module) that parses `{"denied_permissions": [...]}`, builds `OverrideDeniedPermissionsCommand`, calls the use case, and renders the success envelope (`{"permissions": {...}}`) and the error table from design.md via `_ERROR_MAP`
    - Register the four new error types in `http_common.py`'s `_ERROR_MAP`
    - _Requirements: 5.1, 5.5, 9.5_

  - [ ] 12.3 Add the optional `withPermissions` query parameter to the `GET /employee` route/controller, wiring it into `ListEmployeesCommand.with_permissions` and rendering `permissions` per entry from `EmployeeListResult.permissions`
    - _Requirements: 4.15_

  - [ ] 12.4 Change `_parse_bool` in `employee_http.py` to raise `InvalidCommandError` for any value other than `None`, `"true"`, `"false"`, instead of silently defaulting
    - _Requirements: 4.16_

  - [ ]* 12.5 Write controller/route unit tests for the `withPermissions` query parameter (absent, `"true"`, `"false"`, invalid string) mirroring `tests/infrastructure/http/test_http_common.py`
    - _Requirements: 4.1, 4.15, 4.16_

  - [ ]* 12.6 Write controller/route unit tests for the override endpoint success response and each error case (access denied, not found, validation error, authentication error)
    - _Requirements: 5.1, 5.5, 9.5_

- [ ] 13. Wire everything in the composition root
  - [ ] 13.1 In `src/main.py`, instantiate `PostgresDeniedPermissionRepository`, instantiate `OverrideDeniedPermissionsUseCase(employees, roles, denied_permissions)`, inject `denied_permissions` into `LoginUseCase` and `ListEmployeesUseCase`, and pass the override use case into the employee controller
    - _Requirements: 9.4_

- [ ] 14. Checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 15. Update documentation
  - [ ] 15.1 Update `docs/RBAC.md`: add both new permissions to the permission catalogue, use case mapping, and role assignment matrix sections; add the no-scope/additional-gate note; add subsections for the Deny_Override, the Effective_Permissions rule, the Non_Deniable_Permission (`write.attendance.local`), and session invalidation after an override including the one-second truncation and same-second non-invalidation note
    - _Requirements: 2.7, 2.8, 2.9, 8.10_

  - [ ] 15.2 Update `docs/API.v1.md`: document the `withPermissions` query parameter (type, default `false`), the `permissions` field of each employee entry, and the new "PUT - Override permissions" subsection with request body, success response, and one error entry for access denied, not found, validation error, and authentication error
    - _Requirements: 9.5_

- [ ] 16. Final checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP; the model MUST NOT implement sub-tasks postfixed with `*` as part of automatic task execution unless explicitly requested.
- Properties 1-11 map one-to-one to the Correctness Properties section of design.md; each property test task cites its property number and the requirement clauses it validates.
- Integration-level scenarios described in design.md's Testing Strategy (trigger/constraint rejections, concurrent `replace` calls, cross-transaction rollback) live in the sibling `estancias-integration` test suite per the existing CI note and are out of scope for `api/tests/`.
- Task 4.2 and 9.2 touch shared files (`pg_errors.py`, `errors.py`) that are also touched by no other task in this plan, so no further split was needed to avoid file conflicts.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "2.1", "2.2"] },
    { "id": 1, "tasks": ["2.3", "3.1", "4.1", "4.2"] },
    { "id": 2, "tasks": ["3.2", "6.1", "7.1", "9.1", "9.2"] },
    { "id": 3, "tasks": ["6.2", "6.3", "7.2", "9.3", "11.1"] },
    { "id": 4, "tasks": ["7.3", "7.4", "7.5", "9.4", "9.5", "9.6", "9.7", "9.8", "9.9", "9.10", "12.1"] },
    { "id": 5, "tasks": ["12.2", "12.3", "12.4"] },
    { "id": 6, "tasks": ["12.5", "12.6", "13.1"] },
    { "id": 7, "tasks": ["15.1", "15.2"] }
  ]
}
```
