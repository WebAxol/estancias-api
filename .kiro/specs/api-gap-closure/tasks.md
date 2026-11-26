# Implementation Plan

Conventions for every task:

- Work in `api/` unless the task names `db/`. Follow `.kiro/steering/*.md`: one command and one use case per operation, ports in `domain/ports`, wiring only in `main.py`.
- Each use case task includes its command, its use case, its tests with the fakes (one allowed case and one 403 case per role that must be denied), and its controller, route and wiring when it has an endpoint. The `docs/API.v1.md` entry is part of the same task.
- Run `pytest` before closing a task. Adapter tests need `TEST_POSTGRES_DSN` (task 1.3).
- Tasks marked with `*` are optional property-based or performance tests.

## Phase 1. Database and test infrastructure

- [ ] 1. Database changes (repository `db`)
  - [ ] 1.1 Write migration `db/migrations/014-api-permissions-and-login-throttle.sql`
    - Add the six permissions, assign them to Manager and Director, create `LoginAttempt` with its index, add `uq_permission_name`.
    - Apply 001 to 014 on a scratch PostgreSQL and check that it runs from empty and on top of 013.
    - _Requirements: 3.1, 9 (migration 014)_
  - [ ] 1.2 Write `db/seeds/load-test-seed.sql`
    - 60 sites named `Load <n>`, 3 to 5 rooms each, about 22 employees per site (emails `@load.example.com`), 30 work days of attendance (85% present, 10% late, 5% absent), seeded random generator, about 15% of rooms below their minimum per day.
    - Add a section to `db/README.md` for migration 014 and this seed.
    - _Requirements: 22.3_
  - [ ] 1.3 Create the adapter test fixture in `api/tests/conftest.py`
    - Session fixture: create database `api_test_<pid>` from `TEST_POSTGRES_DSN`, apply `db/migrations/*.sql` in order, yield a `ConnectionPool`, drop the database at the end. Skip adapter tests when the variable is not set.
    - Per-test fixture that truncates the tables the test touched, so tests do not depend on each other.
    - Add `hypothesis` to `requirements.txt` with a pinned version.
    - _Requirements: 23.4_

## Phase 2. Authorization foundation

- [ ] 2. Domain models for access control
  - [ ] 2.1 Add `RoleName`, extend `Session`, add `Principal` (`domain/models/principal.py`, `session.py`)
    - `Session` gains `role_name`, `subsidiary_id` (nullable) and `permissions` (frozenset). `Principal` holds the session and the current `room_id`, with `has()` and shortcuts.
    - Update `tests/fakes.py` helpers: `make_session`, new `make_principal(role=..., permissions=..., subsidiary_id=..., room_id=...)` with the default permission set of each role from section 3.1 of the requirements.
    - _Requirements: 1.1, 1.6_
  - [ ] 2.2 Add `Scope`, permission constants and `AccessDeniedError` (`domain/models/access.py`, `domain/errors.py`)
    - Permission names as constants, so a typo fails at import time.
    - _Requirements: 1.5, 3.2_
  - [ ] 2.3 Implement `AccessPolicy` (`domain/policies/access_policy.py`)
    - Functions from the design: `require`, `resolve_scope`, `require_site`, `attendance_scope`, `require_group_attendance`, `require_attendance_target`, `require_assignable_role`, `require_manageable`, `course_scope`, `require_course_target`.
    - Unit tests: every row of the tables in requirements 3.2, 3.3 and 3.4 for the four roles.
    - _Requirements: 1.2, 1.3, 1.5, 3.2, 3.3, 3.4_
  - [ ]* 2.4 Property tests for the policy
    - Scope is total and safe, global dominates, room confinement (design properties 1 to 3).
    - _Requirements: 1.2, 1.3, 1.5, 8.5, 9.1_

