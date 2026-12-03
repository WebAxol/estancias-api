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
| Target is not a Coordinator, caller is the target, unknown permission name, permission not in the Coordinator's `Role_Permissions`, or a submitted permission is not Overridable for the Coordinator role (requirement 12; the four Overridable_Coordinator_Permission values are the only ones accepted) | 400 | `INVALID_REQUEST` (new `InvalidCommandError` subclass, see Error Handling) |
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

## Amendment: Permission catalogue metadata and per-role overridability (Requirements 10-13)

This amendment adds two independent data points to the permission catalogue and replaces the Override_Use_Case's hardcoded `write.attendance.local` exclusion with a data-driven rule. Requirements 1-9 and the design above are otherwise unchanged; Requirement 12 explicitly supersedes Requirement 7 Acceptance Criterion 4 and the old Non_Deniable_Permission term, which the Error Handling and Correctness Properties sections below are updated to reflect.

### Schema: `Permission.title`/`description`, `RolePermission.overridable`

`Permission` gains two non-null `TEXT` columns, `title` and `description` (requirement 10.1). `RolePermission` gains one non-null `BOOLEAN` column, `overridable`, default `false` (requirement 11.1). Per the Glossary, `overridable` is deliberately on `RolePermission`, not `Permission`, because the same permission's deniability can differ by role (requirement 11.2); `title`/`description` are deliberately on `Permission`, because they describe the permission itself regardless of which role holds it (requirement 10.1-10.3, 10.5).

New file `db/migrations/019-permission-metadata.sql`, immediately after `018-employee-permission-overrides.sql` (requirement 13.1). Besides the columns, backfill, and `overridable` flags, this migration also replaces the body of `check_employee_denied_permission()` (the `BEFORE INSERT OR UPDATE` trigger function on `EmployeeDeniedPermission` created in migration `018`) to remove its hardcoded `write.attendance.local` rejection branch — see the `CREATE OR REPLACE FUNCTION` below and the note following it. Without this, Requirement 12.6 (making `write.attendance.local` one of the four Overridable Coordinator permissions) would be satisfied at the application-policy layer but still fail at the database layer: `OverrideDeniedPermissionsUseCase.replace(...)` would reach the `INSERT`, the trigger's old literal check would still fire, and the request would fail with a translated `check_violation` instead of succeeding.

