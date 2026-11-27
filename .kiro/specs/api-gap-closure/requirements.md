# Requirements Document

Feature: API gap closure (`api-gap-closure`).

Status: DRAFT for review. Design: `design.md`. The task list (`tasks.md`) follows once the design is approved.

## Introduction

This spec closes the gap between `api/docs/REQUIREMENTS.v1.md` and the API as it exists today, and adds the access control that no use case enforces yet.

**Database basis.** The target schema is the one in `db/migrations/001` to `013` (repository `db`, commit `f12efb4`). The older copy in `integration/db` is out of scope. One more migration (`014`) is needed by this spec; see section 9.

**In scope:** HTTP API (`api/`), its tests and documentation (`docs/API.v1.md`, `docs/RBAC.md`, `README.md`), and migration `014`.

**Out of scope:** the Android app (it still points at another API), a push-notification channel, room creation screens beyond what RF-05 needs, real deployment and hosting, any change to `integration/`.

### 1.1 What exists today

| Area | State |
|---|---|
| Session | `POST /session`, `DELETE /session` work. `GET /session` is "not implemented". The token has no `permissions` or `subsidiary` claim. Revoked tokens are kept in memory. |
| Authorization | None. Every use case checks only that the session is valid. Any logged-in user can list another site's employees or register an employee with any `role_id`. |
| Employee | `POST /employee`, `GET /employee`. No personnel type, no termination, no transfer. |
| Attendance | `POST /attendance` (group, all or nothing, reasons not stored), `GET /attendance` (caller's room, today in UTC). No check-out, no staffing alert, no history. |
| Incident | Use cases exist but are not wired in `main.py`. No repository adapter for incidents or incident types. |
| Capacitation | `POST /capacitation`, `POST /capacitation/assignment`. The `capacitation/list` use case exists but has no route. |
| Scaffolds | Empty files for schedule read/edit, password change, room transfer, `capacitation/me/*` and subsidiary/room list. |
| Everything else | Not present: reports, CSV, coverage dashboard, sync, aliases, privacy, ARCO. |

## Glossary

| Term | Meaning |
|---|---|
| Caller | The employee identified by the access token. |
| Principal | The caller's role, subsidiary, permissions and token data, built from the token. |
| Site, subsidiary | Same thing. Subsidiary id 0 is the Null subsidiary used by Directors. |
| Work date | `AssistanceRecord.work_date`: a calendar day in the subsidiary's time zone. |
| Local permission | `*.local`: applies only to the caller's own subsidiary. |
| Global permission | `*.global`: applies to every subsidiary. |
| Foundation-wide course | A course whose `subsidiary_id` is 0. Visible to every site. |
| Self endpoint | An endpoint that acts only on the caller. It needs a valid token and no permission. |

## 3. Cross-cutting access control

### 3.1 Roles and permissions

Permissions come from `db` migrations `004`, `012` and `014`. The roles are Employee (id 1), Coordinator (2), Manager (3, "Responsable" or site manager) and Director (4).

| Permission | Employee | Coordinator | Manager | Director |
|---|:-:|:-:|:-:|:-:|
| `write.attendance.local` | x | x | x | |
| `read.attendance.local` | | x | x | |
| `read.attendance.global` | | | | x |
| `write.employee.local` | | | x | |
| `write.employee.global` | | | | x |
| `read.employee.local` | | x | x | |
| `read.employee.global` | | | | x |
| `write.incident.local` | | x | | |
| `read.incident.local` | | x | x | |
| `read.incident.global` | | | | x |
| `write.capacitation.local` | | x | x | |
| `write.capacitation.global` | | | | x |
| `write.employee_capacitation.local` | | x | x | |
| `read.capacitation.local` | | x | x | |
| `read.capacitation.global` | | | | x |
| `read.employee_capacitation.local` | | x | x | |
| `read.employee_capacitation.global` | | | | x |
| `write.role_alias.local` | | | x | |
| `read.report.local` (new in 014) | | | x | |
| `read.report.global` (new in 014) | | | | x |
| `read.coordinator.local` (new in 014) | | | x | |
| `read.coordinator.global` (new in 014) | | | | x |
| `read.arco_request.global` (new in 014) | | | | x |
| `write.arco_request.global` (new in 014) | | | | x |

Self endpoints need no permission: own attendance, own courses, own schedule, own password, role aliases of the caller's site, reference data (roles, personnel types, incident types), privacy acceptance and own ARCO requests.

### 3.2 Scope resolution

Every list and every write that targets a site goes through one domain policy. For a permission pair `X.local` / `X.global` and an optional requested `subsidiary_id`:

| Caller holds | Requested `subsidiary_id` | Result |
|---|---|---|
| `X.global` | absent | All sites. |
| `X.global` | present | That site. A site that does not exist returns 404. |
| `X.local` only | absent | The caller's own site. |
| `X.local` only | equals the caller's site | The caller's own site. |
| `X.local` only | another site | 403 `FORBIDDEN`. |
| neither | any | 403 `FORBIDDEN`. |

The global permission takes precedence when both are held (`RBAC.md` 7.3). The site always comes from the token, never from the body.

### 3.3 Rows each role sees in the main lists

| List | Employee | Coordinator | Manager | Director |
|---|---|---|---|---|
| `GET /employee` | 403 | own site | own site | all sites, `subsidiary_id` optional |
| `GET /attendance` | 403 (uses `/attendance/me`) | own room only | all rooms of own site, `room_id` optional | all sites, `subsidiary_id` and `room_id` optional |
| `GET /attendance/history` | 403 | own room only | own site | all sites |
| `GET /incident` | 403 | own site | own site | all sites |
| `GET /coverage` | 403 | own site | own site | all sites |
| `GET /capacitation` | 403 (uses `/capacitation/me`) | own site and Foundation-wide | own site and Foundation-wide | all, `subsidiary_id` optional |
| `GET /capacitation/assignment` | 403 | own site | own site | all sites |
| `GET /coordinator` | 403 | 403 | own site | all sites |
| `GET /report/*` | 403 | 403 | own site | all sites |
| `GET /role-alias` | own site | own site | own site | all sites, `subsidiary_id` optional |
| `GET /arco-request` | 403 | 403 | 403 | all |

A Coordinator's room is `Employee.room_id`. A Coordinator with no room gets 403 on the room-scoped lists, as `GET /attendance` does today.

### 3.4 Write rules that depend on the target

- A write whose target employee belongs to another site than the caller's returns 403 under a local permission. A target that does not exist returns 404.
- A Coordinator can act on attendance only for employees of their own room. A Manager can act on any room of their site.
- Role assignment rule: with `write.employee.local` (Manager) the target role must be Employee or Coordinator and the site must be the caller's. With `write.employee.global` (Director) any role and any site are allowed.
- A Director cannot record attendance or incidents (no write permission).

## Requirements

Each requirement uses EARS wording ("WHEN ... THE SYSTEM SHALL ..."). "Trace" lists the source requirements in `REQUIREMENTS.v1.md`.

### R1. Authorization foundation

Trace: RF-01, RNF-05, RNF-11.

User story: as the Foundation, I need every endpoint to enforce the role permissions, so that users only see and change what their profile allows.

1. WHEN a user logs in, THE SYSTEM SHALL issue a JWT (HS256) with claims `sub`, `jti`, `role` (role id), `role_name`, `subsidiary` (omitted for the Director), `permissions` (array), `iat` and `exp`, as in `RBAC.md` 7.2.
2. WHEN a protected endpoint is called, THE SYSTEM SHALL check in this order: signature and expiry (401), revocation (401), caller still exists and is not terminated (401), required permission (403), scope (3.2 and 3.4), then domain policies.
3. THE SYSTEM SHALL implement the permission and scope check once, as a domain policy used by every use case, and SHALL NOT repeat it inside individual use cases.
4. WHEN the caller's role, site, room or termination changed after the token was issued (a row in `EmployeeChange` with `changed_at` later than the token's `iat`), THE SYSTEM SHALL reject the token with 401, so the user logs in again and gets the new permissions.
5. WHEN a use case receives a request for a permission the token does not carry, THE SYSTEM SHALL respond 403 with `error.code = FORBIDDEN` and SHALL NOT reveal whether the target resource exists.
6. THE SYSTEM SHALL read permissions from the token. It SHALL NOT query the role tables on each request.

