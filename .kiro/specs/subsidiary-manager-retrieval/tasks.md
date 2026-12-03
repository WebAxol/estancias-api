# Implementation Plan: Subsidiary Manager Retrieval

## Overview

Implementation language: Python (existing codebase, FastAPI, psycopg, pytest, Hypothesis). Work proceeds bottom-up: domain model and port, Postgres adapter, use cases, controller, composition root, docs, then tests next to each piece.

Paths under `src/`, `tests/` and `docs/` are relative to the `api/` repository. The Postgres adapter integration test lives in the parent repository (`tests/repository/`), because `api/` CI runs no tests that need a database.

## Tasks

- [ ] 1. Add domain model and port
  - [ ] 1.1 Create `ManagerSummary` and add `Subsidiary.manager`
    - Create `src/domain/models/manager_summary.py` with the frozen dataclass `ManagerSummary(id, name, email)`
    - Add `manager: ManagerSummary | None = None` as the last field of `Subsidiary` in `src/domain/models/subsidiary.py`, keeping all existing fields and their order
    - _Requirements: 1.1, 1.2, 5.1_

  - [ ] 1.2 Create `ManagerQueryPort`
    - Create `src/domain/ports/manager_query.py` with the abstract `find_managers(subsidiary_ids: list[int]) -> dict[int, ManagerSummary]`
    - Document the selection rule and that missing ids are absent from the result
    - _Requirements: 2.1, 3.4_