- [ ] 3. Tokens and authentication
  - [ ] 3.1 Extend the token port and the JWT adapter
    - `TokenIssuer.issue(claims: TokenClaims)`; `JwtTokenIssuer` writes `role`, `role_name`, `subsidiary` (omitted for the Director) and `permissions`; `verify` raises `InvalidTokenError` when `permissions` or `role_name` is missing.
    - Update `tests/infrastructure/tokens` and the fake issuer.
    - _Requirements: 1.1_
  - [ ] 3.2 Add `RoleRepository` and its Postgres adapter
    - `find_by_id`, `permissions_for(role_id)`. Adapter test checks the permission sets of the four roles against migrations 004, 012 and 014.
    - _Requirements: 1.1, 3.1_
  - [ ] 3.3 Add `find_session_state` to `EmployeeRepository`
    - Returns `EmployeeSessionState(room_id, subsidiary_id, terminated_at, last_change_at)` with the single-query SQL of the design. Fake and Postgres versions, with adapter tests for a hire row only, a later transfer and a termination.
    - _Requirements: 1.2, 1.4_
  - [ ] 3.4 Persistent revocation
    - Change `RevokedTokenCache.revoke(token_id, employee_id, expires_at)`. Write `PostgresRevokedTokenCache` (insert with `ON CONFLICT DO NOTHING`, `expires_at > now()` check, hourly cleanup of expired rows). Adapter tests including the restart case (new instance, same database).
    - _Requirements: 3.1, 3.2, 3.3_
  - [ ] 3.5 `AuthenticateUseCase` (`application/session/authenticate/`)
    - Steps in design section 1. Use case tests: expired, revoked, deleted caller, terminated caller, token older than the last change (2 seconds apart and the same second), valid token.
    - _Requirements: 1.2, 1.4_

- [ ] 4. Error handling, adapters infrastructure and cleanup
  - [ ] 4.1 Add the new error classes and the HTTP mapping
    - `NotFoundError`, `ConflictError`, `IntegrityRuleError`, `TooManyAttemptsError` and the specific subclasses of the design. Update `_ERROR_MAP` (with `AccessDeniedError` before `DomainError`) and the tests of `http_common`.
    - _Requirements: 1.5, 2.4, 18.1, 18.2_
  - [ ] 4.2 `repository/pg_errors.py`
    - `translate(exc)` by constraint name, with the table of the design. Adapter test per mapped constraint, using the real database.
    - _Requirements: 18.1, 18.2_
  - [ ] 4.3 `authenticate` helper and controller base
    - Replace `authenticate(tokens, authorization)` in `http_common.py` with a function that parses the header and calls `AuthenticateUseCase`. Add the `x-permission` helper for routes.
    - _Requirements: 1.2, 23.5_
  - [ ] 4.4 Remove the memory mode
    - Delete the `Memory*` repositories and `MemoryRevokedTokenCache`, make `POSTGRES_*` required in `main.py`, enforce `JWT_SECRET` of 32 characters or more, update `.env.sample` and the README run steps. Keep `tests/fakes.py`.
    - _Requirements: 20.1, 23.2_

- [ ] 5. Checkpoint: foundation
  - Ensure all tests pass, ask the user if questions arise.

## Phase 3. Session and profile

- [ ] 6. Login, profile, logout, password
  - [ ] 6.1 Login throttle
    - `LoginAttemptRepository` (fake and Postgres, with cleanup of rows older than one day), `login_throttle.is_locked`, `TooManyAttemptsError`. Adapter and policy tests.
    - _Requirements: 2.4_
  - [ ] 6.2 Update `LoginUseCase`
    - Steps in design section 4 (throttle, constant-time check with a dummy hash, record the attempt, permissions, role name, alias, `Profile`). Terminated employees get the same 401. Update `POST /session` and its tests.
    - _Requirements: 2.1, 2.2, 2.4, 2.6, 20.2_
  - [ ] 6.3 `session/profile` and `GET /session`
    - Returns `Profile`, including `privacy_notice_accepted` (stub `False` until task 22 wires `PrivacyRepository`; the field stays in the contract).
    - _Requirements: 2.3_
  - [ ] 6.4 Update `LogoutUseCase` and `DELETE /session`
    - Uses the new `RevokedTokenCache` signature. A second logout with the same token returns 401.
    - _Requirements: 3.1_
  - [ ] 6.5 `employee/password/change` and `PUT /employee/me/password`
    - Verify the current password, minimum 8 characters, store the hash (`update_password`), revoke the token used. Tests include a wrong current password and a token reused after the change.
    - _Requirements: 2.5, 20.3_

## Phase 4. Personnel, catalogs and structure

- [ ] 7. Employee model and repository
  - [ ] 7.1 Extend `Employee` and add `EmployeeView`, `Page`, `PageResult`
    - New fields of migration 006, `terminate` and `reinstate` with their invariants, `Page` validation (limit 1 to 1000, offset 0 or more). Unit tests.
    - _Requirements: 4.7, 21.1, 21.2_
  - [ ] 7.2 Update `EmployeeRepository` and `PostgresEmployeeRepository`
    - `find_view`, `list_by_ids`, `list_views(filter, page)` with the alias join and the total, `save(employee, actor_id)`, `update(employee, actor_id)`. Writes set `app.actor_id` with `set_config` in the same transaction. Fake updated. Adapter tests: filters, stable order, total, alias join, `EmployeeChange` rows with `changed_by`.
    - _Requirements: 4.5, 4.7, 17.6, 21.1, 21.3_
  - [ ]* 7.3 Property test for pagination
    - Concatenated pages equal the full list, same total (design property 9).
    - _Requirements: 21.1, 21.3_