### R2. Session, profile and login protection

Trace: RF-01, RNF-05, RNF-11.

1. WHEN a user logs in with valid credentials, THE SYSTEM SHALL return the token, `expires_at` and a `profile` object: employee id, name, role name, role alias (R17), site, room, permissions, and whether the current privacy notice was accepted (R19).
2. WHEN a terminated employee logs in, THE SYSTEM SHALL respond 401 with the same message as for wrong credentials.
3. WHEN `GET /session` is called with a valid token, THE SYSTEM SHALL return the same `profile`.
4. WHEN an email reaches 5 failed logins within 15 minutes, THE SYSTEM SHALL respond 429 `TOO_MANY_ATTEMPTS` to further logins for that email for the next 15 minutes, even with the right password. The failed attempts are stored in the database.
5. WHEN a caller changes their password with `PUT /employee/me/password` (current and new password), THE SYSTEM SHALL verify the current password, store the new hash, and revoke the token used.
6. THE SYSTEM SHALL keep the login message identical for unknown email and wrong password.

### R3. Persistent token revocation

Trace: RNF-05, RNF-11.

1. WHEN a caller logs out, THE SYSTEM SHALL store the token's `jti` and `exp` in `RevokedToken`.
2. WHEN the API restarts, or a second instance runs, THE SYSTEM SHALL still reject revoked tokens.
3. THE SYSTEM SHALL delete `RevokedToken` rows whose `expires_at` has passed, at most once per hour.