- [ ] 2. Implement the Postgres adapter
  - [ ] 2.1 Create `PostgresManagerQuery`
    - Create `src/infrastructure/repository/postgres_manager_query.py` using `SELECT DISTINCT ON (e.subsidiary_id)` over `Employee JOIN Role`, filtered by `Role.name = 'Manager'`, `terminated_at IS NULL` and `subsidiary_id = ANY(%s)`, ordered by `subsidiary_id, id`
    - Return `{}` without querying when `subsidiary_ids` is empty
    - Confirm `PostgresSubsidiaryRepository` is not modified and does not join `Employee`
    - _Requirements: 2.2, 2.3, 3.1, 3.2, 3.3, 3.4_

  - [ ]* 2.2 Write integration test for `PostgresManagerQuery`
    - Create `tests/repository/test_postgres_manager_query.py` in the parent integration repository, following `test_postgres_coordinator_query.py` and the `pg_pool` / `clean_tables` fixtures
    - Cover: non-manager roles ignored, terminated manager ignored, lowest id wins among several managers, subsidiary without manager absent from the result, several subsidiaries in one call, empty list returns `{}`
    - _Requirements: 3.1, 3.2, 3.3, 3.4_

  - [ ]* 2.3 Write property test for the manager selection rule
    - **Property 2: Manager selection rule is deterministic**
    - Generate employees varying `id`, role, `terminated_at` and `subsidiary_id`, and compare `find_managers` against an in-memory model of the rule (in the parent repository's `tests/repository/`, using the real database)
    - Tag with `Feature: subsidiary-manager-retrieval, Property 2`; at least 100 iterations
    - **Validates: Requirements 3.1, 3.2, 3.3, 3.4**

- [ ] 3. Change the use cases
  - [ ] 3.1 Add `FakeManagerQuery` to `tests/fakes.py`
    - Implement `ManagerQueryPort` over an in-memory `dict[int, ManagerSummary]`, defaulting to empty
    - Record the number of `find_managers` calls and the ids received, so tests can assert call counts
    - _Requirements: 2.4, 2.5, 5.3_

  - [ ] 3.2 Update `ListSubsidiariesUseCase`
    - In `src/application/subsidiary/list/list_usecase.py`, accept `managers: ManagerQueryPort` in the constructor
    - Call `find_managers` once with all returned ids and attach each manager with `dataclasses.replace`, using `None` when absent
    - Return an empty list when the repository returns none
    - _Requirements: 1.3, 1.5, 2.4, 2.6, 2.7, 5.2_

  - [ ] 3.3 Update `GetSubsidiaryUseCase`
    - In `src/application/subsidiary/get/get_usecase.py`, accept `managers: ManagerQueryPort` in the constructor
    - Keep both `SubsidiaryNotFoundError` branches unchanged and returning before any call to the port
    - Call `find_managers([site.id])` once and attach the result with `replace`
    - _Requirements: 1.4, 1.5, 2.5, 2.6, 2.7, 5.3_

  - [ ] 3.4 Update existing use case tests for the new constructors
    - Update `tests/application/subsidiary/list/test_list_usecase.py` and `tests/application/subsidiary/get/test_get_usecase.py` to build the use cases with a `FakeManagerQuery`
    - Fix any other test that constructs these use cases (search `ListSubsidiariesUseCase(` and `GetSubsidiaryUseCase(` under `tests/`, including `tests/infrastructure/http/`)
    - _Requirements: 2.6, 5.1_

  - [ ]* 3.5 Write unit tests for the use cases
    - List: one repository call and one `find_managers` call regardless of result size; empty repository gives `[]`; subsidiary with a manager and one without
    - Get: one call to each port; not-found paths (no caller site, missing row) raise `SubsidiaryNotFoundError` and leave `FakeManagerQuery` with zero calls
    - _Requirements: 1.3, 1.4, 1.5, 2.4, 2.5, 5.2, 5.3_

  - [ ]* 3.6 Write property test for the manager merge
    - **Property 1: Manager merge attaches the matching manager or null**
    - Generate subsidiary lists and partial id-to-manager mappings; assert `ListSubsidiariesUseCase` and `GetSubsidiaryUseCase` set `manager` from the mapping or `None`, and leave every other field unchanged
    - Tag with `Feature: subsidiary-manager-retrieval, Property 1`; at least 100 iterations
    - **Validates: Requirements 1.3, 1.4, 1.5, 2.7**

- [ ] 4. Checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [ ] 5. Serialize, wire and document
  - [ ] 5.1 Update controller serialization
    - In `src/infrastructure/controllers/subsidiary_http.py`, add `_manager_to_dict` and include `"manager"` in `_subsidiary_to_dict`
    - Leave `list()` and `get()` unchanged, since both use `_subsidiary_to_dict`
    - _Requirements: 4.1, 4.2, 4.3, 5.1_

  - [ ] 5.2 Wire the adapter in `src/main.py`
    - Create `PostgresManagerQuery(pool)` with the existing pool and pass it to `ListSubsidiariesUseCase` and `GetSubsidiaryUseCase`
    - _Requirements: 5.4_

  - [ ] 5.3 Update `docs/API.v1.md`
    - In the "Subsidiary and room" section, add `manager` to the Subsidiary JSON example and describe it as `{ "id", "name", "email" }` or `null`
    - State the selection rule (active employee with role Manager in the site, lowest id) and that `manager` is `null` when none qualifies
    - Note the field applies to both `GET /subsidiary` and `GET /subsidiary/me`
    - _Requirements: 4.4_

  - [ ]* 5.4 Write unit tests for controller serialization
    - Extend `tests/infrastructure/http/test_subsidiary_dto.py`: `manager` present as an object with `id`, `name`, `email`, and as `null`, in both the list and the get response
    - _Requirements: 4.1, 4.2, 4.3_

  - [ ]* 5.5 Write property test for manager serialization
    - **Property 3: Manager serialization round-trips the summary fields**
    - Generate `Subsidiary` values with `manager=None` or a `ManagerSummary`; assert the dict output
    - Tag with `Feature: subsidiary-manager-retrieval, Property 3`; at least 100 iterations
    - **Validates: Requirements 4.1, 4.2**

  - [ ]* 5.6 Write property test for preserved subsidiary fields
    - **Property 4: Existing subsidiary fields are preserved**
    - Assert `id`, `name`, `timezone`, `latitude`, `longitude` and `direction` in the output equal the input, for any `manager` value
    - Tag with `Feature: subsidiary-manager-retrieval, Property 4`; at least 100 iterations
    - **Validates: Requirements 5.1**

- [ ] 6. Final checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for a faster MVP
- Task 3.4 is required, not optional, because the constructor change breaks existing tests
- The `api/` CI forbids skipped tests and has no database, so tests 2.2 and 2.3 belong in the parent repository's Postgres integration suite
- Property tests use Hypothesis, already used in `tests/domain/policies/test_work_date_and_coverage_properties.py`

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2"] },
    { "id": 2, "tasks": ["2.1", "3.1", "5.1"] },
    { "id": 3, "tasks": ["3.2", "3.3", "5.3", "2.2", "5.4", "5.5", "5.6"] },
    { "id": 4, "tasks": ["3.4", "5.2", "2.3"] },
    { "id": 5, "tasks": ["3.5", "3.6"] }
  ]
}
```