- [ ] 8. Employee use cases and routes
  - [ ] 8.1 Update `employee/register`
    - New fields, `require_assignable_role`, room-to-site check, case-insensitive duplicate email. Update the command, use case, controller and tests.
    - _Requirements: 4.1, 4.2, 4.3, 4.4_
  - [ ] 8.2 Update `employee/list` and add `employee/get`
    - Scope through `resolve_scope`, filters, pagination, `EmployeeView` serialization. Replace the old behaviour where any caller could list another site.
    - _Requirements: 4.5, 4.6, 4.7, 21.1_
  - [ ] 8.3 Add `employee/update` (`PATCH /employee/{id}`)
    - Name, personnel type, room, schedule, role, site. `require_manageable`, plus `require_assignable_role` when role or site change. Delete the empty `employee/room/transfer` and `employee/schedule/edit` scaffolds.
    - _Requirements: 4.8_
  - [ ] 8.4 Add `employee/terminate` and `employee/reinstate`
    - `POST` and `DELETE /employee/{id}/termination`. A Manager cannot terminate a Manager or a Director. Tests include that a token issued before the termination gets 401 afterwards.
    - _Requirements: 1.4, 4, 13.3_
  - [ ] 8.5 `catalog/list`, `ScheduleRepository`, `employee/schedule/read`
    - `GET /personnel-type`, `/role`, `/schedule`, `/incident/type` (incident type adapter is added in task 13.1; return the first three now) and `GET /employee/me/schedule` (empty result without a schedule).
    - _Requirements: 4.9, 10.6_

- [ ] 9. Sites and rooms
  - [ ] 9.1 `SubsidiaryRepository` (fake and Postgres)
    - `find_by_id`, `list(scope)` without site 0, `find_room`, `list_rooms(scope)` with assigned counts, `save_room`, `update_room`. Adapter tests including the unique room name.
    - _Requirements: 5.1, 5.2, 5.3_
  - [ ] 9.2 Use cases and routes
    - `subsidiary/list`, `subsidiary/rooms/list`, `subsidiary/rooms/create`, `subsidiary/rooms/update` and `GET /subsidiary`, `GET /room`, `POST /room`, `PATCH /room/{id}`. Fill the empty scaffolds.
    - _Requirements: 5.1, 5.2, 5.3_

- [ ] 10. Checkpoint: personnel and structure
  - Ensure all tests pass, ask the user if questions arise.

## Phase 5. Attendance, offline sync and incidents

- [ ] 11. Attendance domain and repository
  - [ ] 11.1 Domain pieces
    - Rename `EmployeeAttendance` to `AttendanceEntry` with the new fields (reason required for `ABSENT`), add `work_calendar`, `arrival_status`, `can_exit`, `sync_window`, `RoomCoverage`, `SiteCoverage`. Update the existing tests.
    - _Requirements: 6.1, 6.2, 6.4, 6.7, 8.2, 8.3, 8.4, 12.5_
  - [ ]* 11.2 Property tests
    - Work date in the site's zone, coverage definition (design properties 4 and 5).
    - _Requirements: 6.7, 8.3, 8.4, 11.2, 12.7_
  - [ ] 11.3 `AttendanceRepository` and `AttendanceQuery`
    - `list_by_employees_on_day`, `find_by_client_uuids`, `save_all` (one transaction, unique-index errors translated); `day_sheet`, `history`, `coverage` as one statement each. Fakes enforce the same unique rules. Adapter tests including a concurrent duplicate (two connections).
    - _Requirements: 7.6, 7.8, 8.1, 9.1, 11.3, 18.1_