### R4. Personnel catalog by site

Trace: RF-02, HS-02.

1. WHEN a caller with `write.employee.*` registers an employee, THE SYSTEM SHALL require `name`, `email`, `password`, `role_id` and `personnel_type_id`, and accept optional `room_id`, `schedule_id`, `subsidiary_id` (global permission only) and `hired_at`.
2. WHEN the role or site violates the rule in section 3.4, THE SYSTEM SHALL respond 403.
3. WHEN the room does not belong to the target site, THE SYSTEM SHALL respond 400.
4. WHEN the email already exists, ignoring case, THE SYSTEM SHALL respond 409.
5. WHEN a caller with `read.employee.*` lists employees, THE SYSTEM SHALL apply section 3.2 and accept the filters `room_id`, `personnel_type_id`, `role_id` and `active` (default true: not terminated).
6. WHEN a caller with `read.employee.*` requests `GET /employee/{id}`, THE SYSTEM SHALL apply the scope rule and return 403 for another site and 404 for a missing id.
7. THE SYSTEM SHALL return in each employee object: `id`, `name`, `email`, `role_id`, `role_name`, `role_alias`, `personnel_type_id`, `subsidiary_id`, `room_id`, `schedule_id`, `hired_at`, `terminated_at`. It SHALL NOT return `password_hash`.
8. WHEN a caller with `write.employee.*` calls `PATCH /employee/{id}`, THE SYSTEM SHALL update any of `name`, `personnel_type_id`, `room_id`, `schedule_id`, `role_id`, and `subsidiary_id` (global permission only), subject to section 3.4. This covers the room transfer and schedule edit scaffolds.
9. THE SYSTEM SHALL provide `GET /personnel-type`, `GET /role` and `GET /schedule` for any authenticated caller, and `GET /employee/me/schedule` for the caller's own schedule. A caller with no schedule gets an empty result, not an error (`RBAC.md` section 5 notes).

### R5. Site and room structure

Trace: RF-05 (minimum staffing).

1. WHEN a caller with `read.employee.*` calls `GET /subsidiary`, THE SYSTEM SHALL apply section 3.2. The Null subsidiary (id 0) is never listed.
2. WHEN a caller with `read.employee.*` calls `GET /room`, THE SYSTEM SHALL apply section 3.2 and accept `subsidiary_id`. Each room carries `required_personal` and the number of assigned employees.
3. WHEN a caller with `write.employee.*` calls `POST /room` or `PATCH /room/{id}` with `name` and `required_personal` (integer, 0 or more), THE SYSTEM SHALL save it for the caller's site, or for any site with the global permission. Room names are unique per site; a repeat returns 409.

### R6. Individual check-in and check-out

Trace: RF-03, HS-03, RNF-01.

1. WHEN any authenticated employee with `write.attendance.local` calls `POST /attendance/me`, THE SYSTEM SHALL record an arrival for the caller only. The status is `ON_TIME` when the arrival is at most 10 minutes after the shift start of the caller's schedule for that weekday, and `LATE` after that. The shift and room are stored as in the database triggers.
2. WHEN the caller has no schedule, or the schedule has no entry for today, THE SYSTEM SHALL record `ON_TIME` and mark the response `schedule_missing = true`.
3. WHEN the caller already has an arrival for the work date, THE SYSTEM SHALL respond 409.
4. WHEN the caller calls `POST /attendance/me/exit`, THE SYSTEM SHALL record an `EXITED` entry for the work date. It SHALL respond 409 if the caller has no arrival that day, or already has an exit.
5. WHEN a Coordinator or Manager calls `POST /attendance/exit` with `employee_ids`, THE SYSTEM SHALL record `EXITED` for each one within the caller's scope (3.4). The operation is all or nothing.
6. WHEN a caller calls `GET /attendance/me`, THE SYSTEM SHALL return the caller's entries for today (or `date`), so a complete daily record exists at the end of the day.
7. THE SYSTEM SHALL compute the work date in the subsidiary's time zone (`Subsidiary.timezone`), not in UTC.

### R7. Group attendance

Trace: RF-04, HS-04.