```sql
BEGIN;

ALTER TABLE Permission
    ADD COLUMN title TEXT,
    ADD COLUMN description TEXT;

ALTER TABLE RolePermission
    ADD COLUMN overridable BOOLEAN NOT NULL DEFAULT false;

-- Backfill title/description for every existing permission (requirement 10.4).
-- Spanish copy, one UPDATE per name so a typo in a name is a silent no-op
-- rather than a wrong row; requirement 13.6 (fail on a mismatched name) is
-- handled separately for the four overridable rows below, where a silent
-- no-op is not acceptable.
UPDATE Permission SET
    title = 'Registrar asistencia local',
    description = 'Registrar la asistencia en la estancia del usuario: entrada/salida individual y pase de asistencia para toda la estancia o un subconjunto de empleados.'
WHERE name = 'write.attendance.local';

UPDATE Permission SET
    title = 'Consultar asistencia local',
    description = 'Consultar la asistencia y cobertura de la estancia del usuario.'
WHERE name = 'read.attendance.local';

UPDATE Permission SET
    title = 'Consultar asistencia global',
    description = 'Consultar la asistencia y cobertura de todas las estancias.'
WHERE name = 'read.attendance.global';

UPDATE Permission SET
    title = 'Registrar personal local',
    description = 'Dar de alta y modificar al personal de la estancia del usuario.'
WHERE name = 'write.employee.local';

UPDATE Permission SET
    title = 'Registrar personal global',
    description = 'Dar de alta personal en cualquier estancia, asignándolo a la estancia indicada.'
WHERE name = 'write.employee.global';

UPDATE Permission SET
    title = 'Consultar personal local',
    description = 'Consultar el personal y sus cambios (altas, bajas) de la estancia del usuario.'
WHERE name = 'read.employee.local';

UPDATE Permission SET
    title = 'Consultar personal global',
    description = 'Consultar el personal y sus cambios de todas las estancias.'
WHERE name = 'read.employee.global';

UPDATE Permission SET
    title = 'Registrar incidentes local',
    description = 'Registrar incidentes en la estancia del usuario.'
WHERE name = 'write.incident.local';

UPDATE Permission SET
    title = 'Consultar incidentes local',
    description = 'Consultar los incidentes de la estancia del usuario.'
WHERE name = 'read.incident.local';

UPDATE Permission SET
    title = 'Consultar incidentes global',
    description = 'Consultar los incidentes de todas las estancias.'
WHERE name = 'read.incident.global';

UPDATE Permission SET
    title = 'Crear cursos local',
    description = 'Crear cursos de capacitación en la estancia del usuario.'
WHERE name = 'write.capacitation.local';

UPDATE Permission SET
    title = 'Crear cursos global',
    description = 'Crear cursos de capacitación en cualquier estancia.'
WHERE name = 'write.capacitation.global';

UPDATE Permission SET
    title = 'Consultar cursos local',
    description = 'Consultar los cursos de capacitación de la estancia del usuario.'
WHERE name = 'read.capacitation.local';

UPDATE Permission SET
    title = 'Consultar cursos global',
    description = 'Consultar los cursos de capacitación de todas las estancias.'
WHERE name = 'read.capacitation.global';

UPDATE Permission SET
    title = 'Asignar cursos local',
    description = 'Asignar un curso de capacitación a empleados de la estancia del usuario.'
WHERE name = 'write.employee_capacitation.local';

UPDATE Permission SET
    title = 'Consultar progreso de cursos local',
    description = 'Consultar las asignaciones de cursos y el avance de los empleados de la estancia del usuario.'
WHERE name = 'read.employee_capacitation.local';

UPDATE Permission SET
    title = 'Consultar progreso de cursos global',
    description = 'Consultar las asignaciones de cursos y el avance de los empleados de todas las estancias.'
WHERE name = 'read.employee_capacitation.global';

UPDATE Permission SET
    title = 'Registrar alias de rol local',
    description = 'Registrar un alias de presentación para un rol en la estancia del usuario.'
WHERE name = 'write.role_alias.local';

UPDATE Permission SET
    title = 'Consultar reportes local',
    description = 'Consultar los reportes de asistencia, ausencias, incidentes, altas y bajas, y rotación de la estancia del usuario, y exportarlos como CSV.'
WHERE name = 'read.report.local';

UPDATE Permission SET
    title = 'Consultar reportes global',
    description = 'Consultar los mismos reportes para todas las estancias.'
WHERE name = 'read.report.global';

UPDATE Permission SET
    title = 'Consultar resumen de coordinadores local',
    description = 'Consultar el resumen de coordinadores, sus salones e incidentes de la estancia del usuario.'
WHERE name = 'read.coordinator.local';

UPDATE Permission SET
    title = 'Consultar resumen de coordinadores global',
    description = 'Consultar el mismo resumen para todas las estancias.'
WHERE name = 'read.coordinator.global';

UPDATE Permission SET
    title = 'Consultar solicitudes ARCO',
    description = 'Consultar las solicitudes de Acceso, Rectificación, Cancelación y Oposición de datos personales.'
WHERE name = 'read.arco_request.global';

UPDATE Permission SET
    title = 'Resolver solicitudes ARCO',
    description = 'Registrar la resolución de una solicitud de Acceso, Rectificación, Cancelación u Oposición de datos personales.'
WHERE name = 'write.arco_request.global';

UPDATE Permission SET
    title = 'Consultar permisos de empleado',
    description = 'Consultar los permisos individuales anulados de un coordinador. No tiene alcance propio; el alcance lo determina read.employee.local o read.employee.global.'
WHERE name = 'read.employee_permission';

UPDATE Permission SET
    title = 'Modificar permisos de empleado',
    description = 'Reemplazar el conjunto de permisos individuales anulados de un coordinador. No tiene alcance propio; el alcance lo determina write.employee.local o write.employee.global.'
WHERE name = 'write.employee_permission';

-- requirement 13.3: fail the migration instead of leaving a null row if the
-- catalogue ever gains a permission not covered by one of the UPDATEs above.
DO $$
DECLARE
    missing_count INT;
BEGIN
    SELECT count(*) INTO missing_count FROM Permission WHERE title IS NULL OR description IS NULL;
    IF missing_count > 0 THEN
        RAISE EXCEPTION 'migration 019: % Permission row(s) left without title/description', missing_count;
    END IF;
END $$;

ALTER TABLE Permission
    ALTER COLUMN title SET NOT NULL,
    ALTER COLUMN description SET NOT NULL;

-- Backfill overridable=false everywhere (requirement 11.3, 13.3), then flip
-- exactly the four Coordinator rows (requirement 11.3, 11.4, 13.4).
UPDATE RolePermission SET overridable = false;

DO $$
DECLARE
    updated_count INT;
BEGIN
    UPDATE RolePermission rp
    SET overridable = true
    FROM Role r, Permission p
    WHERE rp.role_id = r.id
      AND rp.permission_id = p.uniqueId
      AND r.name = 'Coordinator'
      AND p.name IN (
          'read.attendance.local', 'write.attendance.local',
          'write.incident.local', 'write.capacitation.local'
      );
    -- requirement 13.6: fail instead of silently matching fewer than four
    -- rows, so a Permission.name/Role.name mismatch is caught at migration
    -- time, not at override time.
    GET DIAGNOSTICS updated_count = ROW_COUNT;
    IF updated_count <> 4 THEN
        RAISE EXCEPTION 'migration 019: expected 4 overridable Coordinator rows, matched %', updated_count;
    END IF;
END $$;

-- Requirement 12.6 makes write.attendance.local one of the four Overridable
-- Coordinator permissions above, so the defensive literal check this trigger
-- used to carry (migration 018) is now stale: it would unconditionally reject
-- the exact write that Requirement 12 requires to succeed, regardless of what
-- the application layer's OverrideDeniedPermissionsUseCase decides. This
-- CREATE OR REPLACE drops only that one IF branch; the employee-is-Coordinator
-- check (requirement 1.3) and the RolePermission-membership check (requirement
-- 1.4) are copied over unchanged from migration 018, since the `overridable`
-- column does not change which permissions are *in* the Coordinator role's
-- RolePermission set, only which of those rows a Deny_Override is further
-- allowed to target. Deniability now lives entirely in the application-layer
-- check added by Requirement 12 (`permissions_not_overridable`, consulted
-- before the write); the trigger no longer duplicates it.
CREATE OR REPLACE FUNCTION check_employee_denied_permission() RETURNS TRIGGER AS $$
DECLARE
    emp_role_id    INT;
    coordinator_id INT := (SELECT id FROM Role WHERE name = 'Coordinator');
BEGIN
    SELECT roleId INTO emp_role_id FROM Employee WHERE id = NEW.employee_id;

    IF emp_role_id IS DISTINCT FROM coordinator_id THEN
        RAISE EXCEPTION 'employee % is not a Coordinator', NEW.employee_id
            USING ERRCODE = 'check_violation';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM RolePermission rp
        WHERE rp.role_id = coordinator_id AND rp.permission_id = NEW.permission_id
    ) THEN
        RAISE EXCEPTION 'permission % is not in the Coordinator role permissions', NEW.permission_id
            USING ERRCODE = 'check_violation';
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

COMMIT;
```

