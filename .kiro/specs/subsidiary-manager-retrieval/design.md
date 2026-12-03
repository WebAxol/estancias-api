# Design Document

## Overview

Subsidiary list and get responses gain a `manager` field: a `Manager_Summary` (`id`, `name`, `email`) or `null`. The data comes from two independent queries, kept separate per the existing clean-architecture layering already used by `CoordinatorQuery`/`IncidentQuery`:

1. `SubsidiaryRepository` (unchanged) fetches `Subsidiary` rows, no join to `Employee`.
2. A new `ManagerQueryPort` fetches one `ManagerSummary` per subsidiary id that has a qualifying manager.

The `ListSubsidiariesUseCase` and `GetSubsidiaryUseCase` receive the new port through constructor injection and merge both results before returning. `SubsidiaryController` serializes the merged `manager` field.

### Verified schema (db/migrations)

- `Subsidiary(uniqueId, name, direction, timezone, latitude, longitude)` — `001-init.sql`, `005-timestamptz-and-timezone.sql`, `016-subsidiary-coordinates.sql`. No manager/employee column.
- `Employee(id, subsidiary_id, room_id, roleId, schedule_id, name, email, password_hash, ...)` plus `terminated_at` from `006-personnel-and-lifecycle.sql`. `name` and `email` live directly on `Employee`.
- `Employee.subsidiary_id` is the FK linking an employee to its subsidiary (`REFERENCES Subsidiary(uniqueId)`), confirming Requirement 3.2's "association through the employee's subsidiary assignment" is `Employee.subsidiary_id = Subsidiary.uniqueId`.
- `Role(id, name)` — `002-seed-roles.sql` seeds `('Manager', 'Manages a site')`. `RoleName.MANAGER = "Manager"` (`src/domain/models/role_name.py`) is the string to match against `Role.name`.
- "Not terminated" is `Employee.terminated_at IS NULL`, the same predicate used throughout the codebase (e.g. `postgres_coordinator_query.py`, `postgres_subsidiary_repository.list_rooms`).

This confirms the manager query is: `Employee JOIN Role ON Role.id = Employee.roleId WHERE Role.name = 'Manager' AND Employee.terminated_at IS NULL AND Employee.subsidiary_id = ANY(<ids>)`, picking the lowest `Employee.id` per `subsidiary_id`.

## Architecture

```
SubsidiaryController
        |
        v
ListSubsidiariesUseCase / GetSubsidiaryUseCase
   |                                   |
   v                                   v
SubsidiaryRepository (port)     ManagerQueryPort (port)      <-- two separate queries
   |                                   |
   v                                   v
PostgresSubsidiaryRepository    PostgresManagerQuery (adapter)
```

The use cases are the only place that knows both ports exist; they call each once and merge in memory. Neither port depends on the other. This mirrors the existing pattern where `CoverageUseCase` injects both `AttendanceQuery` and `SubsidiaryRepository` and combines them itself.

## Components and Interfaces

### Domain model: `ManagerSummary`

New file `src/domain/models/manager_summary.py`:

```python
from dataclasses import dataclass


@dataclass(frozen=True)
class ManagerSummary:
    """The Manager of a subsidiary: id, name and email (Requirement 1.2)."""

    id: int
    name: str
    email: str
```

### Domain model: `Subsidiary.manager`

`src/domain/models/subsidiary.py` gains an optional field, keeping all existing fields and their order (Requirement 5.1):

```python
from dataclasses import dataclass

from src.domain.models.manager_summary import ManagerSummary


@dataclass(frozen=True)
class Subsidiary:
    id: int
    name: str
    timezone: str  # IANA name
    latitude: float | None = None  # decimal degrees, WGS 84
    longitude: float | None = None
    direction: str | None = None  # street address
    manager: ManagerSummary | None = None
```