1. WHEN a Coordinator or Manager calls `POST /attendance` with `records[]` (`employee_id`, `status`, optional `reason`), THE SYSTEM SHALL record all of them or none.
2. THE SYSTEM SHALL accept only `ON_TIME`, `LATE` and `ABSENT` here. `EXITED` is recorded by R6.
3. WHEN a status is `ABSENT`, THE SYSTEM SHALL require a non-blank `reason` (at most 255 characters). For `LATE` the reason is optional.
4. WHEN a Coordinator includes an employee of another room, or any caller includes an employee of another site, THE SYSTEM SHALL respond 403.
5. WHEN a plain Employee calls `POST /attendance`, THE SYSTEM SHALL respond 403 and point to `/attendance/me`.
6. WHEN an employee already has an arrival entry for the work date, THE SYSTEM SHALL respond 409 for the whole request, and SHALL also respond 409 if the database unique index rejects a concurrent duplicate.
7. THE SYSTEM SHALL record `registered_by` from the caller and `registered_at` from the server clock.
8. WHEN a group of 20 employees is recorded, THE SYSTEM SHALL use a single database transaction and no per-employee lookups, so it takes fewer round trips than 20 individual calls.

### R8. Attendance listing and staffing alert

Trace: RF-05, HS-05, RNF-01, RNF-02.

