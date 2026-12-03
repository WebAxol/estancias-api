# Design Document

## Overview

This feature lets a Manager or Director deny individual permissions of one Coordinator, on top of the role the Coordinator already holds. It touches four existing layers of the hexagonal API (`api/src`):

1. **Login** (`application/session/login`) subtracts the Coordinator's denies from the role's permissions before issuing the token.
2. **Employee list** (`application/employee/list`) gains an optional `withPermissions` flag that reports each Coordinator's permission map.
3. A new **Override use case** (`application/employee/permission/override`) replaces a Coordinator's denied-permission set in one transaction.
4. **Session invalidation** reuses the existing `EmployeeChange` / `Authenticate_Use_Case` mechanism (`find_session_state`, one-second truncation) by writing a new `EmployeeChange` row of a new change type when an override happens.

No existing permission check, token claim, or response shape changes for employees that have no deny. The two new permissions (`read.employee_permission`, `write.employee_permission`) are additional gates layered on top of the existing `read.employee.*` / `write.employee.*` scope permissions — they never replace them and never carry a scope of their own.

### Design decision: app-level delete vs. DB trigger for denies on role change

Requirement 1.7 ("role changes away from Coordinator delete all Deny_Override rows, in the same transaction as the role change") is implemented as a **PostgreSQL trigger**, not application code, for the same reason migration `006` already uses a trigger (`track_employee_change`) rather than application code to maintain `EmployeeChange`: `UpdateEmployeeUseCase.execute` is the only code path that changes `Employee.roleId` today, but a trigger guarantees the invariant *"Deny_Override rows only exist for Coordinators"* (requirement 1.6) even if a future code path, a script, or a direct SQL update changes the role. An application-level delete in `UpdateEmployeeUseCase` would have to be duplicated in every future writer of `Employee.roleId` and would silently break requirement 1.6 if someone forgot it. The trigger fires `AFTER UPDATE OF roleId ON Employee` in the same statement's transaction, so it is automatically atomic with the role change — no code in `UpdateEmployeeUseCase` has to know about `EmployeeDeniedPermission` at all. This keeps the use case unchanged (requirement 9.1) and keeps the invariant enforced at the one place that can never be bypassed: the table itself.

Requirement 1.8 (employee deletion must leave zero rows) is likewise handled by `ON DELETE CASCADE` on the employee FK, consistent with how other audited child tables in this schema behave relative to their parent.

## Architecture

```mermaid
flowchart TB
    subgraph HTTP
        R1[POST /employee/permission/override]
        R2[GET /employee?withPermissions=true]
        R3[POST /session - login]
    end
    subgraph Application
        OV[OverrideDeniedPermissionsUseCase]
        LU[ListEmployeesUseCase]
        LG[LoginUseCase]
        AU[AuthenticateUseCase]
    end
    subgraph Domain
        AP[access_policy.py]
        DOP[DeniedPermissionPort]
    end
    subgraph Infrastructure
        PDR[PostgresDeniedPermissionRepository]
        PER[PostgresEmployeeRepository]
        PRR[PostgresRoleRepository]
    end
    subgraph DB[PostgreSQL]
        T1[EmployeeDeniedPermission]
        T2[EmployeeChange]
        T3[RolePermission / Permission]
    end
    R1 --> OV --> AP
    OV --> DOP
    R2 --> LU --> DOP
    R3 --> LG --> DOP
    DOP -.implemented by.-> PDR --> T1
    OV --> PER --> T2
    LG --> PRR --> T3
    AU --> PER
```

The feature adds exactly one new domain port (`DeniedPermissionRepository`), one new use case (`OverrideDeniedPermissionsUseCase`), one new controller method and route, and extends two existing use cases (`LoginUseCase`, `ListEmployeesUseCase`) by constructor injection, matching how `LoginUseCase` already receives `EmployeeRepository`, `RoleRepository`, `SubsidiaryRepository`, etc. `AuthenticateUseCase` and `EmployeeRepository.find_session_state` need **no code change**: a new `EmployeeChange` row for an override is written through the existing `Employee` trigger path already consumed by `find_session_state`'s `max(changed_at)` sub-select.

## Components and Interfaces

### Domain port: `DeniedPermissionRepository`

New file `src/domain/ports/denied_permission_repository.py`, parallel to `RoleRepository` and `EmployeeRepository`:

```python
class DeniedPermissionRepository(ABC):
    @abstractmethod
    def denied_for(self, employee_id: int) -> frozenset[str]:
        """Permission names denied for this employee. Empty set when none."""

    @abstractmethod
    def denied_for_many(self, employee_ids: list[int]) -> dict[int, frozenset[str]]:
        """One query. Only employees with at least one deny appear as keys."""

    @abstractmethod
    def replace(
        self, employee_id: int, permission_names: frozenset[str], actor_id: int
    ) -> None:
        """Replace the Denied_Set of employee_id with permission_names in one
        transaction, together with an EmployeeChange row of type
        'PERMISSIONS_OVERRIDDEN', unless the set is unchanged (requirement 5.4,
        8.3). Raises IntegrityRuleError translated from the DB trigger when a
        row would violate the Coordinator-only or role-baseline-only rule."""
```

`denied_for` is used by `LoginUseCase` (single employee, already loaded). `denied_for_many` is used by `ListEmployeesUseCase` for the whole page in one query (requirement 4.14), mirroring how `PostgresManagerQuery.find_managers` already takes a list of ids and returns a dict (`tests/fakes.py:507`, `FakeManagerQuery`). `replace` is used by the new use case.

This port is injected into `LoginUseCase` and `ListEmployeesUseCase` by constructor, next to their existing `EmployeeRepository`/`RoleRepository` dependencies (requirement 3.7, 9.4), and into `OverrideDeniedPermissionsUseCase`.

### Infrastructure: `PostgresDeniedPermissionRepository`

New file `src/infrastructure/repository/postgres_denied_permission_repository.py`, following the shape of `PostgresEmployeeCapacitationRepository` (RecordMetadata-backed rows, one connection block per transaction, `translate()` on `IntegrityError`):