- [ ] 12. Attendance use cases
  - [ ] 12.1 `attendance/me/arrive` and `attendance/me/exit`
    - `POST /attendance/me` and `/attendance/me/exit`, `GET /attendance/me` (`attendance/me/list`). Server-computed status, `schedule_missing`, duplicate handling by `client_uuid`, exit requires an arrival.
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.6, 12.1, 12.2_
  - [ ] 12.2 Update `attendance/record` and add `attendance/exit`
    - Group record by Coordinator (own room) or Manager (own site), `reason` rules, one `list_by_ids` query, all or nothing, 201 or 200 for all duplicates. `POST /attendance/exit` for others. An Employee gets 403.
    - _Requirements: 6.5, 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7, 7.8_
  - [ ] 12.3 Update `attendance/list`
    - Room sheets with `coverage`, `date`, `room_id`, `subsidiary_id`, scope per role (Coordinator own room, Manager own site, Director all).
    - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5_
  - [ ] 12.4 `attendance/history`
    - `GET /attendance/history`, date range of 92 days at most, filters, pagination, audit fields with the registering employee's name.
    - _Requirements: 9.1, 9.2, 9.3, 9.4_
  - [ ] 12.5 `attendance/coverage`
    - `GET /coverage`, incomplete sites first, fixed number of queries regardless of site count.
    - _Requirements: 11.1, 11.2, 11.3, 11.4_
  - [ ]* 12.6 Property test: no duplicate arrivals
    - Interleave group records, self arrivals and sync items for one employee and date (design property 7), against the test database.
    - _Requirements: 6.3, 7.6, 18.1_

- [ ] 13. Incidents
  - [ ] 13.1 Adapters
    - `IncidentRepository`, `IncidentQuery`, `IncidentTypeRepository` (Postgres, with `client_uuid` lookup and the joined registering name). Adapter tests.
    - _Requirements: 10.1, 10.3, 10.4_
  - [ ] 13.2 Update `incident/record` and `incident/list`
    - Description, `occurred_at`, `client_uuid` with idempotent replay, one `list_by_ids` query for all employees, scope through the policy, filters and pagination. Wire the router in `main.py` (not wired today).
    - _Requirements: 10.1, 10.2, 10.3, 10.4, 10.5, 10.6_

- [ ] 14. Offline sync
  - [ ] 14.1 `POST /sync` controller
    - Envelope validation (1 to 500 items, known types, `client_uuid` required), per-item call of the single-record use cases, per-item error mapping, 200 with `results`. Own transaction per item.
    - _Requirements: 12.3, 12.4, 12.6_
  - [ ] 14.2 End-to-end sync tests
    - One workday registered offline and uploaded in two batches, replay of the same body (all `duplicate`), an unauthorized item rejected without stopping the others, `occurred_at` out of window rejected, Monday record uploaded on Tuesday keeps Monday's work date.
    - _Requirements: 12.1, 12.2, 12.3, 12.4, 12.5, 12.7_
  - [ ]* 14.3 Property test: idempotent sync
    - Same body twice gives the same stored rows (design property 6).
    - _Requirements: 12.2, 12.3_

- [ ] 15. Checkpoint: attendance, sync and incidents
  - Ensure all tests pass, ask the user if questions arise.

## Phase 6. Reports and overview

- [ ] 16. Coordinator overview
  - [ ] 16.1 `CoordinatorQuery` and use cases
    - `coordinator/list` (`GET /coordinator`, with `incident_count` and `last_incident_at`) and `coordinator/incidents` (`GET /coordinator/{id}/incident`). A Coordinator caller gets 403. Adapter tests.
    - _Requirements: 17.1, 17.2_

- [ ] 17. Reports and CSV
  - [ ] 17.1 `ReportQuery` (Postgres)
    - `turnover` with `generate_series` over months, and four row iterators using server-side cursors with `itersize=1000`. Adapter tests with known data: hires, departures, absent days, headcount, a transfer.
    - _Requirements: 13.2, 13.3, 14.5_
  - [ ] 17.2 Report use cases
    - `report/turnover` (previous month by default, 24-month cap, `turnover_rate` in the domain) and `report/attendance`, `absences`, `incidents`, `personnel_changes` (92-day cap for attendance and absences), scope through `resolve_scope("report")`.
    - _Requirements: 13.1, 13.2, 13.4, 14.2, 14.4, 14.6_
  - [ ] 17.3 CSV encoder and `GET /report/{kind}`
    - `controllers/csv_stream.py` (BOM, `\r\n`, formula guard, `Content-Disposition`), `StreamingResponse`, `format=csv` or the JSON envelope, a separate pool of 2 connections for exports. Tests: headers, quoting, injection guard, authorization errors before streaming starts, Coordinator and Employee get 403.
    - _Requirements: 14.1, 14.2, 14.3, 14.5, 14.6_
  - [ ]* 17.4 Property tests
    - CSV round trip and guard, turnover rate (design properties 8 and 10).
    - _Requirements: 13.2, 14.3_

## Phase 7. Courses and aliases