1. WHEN a caller with `read.attendance.*` calls `GET /attendance`, THE SYSTEM SHALL apply sections 3.2 and 3.3 and accept `date` (default today in the site's zone), `room_id` and `subsidiary_id`.
2. THE SYSTEM SHALL group the result by room. Each room carries its employees with that day's entries, and a `coverage` block: `required`, `assigned`, `absent`, `present` (`ON_TIME` or `LATE`), `available` (`assigned - absent`) and `below_minimum`.
3. WHEN `available` is lower than `required_personal` for a room, THE SYSTEM SHALL set `below_minimum = true`. This is the alert the coordinator sees (RF-05). It is computed on each request. No push message is sent.
4. WHEN `required_personal` is 0, THE SYSTEM SHALL never set `below_minimum`.
5. WHEN a Coordinator lists attendance, THE SYSTEM SHALL return only their own room.

### R9. Attendance history and audit trail

Trace: RF-06, RF-09, HS-06, HS-09.

1. WHEN a caller with `read.attendance.*` calls `GET /attendance/history`, THE SYSTEM SHALL apply section 3.2 and accept `from`, `to` (work dates, at most 92 days apart), `employee_id`, `status`, `room_id` and `subsidiary_id`, plus pagination (R21).
2. THE SYSTEM SHALL return for each entry: employee, `status`, `reason`, `work_date`, `occurred_at`, shift, room, `registered_by` (id and name) and `registered_at`.
3. WHEN a Director calls it with no `subsidiary_id`, THE SYSTEM SHALL return entries of all sites. This is how the Director sees who registered each record and when.
4. THE SYSTEM SHALL never allow an attendance entry to be edited or deleted through the API.

### R10. Incidents

Trace: RF-06, RF-14, HS-06.

1. THE SYSTEM SHALL wire the incident routes in `main.py` and provide PostgreSQL and in-memory repositories for incidents and incident types.
2. WHEN a caller with `write.incident.local` calls `POST /incident` with `incident_type_id`, `employee_ids`, optional `description` (at most 500 characters), `occurred_at` and `client_uuid`, THE SYSTEM SHALL record it. Every implicated employee must belong to the caller's site (403 otherwise).
3. WHEN a caller with `read.incident.*` calls `GET /incident`, THE SYSTEM SHALL apply section 3.2 and accept `subsidiary_id`, `registered_by`, `employee_id`, `incident_type_id`, `from`, `to` and pagination.
4. THE SYSTEM SHALL return for each incident: id, type, description, employees, `registered_by` (id and name), `registered_at`, `occurred_at` and `subsidiary_id`.
5. WHEN a request carries a `client_uuid` that already exists, THE SYSTEM SHALL return the stored incident with 200 and SHALL NOT create another.
6. THE SYSTEM SHALL provide `GET /incident/type` for any authenticated caller.

### R11. Consolidated dashboard

Trace: RF-07, HS-07, RNF-08.

1. WHEN a caller with `read.attendance.*` calls `GET /coverage` with an optional `date` and `subsidiary_id`, THE SYSTEM SHALL apply section 3.2 and return one row per site: `subsidiary_id`, name, `required`, `assigned`, `absent`, `present`, `rooms_below_minimum` and `complete`.
2. THE SYSTEM SHALL set `complete = true` for a site only when no room is below its minimum. A site with no rooms that have a minimum is `complete`.
3. WHEN 60 or more sites exist, THE SYSTEM SHALL answer the Director's request with no `subsidiary_id` using a fixed number of queries (not one per site) in under 3 seconds (R22).
4. THE SYSTEM SHALL sort incomplete sites first.

### R12. Offline synchronization

Trace: RF-08, RNF-03, RNF-04, RNF-06, HS-08.

1. WHEN a record is sent to `POST /attendance`, `POST /attendance/me`, `POST /attendance/me/exit` or `POST /incident` with `client_uuid` and `occurred_at`, THE SYSTEM SHALL store both. `occurred_at` is the device time.
2. WHEN the same `client_uuid` arrives again, THE SYSTEM SHALL return the stored record with 200 and SHALL NOT create a duplicate or respond 409.
3. WHEN a caller sends `POST /sync` with an `items` array (`type` is `attendance` for a group entry of one employee, `attendance_self` for the caller's own arrival, `attendance_exit` for the caller's own exit or, with `employee_id`, another employee's, or `incident`, plus the same fields as the single endpoints), THE SYSTEM SHALL process each item independently and respond 200 with one result per item: `status` (`created`, `duplicate` or `rejected`), the stored record or an `error.code`.
4. THE SYSTEM SHALL check the permission and scope of every item in `POST /sync` with the same rules as the single endpoint. An unauthorized item is `rejected` with `FORBIDDEN` and does not stop the others.
5. WHEN `occurred_at` is more than 5 minutes in the future, or more than 7 days in the past, THE SYSTEM SHALL reject the item with `INVALID_REQUEST`.
6. WHEN `POST /sync` has more than 500 items, THE SYSTEM SHALL respond 400.
7. THE SYSTEM SHALL compute the work date from `occurred_at`, so a record made offline on Monday and uploaded on Tuesday belongs to Monday.

### R13. Turnover report

Trace: RF-10, HS-10.

1. WHEN a caller with `read.report.*` calls `GET /report/turnover` with optional `from`, `to` and `subsidiary_id`, THE SYSTEM SHALL apply section 3.2. When `from` and `to` are absent, THE SYSTEM SHALL use the previous calendar month.
2. THE SYSTEM SHALL return one row per site and month: `hires`, `departures`, `absent_days`, `headcount_start`, `headcount_end` and `turnover_rate` (departures divided by average headcount, or null when the average is 0).
3. THE SYSTEM SHALL take hires and departures from `EmployeeChange` (`HIRED`, `TERMINATED`) and absences from `AssistanceRecord` with status `ABSENT`.
4. THE SYSTEM SHALL cap the range at 24 months.

### R14. CSV export

Trace: RF-11.

1. WHEN a caller with `read.report.*` calls `GET /report/{kind}?format=csv`, with `kind` in `attendance`, `absences`, `incidents`, `personnel-changes` or `turnover`, THE SYSTEM SHALL return `text/csv; charset=utf-8` with a header row and a `Content-Disposition` file name. Without `format=csv` it returns the JSON envelope.
2. THE SYSTEM SHALL apply the same scope and filters (`from`, `to`, `subsidiary_id`) as the JSON report. A caller can export only what they can view.
3. THE SYSTEM SHALL write dates as ISO 8601, use `,` as separator, quote fields that contain commas, quotes or line breaks, and prefix any field that starts with `=`, `+`, `-` or `@` with `'` to prevent spreadsheet formula injection.
4. WHEN the range exceeds 92 days for `attendance` or `absences`, THE SYSTEM SHALL respond 400.
5. THE SYSTEM SHALL stream the file in chunks and SHALL NOT load the whole result in memory.
6. A Coordinator and an Employee SHALL get 403.

### R15. Training courses (management)

Trace: RF-12.

1. WHEN a caller with `write.capacitation.*` calls `POST /capacitation` with `name`, `description`, `starts_at`, `due_at` and optional `subsidiary_id`, THE SYSTEM SHALL create the course. `due_at` must not be earlier than `starts_at` (400).
2. WHEN the caller holds only the local permission, THE SYSTEM SHALL create the course in the caller's site and SHALL respond 403 if `subsidiary_id` names another site.
3. WHEN a Director omits `subsidiary_id`, THE SYSTEM SHALL create a Foundation-wide course (site 0).
4. WHEN a caller with `read.capacitation.*` calls `GET /capacitation` or `GET /capacitation/{id}`, THE SYSTEM SHALL apply section 3.3 (local callers also see Foundation-wide courses).
5. WHEN a caller with `write.employee_capacitation.local` calls `POST /capacitation/assignment` with `capacitation_id`, `employee_id` and optional `due_at`, THE SYSTEM SHALL assign it. The employee must belong to the caller's site (403) and the course must belong to that site or be Foundation-wide (403).
6. WHEN the employee already has the course pending, THE SYSTEM SHALL respond 409. A completed course can be assigned again.
7. WHEN a caller with `read.employee_capacitation.*` calls `GET /capacitation/assignment` with `capacitation_id`, `employee_id`, `is_pending`, `overdue` or `subsidiary_id`, THE SYSTEM SHALL apply section 3.2 and return each assignment with employee, course, `due_at`, `is_pending` and `accredited_at`, so progress can be monitored.
8. THE SYSTEM SHALL mark an assignment `overdue` when it is pending and its effective deadline (assignment `due_at`, otherwise the course's) is past.

### R16. Training courses (employee view)

Trace: RF-13.

1. WHEN an authenticated employee calls `GET /capacitation/me`, THE SYSTEM SHALL return the caller's assignments. By default only pending ones (`pending=false` returns all).
2. WHEN the caller calls `GET /capacitation/me/{assignment_id}`, THE SYSTEM SHALL return the course details (name, description, dates, deadline, state). An assignment of another employee returns 404.
3. WHEN the caller calls `POST /capacitation/me/{assignment_id}/completion`, THE SYSTEM SHALL set `is_pending = false` and `accredited_at` to the server time. A completed assignment returns 409.

### R17. Coordinator overview and role aliases

Trace: RF-14, RF-15, HS-02.

1. WHEN a caller with `read.coordinator.*` calls `GET /coordinator`, THE SYSTEM SHALL apply section 3.2 and return the coordinators with `incident_count` (incidents they registered) and `last_incident_at`. A Coordinator caller gets 403.
2. WHEN a caller with `read.coordinator.*` calls `GET /coordinator/{id}/incident`, THE SYSTEM SHALL return the incidents registered by that coordinator, in the same shape as R10, within the caller's scope.
3. WHEN a caller with `write.role_alias.local` calls `PUT /role-alias/{role_id}` with `alias` (not blank, at most 100 characters), THE SYSTEM SHALL create or replace the alias for that role in the caller's site. Only the Manager and Coordinator roles can have one (400 otherwise).
4. WHEN a Manager calls `DELETE /role-alias/{role_id}`, THE SYSTEM SHALL remove the alias of their own site.
5. WHEN any authenticated caller calls `GET /role-alias`, THE SYSTEM SHALL apply section 3.3. The Director sees all sites.
6. THE SYSTEM SHALL return `role_alias` (null when none) next to `role_name` in every employee object, in `/session`, in coordinator lists and in Director lists. The alias is the one of the employee's own site.

### R18. Data integrity

Trace: RNF-06.

1. THE SYSTEM SHALL rely on the database unique indexes (work-date, `client_uuid`, email, pending course) and translate their violations into 409 `CONFLICT`.
2. THE SYSTEM SHALL translate other constraint violations (check, foreign key) into 400 or 409, and SHALL NOT return a 500 for them.
3. THE SYSTEM SHALL keep each use case's database writes in one transaction.
4. THE SYSTEM SHALL preserve employee, work date, time and shift in every attendance record.

### R19. Privacy and ARCO rights

Trace: RNF-10.

1. WHEN anyone calls `GET /privacy/notice`, THE SYSTEM SHALL return the current notice `version`, `url` and a summary, read from configuration. No token is needed.
2. WHEN an authenticated caller calls `POST /privacy/acceptance` with the current `notice_version`, THE SYSTEM SHALL store it once per version (a repeat returns 200). A stale or unknown version returns 400.
3. WHEN an authenticated caller calls `POST /arco-request` with `request_type` (`ACCESS`, `RECTIFICATION`, `CANCELLATION`, `OPPOSITION`) and `description`, THE SYSTEM SHALL create an `OPEN` request. `GET /arco-request/me` lists the caller's requests.
4. WHEN a caller with `read.arco_request.global` calls `GET /arco-request` (filters `status`, `request_type`), THE SYSTEM SHALL return all requests. Other callers get 403.
5. WHEN a caller with `write.arco_request.global` calls `PATCH /arco-request/{id}` with `status` and `resolution_note`, THE SYSTEM SHALL update it and set `resolved_at` and `resolved_by` for `RESOLVED` and `REJECTED`. A closed request cannot be changed (409).
6. THE SYSTEM SHALL provide `docs/DATA-PROTECTION.md` listing the personal data stored, the purpose of each item, the protection measures and the ARCO procedure.
7. THE SYSTEM SHALL NOT write passwords, password hashes, tokens or full request bodies to logs.

### R20. Security hardening

Trace: RNF-05, RNF-11.

1. THE SYSTEM SHALL refuse to start without `JWT_SECRET` of at least 32 characters.
2. THE SYSTEM SHALL return the same 401 body for unknown email, wrong password and terminated employee.
3. THE SYSTEM SHALL require passwords of at least 8 characters on register and change.
4. THE SYSTEM SHALL return only the fields in the API contract for every object (no internal ids of metadata rows, no hashes).
5. THE SYSTEM SHALL document that production must run behind HTTPS, and that the Android app must not ship with cleartext traffic.

### R21. Pagination and filters

Trace: RNF-02, RNF-08.

1. THE SYSTEM SHALL accept `limit` (default 200, maximum 1000) and `offset` (default 0) on `GET /employee`, `GET /attendance/history`, `GET /incident`, `GET /capacitation/assignment` and `GET /coordinator`, and return `total` in the response.
2. WHEN `limit` or `offset` is invalid, THE SYSTEM SHALL respond 400 naming the field.
3. THE SYSTEM SHALL return results in a stable order (by id, or by date then id).

### R22. Performance and scalability

Trace: RNF-02, RNF-08.

1. WHEN the database holds 60 sites (about 1 300 employees and 30 days of attendance), THE SYSTEM SHALL answer login, `POST /attendance` (20 records), `GET /attendance`, `GET /coverage` and `GET /employee` in under 3 seconds each (measured at the 95th percentile on the test machine, 10 sequential runs).
2. THE SYSTEM SHALL NOT run a query per row in any list. Lists load related data with joins or batched queries. The existing loops in `RecordIncidentUseCase` and `ListCapacitationsUseCase` are replaced.
3. THE SYSTEM SHALL provide a seed script `db/seeds/load-test-seed.sql` that generates 60 or more sites with 30 days of attendance, and a test that runs the checks above against it.

### R23. Maintainability and documentation

Trace: RNF-09.

1. THE SYSTEM SHALL update `docs/API.v1.md` for every endpoint in this spec, including the access rule and the rows each role receives.
2. THE SYSTEM SHALL update `docs/RBAC.md` (catalogue, matrix, claims, open questions) and `README.md` (variables, run, test).
3. THE SYSTEM SHALL follow the layout and rules in `.kiro/steering/*.md`: one command and one use case per operation, ports in `domain/ports`, adapters named after technology and port, and wiring only in `main.py`.
4. THE SYSTEM SHALL have tests: commands (validation), the access policy (every role and scope row in 3.2 to 3.4), use cases with in-memory fakes, and Postgres adapters against a real PostgreSQL.
5. THE SYSTEM SHALL fail the build when a route has no permission declared (a test lists every route and its permission).

## 5. Traceability

| Source | Covered by |
|---|---|
| RF-01 | R1, R2 |
| RF-02 | R4, R5 |
| RF-03 | R6 |
| RF-04 | R7 |
| RF-05 | R5, R8 |
| RF-06 | R7, R9, R10 |
| RF-07 | R11 |
| RF-08 | R12 |
| RF-09 | R9 |
| RF-10 | R13 |
| RF-11 | R14 |
| RF-12 | R15 |
| RF-13 | R16 |
| RF-14 | R17 |
| RF-15 | R17 |
| RNF-01 | R6, R8 (simple self and group flows) |
| RNF-02 | R21, R22 |
| RNF-03, RNF-04 | R12 |
| RNF-05 | R1, R2, R3, R20 |
| RNF-06 | R12, R18 |
| RNF-07 | Not an API task. R20.5 covers the transport rule. |
| RNF-08 | R11, R21, R22 |
| RNF-09 | R23 |
| RNF-10 | R19 |
| RNF-11 | R1, R2, R3, R20 |

## 6. Endpoint inventory with access control

"Auth" means a valid token and no permission. "Local/global" follows section 3.2. Rows marked new are added by this spec.

| Method and path | Permission | Scope and role behaviour | Req |
|---|---|---|---|
| `POST /session` | public | Throttled per email. | R2 |
| `GET /session` (new) | auth | Own profile. | R2 |
| `DELETE /session` | auth | Persistent revocation. | R3 |
| `PUT /employee/me/password` (new) | auth | Self. | R2 |
| `GET /employee/me/schedule` (new) | auth | Self. Empty when none. | R4 |
| `GET /employee` | `read.employee.local` or `.global` | 3.2 plus filters. | R4 |
| `GET /employee/{id}` (new) | `read.employee.*` | 3.2. | R4 |
| `POST /employee` | `write.employee.local` or `.global` | Role and site rule 3.4. | R4 |
| `PATCH /employee/{id}` (new) | `write.employee.*` | 3.4. Site change needs global. | R4 |
| `POST /employee/{id}/termination` (new) | `write.employee.*` | `reason`, optional `date`. Manager cannot terminate a Manager or Director. | R4 |
| `DELETE /employee/{id}/termination` (new) | `write.employee.*` | Reinstate. Same limits. | R4 |
| `GET /personnel-type`, `GET /role`, `GET /schedule`, `GET /incident/type` (new) | auth | Reference data. | R4, R10 |
| `GET /subsidiary` (new) | `read.employee.*` | 3.2. Never lists site 0. | R5 |
| `GET /room` (new) | `read.employee.*` | 3.2. | R5 |
| `POST /room`, `PATCH /room/{id}` (new) | `write.employee.*` | Own site, or any with global. | R5 |
| `POST /attendance/me` (new) | `write.attendance.local` | Self only. Server computes status. | R6 |
| `POST /attendance/me/exit` (new) | `write.attendance.local` | Self only. | R6 |
| `GET /attendance/me` (new) | auth | Self. | R6 |
| `POST /attendance` | `write.attendance.local` | Coordinator: own room. Manager: own site. Employee: 403. | R7 |
| `POST /attendance/exit` (new) | `write.attendance.local` | Same as group record. | R6 |
| `GET /attendance` | `read.attendance.local` or `.global` | 3.3 row. Coverage block. | R8 |
| `GET /attendance/history` (new) | `read.attendance.*` | Coordinator: own room. Manager: site. Director: all. | R9 |
| `GET /coverage` (new) | `read.attendance.*` | 3.2. | R11 |
| `POST /incident` | `write.incident.local` | Coordinator only. Employees in own site. | R10 |
| `GET /incident` | `read.incident.*` | 3.2 plus filters. | R10 |
| `GET /coordinator`, `GET /coordinator/{id}/incident` (new) | `read.coordinator.*` | Manager: own site. Director: all. | R17 |
| `POST /sync` (new) | per item | Each item checked like its single endpoint. | R12 |
| `GET /report/{kind}` (new) | `read.report.local` or `.global` | Manager: own site. Director: all. `format=csv`. | R13, R14 |
| `POST /capacitation` | `write.capacitation.local` or `.global` | Local: own site. Global: any or Foundation-wide. | R15 |
| `GET /capacitation`, `GET /capacitation/{id}` (new) | `read.capacitation.*` | Local also sees Foundation-wide. | R15 |
| `POST /capacitation/assignment` | `write.employee_capacitation.local` | Employee in own site. Course own or Foundation-wide. | R15 |
| `GET /capacitation/assignment` (new) | `read.employee_capacitation.*` | 3.2. | R15 |
| `GET /capacitation/me`, `GET /capacitation/me/{id}` (new) | auth | Self. | R16 |
| `POST /capacitation/me/{id}/completion` (new) | auth | Self. | R16 |
| `GET /role-alias` (new) | auth | Own site. Director: all. | R17 |
| `PUT /role-alias/{role_id}`, `DELETE /role-alias/{role_id}` (new) | `write.role_alias.local` | Manager, own site. | R17 |
| `GET /privacy/notice` (new) | public | | R19 |
| `POST /privacy/acceptance` (new) | auth | Self. | R19 |
| `POST /arco-request`, `GET /arco-request/me` (new) | auth | Self. | R19 |
| `GET /arco-request` (new) | `read.arco_request.global` | Director. | R19 |
| `PATCH /arco-request/{id}` (new) | `write.arco_request.global` | Director. | R19 |

## 7. Non-functional constraints for the work

- Python 3.12, FastAPI, psycopg 3 (no new framework). Dependencies stay pinned in `requirements.txt`.
- Hexagonal rules from `.kiro/steering/architecture.md`. Authorization is a domain policy, not framework middleware.
- No endpoint returns a stack trace or SQL text.
- Timestamps in responses are ISO 8601 UTC. Work dates are `YYYY-MM-DD` in the site's zone.

## 8. Assumptions to review

These were not fixed by the source document. They are written as requirements above and can change before the design starts.

1. Grace period for `LATE` on self check-in: 10 minutes (R6.1).
2. Staffing alert uses `assigned - absent < required_personal` (R8.3).
3. A Manager can create only Employee and Coordinator roles (3.4).
4. `occurred_at` accepted from 7 days back to 5 minutes ahead (R12.5). `POST /sync` limit 500 items.
5. An employee marks their own course as completed (R16.3), as the empty `capacitation/me/complete` scaffold suggests. A stricter option is confirmation by a Coordinator or Manager.
6. Room creation and the minimum staffing use `write.employee.*`, since there is no room permission (R5.3).
7. Coordinators see the incidents of their whole site, not only their own (3.3).
8. Reports and CSV exports are limited to Manager and Director through a new `read.report.*` permission, since Coordinators already hold the read permissions they would otherwise reuse (R14.6).
9. Tokens issued before a role, site, room or termination change are rejected, using `EmployeeChange.changed_at` (R1.4). This adds one indexed lookup per request.
10. Pagination defaults: 200 rows, maximum 1000 (R21).
11. `reason` is required for `ABSENT` and optional for `LATE` (R7.3).
12. Privacy notice text and version live in configuration, and the Director resolves ARCO requests (R19).

## 9. Database changes required (migration `014`)

Migration `db/migrations/014-api-permissions-and-login-throttle.sql`:

1. Add permissions `read.report.local`, `read.report.global`, `read.coordinator.local`, `read.coordinator.global`, `read.arco_request.global`, `write.arco_request.global`, and assign them as in section 3.1.
2. Add table `LoginAttempt (id, email, attempted_at, succeeded)` with an index on `(lower(email), attempted_at)`.
3. Add `db/seeds/load-test-seed.sql` (not a migration) for R22.

`api/docs/RBAC.md` is updated in the same change, so the two stay in sync.

## 10. Open questions

None blocking. The assumptions in section 8 are the review points.