`manager` is added last with a default so every existing call site (`Subsidiary(1, "S1", "America/Mexico_City")` in tests, `_to_subsidiary` in the repository) keeps working unchanged — the repository itself never sets it, so it is `None` until a use case attaches it.

### Domain port: `ManagerQueryPort`

New file `src/domain/ports/manager_query.py`, sibling to `subsidiary_repository.py`:

```python
from abc import ABC, abstractmethod

from src.domain.models.manager_summary import ManagerSummary


class ManagerQueryPort(ABC):
    """Read model that resolves the Manager of a set of subsidiaries.

    Kept separate from SubsidiaryRepository so the subsidiary query never
    joins Employee (Requirement 2.3).
    """

    @abstractmethod
    def find_managers(self, subsidiary_ids: list[int]) -> dict[int, ManagerSummary]:
        """Return a mapping from subsidiary id to its Manager, for the ids in
        `subsidiary_ids` that have one.

        A subsidiary qualifies for a Manager when an Employee is assigned to it
        (Employee.subsidiary_id), holds the role Manager, and is not terminated.
        When several qualify, the one with the lowest Employee id wins. Ids
        without a qualifying employee are absent from the returned mapping
        (Requirement 3.4). `subsidiary_ids` may be empty, in which case an
        empty mapping is returned without issuing a query.
        """
```

A single batched method (`subsidiary_ids: list[int]`) serves both use cases: the list use case passes every id it got back from the repository (one query total, Requirement 2.4), and the get use case passes a single-element list (one query, Requirement 2.5). Returning a `dict` keyed by subsidiary id makes the "no manager" case a plain missing key, which is what the merge step in the use cases checks.

### Infrastructure adapter: `PostgresManagerQuery`

New file `src/infrastructure/repository/postgres_manager_query.py`:

```python
from __future__ import annotations

from psycopg_pool import ConnectionPool

from src.domain.models.manager_summary import ManagerSummary
from src.domain.ports.manager_query import ManagerQueryPort

_FIND_MANAGERS = """
    SELECT DISTINCT ON (e.subsidiary_id)
           e.subsidiary_id, e.id, e.name, e.email
    FROM Employee e
    JOIN Role r ON r.id = e.roleId
    WHERE r.name = 'Manager'
      AND e.terminated_at IS NULL
      AND e.subsidiary_id = ANY(%s)
    ORDER BY e.subsidiary_id, e.id
"""


class PostgresManagerQuery(ManagerQueryPort):
    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def find_managers(self, subsidiary_ids: list[int]) -> dict[int, ManagerSummary]:
        if not subsidiary_ids:
            return {}
        with self._pool.connection() as conn:
            rows = conn.execute(_FIND_MANAGERS, (subsidiary_ids,)).fetchall()
        return {row[0]: ManagerSummary(id=row[1], name=row[2], email=row[3]) for row in rows}
```

`DISTINCT ON (e.subsidiary_id) ... ORDER BY e.subsidiary_id, e.id` is Postgres's standard idiom for "one row per group, picking the smallest id" (Requirement 3.3) in a single statement — the same one-query-for-all-ids shape already used by `_EMPLOYEES` in `postgres_incident_query.py` (`WHERE e.id = ANY(%s)`).

### Application layer: use case changes

`ListSubsidiariesUseCase` (`src/application/subsidiary/list/list_usecase.py`):

```python
class ListSubsidiariesUseCase:
    def __init__(
        self, subsidiaries: SubsidiaryRepository, managers: ManagerQueryPort
    ) -> None:
        self._subsidiaries = subsidiaries
        self._managers = managers

    def execute(self, command: ListSubsidiariesCommand) -> list[Subsidiary]:
        scope = resolve_scope(command.principal, "employee")
        sites = self._subsidiaries.list(scope)
        by_id = self._managers.find_managers([s.id for s in sites])
        return [replace(s, manager=by_id.get(s.id)) for s in sites]
```

`GetSubsidiaryUseCase` (`src/application/subsidiary/get/get_usecase.py`):