This follows the same "expected N rows affected, else abort" idiom already used by this migration series for exact-count guarantees (e.g. `010-role-alias.sql`'s seed checks). If `Permission.name` or the Coordinator `Role.name` ever drifts from what the migration expects, `updated_count` is less than 4, the `RAISE EXCEPTION` aborts the `DO` block, and the whole transaction — columns, title/description backfill, and overridable flags — rolls back together (requirement 13.5), satisfying requirement 13.4 and 13.6.

`CREATE OR REPLACE FUNCTION` on an existing trigger function does not require re-creating the trigger itself (`trg_employee_denied_permission_check`, from migration `018`) — Postgres re-resolves the function body the trigger points to, so no `DROP TRIGGER`/`CREATE TRIGGER` pair is needed in migration `019`. The `perm_name` variable and the `SELECT name INTO perm_name FROM Permission ...` lookup from migration `018`'s version are removed along with the branch that used them, since nothing else in the function needs the permission's name once the literal comparison is gone.

Requirement 10.5 (title/description independent of overridable) and 11.7 hold by construction: the title/description `UPDATE`s key only on `Permission.name` and never touch `RolePermission`, and the `overridable` backfill keys only on `(Role.name, Permission.name)` and never touches `title`/`description`.

### Port change: `RoleRepository.overridable_permissions_for`

`RoleRepository.permissions_for` keeps its exact current signature and behavior (`frozenset[str]` of permission names, no overridable information) — `ListEmployeesUseCase`, `LoginUseCase`, and `access_policy` call only this method today and need no change (requirement 12 does not touch them). A second abstract method is added to the same port, following its existing one-method-per-query convention:

```python
class RoleRepository(ABC):
    @abstractmethod
    def find_by_id(self, role_id: int) -> Role | None: ...

    @abstractmethod
    def permissions_for(self, role_id: int) -> frozenset[str]:
        """Return the permission names of the role, or an empty set when it has none."""

    @abstractmethod
    def overridable_permissions_for(self, role_id: int) -> frozenset[str]:
        """Return the permission names of the role whose RolePermission row has
        overridable = true. Always a subset of permissions_for(role_id). Empty
        set for a role with no overridable permissions (requirement 11.5)."""
```

A new method, rather than changing `permissions_for`'s return shape (e.g. to `dict[str, bool]`), is the simplest change that satisfies requirement 11.5 ("expose... the Overridable flag... through a port associated with the RoleRepository") while keeping its blast radius to exactly the one caller that needs it (`OverrideDeniedPermissionsUseCase`): changing `permissions_for`'s return type would force every existing caller (`ListEmployeesUseCase`'s Permission_Map builder, `LoginUseCase`'s `role_permissions - denied`, every `FakeRoleRepository`-based test) to change for a fact only the override path needs.

`PostgresRoleRepository.overridable_permissions_for`:

```python
def overridable_permissions_for(self, role_id: int) -> frozenset[str]:
    with self._pool.connection() as conn:
        rows = conn.execute(
            """
            SELECT p.name
            FROM RolePermission rp
            JOIN Permission p ON p.uniqueId = rp.permission_id
            WHERE rp.role_id = %s AND rp.overridable
            """,
            (role_id,),
        ).fetchall()
    return frozenset(row[0] for row in rows)
```

`FakeRoleRepository.overridable_permissions_for` (`tests/fakes.py`), extending the existing `ROLE_IDS`/`DEFAULT_PERMISSIONS` module-level tables with a third table rather than changing either existing one, so every existing test that builds a `FakeRoleRepository()` with no arguments keeps working unchanged:

```python
DEFAULT_OVERRIDABLE_PERMISSIONS = {
    RoleName.COORDINATOR: frozenset({
        "read.attendance.local", "write.attendance.local",
        "write.incident.local", "write.capacitation.local",
    }),
}

class FakeRoleRepository(RoleRepository):
    ...
    def overridable_permissions_for(self, role_id: int) -> frozenset[str]:
        role = self.find_by_id(role_id)
        if role is None:
            return frozenset()
        return DEFAULT_OVERRIDABLE_PERMISSIONS.get(role.name, frozenset())
```

### Domain policy: data-driven deniability, replacing the hardcoded check

A new pure function is added to `src/domain/policies/access_policy.py`, next to `require_permission_write`, following the file's convention of composing already-known values rather than performing I/O:

```python
def permissions_not_overridable(
    permission_names: frozenset[str], overridable_permissions: frozenset[str]
) -> frozenset[str]:
    """Requirement 12.1, 12.3: the subset of permission_names that is not
    Overridable. Pure set difference — the caller has already fetched
    overridable_permissions for the target's specific role_id via
    RoleRepository.overridable_permissions_for(role_id), the same way
    require_site takes an already-resolved target_subsidiary_id instead of
    fetching it itself. Empty result means every submitted name is deniable."""
    return frozenset(permission_names) - overridable_permissions
```

Requirement 12.3 describes the function as taking "a role id and a set of permission names"; here the role id is consumed one step earlier, when `OverrideDeniedPermissionsUseCase` calls `self._roles.overridable_permissions_for(view.employee.role_id)` — the policy function itself stays role-id-agnostic and side-effect-free, consistent with every other function in `access_policy.py` (none of them take a repository or perform a query; `require_site` takes `target_subsidiary_id`, not a `Repository`, for the same reason).

`OverrideDeniedPermissionsUseCase.execute` step 5 (requirement 12.5: after confirming membership in `Role_Permissions`, before replacing the Denied_Set) changes from:

```python
if Permission.WRITE_ATTENDANCE_LOCAL in submitted:
    raise PermissionNotDeniableError(
        f"{Permission.WRITE_ATTENDANCE_LOCAL} is not deniable"
    )
```

to:

```python
overridable = self._roles.overridable_permissions_for(view.employee.role_id)
not_overridable = sorted(permissions_not_overridable(frozenset(submitted), overridable))
if not_overridable:
    raise PermissionNotDeniableError(
        f"permission(s) not overridable for this role: {', '.join(not_overridable)}"
    )
```

This removes the only permission-name literal from the use case (requirement 12.8) and makes the deniable set exactly `overridable_permissions_for(Coordinator role id)` — the four names of requirement 11.3 — rather than "every Role_Permission except `write.attendance.local`" (requirement 12.6). The updated validation order inside `execute` is unchanged in shape, only step 5's last check is replaced:

1. Caller authorization, scope-independent part (6.1, 6.2).
2. Target existence and active status (6.7, 6.8).
3. Site match (6.3-6.6, 6.10).
4. Target role and self-change (7.1, 7.5).
5. Submitted permission names: unknown-name check (7.2) → Role_Permissions membership check (7.3) → **overridability check (12.1, 12.2, 12.5)**, replacing the old `write.attendance.local` literal check (12.6, 12.8).
6. Deduplicate (7.9) and replace the Denied_Set.

### Error handling: reusing `PermissionNotDeniableError`

`PermissionNotDeniableError` is reused for the "not overridable" case (requirement 12.7) rather than introducing a new exception type, because it is semantically the same outcome as before — "this permission cannot be put in this Coordinator's Deny_Override" — now driven by the `overridable` column instead of a hardcoded name; the HTTP mapping (400, `INVALID_REQUEST`) and the existing `_ERROR_MAP` row are unchanged, so no new table row is needed. Only the message text changes, from naming `write.attendance.local` specifically to naming whichever submitted permission(s) are not overridable for the Target's role:

> `permission(s) not overridable for this role: <name>[, <name>...]`

A single `PermissionNotDeniableError` type continues to cover both the "outside the Role_Permissions" case (7.3) and the "not overridable" case (12.2) — the two checks raise the same exception type with different messages, consistent with requirement 12.7 ("every rejection for lack of Overridable continues to raise one uniform error type") and requirement 7.6/12's shared "leave everything unchanged" contract. No change to the *application-layer* error mapping (`_ERROR_MAP`, `PermissionNotDeniableError`) is needed for the overridability check itself: it is an application-layer check, not a database trigger (unlike the Coordinator-only/role-baseline-only invariants of migration `018`), because `overridable` is read-only data consulted before the write, not an invariant enforced on every write path.

This amendment does, however, make one mapping in `pg_errors.py`'s `_TRIGGER_MESSAGES` tuple (task 4.2, migration `018`) unreachable: the `("cannot be denied", "This permission cannot be denied.")` entry existed only to translate the `check_violation` raised by `check_employee_denied_permission()`'s old `write.attendance.local` branch, and migration `019`'s `CREATE OR REPLACE FUNCTION` (Schema, above) removes that branch entirely — no code path can raise that `check_violation` message anymore. `translate()` in `pg_errors.py` falls through `_TRIGGER_MESSAGES` as an ordered sequence of fragment checks with no exhaustiveness requirement, so an entry that no longer matches anything is dead but harmless: it costs one tuple entry and one string comparison per `CheckViolation` that reaches that point, and cannot misfire because no trigger emits that fragment anymore. This design leaves the entry in place rather than deleting it, since removing dead-but-harmless code in `pg_errors.py` is out of scope for this amendment and not needed to satisfy any requirement of 10-13; a future cleanup may remove it together with any other stale `_TRIGGER_MESSAGES` entries.

### `Permission.title`/`description` exposure

Neither `title` nor `description` is added to any HTTP response in this amendment. Requirements 10-13 describe them only as catalogue metadata (`RBAC_Document`, requirement 10.6) and do not ask for a new field on the employee list, the login profile, or the override response — `GET /employee`'s `permissions` map, the login token/profile's `permissions` list, and the override endpoint's response (`Design` above, HTTP contract) all continue to key permissions by `name` only. `PermissionMap` (`dict[str, bool]`) is unchanged. If a future spec needs these fields in an API response (e.g. a catalogue endpoint for the mobile app), that is a new requirement, not implied by Requirements 10-13 as written; this design adds no speculative endpoint or DTO field for them.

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

*Amended by Requirement 12: the deniable universe is no longer "`Role_Permissions` minus the Non_Deniable_Permission" — Requirement 12.6 supersedes that rule and fixes the deniable universe, for the Coordinator role, to exactly the `Overridable_Coordinator_Permission` values. The property below is restated to draw from `overridable_permissions_for(role_id)` so the round-trip claim stays accurate; this is a necessary consequence of 12.6 and should be reflected in tasks.md's mapping for this property.*

For all sets of permissions drawn from the Overridable_Coordinator_Permission values returned by `overridable_permissions_for(role_id)` for a Coordinator's role, submitted as a list that may repeat entries, replacing the Denied_Set with that list and immediately reading it back yields exactly the deduplicated submitted set, including the empty set.

**Validates: Requirements 5.2, 5.3, 5.9, 12.4, 12.6**

### Property 6: Replacing with the current set is a no-op

For all current Denied_Sets and any submission equal to that set, calling `replace` again creates no new `RecordMetadata` row, writes no `EmployeeChange` row, and leaves `Last_Change_At` unchanged.

**Validates: Requirements 5.4, 8.3**

### Property 7: Newly created denies are audited to the caller

For all overrides that add at least one permission not previously in the Denied_Set, every newly created row's audit metadata records the caller's employee id as `created_by`, for any caller id and any newly denied permission.

**Validates: Requirements 5.6**

### Property 8: Invalid submissions are rejected and change nothing

*Amended by Requirement 12: the "Non_Deniable_Permission" condition below is superseded by "not Overridable for the Target's role" — see Property 12 for the data-driven restatement of the old criterion 7.4.*

For all submissions where at least one of the following holds — an unknown permission name, a permission outside the Coordinator's `Role_Permissions`, a permission that is not Overridable for the Target's role, a target that is not a Coordinator, or a caller equal to the target — `OverrideDeniedPermissionsUseCase` raises a validation error naming the offending condition and leaves the target's Denied_Set and `Last_Change_At` unchanged.

**Validates: Requirements 7.1, 7.2, 7.3, 7.5, 7.6, 12.2**

### Property 9: Only the earliest failing check is ever reported

For all commands that simultaneously violate two or more checks from the ordered list (1. caller authorization, 2. target existence, 3. target role and self-change, 4. submitted permissions), the error raised is always the one belonging to the earliest-violated stage, never a later one.

**Validates: Requirements 7.7**

### Property 10: Token invalidation matches truncated-second comparison exactly

For all pairs of a token issue time and an employee's `Last_Change_At`, `AuthenticateUseCase` rejects the token because of a change if and only if `Last_Change_At` truncated to whole seconds is strictly later than the issue time truncated to whole seconds; equal truncated seconds never reject.

**Validates: Requirements 8.4, 8.5, 8.10**

### Property 11: An override touches only its target

For all overrides on a target employee, by any caller, no `EmployeeDeniedPermission`, `RecordMetadata`, or `EmployeeChange` row belonging to any employee other than the target is created or modified.

**Validates: Requirements 8.6, 8.8**

### Property 12: A submitted permission is accepted iff it is Overridable for the Target's role

For all roles, all sets of permission names that are a subset of that role's `Role_Permissions`, and all possible Overridable flags on each of that role's `RolePermission` rows, `permissions_not_overridable(submitted, overridable_permissions_for(role_id))` is empty if and only if every submitted permission's `RolePermission` row for that role has `overridable = true`; whenever it is non-empty, it names exactly the submitted permissions whose row has `overridable = false`, and `OverrideDeniedPermissionsUseCase` rejects the request if and only if this set is non-empty. This holds regardless of which permission names happen to be Overridable, so the rule is correct for any future change to the Overridable flags and not only for the four Coordinator permissions named in Requirement 11.3.

**Validates: Requirements 12.1, 12.2, 12.4, 12.6, 12.8**

## Error Handling

The feature introduces no new HTTP status codes or envelope shape; it reuses `src/infrastructure/controllers/http_common.py`'s `_ERROR_MAP` and `respond()`/`map_error()` pattern. New `ApplicationError` subclasses are added to `src/application/errors.py`, each mapped in `_ERROR_MAP`:

| New exception | HTTP | `error.code` | Raised when |
|---|---|---|---|
| `TargetRoleNotSupportedError(InvalidCommandError)` | 400 | `INVALID_REQUEST` | Target is not a Coordinator (7.1) |
| `UnknownPermissionError(InvalidCommandError)` | 400 | `INVALID_REQUEST` | Submitted name is not in the permission catalogue (7.2) |
| `PermissionNotDeniableError(InvalidCommandError)` | 400 | `INVALID_REQUEST` | Submitted permission is outside the Coordinator baseline (7.3), or is not Overridable for the Coordinator role (12.1, 12.2 — supersedes the old "is `write.attendance.local`" rule of 7.4) |
| `SelfPermissionChangeError(InvalidCommandError)` | 400 | `INVALID_REQUEST` | Caller id equals target id (7.5) |

All four extend the existing `InvalidCommandError` so they fall through the existing `(InvalidCommandError, 400, "INVALID_REQUEST")` row in `_ERROR_MAP` without a new row, and each carries a message naming the offending field or permission, consistent with `InvalidCommandError`'s existing contract elsewhere in the codebase. `AccessDeniedError` (403) and `EmployeeNotFoundError` (404) are reused unchanged for requirements 6.1-6.2, 6.5, 6.7-6.8 — no new error types needed there, so the uniform "access denied" message (which deliberately reveals nothing about the target, per `access_policy._denied()`) is preserved.

`DeniedPermissionRepository` failures: `PostgresDeniedPermissionRepository` wraps its writes in the existing `try/except psycopg.errors.IntegrityError: raise translate(exc)` pattern. The `check_employee_denied_permission()` trigger's `check_violation` is added to `pg_errors.py`'s `_TRIGGER_MESSAGES` tuple (message fragment → a fixed, non-leaking text), the same way `trg_employee_room` and `trg_role_alias_check` are handled today. A `denied_for`/`denied_for_many` failure during login (requirement 3.6) is **not** caught by `LoginUseCase` — it propagates past `respond()` to `map_error()`'s fallback branch, which logs the exception and returns `500 INTERNAL_ERROR` without exposing details, satisfying "reject the login... indicating that the service failed" without inventing a new error path that could be mistaken for an authentication failure (401) and without ever reaching `self._tokens.issue(...)`.

`_parse_bool` in `employee_http.py` currently maps anything other than the literal strings `"true"`/`"false"` to `True` (silently defaulting), which conflicts with requirement 4.16 ("reject the request with a validation error" for an invalid `withPermissions` value). This design changes `_parse_bool` to raise `InvalidCommandError` for any non-`None`, non-`"true"`, non-`"false"` string, which `respond()` already maps to `400 INVALID_REQUEST`. This only affects the new `withPermissions` parameter's validation path going forward; the existing `active` query parameter, which also uses `_parse_bool`, becomes stricter in the same way — this is flagged here because it is a small, deliberate behavior change to shared code, not a regression: today a typo like `active=yes` silently means "true" (hiding terminated employees) rather than failing loudly, and the stricter behavior is strictly safer for callers of both parameters.

## Testing Strategy

**Property tests** (Hypothesis, already a dependency — `requirements.txt:10`, `hypothesis==6.152.9`) implement the twelve Correctness Properties above as pure, mock/fake-backed tests, following the existing style in `tests/domain/policies/test_access_policy_properties.py` (principal builders from `tests/fakes.py`, `@given` with `st.sets`/`st.sampled_from`/`st.integers`, no real database). Each new in-memory fake needed for these tests (`FakeDeniedPermissionRepository`, recording calls and backing store) is added to `tests/fakes.py` next to `FakeRoleRepository`/`FakeManagerQuery`, following their existing call-recording convention. Each test:
- runs a minimum of 100 iterations (Hypothesis default `max_examples=100` or an explicit `@settings(max_examples=100)`),
- is tagged in a docstring with **Feature: coordinator-permission-overrides, Property N: \<property text\>**, matching the `"""**Validates: Requirements ...**"""` convention already used in `test_access_policy_properties.py`.

Suggested placement, mirroring the existing test tree:
- Property 1 → `tests/application/session/login/test_effective_permissions_properties.py` and/or `tests/domain/models/test_permission_map_properties.py` (shared builder function used by both Login and List/Override).
- Property 2 → `tests/domain/policies/test_access_policy_properties.py` (extends the existing file with `require_permission_read`/`require_permission_write`).
- Properties 3, 4 → `tests/application/employee/list/test_list_with_permissions_properties.py`.
- Properties 5, 6, 7, 8, 9 → `tests/application/employee/permission/override/test_override_properties.py`.
- Property 10 → `tests/application/session/authenticate/test_invalidation_properties.py`.
- Property 11 → folded into the override property test file (asserts on the fake repository's full call log, not just the target's final state).
- Property 12 → `tests/domain/policies/test_access_policy_properties.py` for the pure `permissions_not_overridable` function (any role's `Role_Permissions` as the universe, any subset as `overridable_permissions`, any subset of `Role_Permissions` as the submission — Hypothesis `st.sets` over a small alphabet of permission-name strings, no Postgres), plus one assertion in the override property test file that `OverrideDeniedPermissionsUseCase` rejects if and only if `permissions_not_overridable(...)` is non-empty, using `FakeRoleRepository.overridable_permissions_for`.

**Unit (example-based) tests** cover scenarios that are single fixed scenarios rather than wide input spaces, following the existing style in `tests/application/employee/terminate` and `tests/application/employee/update`:
- 3.6: `denied_permissions.denied_for` raising during login does not fall back to `role_permissions` and does not call `tokens.issue`.
- 6.7, 6.8: override on a nonexistent or terminated target raises `EmployeeNotFoundError`, no repository write occurs.
- 7.1: parametrized over the three non-Coordinator roles (Employee, Manager, Director) as target.
- 4.1, 4.15, 4.16: controller/route tests for the `withPermissions` query parameter (absent, `"true"`, `"false"`, an invalid string) mirroring `tests/infrastructure/http/test_http_common.py`'s style.
- 2.1-2.5, 2.7-2.9: a seed/data test asserting the migration inserts exactly the two new permissions and assigns them to exactly Manager and Director (reading `RolePermission` through a test connection, or a lightweight assertion against the migration SQL content, consistent with how this repository already has no migration-level tests in `api/` — see note below), plus a documentation presence check if the project has one (none currently exists; this design does not add one).
- 12.7: one unit test asserting the "outside Role_Permissions" case (7.3) and the "not Overridable" case (12.2) both raise `PermissionNotDeniableError`, with different messages.

**Integration tests** (this repository's `api/` CI explicitly has none against a real database — `.github/workflows/ci.yml`: *"This repository has no tests that need a database or another service. Those live in estancias-integration."* — so these are scoped to that sibling test suite, not `api/tests/`):
- 1.2-1.5: inserting a duplicate pair, a non-Coordinator employee, a permission outside the role's baseline, and a dangling foreign key, each rejected by the migration's constraints/trigger.
- 1.7, 1.8: a role change away from Coordinator deletes all `EmployeeDeniedPermission` rows in the same transaction; deleting an employee cascades.
- 5.7, 5.8, 8.1, 8.2: a forced mid-transaction failure during `replace()` leaves both the Denied_Set and `EmployeeChange` unchanged; a successful replace writes both in one transaction.
- 5.10: two concurrent override requests for the same target serialize, and the stored Denied_Set equals exactly one of the two submitted sets.
- 8.7: an end-to-end login → override → re-login → authenticate flow, confirming the new token is accepted and carries the new Effective_Permissions.
- 10.4, 13.3: after running migration `019` against a freshly migrated database, every `Permission` row has non-null `title` and `description`, and every `RolePermission` row has a non-null `overridable`.
- 11.3, 13.4: after migration `019`, `overridable = true` holds for exactly the four `(Coordinator, read.attendance.local|write.attendance.local|write.incident.local|write.capacitation.local)` rows and for no other row.
- 13.6: running migration `019` against a database whose `Permission` table is missing one of the four named permissions aborts the migration (transaction rolled back, no column added) rather than completing with fewer than four overridable rows.

**Dual coverage rationale**: the twelve properties exercise the universal rules (gating, computation, ordering, round-trips) across generated inputs; the unit and integration tests pin down the specific scenarios — DB constraints, transactions, concurrency, and wiring — that are either not pure functions or too costly to repeat 100+ times, per the PBT applicability guidance in this workflow.
