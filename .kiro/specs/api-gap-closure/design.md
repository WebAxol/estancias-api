# Design Document

Feature: API gap closure (`api-gap-closure`). Requirements: `requirements.md` in this folder (R1 to R23). Database: `db/migrations/001` to `013`, plus `014` defined here.

## Overview

The work has three layers of change:

1. **An authentication and authorization foundation** that every endpoint goes through. Today each use case repeats an expiry and revocation check and none checks permissions. After this change, a controller authenticates once per request with `AuthenticateUseCase`, which returns a `Principal`. Every command carries that `Principal`, and every use case authorizes with one domain policy, `AccessPolicy`.
2. **Schema alignment.** The domain models and Postgres adapters catch up with migrations `005` to `013`: personnel type, hire and termination, work date in the site's time zone, attendance reasons and snapshots, `client_uuid`, incident site and description, course site and dates, role aliases, revoked tokens, privacy and ARCO.
3. **New features** on top: self check-in and check-out, staffing coverage, history, the Director dashboard, offline sync, reports and CSV, course monitoring, coordinator overview, role aliases, privacy and ARCO, login throttling and pagination.

The architecture rules in `.kiro/steering/` stay as they are: dependencies point inward, there is one command and one use case per operation, ports are defined in `domain/ports`, and all wiring happens in `main.py`. The one convention added is described in "Authentication as a use case" below.

### Design decisions