```python
class GetSubsidiaryUseCase:
    def __init__(
        self, subsidiaries: SubsidiaryRepository, managers: ManagerQueryPort
    ) -> None:
        self._subsidiaries = subsidiaries
        self._managers = managers

    def execute(self, command: GetSubsidiaryCommand) -> Subsidiary:
        principal = command.principal
        site_id = principal.subsidiary_id
        if site_id is None or site_id <= 0:
            raise SubsidiaryNotFoundError("caller has no subsidiary")
        site = self._subsidiaries.find_by_id(site_id)
        if site is None:
            raise SubsidiaryNotFoundError("subsidiary does not exist")
        manager = self._managers.find_managers([site.id]).get(site.id)
        return replace(site, manager=manager)
```

The not-found branch returns before `find_managers` is ever called, satisfying Requirement 5.3 by construction (not a guard flag). `replace` (from `dataclasses`) is used instead of mutating `Subsidiary`, matching its frozen dataclass nature and the pattern already used on `Employee` (`terminate`/`reinstate`) and `Session` elsewhere.

### Infrastructure layer: controller and wiring

`src/infrastructure/controllers/subsidiary_http.py`, `_subsidiary_to_dict`:

```python
def _manager_to_dict(manager: ManagerSummary | None) -> dict[str, Any] | None:
    if manager is None:
        return None
    return {"id": manager.id, "name": manager.name, "email": manager.email}


def _subsidiary_to_dict(site: Subsidiary) -> dict[str, Any]:
    return {
        "id": site.id,
        "name": site.name,
        "timezone": site.timezone,
        "latitude": site.latitude,
        "longitude": site.longitude,
        "direction": site.direction,
        "manager": _manager_to_dict(site.manager),
    }
```

No changes to `list()`/`get()` controller methods: both already route through `_subsidiary_to_dict`, so the field reaches both responses automatically (Requirement 4.3).

`src/main.py` composition root — add one adapter instance and pass it to both use cases:

```python
manager_query = PostgresManagerQuery(pool)
...
subsidiary_controller = SubsidiaryController(
    ListSubsidiariesUseCase(subsidiaries, manager_query),
    GetSubsidiaryUseCase(subsidiaries, manager_query),
    ListRoomsUseCase(subsidiaries),
    CreateRoomUseCase(subsidiaries),
    UpdateRoomUseCase(subsidiaries),
    authenticator,
)
```

(`pool` is the same `ConnectionPool` already passed to `PostgresSubsidiaryRepository` and `PostgresCoordinatorQuery`.)

### Test doubles