- `denied_for(employee_id)`: `SELECT p.name FROM EmployeeDeniedPermission d JOIN Permission p ON p.uniqueId = d.permission_id WHERE d.employee_id = %s`.
- `denied_for_many(employee_ids)`: same join with `WHERE d.employee_id = ANY(%s)`, grouped in Python into a `dict[int, frozenset[str]]`.
- `replace(employee_id, permission_names, actor_id)`: one connection block that
  1. reads the current denied permission ids for the employee (`FOR UPDATE` on the row set, or relies on serializable row locks implicit in the delete+insert, to satisfy requirement 5.10's "apply concurrent requests one after the other" — see Data Models),
  2. if the target set equals the current set, does nothing and returns (requirement 5.4, 8.3),
  3. otherwise deletes rows not in the new set and inserts rows for permissions newly denied, each insert creating one `RecordMetadata` row with `created_by = lastly_updated_by = actor_id` (requirement 5.6),
  4. inserts one `EmployeeChange` row of type `'PERMISSIONS_OVERRIDDEN'` for `employee_id` with `changed_by = actor_id`, in the same transaction.

### Application: `OverrideDeniedPermissionsUseCase`

New package `src/application/employee/permission/override/` with `override_command.py` and `override_usecase.py`, mirroring `TerminateEmployeeUseCase`'s shape (`employees` repository + a pure policy check + a side effect):

```python
@dataclass(frozen=True)
class OverrideDeniedPermissionsCommand:
    principal: Principal
    target_employee_id: int
    denied_permissions: list[str]   # as submitted, may contain duplicates
```

```python
class OverrideDeniedPermissionsUseCase:
    def __init__(
        self,
        employees: EmployeeRepository,
        roles: RoleRepository,
        denied_permissions: DeniedPermissionRepository,
    ) -> None: ...

    def execute(self, command) -> PermissionMap:
        """Validates in the order of requirement 7.7: caller authorization
        (6.1-6.5), target existence (6.7), target role and self-change (7.1,
        7.5), then the submitted permissions (7.2-7.4). On success, replaces
        the Denied_Set and returns the resulting Permission_Map (5.5)."""
```

Validation order (requirement 7.7), implemented as early returns so only the first failing check is reported:

1. `require(principal, "write.employee_permission")` (6.1).
2. `require_site(principal, "employee", "write", target.subsidiary_id)` once the target is known — but site cannot be checked before the target is fetched, and existence must not leak to an unauthorized caller. To satisfy both 6.1/6.2 (reveal nothing before authorization) and 6.7/6.8 (404 after authorization), the use case checks the *scope-independent* part of authorization first (`write.employee_permission` plus holding `write.employee.local` or `write.employee.global`, requirement 6.2) using `require` alone (no subsidiary comparison yet), then fetches the target, then applies `require_site` with the target's subsidiary — which raises the same `AccessDeniedError` for "wrong site" as for "no permission", so a caller with only local scope cannot distinguish "target does not exist" from "target is in another site" (both look like 403 or 404 only after the 403 gate already passed uniformly).
3. Target existence and active status → `EmployeeNotFoundError` (6.7, 6.8).
4. Target role is Coordinator, and caller is not the target → validation errors (7.1, 7.5).
5. Submitted permission names: exist in the catalogue, belong to the Coordinator role's `Role_Permissions`, and exclude `write.attendance.local` → validation errors naming the offending permissions (7.2-7.4).
6. Deduplicate (7.9) and call `denied_permissions.replace(...)`.
7. Return the Permission_Map built from the Coordinator role's `Role_Permissions` and the just-stored Denied_Set (5.5).

### Application: `ListEmployeesUseCase` extension

`ListEmployeesCommand` gains `with_permissions: bool = False` (requirement 4.1). `ListEmployeesUseCase.execute`:

- When `with_permissions` is false: behaves exactly as today (4.2) — no change to the query or the `EmployeeFilter`/`PageResult` path.
- When `with_permissions` is true: additionally requires `read.employee_permission` (4.3) — checked with `require(principal, "read.employee_permission")` before `resolve_scope`, so a caller without it never reaches the Denied_Set query (4.3). The existing `resolve_scope(principal, "employee", ...)` call still gates `read.employee.local`/`.global` (4.4, 4.9). After fetching the page, for every `EmployeeView` whose `role_name is RoleName.COORDINATOR`, the use case calls `denied_permissions.denied_for_many([ids of coordinators in page])` once (4.14) and builds a `permissions: dict[str, bool]` per Coordinator from the Coordinator role's baseline `Role_Permissions` (looked up once via `roles.permissions_for(coordinator_role_id)`, 4.10-4.12); non-Coordinator rows get `permissions=None` (4.13).

### Application: `LoginUseCase` extension

`LoginUseCase` gains a `denied_permissions: DeniedPermissionRepository` constructor argument (requirement 3.7). After computing `role_permissions = self._roles.permissions_for(employee.role_id)`, it computes:

```python
denied = self._denied_permissions.denied_for(employee.id)
permissions = role_permissions - denied
```

Any exception from `denied_permissions.denied_for` propagates as a failed login — per requirement 3.6 the use case must not catch it and fall back to `role_permissions`; the controller's existing `respond()`/`map_error()` path maps an unexpected exception to `500 INTERNAL_ERROR`, which already satisfies "reject the login... indicating that the service failed" without adding a new error type, consistent with how other infra failures surface today. `permissions` (not `role_permissions`) is used for both the token (`TokenClaims.permissions`) and `Profile.permissions` (3.1, 3.5).

### Domain: `access_policy.py` additions

Two small, pure helper functions, next to `require_assignable_role`:

```python
def require_permission_read(principal: Principal) -> None:
    """Requirement 4.3: the additional read gate, scope-independent."""
    require(principal, "read.employee_permission")

def require_permission_write(principal: Principal, target_subsidiary_id: int | None) -> None:
    """Requirement 6.1, 6.2, 6.6: write.employee_permission gates first, then
    the scope comes only from write.employee.local/.global."""
    require(principal, "write.employee_permission")
    require_site(principal, "employee", "write", target_subsidiary_id)
```

These compose the existing `require` and `require_site` rather than duplicating scope logic, per requirement 6.6, 6.9, 6.10 (scope always comes from `Employee_Write_Permission`, never from the new permission; subsidiary id always from the token via `principal.subsidiary_id`, never the request body).

### HTTP contract

New route in `src/infrastructure/routes/employee.py`:

```
PUT /employee/{employee_id}/permissions
x-permission: write.employee_permission
```

(`PUT` because the endpoint fully replaces the Denied_Set, matching the semantics of "replace the set of denied permissions" in requirement 5.2, the same way `PUT /employee/me/password` already uses `PUT` for a full replacement in this codebase.)

Request body:
```json
{ "denied_permissions": ["write.incident.local", "write.capacitation.local"] }
```

Success response (200):
```json
{
  "success": true,
  "message": "permissions overridden",
  "data": {
    "permissions": {
      "write.attendance.local": true,
      "read.attendance.local": true,
      "read.employee.local": true,
      "write.incident.local": false,
      "read.incident.local": true,
      "write.capacitation.local": false,
      "write.employee_capacitation.local": true
    }
  }
}
```

Error responses, added to the existing envelope (`http_common.py` `_ERROR_MAP`), reusing existing error types wherever one already fits so no behavior outside this feature changes:

| Case | Status | `error.code` |
|---|---|---|
| Caller lacks `write.employee_permission`, or holds it but lacks `write.employee.local`/`.global`, or local caller targets another site | 403 | `FORBIDDEN` (`AccessDeniedError`) |
| Target does not exist or is terminated | 404 | `NOT_FOUND` (`EmployeeNotFoundError`) |
| Target is not a Coordinator, caller is the target, unknown permission name, permission not in the Coordinator's `Role_Permissions`, or `write.attendance.local` submitted | 400 | `INVALID_REQUEST` (new `InvalidCommandError` subclass, see Error Handling) |
| Malformed body (`denied_permissions` missing or not a list of strings) | 400 | `INVALID_REQUEST` |
| Token invalid/expired/revoked, or stale after an earlier override | 401 | `UNAUTHENTICATED` |

`GET /employee` gains the optional query parameter `withPermissions` (boolean, default `false`), validated the same way other boolean query parameters are parsed in `employee_http.py` (`_parse_bool`); an invalid value is rejected as `400 INVALID_REQUEST` per requirement 4.16 — this requires a small change to `_parse_bool`, which today silently defaults instead of rejecting (see Error Handling). Each entry of `data.employees[]` gains `"permissions": {...} | null`, present only when `withPermissions=true` was requested successfully.

### Composition root (`main.py`)

```python
denied_permissions = PostgresDeniedPermissionRepository(pool)
override_usecase = OverrideDeniedPermissionsUseCase(employees, roles, denied_permissions)
# LoginUseCase(..., denied_permissions=denied_permissions)
# ListEmployeesUseCase(employees, subsidiaries, denied_permissions)
# EmployeeController(..., override=override_usecase)
```

Matches requirement 9.4: the port and the use case are instantiated in the composition root and injected into `LoginUseCase` and `ListEmployeesUseCase`.

## Data Models

### `EmployeeDeniedPermission` table (migration `018`, new file `db/migrations/018-employee-permission-overrides.sql`)

```sql
CREATE TYPE employee_change_type_v2 ...  -- see note below on enum extension
CREATE TABLE EmployeeDeniedPermission (
    id             INT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    employee_id    INT NOT NULL REFERENCES Employee (id) ON DELETE CASCADE,
    permission_id  INT NOT NULL REFERENCES Permission (uniqueId),
    record_meta_id INT NOT NULL UNIQUE REFERENCES RecordMetadata (id),
    UNIQUE (employee_id, permission_id)
);
```

- `UNIQUE (employee_id, permission_id)` satisfies requirement 1.2 (reject a repeated pair) — `psycopg.errors.UniqueViolation` on this constraint is translated by `pg_errors.translate` the same way `uq_room_name_per_subsidiary` is today.
- `ON DELETE CASCADE` on `employee_id` satisfies requirement 1.8.
- `record_meta_id` not null and unique, referencing `RecordMetadata`, matches the `RoleAlias` pattern exactly (migration `010`) and satisfies requirement 1.1's audit metadata requirement; `RecordMetadata.created_by`/`lastly_updated_by` record the acting Manager/Director (requirement 5.6).
- A trigger function `check_employee_denied_permission()` fires `BEFORE INSERT OR UPDATE OF employee_id, permission_id ON EmployeeDeniedPermission` and raises a `check_violation` (translated to `IntegrityRuleError`, consistent with the `trg_employee_room`/`trg_role_alias_check` pattern) when:
  - the employee's current role is not Coordinator (requirement 1.3), or
  - the permission is not in that Coordinator role's `RolePermission` set (requirement 1.4), or
  - (defensively) the permission is `write.attendance.local` — the `Non_Deniable_Permission` — even though the application layer already rejects this (requirement 7.4), the trigger is the backstop that keeps requirement 1.6 true regardless of which code path writes the row.
  - Referential integrity for employee id, permission id, and record metadata id (requirement 1.5) is already guaranteed by the three `REFERENCES` foreign keys; no extra trigger logic is needed for that part.
- A second trigger, `trg_employee_denied_permission_role_change`, fires `AFTER UPDATE OF roleId ON Employee` and runs `DELETE FROM EmployeeDeniedPermission WHERE employee_id = NEW.id` whenever `NEW.roleId IS DISTINCT FROM OLD.roleId AND OLD.roleId = (coordinator role id)`. This satisfies requirement 1.7 (see the Architecture decision above) and composes with the existing `trg_employee_change` trigger on the same table/event without conflicting, since both are independent `AFTER UPDATE` triggers on `Employee`.

### `employee_change_type` enum extension

`EmployeeChange.change_type` is a Postgres `ENUM` (`'HIRED', 'TRANSFERRED', 'ROLE_CHANGED', 'TERMINATED', 'REINSTATED'`, migration `006`). Migration `018` adds one value:

```sql
ALTER TYPE employee_change_type ADD VALUE 'PERMISSIONS_OVERRIDDEN';
```

`ALTER TYPE ... ADD VALUE` cannot run inside the same transaction block as statements that use the new value in PostgreSQL ≤ 11, but PostgreSQL 17 (this project's image, `db/docker-compose.yml:3`) allows using a newly added enum value later in the same transaction as long as it is not used in the same sub-transaction that added it; to avoid any version ambiguity the migration adds the enum value in its own `BEGIN; ... COMMIT;` block, separate from the `BEGIN; CREATE TABLE ...; COMMIT;` block that creates `EmployeeDeniedPermission` and its triggers, matching how `006-personnel-and-lifecycle.sql` already keeps its `CREATE TYPE` and table creation together but is itself one self-contained migration file with multiple statements. No `CHECK` constraint needs to change: `EmployeeChange.change_type` is typed as the enum itself, not a `CHECK`-constrained text column, so widening the enum is sufficient and requires no application-side migration of existing rows.

This distinct type satisfies requirement 8.9: `personnel_changes` reports (`application/report/personnel_changes`, `PostgresReportQuery.personnel_changes`, `docs/API.v1.md` Report section) already select `change_type::text` and pass it through unfiltered to `PersonnelChangeReportRow.change_type`; a caller filtering or counting by `change_type` in application code (or downstream reporting) can already separate `'PERMISSIONS_OVERRIDDEN'` from `'HIRED'/'TERMINATED'/'ROLE_CHANGED'` without any code change to `PostgresReportQuery` — the new value flows through the same `c.change_type::text` projection used for the other four values. No existing index on `EmployeeChange` (migration `013`, partial indexes on `'HIRED'`/`'TERMINATED'`) needs to change, since those indexes are scoped to their own literal values and are unaffected by a new enum member.

### New permissions and role assignments (migration `018`, continued)

```sql
INSERT INTO Permission (name) VALUES
    ('read.employee_permission'),
    ('write.employee_permission');

INSERT INTO RolePermission (role_id, permission_id)
SELECT r.id, p.uniqueId
FROM (VALUES
    ('Manager',  'read.employee_permission'),
    ('Manager',  'write.employee_permission'),
    ('Director', 'read.employee_permission'),
    ('Director', 'write.employee_permission')
) AS v(role_name, permission_name)
JOIN Role r       ON r.name = v.role_name
JOIN Permission p ON p.name = v.permission_name;
```

Satisfies requirements 2.1-2.5. The existing `uq_permission_name` constraint (migration `014`) already guards against a duplicate name.

### Domain models

`src/domain/models/permission_map.py` (new):

```python
PermissionMap = dict[str, bool]  # type alias; keys are the Coordinator Role_Permissions
```

`EmployeeView` is extended with an optional field used only by the list response DTO layer, not stored on the dataclass itself — the controller builds `permissions` as a sibling key in `_view_to_dict`, sourced from a side map `dict[employee_id, PermissionMap | None]` the use case returns alongside the `PageResult`, so `EmployeeView` (used by `GetEmployeeUseCase`, `UpdateEmployeeUseCase`, etc.) stays unchanged, satisfying requirement 9.1's "no other change" and avoiding a wide ripple through every `EmployeeView` consumer. Concretely, `ListEmployeesUseCase.execute` returns `PageResult[EmployeeView]` as today **plus** a parallel `dict[int, PermissionMap | None]` is attached by introducing:

```python
@dataclass(frozen=True)
class EmployeeListResult:
    page: PageResult[EmployeeView]
    permissions: dict[int, PermissionMap | None]  # empty dict when with_permissions is False
```

`ListEmployeesUseCase.execute` changes its return type from `PageResult[EmployeeView]` to `EmployeeListResult`; `EmployeeController.list` reads `result.page.items`/`result.page.total` as before and additionally looks up `result.permissions.get(view.employee.id)` per row.

### RBAC.md and API.v1.md updates

`docs/RBAC.md` gains:
- Two rows in section 4 (permission catalogue) and section 6 (role matrix) for `read.employee_permission` / `write.employee_permission`, both columns checked only for Responsable (Manager) and Director (requirement 2.7).
- A note next to the catalogue entries stating they carry no scope and act only as an additional gate (requirement 2.8).
- New subsections under section 7 for: the Deny_Override and `EmployeeDeniedPermission` table, the Effective_Permissions rule (`Role_Permissions - Denied_Set`), the Non_Deniable_Permission (`write.attendance.local`), and session invalidation after an override including the one-second truncation and same-second non-invalidation (requirement 2.9, 8.10).

`docs/API.v1.md` gains: the `withPermissions` query parameter and `permissions` field documented under "Employee" → "GET - List" and the "Employee object", and a new "PUT - Override permissions" subsection with the request/response/error table above (requirement 9.5).

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

The pure logic of this feature (effective-permission computation, the Permission_Map builder, the access-gating rules, the override validation pipeline, and the truncated-time comparison in `AuthenticateUseCase`) is pure functions over clear input/output pairs, so property-based testing applies well to it. Database-only behaviors (triggers, foreign keys, cascades, transaction atomicity, concurrency) are not pure functions over an application-level input space and are covered by integration tests instead (see Testing Strategy).

### Property 1: Effective permissions and the Permission_Map agree with Role_Permissions minus Denied_Set

For all sets of role permissions `R` and all subsets `D` of `R` (a Denied_Set), the effective permissions `R - D` are a subset of `R`; the Permission_Map built from `(R, D)` has exactly the keys of `R`; for every key `p`, the map holds `true` iff `p` is in `R - D` and `false` iff `p` is in `D`; and no permission outside `R` ever appears in the issued token, the login profile, or the map, for any `D` including the empty set.

**Validates: Requirements 3.1, 3.2, 3.3, 3.4, 4.10, 4.11, 4.12, 5.5, 9.1, 9.3**

### Property 2: The two new permissions never substitute for the matching scope permission

For all principals and for both the read gate and the write gate, the gated operation succeeds only when the principal holds the additional permission (`read.employee_permission` or `write.employee_permission`) **and** holds at least one scope permission of the matching capability (`read.employee.local`/`.global` or `write.employee.local`/`.global`, with the local one additionally requiring the target's subsidiary to match the caller's); holding only the additional permission, or only a scope permission, always denies.

**Validates: Requirements 2.6, 4.3, 4.4, 4.5, 6.1, 6.2, 6.3, 6.4, 6.5, 6.6**

### Property 3: Turning `withPermissions` on never changes which employees are returned

For all filters, pages and principals that produce a successful listing, the ordered sequence of employee ids returned by `ListEmployeesUseCase` is identical whether `with_permissions` is true or false; the only difference is the presence of the `permissions` field, which is always `null` for a non-Coordinator entry and always a `Permission_Map` for a Coordinator entry.

**Validates: Requirements 4.2, 4.8, 4.9, 4.13**

### Property 4: Denied sets for a page are loaded with exactly one query

For all pages containing any number of Coordinators (including zero) and any `with_permissions` value, `denied_for_many` is called exactly once when `with_permissions` is true and the page contains at least one Coordinator, and exactly zero times otherwise, regardless of how many Coordinators are in the page.

**Validates: Requirements 4.14**

### Property 5: Override replacement is a round trip

For all sets of permissions drawn from a Coordinator's `Role_Permissions` minus the Non_Deniable_Permission, submitted as a list that may repeat entries, replacing the Denied_Set with that list and immediately reading it back yields exactly the deduplicated submitted set, including the empty set.

**Validates: Requirements 5.2, 5.3, 5.9**

### Property 6: Replacing with the current set is a no-op

For all current Denied_Sets and any submission equal to that set, calling `replace` again creates no new `RecordMetadata` row, writes no `EmployeeChange` row, and leaves `Last_Change_At` unchanged.

**Validates: Requirements 5.4, 8.3**

### Property 7: Newly created denies are audited to the caller

For all overrides that add at least one permission not previously in the Denied_Set, every newly created row's audit metadata records the caller's employee id as `created_by`, for any caller id and any newly denied permission.

**Validates: Requirements 5.6**

### Property 8: Invalid submissions are rejected and change nothing

For all submissions where at least one of the following holds — an unknown permission name, a permission outside the Coordinator's `Role_Permissions`, the Non_Deniable_Permission, a target that is not a Coordinator, or a caller equal to the target — `OverrideDeniedPermissionsUseCase` raises a validation error naming the offending condition and leaves the target's Denied_Set and `Last_Change_At` unchanged.

**Validates: Requirements 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 9.3**

### Property 9: Only the earliest failing check is ever reported

For all commands that simultaneously violate two or more checks from the ordered list (1. caller authorization, 2. target existence, 3. target role and self-change, 4. submitted permissions), the error raised is always the one belonging to the earliest-violated stage, never a later one.

**Validates: Requirements 7.7**

### Property 10: Token invalidation matches truncated-second comparison exactly

For all pairs of a token issue time and an employee's `Last_Change_At`, `AuthenticateUseCase` rejects the token because of a change if and only if `Last_Change_At` truncated to whole seconds is strictly later than the issue time truncated to whole seconds; equal truncated seconds never reject.

**Validates: Requirements 8.4, 8.5, 8.10**

### Property 11: An override touches only its target

For all overrides on a target employee, by any caller, no `EmployeeDeniedPermission`, `RecordMetadata`, or `EmployeeChange` row belonging to any employee other than the target is created or modified.

**Validates: Requirements 8.6, 8.8**

## Error Handling

The feature introduces no new HTTP status codes or envelope shape; it reuses `src/infrastructure/controllers/http_common.py`'s `_ERROR_MAP` and `respond()`/`map_error()` pattern. New `ApplicationError` subclasses are added to `src/application/errors.py`, each mapped in `_ERROR_MAP`:

| New exception | HTTP | `error.code` | Raised when |
|---|---|---|---|
| `TargetRoleNotSupportedError(InvalidCommandError)` | 400 | `INVALID_REQUEST` | Target is not a Coordinator (7.1) |
| `UnknownPermissionError(InvalidCommandError)` | 400 | `INVALID_REQUEST` | Submitted name is not in the permission catalogue (7.2) |
| `PermissionNotDeniableError(InvalidCommandError)` | 400 | `INVALID_REQUEST` | Submitted permission is outside the Coordinator baseline, or is `write.attendance.local` (7.3, 7.4) |
| `SelfPermissionChangeError(InvalidCommandError)` | 400 | `INVALID_REQUEST` | Caller id equals target id (7.5) |

All four extend the existing `InvalidCommandError` so they fall through the existing `(InvalidCommandError, 400, "INVALID_REQUEST")` row in `_ERROR_MAP` without a new row, and each carries a message naming the offending field or permission, consistent with `InvalidCommandError`'s existing contract elsewhere in the codebase. `AccessDeniedError` (403) and `EmployeeNotFoundError` (404) are reused unchanged for requirements 6.1-6.2, 6.5, 6.7-6.8 — no new error types needed there, so the uniform "access denied" message (which deliberately reveals nothing about the target, per `access_policy._denied()`) is preserved.

`DeniedPermissionRepository` failures: `PostgresDeniedPermissionRepository` wraps its writes in the existing `try/except psycopg.errors.IntegrityError: raise translate(exc)` pattern. The `check_employee_denied_permission()` trigger's `check_violation` is added to `pg_errors.py`'s `_TRIGGER_MESSAGES` tuple (message fragment → a fixed, non-leaking text), the same way `trg_employee_room` and `trg_role_alias_check` are handled today. A `denied_for`/`denied_for_many` failure during login (requirement 3.6) is **not** caught by `LoginUseCase` — it propagates past `respond()` to `map_error()`'s fallback branch, which logs the exception and returns `500 INTERNAL_ERROR` without exposing details, satisfying "reject the login... indicating that the service failed" without inventing a new error path that could be mistaken for an authentication failure (401) and without ever reaching `self._tokens.issue(...)`.

`_parse_bool` in `employee_http.py` currently maps anything other than the literal strings `"true"`/`"false"` to `True` (silently defaulting), which conflicts with requirement 4.16 ("reject the request with a validation error" for an invalid `withPermissions` value). This design changes `_parse_bool` to raise `InvalidCommandError` for any non-`None`, non-`"true"`, non-`"false"` string, which `respond()` already maps to `400 INVALID_REQUEST`. This only affects the new `withPermissions` parameter's validation path going forward; the existing `active` query parameter, which also uses `_parse_bool`, becomes stricter in the same way — this is flagged here because it is a small, deliberate behavior change to shared code, not a regression: today a typo like `active=yes` silently means "true" (hiding terminated employees) rather than failing loudly, and the stricter behavior is strictly safer for callers of both parameters.

## Testing Strategy

**Property tests** (Hypothesis, already a dependency — `requirements.txt:10`, `hypothesis==6.152.9`) implement the eleven Correctness Properties above as pure, mock/fake-backed tests, following the existing style in `tests/domain/policies/test_access_policy_properties.py` (principal builders from `tests/fakes.py`, `@given` with `st.sets`/`st.sampled_from`/`st.integers`, no real database). Each new in-memory fake needed for these tests (`FakeDeniedPermissionRepository`, recording calls and backing store) is added to `tests/fakes.py` next to `FakeRoleRepository`/`FakeManagerQuery`, following their existing call-recording convention. Each test:
- runs a minimum of 100 iterations (Hypothesis default `max_examples=100` or an explicit `@settings(max_examples=100)`),
- is tagged in a docstring with **Feature: coordinator-permission-overrides, Property N: \<property text\>**, matching the `"""**Validates: Requirements ...**"""` convention already used in `test_access_policy_properties.py`.

Suggested placement, mirroring the existing test tree:
- Property 1 → `tests/application/session/login/test_effective_permissions_properties.py` and/or `tests/domain/models/test_permission_map_properties.py` (shared builder function used by both Login and List/Override).
- Property 2 → `tests/domain/policies/test_access_policy_properties.py` (extends the existing file with `require_permission_read`/`require_permission_write`).
- Properties 3, 4 → `tests/application/employee/list/test_list_with_permissions_properties.py`.
- Properties 5, 6, 7, 8, 9 → `tests/application/employee/permission/override/test_override_properties.py`.
- Property 10 → `tests/application/session/authenticate/test_invalidation_properties.py`.
- Property 11 → folded into the override property test file (asserts on the fake repository's full call log, not just the target's final state).

**Unit (example-based) tests** cover scenarios that are single fixed scenarios rather than wide input spaces, following the existing style in `tests/application/employee/terminate` and `tests/application/employee/update`:
- 3.6: `denied_permissions.denied_for` raising during login does not fall back to `role_permissions` and does not call `tokens.issue`.
- 6.7, 6.8: override on a nonexistent or terminated target raises `EmployeeNotFoundError`, no repository write occurs.
- 7.1: parametrized over the three non-Coordinator roles (Employee, Manager, Director) as target.
- 4.1, 4.15, 4.16: controller/route tests for the `withPermissions` query parameter (absent, `"true"`, `"false"`, an invalid string) mirroring `tests/infrastructure/http/test_http_common.py`'s style.
- 2.1-2.5, 2.7-2.9: a seed/data test asserting the migration inserts exactly the two new permissions and assigns them to exactly Manager and Director (reading `RolePermission` through a test connection, or a lightweight assertion against the migration SQL content, consistent with how this repository already has no migration-level tests in `api/` — see note below), plus a documentation presence check if the project has one (none currently exists; this design does not add one).

**Integration tests** (this repository's `api/` CI explicitly has none against a real database — `.github/workflows/ci.yml`: *"This repository has no tests that need a database or another service. Those live in estancias-integration."* — so these are scoped to that sibling test suite, not `api/tests/`):
- 1.2-1.5: inserting a duplicate pair, a non-Coordinator employee, a permission outside the role's baseline, and a dangling foreign key, each rejected by the migration's constraints/trigger.
- 1.7, 1.8: a role change away from Coordinator deletes all `EmployeeDeniedPermission` rows in the same transaction; deleting an employee cascades.
- 5.7, 5.8, 8.1, 8.2: a forced mid-transaction failure during `replace()` leaves both the Denied_Set and `EmployeeChange` unchanged; a successful replace writes both in one transaction.
- 5.10: two concurrent override requests for the same target serialize, and the stored Denied_Set equals exactly one of the two submitted sets.
- 8.7: an end-to-end login → override → re-login → authenticate flow, confirming the new token is accepted and carries the new Effective_Permissions.

**Dual coverage rationale**: the eleven properties exercise the universal rules (gating, computation, ordering, round-trips) across generated inputs; the unit and integration tests pin down the specific scenarios — DB constraints, transactions, concurrency, and wiring — that are either not pure functions or too costly to repeat 100+ times, per the PBT applicability guidance in this workflow.