| # | Decision | Reason | Alternative rejected |
|---|---|---|---|
| D1 | Controllers call `AuthenticateUseCase` first, then the operation's use case with a `Principal` in the command. | Authentication happens once per request (R1.3), including `POST /sync` with 500 items. Use cases lose their `RevokedTokenCache` and `Clock` checks. | Keep the check in every use case: duplicated, and costs one session query per sync item. FastAPI dependency: puts application logic in the framework layer. |
| D2 | Authorization is a pure domain policy (`AccessPolicy`) that reads only the `Principal`. | Testable without fakes. A single table of rules (requirements 3.2 to 3.4). | Middleware keyed by route: cannot see the target employee's site or room. |
| D3 | Role-specific behaviour uses the role name from the token (`Coordinator`, `Manager`, ...), not only permissions. | Coordinator and Manager hold the same attendance permissions but see different rows (RBAC Q1). | New permissions per room scope: more permissions to keep in sync for a single difference. |
| D4 | PostgreSQL becomes required. `Memory*` adapters in `src/infrastructure/repository` are deleted. Use case tests keep using `tests/fakes.py`. | Coverage, reports, turnover and sync depend on SQL aggregates, triggers and unique indexes that an in-memory copy would only imitate. | Keep the memory mode: doubles the adapter work and gives false confidence about integrity rules. |
| D5 | Each write use case calls exactly one repository write method, which runs in one transaction. No unit-of-work port. | Meets R18.3 with the current pattern (`with pool.connection()` is one transaction). | Unit of work port: more code for no use case that needs two repositories in one transaction. |
| D6 | Reads that aggregate (coverage, history, reports, coordinator overview) go through read-model ports (`*Query`) that return read-model dataclasses. Writes keep using entity repositories. | Lets one SQL statement answer each list (R22.2) without bending the entity repositories. | Load entities and aggregate in Python: one query per row and slow for 60 sites. |
| D7 | `POST /sync` is orchestrated by its controller, which calls the same single-record use cases per item and maps errors per item. | Same permission and scope rules as the single endpoints by construction (R12.4). Use cases must not call other use cases. | A `SyncUseCase` that reimplements the rules. |
| D8 | CSV is produced in the infrastructure layer from iterators of read-model rows, streamed from a server-side cursor. | Use cases stay free of serialization. Memory stays flat (R14.5). | Building CSV in the use case. |
| D9 | The API computes `work_date` itself (from `occurred_at` and the site's time zone) and passes it to the insert. The database trigger only fills it when it is omitted. | The API needs the same value for its own checks and responses. Both use the same IANA zone. | Rely only on the trigger: the API would have to re-read every row to learn its date. |
| D10 | Token invalidation after a role, site, room or termination change compares `max(EmployeeChange.changed_at)` with the token's `iat`, at one-second precision. | One indexed query, already needed to load the caller's room (R1.4). | A token version column on Employee: needs another migration and code on every write. |

## Architecture

### Request flow

```mermaid
sequenceDiagram
    participant C as Controller
    participant A as AuthenticateUseCase
    participant U as Operation use case
    participant P as AccessPolicy (domain)
    participant R as Repository / Query port
    C->>A: AuthenticateCommand(access_token)
    A->>A: TokenIssuer.verify (signature, expiry)
    A->>R: RevokedTokenCache.is_revoked(jti)
    A->>R: EmployeeRepository.find_session_state(sub)
    A-->>C: Principal
    C->>U: XCommand(principal, fields)
    U->>P: authorize / resolve scope
    P-->>U: Scope or AccessDeniedError
    U->>R: read or write within the scope
    U-->>C: domain model or read model
    C-->>C: build JSON envelope or CSV stream
```

Failures and their HTTP status, in check order (R1.2):

| Step | Failure | HTTP |
|---|---|---|
| Header parsing, `TokenIssuer.verify` | missing header, bad signature, expired, token without `permissions` claim | 401 |
| `RevokedTokenCache.is_revoked` | logged out | 401 |
| `find_session_state` | caller deleted or terminated, or changed after `iat` (D10) | 401 |
| `AccessPolicy` | permission missing, or scope violation | 403 |
| Use case lookups | target missing | 404 |
| Domain rules and constraints | conflict or invalid state | 409 or 400 |

### Authentication as a use case

`AuthenticateUseCase` (`application/session/authenticate/`) is the only use case a controller may call together with another one in the same request. This is added to `.kiro/steering/usecase-and-command.md` as an explicit exception. Commands of protected operations take `principal: Principal` instead of `session: Session`, so a command cannot be built without authentication.

### Module layout

New and changed packages. Existing names stay where they are.

```
src/domain/
  models/
    principal.py            Principal, RoleName
    access.py               Scope (AllSites | Site), Permission
    employee.py             + personnel_type_id, hired_at, terminated_at, termination_reason
    employee_view.py        EmployeeView (employee + role_name + role_alias), EmployeeSessionState
    employee_attendance.py  + work_date, occurred_at, room_id, schedule_id, reason, client_uuid
    incident.py             + subsidiary_id, occurred_at, description, client_uuid
    capacitation.py         + subsidiary_id, starts_at, due_at
    employee_capacitation.py + due_at, overdue()
    subsidiary.py           Subsidiary (id, name, timezone), Room
    coverage.py             RoomCoverage, SiteCoverage
    reports.py              TurnoverRow, AttendanceReportRow, AbsenceRow, IncidentReportRow, PersonnelChangeRow
    role_alias.py           RoleAlias
    privacy.py              PrivacyNotice, ArcoRequest, ArcoRequestType, ArcoRequestStatus
    paging.py               Page, PageResult
  policies/
    access_policy.py        the authorization rules (requirements 3.2 to 3.4)
    attendance_policy.py    + arrival_status, can_exit
    work_calendar.py        work_date, local_time
    sync_window.py          accepts_occurred_at
    login_throttle.py       is_locked
  ports/                    see "Ports" below
src/application/
  session/{login,logout,authenticate,profile}
  employee/{register,list,get,update,terminate,reinstate}
  employee/password/change
  employee/schedule/read
  catalog/list
  subsidiary/list
  subsidiary/rooms/{list,create,update}
  attendance/{record,list,exit,history,coverage}
  attendance/me/{arrive,exit,list}
  incident/{record,list}
  coordinator/{list,incidents}
  report/{turnover,attendance,absences,incidents,personnel_changes}
  capacitation/{create,list,get,assign}
  capacitation/assignment/list
  capacitation/me/{list,get,complete}
  role_alias/{list,set,delete}
  privacy/{notice,accept}
  arco/{create,list_mine,list,resolve}
src/infrastructure/
  repository/postgres_*.py  one adapter per port
  repository/pg_errors.py   constraint name -> application error
  tokens/postgres_revoked_token_cache.py
  controllers/*_http.py     one controller per area, plus sync_http.py
  controllers/csv_stream.py CSV encoder with formula-injection guard
  routes/*.py
```

The empty scaffolds `employee/room/transfer` and `employee/schedule/edit` are deleted. `PATCH /employee/{id}` (`employee/update`) covers both. The other scaffolds are filled in at the paths listed above.

## Components and Interfaces

### 1. Principal and token (R1, R2)

```python
# domain/models/principal.py
class RoleName(Enum):          # values match Role.name in db/migrations/002
    EMPLOYEE = "Employee"
    COORDINATOR = "Coordinator"
    MANAGER = "Manager"
    DIRECTOR = "Director"

@dataclass(frozen=True)
class Session:                 # what the token says (extended)
    employee_id: int
    role_id: int
    role_name: RoleName
    subsidiary_id: int | None  # None for the Director (claim omitted)
    permissions: frozenset[str]
    token_id: str
    issued_at: datetime
    expires_at: datetime

@dataclass(frozen=True)
class Principal:               # session confirmed against the database
    session: Session
    room_id: int | None        # current room, from find_session_state
    def has(self, permission: str) -> bool
    # shortcuts: employee_id, role_name, subsidiary_id, permissions
```

`JwtTokenIssuer` claims become: `sub`, `jti`, `role` (role id, kept for compatibility), `role_name`, `subsidiary` (omitted for the Director), `permissions`, `iat`, `exp`. `issue()` takes a `TokenClaims` value object (employee id, role id, role name, subsidiary id, permissions). `verify()` raises `InvalidTokenError` when `permissions` or `role_name` is missing. Tokens issued before this change are therefore rejected and users log in again.

`AuthenticateUseCase.execute(AuthenticateCommand(access_token))`:

1. `TokenIssuer.verify(access_token)`, which yields a `Session`.
2. `RevokedTokenCache.is_revoked(jti)`, and `AuthenticationError` when it is.
3. `EmployeeRepository.find_session_state(employee_id)` returns an `EmployeeSessionState(room_id, subsidiary_id, terminated_at, last_change_at)` or `None`.
4. Raise `AuthenticationError` when the state is `None`, when `terminated_at` is set, or when `floor(last_change_at) > issued_at` (D10). The HIRED row written at registration is older than any login, so it never triggers this.
5. Return `Principal(session, room_id)`.

SQL for step 3 (one round trip, uses `ix_employee_change_employee`):

```sql
SELECT e.room_id, e.subsidiary_id, e.terminated_at,
       (SELECT max(c.changed_at) FROM EmployeeChange c WHERE c.employee_id = e.id)
FROM Employee e WHERE e.id = %s
```

### 2. AccessPolicy (R1, requirements 3.2 to 3.4)

All functions are pure and raise `AccessDeniedError` (a `DomainError`, mapped to 403). Permission strings are constants in `domain/models/access.py` so a typo fails at import time.

```python
@dataclass(frozen=True)
class Scope:
    subsidiary_id: int | None          # None = all sites
    room_id: int | None = None         # set only for room-scoped attendance
    include_foundation: bool = False   # courses: also site 0

def require(principal, permission) -> None
    """AccessDeniedError when the principal lacks the permission."""

def resolve_scope(principal, domain, requested_subsidiary_id=None, capability="read") -> Scope
    """Requirement 3.2. Global wins over local. With local only, a request for
    another site raises AccessDeniedError. Neither raises AccessDeniedError.
    Checking that a requested site exists is the use case's job (404)."""

def require_site(principal, domain, capability, target_subsidiary_id) -> None
    """Requirement 3.4. For writes on a target that has a site."""

def attendance_scope(principal, requested_subsidiary_id, requested_room_id) -> Scope
    """resolve_scope for attendance, plus room rules:
    Coordinator -> own room only (no room: AccessDeniedError; another room requested: AccessDeniedError).
    Manager     -> own site, optional room of that site.
    Director    -> any site, optional room."""

def require_group_attendance(principal) -> None
    """write.attendance.local and role Coordinator or Manager (R7.5)."""

def require_attendance_target(principal, target: Employee) -> None
    """Target in the caller's site; for a Coordinator, also in the caller's room."""

def require_assignable_role(principal, role_name, target_subsidiary_id) -> None
    """write.employee.global: any role, any site.
    write.employee.local: role Employee or Coordinator, own site only."""

def require_manageable(principal, target: EmployeeView) -> None
    """Update, terminate and reinstate: same rule applied to the target's current role and site."""

def course_scope(principal, requested_subsidiary_id) -> Scope
    """resolve_scope for read.capacitation, with include_foundation=True for local callers."""

def require_course_target(principal, course_subsidiary_id) -> None
    """Assign: course of the caller's site, or Foundation-wide (site 0)."""
```

Use cases call the policy before any lookup that could reveal a target (R1.5). The order is: permission, then requested scope, then target lookup (404), then the target's site or room (403).

### 3. Ports

New ports go in `domain/ports/`, one per file. Methods that already exist keep their names. "Page" means `Page(limit, offset)`, and list methods return `PageResult(items, total)`.

| Port | Methods |
|---|---|
| `TokenIssuer` (changed) | `issue(claims: TokenClaims) -> IssuedSession`, `verify(token) -> Session` |
| `RevokedTokenCache` (changed) | `revoke(token_id, employee_id, expires_at)`, `is_revoked(token_id)` |
| `EmployeeRepository` (changed) | `find_by_email`, `find_by_id`, `find_view(id) -> EmployeeView`, `find_session_state(id)`, `list_by_ids(ids)`, `list_views(filter: EmployeeFilter, page)`, `save(employee, actor_id)`, `update(employee, actor_id)`, `update_password(id, hash)` |
| `RoleRepository` (new) | `find_by_id(id) -> Role`, `permissions_for(role_id) -> frozenset[str]` |
| `CatalogQuery` (new) | `list(kind: CatalogKind) -> list[CatalogItem]`, where the kind is roles, personnel types or incident types |
| `ScheduleRepository` (new) | `find_by_id(id) -> Schedule`, `list_all()` |
| `SubsidiaryRepository` (new) | `find_by_id`, `list(scope)`, `find_room(id)`, `list_rooms(scope) -> list[RoomView]`, `save_room(room, actor_id)`, `update_room(room, actor_id)` |
| `AttendanceRepository` (changed) | `list_by_employees_on_day(ids, work_date)`, `find_by_client_uuids(uuids)`, `save_all(entries)` |
| `AttendanceQuery` (new) | `day_sheet(scope, work_date or None) -> list[RoomSheet]`, `history(filter, page)`, `coverage(scope, work_date or None) -> list[SiteCounts]` |
| `IncidentRepository` (changed) | `find_by_client_uuid`, `save` |
| `IncidentQuery` (new) | `list(filter: IncidentFilter, page) -> PageResult[IncidentView]` |
| `IncidentTypeRepository` | `find_by_id` (unchanged) |
| `CoordinatorQuery` (new) | `list(scope, page) -> PageResult[CoordinatorSummary]` |
| `ReportQuery` (new) | `turnover(scope, from, to) -> list[TurnoverCounts]`, and `attendance`, `absences`, `incidents`, `personnel_changes(scope, from, to) -> Iterator[row]` |
| `CapacitationRepository` (changed) | `find_by_id`, `save`, `list(scope) -> list[CapacitationView]` (creator name joined) |
| `EmployeeCapacitationRepository` (changed) | `find_pending`, `find_by_id`, `save`, `complete(id, at)`, `list(filter, page) -> PageResult[AssignmentView]`, `list_for_employee(employee_id, pending_only)` |
| `RoleAliasRepository` (new) | `list(scope) -> list[RoleAlias]`, `upsert(alias, actor_id)`, `delete(subsidiary_id, role_id) -> bool` |
| `PrivacyRepository` (new) | `accept(employee_id, version, at) -> bool` (False when already accepted), `has_accepted(employee_id, version)` |
| `ArcoRequestRepository` (new) | `save`, `find_by_id`, `list_for_employee(id)`, `list(filter, page)`, `update(request)` |
| `LoginAttemptRepository` (new) | `record(email, at, succeeded)`, `recent_failures(email, since) -> int`, which counts failures after the last success and after `since` |

Every write method that touches `Employee` first runs `SELECT set_config('app.actor_id', %s, true)` inside its transaction (`SET LOCAL` does not accept bind parameters), so that the `EmployeeChange` trigger records who acted. `actor_id=None` (the bootstrap admin) skips it.

### 4. Use cases

Each row is one folder under `src/application/` with one command and one use case. "Policy" names the `AccessPolicy` calls, in order. Every command has a `principal` field except `login`, `authenticate` and `privacy/notice`.

#### Session and employees

| Use case | Command fields (besides principal) | Policy | Returns | Req |
|---|---|---|---|---|
| `session/login` (changed) | email, password | none, throttled | `IssuedSession` + `Profile` | R2 |
| `session/authenticate` (new) | access_token | none | `Principal` | R1 |
| `session/profile` (new) | none | none | `Profile` | R2.3 |
| `session/logout` (changed) | none | none | none | R3 |
| `employee/password/change` (new) | current_password, new_password | none (self) | none; revokes the token | R2.5 |
| `employee/schedule/read` (filled) | none | none (self) | `Schedule` or `None` | R4.9 |
| `employee/register` (changed) | name, email, password, role_id, personnel_type_id, room_id?, schedule_id?, subsidiary_id?, hired_at? | `require_assignable_role` | `EmployeeView` | R4.1 to R4.4 |
| `employee/list` (changed) | subsidiary_id?, room_id?, personnel_type_id?, role_id?, active, page | `resolve_scope("employee")` | `PageResult[EmployeeView]` | R4.5 |
| `employee/get` (new) | employee_id | `require(read.employee.*)`, then `require_site` on the target | `EmployeeView` | R4.6 |
| `employee/update` (new) | employee_id, name?, personnel_type_id?, room_id?, schedule_id?, role_id?, subsidiary_id? | `require_manageable`; plus `require_assignable_role` when the role or site changes | `EmployeeView` | R4.8 |
| `employee/terminate` (new) | employee_id, reason, date? | `require_manageable` | `EmployeeView` | R4, section 6 |
| `employee/reinstate` (new) | employee_id | `require_manageable` | `EmployeeView` | section 6 |
| `catalog/list` (new) | kind | none | `list[CatalogItem]` or `list[Schedule]` | R4.9, R10.6 |
| `subsidiary/list` (filled) | none | `resolve_scope("employee")` | `list[Subsidiary]` without site 0 | R5.1 |
| `subsidiary/rooms/list` (filled) | subsidiary_id? | `resolve_scope("employee")` | `list[RoomView]` | R5.2 |
| `subsidiary/rooms/create`, `update` (new) | subsidiary_id?, name, required_personal, room_id (update) | `require_site("employee", "write", site)` | `Room` | R5.3 |

Login sequence (R2.1, R2.2, R2.4, R20.2):

1. `LoginAttemptRepository.recent_failures(email, now - LOGIN_LOCK_MINUTES)`. When the count is at least `LOGIN_MAX_FAILURES`, raise `TooManyAttemptsError` (429) without checking the password. The attempt is not recorded, so the lock ends 15 minutes after the last counted failure.
2. Find the employee. When it is missing, verify against a fixed dummy bcrypt hash so that response time does not reveal whether the email exists.
3. On failure, record `succeeded=false` and raise `AuthenticationError`. A terminated employee counts as a failure and gets the same message.
4. On success, record `succeeded=true`, load `permissions_for(role_id)`, the role name and the alias, issue the token, and return the profile.

`Profile` = employee id, name, email, role id, role name, role alias, subsidiary id and name, room id, permissions, `privacy_notice_accepted` (for the configured version).

#### Attendance

| Use case | Command fields | Policy | Returns | Req |
|---|---|---|---|---|
| `attendance/me/arrive` (new) | occurred_at?, client_uuid? | `require(write.attendance.local)` | `ArrivalResult(entry, schedule_missing, duplicate)` | R6.1 to R6.3, R12 |
| `attendance/me/exit` (new) | occurred_at?, client_uuid? | `require(write.attendance.local)` | `EntryResult(entry, duplicate)` | R6.4, R12 |
| `attendance/me/list` (new) | date? | none (self) | `list[AttendanceEntry]` | R6.6 |
| `attendance/record` (changed) | records[employee_id, status, reason?, occurred_at?, client_uuid?] | `require_group_attendance`, then `require_attendance_target` for each | `BatchResult(entries, duplicates)` | R7, R12 |
| `attendance/exit` (new) | employee_ids, occurred_at?, client_uuid? (one per employee) | same as record | `BatchResult` | R6.5 |
| `attendance/list` (changed) | date?, subsidiary_id?, room_id? | `attendance_scope` | `list[RoomSheet]` | R8 |
| `attendance/history` (new) | from, to, employee_id?, status?, room_id?, subsidiary_id?, page | `attendance_scope` | `PageResult[AttendanceView]` | R9 |
| `attendance/coverage` (new) | date?, subsidiary_id? | `resolve_scope("attendance")` | `list[SiteCoverage]`, incomplete first | R11 |

Self arrival steps:

1. Load the caller and their subsidiary (`find_by_id`, `SubsidiaryRepository.find_by_id` for the time zone).
2. Set `occurred_at = command.occurred_at or clock.now()`, and check it with `sync_window.accepts_occurred_at(occurred_at, now)` (R12.5).
3. `work_date = work_calendar.work_date(occurred_at, tz)`.
4. When `client_uuid` is given, call `find_by_client_uuids`. A hit for the same employee and kind returns `duplicate=True` (HTTP 200). A hit for anything else raises `ClientUuidConflictError` (409).
5. Load the schedule and call `attendance_policy.arrival_status(local_time, schedule_day_or_none, grace)`, which returns `(ON_TIME or LATE, schedule_missing)`.
6. `save_all([entry])`. The adapter turns `ux_assistance_employee_day` into `AttendanceAlreadyRecordedError` (409) and `ux_assistance_client_uuid` into a re-read that returns the stored row as a duplicate.

Exit (self or group) also requires an arrival with status other than `ABSENT` on that work date (`attendance_policy.can_exit`), otherwise 409. A second `EXITED` hits `ux_assistance_employee_day_exit`, which also gives 409.

Group record steps (R7.8, no per-employee query): `list_by_ids(ids)` with one query, then run the policy on each target in memory, then `list_by_employees_on_day` once for the pre-check, then `save_all` in one transaction. When `client_uuid`s are present, existing ones are returned as duplicates and the rest are inserted all or nothing. The HTTP status is 201 when at least one entry is created, and 200 when all entries are duplicates.

`RoomSheet` = room (id, name, required_personal), its employees each with that day's entries, and `RoomCoverage`. `RoomCoverage` is computed in the domain from counts:

```python
@dataclass(frozen=True)
class RoomCoverage:
    required: int
    assigned: int
    absent: int
    present: int
    @property
    def available(self) -> int: return self.assigned - self.absent
    @property
    def below_minimum(self) -> bool: return self.required > 0 and self.available < self.required
```

`SiteCoverage` sums its rooms. It has `rooms_below_minimum` and `complete = rooms_below_minimum == 0`.

Coverage SQL (R11.3): one statement for all sites. It aggregates `Room`, active employees (`terminated_at IS NULL`, `room_id` = room) and `AssistanceRecord` on the work date. When the date is omitted, the work date is computed per site as `(now() AT TIME ZONE s.timezone)::date`. "Assigned" uses the current room assignment, which is a known limitation for past dates and is documented in `API.v1.md`.

#### Incidents, coordinators, reports

| Use case | Command fields | Policy | Returns | Req |
|---|---|---|---|---|
| `incident/record` (changed) | incident_type_id, employee_ids, description?, occurred_at?, client_uuid? | `require(write.incident.local)`, then `require_site` per employee (one `list_by_ids` query) | `IncidentResult(incident, duplicate)` | R10.2, R10.5 |
| `incident/list` (changed) | subsidiary_id?, registered_by?, employee_id?, incident_type_id?, from?, to?, page | `resolve_scope("incident")` | `PageResult[IncidentView]` | R10.3, R10.4 |
| `coordinator/list` (new) | subsidiary_id?, page | `resolve_scope("coordinator")` | `PageResult[CoordinatorSummary]` | R17.1 |
| `coordinator/incidents` (new) | coordinator_id, page | `require(read.coordinator.*)`, then `require_site` on the coordinator | `PageResult[IncidentView]` | R17.2 |
| `report/turnover` (new) | from?, to?, subsidiary_id? | `resolve_scope("report")` | `list[TurnoverRow]` | R13 |
| `report/attendance`, `absences`, `incidents`, `personnel_changes` (new) | from, to, subsidiary_id? | `resolve_scope("report")` | `Iterator[row]` | R14 |

Range rules are command preconditions: `to >= from`, 92 days at most for attendance, absences and history, and 24 months at most for turnover. Turnover defaults to the previous calendar month in UTC.

`TurnoverRow.turnover_rate = departures / ((headcount_start + headcount_end) / 2)`, or `None` when the average is 0. It is computed in the domain from `TurnoverCounts`.

Turnover SQL: `generate_series` over the months. Hires and departures come from `EmployeeChange` (`HIRED` on `to_subsidiary_id`, `EXEMPLEADO` on `from_subsidiary_id`). Headcount comes from `Employee.hired_at` and `terminated_at` with the current site. Absent days count `AssistanceRecord` rows with status `ABSENT`, joined to the employee's site.

#### Courses, aliases, privacy

| Use case | Command fields | Policy | Returns | Req |
|---|---|---|---|---|
| `capacitation/create` (changed) | name, description, starts_at?, due_at?, subsidiary_id? | `require_site("capacitation", "write", site)`; a global caller with no site gets site 0 | `Capacitation` | R15.1 to R15.3 |
| `capacitation/list` (changed) | subsidiary_id? | `course_scope` | `list[CapacitationView]` | R15.4 |
| `capacitation/get` (new) | capacitation_id | `course_scope`, then check that the course is in the scope | `CapacitationView` | R15.4 |
| `capacitation/assign` (changed) | capacitation_id, employee_id, due_at? | `require(write.employee_capacitation.local)`, `require_site` on the employee, `require_course_target` | `EmployeeCapacitation` | R15.5, R15.6 |
| `capacitation/assignment/list` (new) | capacitation_id?, employee_id?, is_pending?, overdue?, subsidiary_id?, page | `resolve_scope("employee_capacitation")` | `PageResult[AssignmentView]` | R15.7, R15.8 |
| `capacitation/me/list` (filled) | pending (default true) | none (self) | `list[AssignmentView]` | R16.1 |
| `capacitation/me/get` (new) | assignment_id | none; another employee's assignment gives 404 | `AssignmentView` | R16.2 |
| `capacitation/me/complete` (filled) | assignment_id | none (self) | `AssignmentView`; 409 when not pending | R16.3 |
| `role_alias/list` (new) | subsidiary_id? | Director: all or the requested site. Others: own site only | `list[RoleAlias]` | R17.5 |
| `role_alias/set` (new) | role_id, alias | `require(write.role_alias.local)`; role must be `aliasable` | `RoleAlias` | R17.3 |
| `role_alias/delete` (new) | role_id | same | none; 404 when there was none | R17.4 |
| `privacy/notice` (new) | none | public | `PrivacyNotice` from configuration | R19.1 |
| `privacy/accept` (new) | notice_version | none (self); version must equal the configured one | `accepted_now: bool` | R19.2 |
| `arco/create`, `arco/list_mine` (new) | request_type, description, or none | none (self) | `ArcoRequest`, `list[ArcoRequest]` | R19.3 |
| `arco/list` (new) | status?, request_type?, page | `require(read.arco_request.global)` | `PageResult[ArcoRequest]` | R19.4 |
| `arco/resolve` (new) | request_id, status, resolution_note | `require(write.arco_request.global)`; a closed request gives 409 | `ArcoRequest` | R19.5 |

`AssignmentView.overdue` is a property: pending, and the effective deadline (`assignment.due_at or course.due_at`) is before today. The `overdue` filter is applied in SQL with the same rule.

`role_alias` appears in every `EmployeeView` through a `LEFT JOIN RoleAlias ra ON ra.subsidiary_id = e.subsidiary_id AND ra.role_id = e.roleId` (R17.6).

### 5. Controllers and routes

- Each controller method follows the same steps: parse the request, call `AuthenticateUseCase`, build the command, call `execute`, and build the response inside `respond()`. Query strings that fail to parse are passed through unchanged, so the command rejects them with a message that names the field, as `_parse_optional_int` does today.
- Paths and permissions follow the endpoint inventory in `requirements.md` section 6. Path parameters are integers. `GET /incident/type` is declared before `GET /incident/{id}`.
- Every route declares its permission in `openapi_extra={"x-permission": "<permission or auth or public>"}`. A test checks that every registered route has the key (R23.5), and the value is published in the OpenAPI document.
- `PageResult` is serialized as `{"items": [...], "total": n, "limit": l, "offset": o}` under the resource key, for example `data.employees.items`.

#### `POST /sync` (D7)

`SyncController.sync(authorization, body)`:

1. Authenticate once.
2. Validate the envelope: `items` is an array of 1 to 500 objects, each with a known `type`, otherwise 400 for the whole request.
3. For each item, build the command of its single-record use case (`attendance` goes to `attendance/record` with one record, `attendance_self` to `attendance/me/arrive`, `attendance_exit` to `attendance/me/exit` or, with `employee_id`, to `attendance/exit`, and `incident` to `incident/record`). Call it inside its own `try`.
4. Map the outcome to `{"index": i, "client_uuid": ..., "status": "created" | "duplicate" | "rejected", "data": ... | "error": {"code", "message"}}` with the same error map as `respond()`.
5. Respond 200 with `{"results": [...]}`.

Each item runs in its own transaction, so a rejected item does not undo the others. `client_uuid` is required for every sync item, because without it a retried upload could create duplicates.

#### CSV (`controllers/csv_stream.py`, D8)

- `encode_rows(header, rows: Iterator[tuple]) -> Iterator[str]` uses `csv.writer` with `QUOTE_MINIMAL` and `lineterminator="\r\n"`. Dates are written as `isoformat()` and `None` as an empty field.
- The formula guard prefixes a cell with `'` when its text starts with `=`, `+`, `-`, `@`, a tab or a carriage return. Numbers are written as numbers and are never prefixed.
- The response is `StreamingResponse(media_type="text/csv; charset=utf-8")` with `Content-Disposition: attachment; filename="<kind>_<from>_<to>.csv"`. A UTF-8 BOM is written first so that Excel shows accents correctly.
- The query adapter iterates a named (server-side) psycopg cursor with `itersize=1000`. The connection is taken when iteration starts and released when the generator closes, including when the client disconnects.
- Authorization and parameter errors surface before streaming starts, because the use case validates and resolves the scope before it returns the iterator. The iterator is created lazily after those checks.

### 6. Persistent revocation and cleanup (R3)

`PostgresRevokedTokenCache` (in `infrastructure/tokens/`, next to the memory adapter it replaces):

- `revoke` runs `INSERT ... ON CONFLICT (jti) DO NOTHING`.
- `is_revoked` checks `SELECT 1 ... WHERE jti = %s AND expires_at > now()`.
- Cleanup: `revoke` and `LoginAttemptRepository.record` remember the last cleanup time in the adapter instance. When an hour has passed, they also delete `RevokedToken` rows past `expires_at` and `LoginAttempt` rows older than one day. No scheduler is needed.

### 7. Configuration

Read in `main.py` and passed down as constructor arguments.

| Variable | Default | Use |
|---|---|---|
| `JWT_SECRET` | required, 32 characters or more (R20.1) | token signing |
| `JWT_TTL_MINUTES` | 60 | token lifetime |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | required (D4) | database |
| `POSTGRES_HOST`, `POSTGRES_PORT`, `DB_POOL_MAX_SIZE` | `localhost`, 5432, 10 | database |
| `LATE_GRACE_MINUTES` | 10 | R6.1 |
| `LOGIN_MAX_FAILURES`, `LOGIN_LOCK_MINUTES` | 5, 15 | R2.4 |
| `SYNC_MAX_ITEMS`, `SYNC_MAX_AGE_DAYS`, `SYNC_MAX_SKEW_MINUTES` | 500, 7, 5 | R12.5, R12.6 |
| `PRIVACY_NOTICE_VERSION`, `PRIVACY_NOTICE_URL`, `PRIVACY_NOTICE_SUMMARY` | required | R19.1 |
| `BOOTSTRAP_ADMIN_*` | unchanged | first user |

## Data Models

### Domain models (changed and new)

```python
@dataclass(frozen=True)
class Employee:                       # + fields matching migration 006
    subsidiary_id: int
    role_id: int
    name: str
    email: str
    password_hash: str
    personnel_type_id: int = 0
    room_id: int | None = None
    schedule_id: int | None = None
    hired_at: date | None = None      # None = database default (today)
    terminated_at: date | None = None
    termination_reason: str | None = None
    id: int | None = None
    def terminate(self, on: date, reason: str) -> "Employee"   # InvalidEmployeeError if already terminated or on < hired_at
    def reinstate(self) -> "Employee"                          # InvalidEmployeeError if not terminated

@dataclass(frozen=True)
class EmployeeView:                   # read model for every employee response
    employee: Employee
    role_name: RoleName
    role_alias: str | None
    personnel_type_name: str

@dataclass(frozen=True)
class AttendanceEntry:                # replaces EmployeeAttendance (same table)
    employee_id: int
    status: AttendanceStatus
    occurred_at: datetime
    work_date: date
    metadata: RecordMetadata          # created_by = registered_by, created_at = registered_at
    room_id: int | None = None        # None = let the trigger take the snapshot
    schedule_id: int | None = None
    reason: str | None = None         # required when status is ABSENT (InvalidAttendanceError)
    client_uuid: UUID | None = None
    id: int | None = None

@dataclass(frozen=True)
class Subsidiary:
    id: int
    name: str
    timezone: str                     # IANA name, validated with zoneinfo

@dataclass(frozen=True)
class Page:
    limit: int = 200                  # 1..1000, else InvalidCommandError naming "limit"
    offset: int = 0                   # >= 0

@dataclass(frozen=True)
class PageResult(Generic[T]):
    items: tuple[T, ...]
    total: int
    page: Page
```

`Incident`, `Capacitation` and `EmployeeCapacitation` gain the columns of migrations `008` and `009` (see "Components and Interfaces", section 4). `EmployeeAttendance` is renamed to `AttendanceEntry` in one change, together with its existing tests.

### Domain policies (pure functions)

```python
# work_calendar.py
def work_date(occurred_at: datetime, tz: str) -> date
def local_time(occurred_at: datetime, tz: str) -> time
def today(now: datetime, tz: str) -> date

# attendance_policy.py (extends the current module)
def arrival_status(local: time, day: ScheduleDay | None, grace: timedelta) -> tuple[AttendanceStatus, bool]
    # (ON_TIME, True) without a schedule day; LATE when local > entry_time + grace
def can_exit(existing: Iterable[AttendanceStatus]) -> bool
    # True when there is an arrival that is not ABSENT and no EXITED yet

# sync_window.py
def accepts_occurred_at(occurred_at, now, max_age, max_skew) -> bool

# login_throttle.py
def is_locked(recent_failures: int, max_failures: int) -> bool
```

### Response shapes for the composite endpoints

Field lists for every object go in `docs/API.v1.md`. Composite shapes:

```json
// GET /attendance
{ "date": "2026-11-26",
  "rooms": [ { "room": { "id": 4, "name": "Sala 1", "subsidiary_id": 1 },
               "coverage": { "required": 4, "assigned": 5, "absent": 2, "present": 3,
                             "available": 3, "below_minimum": true },
               "employees": [ { "employee": { "...": "EmployeeView" },
                                "attendances": [ { "...": "AttendanceEntry" } ] } ] } ] }

// GET /coverage
{ "sites": [ { "subsidiary_id": 2, "name": "Seed Puebla", "date": "2026-11-26",
               "required": 14, "assigned": 15, "absent": 3, "present": 11,
               "rooms_below_minimum": 1, "complete": false } ] }

// POST /sync
{ "results": [ { "index": 0, "client_uuid": "c0a8...", "status": "created", "data": { } },
               { "index": 1, "client_uuid": "c0a9...", "status": "rejected",
                 "error": { "code": "FORBIDDEN", "message": "employee 12 belongs to another room" } } ] }
```

Attendance entries in responses carry `id`, `employee_id`, `status`, `reason`, `work_date`, `occurred_at`, `room_id`, `schedule_id`, `client_uuid`, `registered_by`, `registered_by_name` (history only) and `registered_at`.

### Migration `014-api-permissions-and-login-throttle.sql`

```sql
BEGIN;

INSERT INTO Permission (name) VALUES
    ('read.report.local'), ('read.report.global'),
    ('read.coordinator.local'), ('read.coordinator.global'),
    ('read.arco_request.global'), ('write.arco_request.global');

INSERT INTO RolePermission (role_id, permission_id)
SELECT r.id, p.uniqueId
FROM (VALUES
    ('Manager',  'read.report.local'),
    ('Manager',  'read.coordinator.local'),
    ('Director', 'read.report.global'),
    ('Director', 'read.coordinator.global'),
    ('Director', 'read.arco_request.global'),
    ('Director', 'write.arco_request.global')
) AS v(role_name, permission_name)
JOIN Role r       ON r.name = v.role_name
JOIN Permission p ON p.name = v.permission_name;

CREATE TABLE LoginAttempt (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email        VARCHAR(255) NOT NULL,
    attempted_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    succeeded    BOOLEAN NOT NULL
);
CREATE INDEX ix_login_attempt_email ON LoginAttempt (lower(email), attempted_at);

-- Unique permission names, so a repeated seed fails instead of duplicating.
ALTER TABLE Permission ADD CONSTRAINT uq_permission_name UNIQUE (name);

COMMIT;
```

`db/seeds/load-test-seed.sql` (R22.3) creates 60 sites named `Load <n>`, with 3 to 5 rooms each, about 22 employees per site and 30 work days of attendance (about 85% present, 10% late, 5% absent). Its random generator is seeded. `required_personal` is set so that about 15% of rooms fall below the minimum on any day. It reuses the helpers of `dev-seed.sql` and uses emails under `@load.example.com`.

## Error Handling

### New errors

| Error | Layer | HTTP | `error.code` |
|---|---|---|---|
| `AccessDeniedError` | domain | 403 | `FORBIDDEN` |
| `TooManyAttemptsError` | application | 429 | `TOO_MANY_ATTEMPTS` |
| `NotFoundError` (base of the existing `*NotFoundError`, plus `SubsidiaryNotFoundError`, `RoomNotFoundError`, `AssignmentNotFoundError`, `ArcoRequestNotFoundError`, `RoleAliasNotFoundError`) | application | 404 | `NOT_FOUND` |
| `ConflictError` (base of the existing conflicts, plus `ClientUuidConflictError`, `AlreadyTerminatedError`, `AssignmentNotPendingError`, `ArcoRequestClosedError`, `RoomNameTakenError`, `NoArrivalError`) | application | 409 | `CONFLICT` |
| `IntegrityRuleError` | application | 400 | `INVALID_REQUEST` |

`_ERROR_MAP` in `http_common.py` gains `AccessDeniedError` before the `DomainError` catch-all (otherwise it would map to 400), `TooManyAttemptsError`, and the two base classes. The existing specific entries stay until their classes subclass the bases.

### Database errors (`repository/pg_errors.py`, R18)

`translate(exc: psycopg.Error) -> Exception` maps errors by `exc.diag.constraint_name`:

| Constraint | Raised |
|---|---|
| `ux_employee_email_lower`, `employee_email_key` | `EmailAlreadyRegisteredError` |
| `ux_assistance_employee_day`, `ux_assistance_employee_day_exit` | `AttendanceAlreadyRecordedError` |
| `ux_assistance_client_uuid`, `ux_incident_client_uuid` | `ClientUuidConflictError`. The use case re-reads and decides whether it is a duplicate. |
| `ux_employee_capacitation_pending` | `CapacitationAlreadyAssignedError` |
| `uq_room_name_per_subsidiary` | `RoomNameTakenError` |
| `uq_employee_incident` | `IntegrityRuleError` (repeated employee) |
| other `UniqueViolation` | `ConflictError` |
| `CheckViolation`, `ForeignKeyViolation`, `trg_employee_room` | `IntegrityRuleError` with a fixed message per constraint. The SQL text is never forwarded. |

Every Postgres adapter wraps its writes as `except psycopg.errors.IntegrityError as exc: raise translate(exc) from exc`. Anything else propagates and becomes a 500 without details (R18.2).

### Logging (R19.7)

- The `uvicorn` access log stays at path level (it never logs bodies).
- `respond()` logs unhandled exceptions with the stack trace and the request path only.
- `psycopg` statement logging stays off.
- A test asserts that a failed login, a login and a password change produce no log record containing the password or the token.

## Testing Strategy

| Level | What | Tooling |
|---|---|---|
| Domain | `AccessPolicy` (every row of the tables in requirements 3.2 to 3.4, for all 4 roles), `work_calendar`, `arrival_status`, `can_exit`, `RoomCoverage`, turnover rate, `overdue`, `sync_window`, `login_throttle`, the CSV guard | pytest; `hypothesis` for the properties below |
| Commands | Each command's validation, one test per rule, named after the field | pytest |
| Use cases | Each use case with `tests/fakes.py`. Authorization tests build a `Principal` per role with `make_principal(role=...)`. Each use case has at least one allowed case and one 403 case per role that must be denied | pytest |
| Adapters | Each Postgres adapter against a database built from `db/migrations/*.sql`. The session fixture creates a database named `api_test_<pid>`, applies the migrations in order, and drops it at the end. Tests are skipped when `TEST_POSTGRES_DSN` is not set | pytest, psycopg |
| HTTP | `TestClient` over the real app and the test database: envelope, status codes, the route permission table (R23.5), CSV headers and body, `/sync` per-item results | pytest, httpx |
| Performance | `tests/perf/test_perf.py`, marked `perf` and skipped by default. It loads `load-test-seed.sql` and measures the p95 of 10 sequential calls per endpoint (R22.1) | pytest |

Fakes added to `tests/fakes.py`: one per new port, with the same behaviour contract (for example, `save_all` of the fake attendance repository raises `AttendanceAlreadyRecordedError` on a work-date duplicate, like the unique index).

`hypothesis` is added to `requirements.txt` with a pinned version.

### Route permission test (R23.5)

`tests/infrastructure/http/test_route_permissions.py` holds the table from `requirements.md` section 6. For every route in `app.routes`:

1. The route has `x-permission`, and it equals the table entry.
2. For a route whose permission is a real permission (not `auth` or `public`), a token with every permission except that one gets 403. A token with only the other scope of the same permission (local instead of global) gets the scoped result.

## Correctness Properties

Properties checked with `hypothesis` (domain) or with generated data against the test database (adapters).

### Property 1: Scope is total and safe

For every principal and requested site, `resolve_scope` either raises `AccessDeniedError` or returns a scope. When the principal holds only a local permission, the returned `subsidiary_id` always equals the principal's site.

**Validates: Requirements 1.3, 1.5**
### Property 2: Global dominates

Adding the global permission to a principal never turns an allowed request into a denied one.

**Validates: Requirements 1.2**
### Property 3: Room confinement

For a Coordinator, `attendance_scope(...).room_id` always equals the principal's room, whatever was requested.

**Validates: Requirements 8.5, 9.1**
### Property 4: Work date

`work_date(t, tz)` equals the local calendar date of `t` in `tz`. For `America/Mexico_City`, an instant between 18:00 and 23:59 local time maps to the same date as 08:00 local time that day.

**Validates: Requirements 6.7, 12.7**
### Property 5: Coverage

`below_minimum` is true exactly when `required > 0 and assigned - absent < required`. A site is `complete` exactly when none of its rooms is below the minimum.

**Validates: Requirements 8.3, 8.4, 11.2**
### Property 6: Idempotent sync

Sending the same `POST /sync` body twice gives the same set of stored rows. The second response has only `duplicate` or `rejected` results, and never `created`.

**Validates: Requirements 12.2, 12.3**
### Property 7: No duplicate arrivals

For any interleaving of group records, self arrivals and sync items for one employee and one work date, at most one non-`EXITED` row and at most one `EXITED` row exist.

**Validates: Requirements 6.3, 7.6, 18.1**
### Property 8: CSV round trip and guard

For any rows of strings, numbers and dates, parsing the encoded CSV with `csv.reader` gives the same cells, except that cells starting with `= + - @`, a tab or a carriage return carry a leading `'`.

**Validates: Requirements 14.3**
### Property 9: Pagination

For any `limit` and `offset`, concatenating every page gives the full list once, in the same order, and each page reports the same `total`.

**Validates: Requirements 21.1, 21.3**
### Property 10: Turnover rate

`turnover_rate` is `None` exactly when the average headcount is 0. Otherwise it equals `departures / average headcount`.

**Validates: Requirements 13.2**

## Documentation changes (R23)

- `docs/API.v1.md`: every endpoint in requirements section 6, with its access rule, the rows each role receives, the query parameters and the error list. Session claims are updated. The memory-mode note is removed.
- `docs/RBAC.md`: version 4. Adds the permissions of migration `014` to the catalogue and the matrix, documents the `role_name` and `permissions` claims and the token invalidation rule, and closes Q1 (D3), Q2 and Q3.
- `docs/DATA-PROTECTION.md` (new, R19.6): the personal data stored, the purpose of each item, the protection measures (hashing, JWT, revocation, throttling, scoping, no sensitive data in logs, HTTPS), retention, and the ARCO procedure through `/arco-request`.
- `README.md`: Postgres is required, the new variables, how to run the tests with `TEST_POSTGRES_DSN`, and the perf tests.
- `.kiro/steering/`: `structure.md` lists the new areas; `usecase-and-command.md` adds the `AuthenticateUseCase` exception (D1) and the `Principal` field rule.
- `db/README.md`: lists migration `014` and the load-test seed.

## Risks and limitations

| Risk | Mitigation |
|---|---|
| All existing tokens become invalid at deployment (no `permissions` claim). | Expected. Users log in again. Noted in the release notes. |
| Coverage for a past date uses the current room assignments. | Documented. History uses the `room_id` snapshot of each entry. |
| Turnover headcount uses the employee's current site, so a transfer moves past headcount with the person. | Documented. Hires and departures use `EmployeeChange`, which is exact. |
| D10 cannot see a change made in the same second as the login. | Accepted. The next change or the token expiry (60 minutes) closes the gap. |
| Long CSV exports hold a pool connection while streaming. | The 92-day cap, plus `DB_POOL_MAX_SIZE`. Exports use their own small pool (2 connections) so that they cannot starve normal requests. |
| Removing the memory mode (D4) changes how the API is run locally. | README steps use `db/docker-compose.yml`, which is already the documented way. |