`tests/fakes.py` gains a `FakeManagerQuery` next to `FakeSubsidiaryRepository`, implementing `ManagerQueryPort` over an in-memory `dict[int, ManagerSummary]`, and existing `FakeSubsidiaryRepository` call sites in use-case tests are updated to also construct the use case with a fake manager query (defaulting to "no managers" when a test doesn't care).

## Data Models

| Model | Field | Type | Notes |
|---|---|---|---|
| `ManagerSummary` | `id` | `int` | Employee id |
| | `name` | `str` | `Employee.name` |
| | `email` | `str` | `Employee.email` |
| `Subsidiary` | `manager` | `ManagerSummary \| None` | New optional field, default `None`, set only by the use cases |

## Error Handling

- `GetSubsidiaryUseCase` keeps raising `SubsidiaryNotFoundError` exactly as before when the caller has no site or the site row is missing; `ManagerQueryPort.find_managers` is not called on that path (Requirement 5.3).
- `ManagerQueryPort.find_managers` never raises for "no manager found" — absence is represented by a missing dict key, not an exception, since "no manager" is an expected, non-error outcome (Requirement 3.4, 1.5).
- `find_managers([])` is a no-op that returns `{}` without touching the database, so `ListSubsidiariesUseCase` on an empty repository result stays a single repository call and an empty list, satisfying Requirement 5.2 without a special case in the use case.
- Postgres errors from the adapter surface unchanged (no new error translation needed; the query is a read-only `SELECT`).

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Manager merge attaches the matching manager or null

For any list of subsidiaries returned by the `SubsidiaryRepository` and any mapping of subsidiary id to `ManagerSummary` returned by the `ManagerQueryPort`, merging them SHALL produce, for every subsidiary, a `manager` equal to the mapping's value for that subsidiary's id when present, and `None` when absent — and SHALL NOT alter any other field of the subsidiary. This holds identically whether the use case under test is `ListSubsidiariesUseCase` (applied to every item of the list) or `GetSubsidiaryUseCase` (applied to the single item).

**Validates: Requirements 1.3, 1.4, 1.5, 2.7**

### Property 2: Manager selection rule is deterministic

For any set of employees with arbitrary roles, termination dates and subsidiary assignments, `ManagerQueryPort.find_managers` applied to a set of subsidiary ids SHALL return, for each id, the `ManagerSummary` of the employee with the lowest `id` among those employees that are assigned to that subsidiary (`Employee.subsidiary_id`), hold the role Manager, and are not terminated (`terminated_at IS NULL`) — and SHALL omit from the result any subsidiary id for which no employee qualifies.

**Validates: Requirements 3.1, 3.2, 3.3, 3.4**

### Property 3: Manager serialization round-trips the summary fields

For any `Subsidiary` with a `manager` of `None`, serializing it with the controller's dict conversion SHALL produce `"manager": None`. For any `Subsidiary` with a `manager` of a `ManagerSummary`, serializing it SHALL produce `"manager"` as an object whose `id`, `name` and `email` equal the summary's fields.

**Validates: Requirements 4.1, 4.2**

### Property 4: Existing subsidiary fields are preserved

For any `Subsidiary`, serializing it with the controller's dict conversion SHALL produce `id`, `name`, `timezone`, `latitude`, `longitude` and `direction` equal to the subsidiary's own fields, regardless of the value of `manager`.

**Validates: Requirements 5.1**

## Testing Strategy

**Unit tests** (examples/edge cases, not iterated 100+ times):
- `ListSubsidiariesUseCase`/`GetSubsidiaryUseCase` call `SubsidiaryRepository` exactly once and `ManagerQueryPort.find_managers` exactly once per `execute()` call, regardless of how many subsidiaries are returned (Requirements 2.4, 2.5) — verified with a spy/counting fake.
- `GetSubsidiaryUseCase` raises `SubsidiaryNotFoundError` and never calls `ManagerQueryPort` when the caller has no site or the site is missing (Requirement 5.3).
- `ListSubsidiariesUseCase` returns `[]` when the repository returns no subsidiaries, without erroring on an empty id list (Requirement 5.2).
- `PostgresManagerQuery.find_managers([])` returns `{}` without a database round trip (edge case).
- Controller: `manager` key appears in both the `list()` and `get()` JSON bodies (Requirement 4.3).
- `docs/API.v1.md` updated with the `manager` field, its shape and the null case (Requirement 4.4) — doc-only, not a test.

**Property tests** (minimum 100 iterations each, tagged with `Feature: subsidiary-manager-retrieval, Property N`):
- Property 1 against `ListSubsidiariesUseCase` and `GetSubsidiaryUseCase` using `FakeSubsidiaryRepository` + `FakeManagerQuery` with randomly generated subsidiary sets and random partial manager mappings.
- Property 2 against `PostgresManagerQuery` (or an equivalent in-memory model of the same rule, cross-checked against a real test-database integration test with a handful of fixed rows) using randomly generated employees varying role, `terminated_at`, `subsidiary_id` and `id`.
- Property 3 and Property 4 against `_subsidiary_to_dict`/`_manager_to_dict` using randomly generated `Subsidiary` and `ManagerSummary` values, including `manager=None`.