- [ ] 18. Courses (management)
  - [ ] 18.1 Update models and adapters
    - `Capacitation` with `subsidiary_id`, `starts_at`, `due_at`; `EmployeeCapacitation` with `due_at` and `overdue`; `CapacitationRepository.list(scope)` with the creator name joined; `EmployeeCapacitationRepository` with `find_by_id`, `complete`, `list(filter, page)`, `list_for_employee`. Adapter tests for the pending unique index and the state check.
    - _Requirements: 15.1, 15.5, 15.6, 15.8_
  - [ ] 18.2 Update `capacitation/create`, `capacitation/list`, add `capacitation/get`
    - Dates validation, site rules (a Director without a site creates a Foundation-wide course), `course_scope` for reading. Wire `GET /capacitation` and `GET /capacitation/{id}`.
    - _Requirements: 15.1, 15.2, 15.3, 15.4_
  - [ ] 18.3 Update `capacitation/assign`, add `capacitation/assignment/list`
    - `require_course_target`, optional `due_at`, 409 only for a pending duplicate, `GET /capacitation/assignment` with filters and `overdue`.
    - _Requirements: 15.5, 15.6, 15.7, 15.8_

- [ ] 19. Courses (employee view)
  - [ ] 19.1 `capacitation/me/list`, `me/get`, `me/complete`
    - `GET /capacitation/me` (pending by default), `GET /capacitation/me/{id}` (another employee's assignment gives 404), `POST /capacitation/me/{id}/completion` (409 when not pending). Fill the empty scaffolds.
    - _Requirements: 16.1, 16.2, 16.3_

- [ ] 20. Role aliases
  - [ ] 20.1 `RoleAliasRepository` and use cases
    - Fake and Postgres adapter (`upsert`, `delete`, `list(scope)`), `role_alias/list`, `set`, `delete`, routes `GET /role-alias`, `PUT` and `DELETE /role-alias/{role_id}`. Roles that are not aliasable return 400. Tests that `role_alias` appears in `EmployeeView`, `/session`, coordinator lists and Director lists.
    - _Requirements: 17.3, 17.4, 17.5, 17.6_

- [ ] 21. Checkpoint: reports, courses and aliases
  - Ensure all tests pass, ask the user if questions arise.

## Phase 8. Privacy

- [ ] 22. Privacy notice and ARCO
  - [ ] 22.1 Notice and acceptance
    - `PrivacyRepository`, `privacy/notice` (from configuration), `privacy/accept`, routes `GET /privacy/notice` and `POST /privacy/acceptance`. Connect `privacy_notice_accepted` in the profile.
    - _Requirements: 19.1, 19.2, 2.1_
  - [ ] 22.2 ARCO requests
    - `ArcoRequestRepository`, `arco/create`, `arco/list_mine`, `arco/list`, `arco/resolve` and their routes. A closed request cannot change (409). Only a Director lists and resolves.
    - _Requirements: 19.3, 19.4, 19.5_
  - [ ] 22.3 Log hygiene test
    - Failed login, login and password change write no log record containing the password or the token.
    - _Requirements: 19.7_

## Phase 9. Verification and documentation

- [ ] 23. Route permission test
  - [ ] 23.1 `tests/infrastructure/http/test_route_permissions.py`
    - Table from requirements section 6. Every route has `x-permission` equal to the table. For real permissions, a token with all permissions except that one gets 403, and a token with only the other scope gets the scoped result.
    - _Requirements: 23.5, 1.2_

- [ ] 24. Performance and scalability
  - [ ] 24.1 `tests/perf/test_perf.py` (marked `perf`, skipped by default)
    - Load `load-test-seed.sql`; p95 of 10 sequential calls under 3 seconds for login, `POST /attendance` (20 records), `GET /attendance`, `GET /coverage`, `GET /employee`. Also check that the number of queries of `GET /coverage` does not change between 6 and 60 sites.
    - _Requirements: 11.3, 22.1, 22.2_

- [ ] 25. Documentation
  - [ ] 25.1 `docs/API.v1.md`
    - Every endpoint of requirements section 6: access rule, rows per role, parameters, errors, new claims, composite response shapes. Remove the memory-mode notes.
    - _Requirements: 23.1_
  - [ ] 25.2 `docs/RBAC.md` version 4, `docs/DATA-PROTECTION.md`, `README.md`, steering files
    - RBAC: permissions of migration 014, claims, token invalidation rule, closed questions. Data protection: personal data, purposes, measures, retention, ARCO procedure. README: required Postgres, variables, running tests with `TEST_POSTGRES_DSN`, perf tests. Steering: `structure.md` areas and the `AuthenticateUseCase` exception in `usecase-and-command.md`.
    - _Requirements: 19.6, 20.5, 23.2, 23.3_

- [ ] 26. Final checkpoint
  - Ensure all tests pass, ask the user if questions arise.
