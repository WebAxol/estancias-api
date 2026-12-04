# HTTP API v1

## Conventions

### Response envelope
Every response, including errors, is JSON with this shape:

```json
{ "success": true,  "message": "…", "data": { } }
{ "success": false, "message": "…", "error": { "code": "…" } }
```

- `data` appears only when `success` is `true` and the endpoint returns something. `error` appears only when `success` is `false`. They are mutually exclusive.
- `message` is human-readable. Clients must branch on `error.code` and the HTTP status, not on `message`.
- Request bodies are JSON objects (`Content-Type: application/json`) that carry all the data the operation needs.
- Timestamps are ISO 8601 in UTC.

### Authentication
Protected endpoints require `Authorization: Bearer <access_token>`, where the token comes from `POST /session`. The token is a JWT (HS256) with claims `sub` (employee id), `role` (role id), `role_name`, `subsidiary` (site id, omitted for the Director), `permissions` (sorted array), `jti` (token id), `iat` and `exp`. Permissions are read from the token, not from the database on each request.

Checks run in this order: signature and expiry (401), revocation (401), the caller still exists and is not terminated (401), the required permission (403), the scope (403 or 404), then the domain rules. A token issued before a change of the caller's role, site, room or termination is rejected with 401, so the user logs in again. Revoked tokens are stored in the database and survive a restart.

### Access rules
`auth` means a valid token and no permission. `X.local` applies to the caller's own site. `X.global` applies to every site, and wins when both are held. For a list with an optional `subsidiary_id`:

| Caller holds | `subsidiary_id` | Result |
|---|---|---|
| `X.global` | absent | Every site. |
| `X.global` | present | That site. 404 when it does not exist. |
| `X.local` only | absent or the caller's site | The caller's site. |
| `X.local` only | another site | 403 `FORBIDDEN`. |
| neither | any | 403 `FORBIDDEN`. |

A write on an employee of another site returns 403 under a local permission, and 404 when the target does not exist. A 403 never reveals whether the target exists.

Rows each role receives in the main lists:

| List | Employee | Coordinator | Manager | Director |
|---|---|---|---|---|
| `GET /employee` | 403 | own site | own site | every site |
| `GET /attendance` | 403 (use `/attendance/me`) | own room | every room of own site | every site |
| `GET /attendance/history` | 403 | own room | own site | every site |
| `GET /incident` | 403 | own site | own site | every site |
| `GET /coverage` | 403 | own site | own site | every site |
| `GET /capacitation` | 403 (use `/capacitation/me`) | own site and Foundation-wide | own site and Foundation-wide | every course |
| `GET /capacitation/assignment` | 403 | own site | own site | every site |
| `GET /coordinator` | 403 | 403 | own site | every site |
| `GET /report/{kind}` | 403 | 403 | own site | every site |
| `GET /report` | 403 | 403 | own site | every site |

### Endpoint index
| Method and path | Permission (`x-permission`) |
|---|---|
| `POST /session` | public (throttled per email) |
| `GET /session`, `DELETE /session` | `auth` |
| `PUT /employee/me/password`, `GET /employee/me/schedule` | `auth` |
| `GET /employee`, `GET /employee/{id}` | `read.employee.*` |
| `POST /employee`, `PATCH /employee/{id}`, `POST` and `DELETE /employee/{id}/termination` | `write.employee.*` |
| `PUT /employee/{employee_id}/permissions` | `write.employee_permission` + `write.employee.*` |
| `GET /personnel-type`, `GET /role`, `GET /schedule`, `GET /incident/type` | `auth` |
| `GET /subsidiary`, `GET /room` | `read.employee.*` |
| `POST /room`, `PATCH /room/{id}` | `write.employee.*` |
| `POST /attendance/me`, `POST /attendance/me/exit` | `write.attendance.local` |
| `GET /attendance/me` | `auth` |
| `POST /attendance`, `POST /attendance/exit` | `write.attendance.local` (Coordinator or Manager) |
| `GET /attendance`, `GET /attendance/history`, `GET /coverage` | `read.attendance.*` |
| `POST /incident` | `write.incident.local` |
| `GET /incident` | `read.incident.*` |
| `GET /coordinator`, `GET /coordinator/{id}/incident` | `read.coordinator.*` |
| `POST /sync` | per item |
| `GET /report/{kind}` | `read.report.*` |
| `GET /report` | `read.report.*` |
| `POST /capacitation` | `write.capacitation.*` |
| `GET /capacitation`, `GET /capacitation/{id}` | `read.capacitation.*` |
| `POST /capacitation/assignment` | `write.employee_capacitation.local` |
| `GET /capacitation/assignment` | `read.employee_capacitation.*` |
| `GET /capacitation/me`, `GET /capacitation/me/{id}`, `POST /capacitation/me/{id}/completion` | `auth` |


### Error codes
| HTTP | `error.code`         | Meaning                                              |
|------|----------------------|------------------------------------------------------|
| 400  | `INVALID_REQUEST`    | Body, query, or a field value is invalid. `message` names the field. |
| 401  | `UNAUTHENTICATED`    | Bad credentials, or missing, expired, or revoked token. |
| 403  | `FORBIDDEN`          | The caller may not act on a referenced resource.     |
| 404  | `NOT_FOUND`          | Referenced resource (or the route) does not exist.   |
| 405  | `METHOD_NOT_ALLOWED` | Method not supported on this route.                  |
| 409  | `CONFLICT`           | The resource already exists, or the operation duplicates an existing record. |
| 429  | `TOO_MANY_ATTEMPTS`  | Login throttled for the email.                       |
| 500  | `INTERNAL_ERROR`     | Unexpected failure. No internal details are exposed. |

Database constraint violations (unique, check, foreign key) are returned as 409 or 400, never as 500. A path id that is not an integer returns 400.

### List pages
Lists that accept `limit` (default 200, 1 to 1000) and `offset` (default 0) return `total`, the number of all matches. The order is stable, by id or by date then id. An invalid `limit` or `offset` returns 400.

### Employee object
```json
{
  "id": 12,
  "name": "Ana Lopez",
  "email": "ana@example.com",
  "role_id": 2,
  "role_name": "Coordinator",
  "role_alias": null,
  "personnel_type": "Unspecified",
  "subsidiary_id": 1,
  "room_id": null,
  "schedule_id": null,
  "hired_at": "2025-01-01",
  "terminated_at": null
}
```
`role_alias` is the alias of the employee's own site, `null` when none. `password_hash` is never returned. `personnel_type` is the name of the personnel type (for example `"Kitchen staff"`). Requests still take `personnel_type_id`.

When a list entry is returned with `withPermissions=true` (see "GET - List"), it additionally has a `permissions` field: an object mapping each permission name in the Coordinator role's permissions to `true` (held) or `false` (denied), for a Coordinator; `null` for every other role, and omitted entirely when `withPermissions` was not requested.

## Session

### POST - Login
`POST /session`. Public.

Request body:
| Field      | Type   | Required | Notes                      |
|------------|--------|----------|----------------------------|
| `email`    | string | yes      | Must contain `@`. Used as given, case-sensitive. |
| `password` | string | yes      | Not empty.                 |

Responses:
- 200 `data`: `{ "access_token": string, "token_type": "bearer", "expires_at": string, "profile": object }`. `profile` has `employee_id`, `name`, `email`, `role_id`, `role_name`, `subsidiary_id`, `subsidiary`, `room_id` and `permissions`.
- 400 `INVALID_REQUEST`: malformed body or invalid field.
- 401 `UNAUTHENTICATED`: unknown email, wrong password or terminated employee (same message for all).
- 429 `TOO_MANY_ATTEMPTS`: 5 failed attempts for the email within 15 minutes.

### GET - Profile
`GET /session`. Requires authentication (`x-permission: auth`). No body. Returns the caller's profile, the same object as `profile` in the login response.

Responses:
- 200 `data`: `profile` object with `employee_id`, `name`, `email`, `role_id`, `role_name`, `subsidiary_id`, `subsidiary`, `room_id` and `permissions`.
`subsidiary` is the caller's full site (`id`, `name`, `timezone`, `latitude`, `longitude`, `direction`), or `null` for a Director. Login returns the same object inside `profile`.
- 401 `UNAUTHENTICATED`: missing, invalid, expired or revoked token, terminated employee, or a role, site or room change after the token was issued.

### DELETE - Logout
`DELETE /session`. Requires authentication. No body. Revokes the presented token until it expires. A second call with the same token returns 401 because the token is already revoked.

Responses:
- 200: no `data`.
- 401 `UNAUTHENTICATED`: missing, invalid, or expired token.

## Employee

### GET - List
`GET /employee`. Requires `read.employee.local` or `read.employee.global` (`x-permission: read.employee.*`).

Rows per role: a Coordinator and a Manager get their own site, a Director gets every site (or the one in `subsidiary_id`). An Employee gets 403.

Query parameters (all optional):
| Parameter           | Type    | Notes |
|---------------------|---------|-------|
| `subsidiary_id`     | integer | Positive. A local caller may only name their own site. |
| `room_id`           | integer | Positive. |
| `personnel_type_id` | integer | Positive. |
| `role_id`           | integer | Positive. |
| `active`            | boolean | `true` (default) hides terminated employees, `false` returns only them. |
| `withPermissions`   | boolean | Default `false`. When `true`, requires `read.employee_permission` in addition to `read.employee.*`, and each entry of `data.employees[]` gains a `permissions` field (see "Employee object"). |
| `limit`, `offset`   | integer | Default 200 and 0. `limit` from 1 to 1000. |

Responses:
- 200 `data`: `{ "employees": [Employee], "total": 0 }`. `total` counts all matches, not only the page.
- 400 `INVALID_REQUEST`: invalid filter or page, or `withPermissions` is not `true` or `false`.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: the caller lacks the permission, or a local caller names another site.
- 404 `NOT_FOUND`: the requested site does not exist.

### GET - Detail
`GET /employee/{id}`. Requires `read.employee.*`. Same scope as the list.

Responses:
- 200 `data`: `{ "employee": Employee }`.
- 400 `INVALID_REQUEST`: `id` is not an integer.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: the caller lacks the permission, or the employee belongs to another site (local permission).
- 404 `NOT_FOUND`: the employee does not exist.

### PATCH - Update
`PATCH /employee/{id}`. Requires `write.employee.local` or `write.employee.global` (`x-permission: write.employee.*`). Updates an employee, including room transfer and schedule change.

Access rule: the role and site rule of "POST - Register" applies to the employee's current role and site, and to the new role and site when they change. A Manager can only manage an Employee or a Coordinator of their own site, and cannot move anyone to another site. A Director can manage any role and site. Employees and Coordinators get 403.

Request body: at least one of the fields below.
| Field               | Type    | Notes |
|---------------------|---------|-------|
| `name`              | string  | |
| `personnel_type_id` | integer | Positive. |
| `room_id`           | integer | Positive. Must belong to the employee's site after the update. |
| `schedule_id`       | integer | Positive. |
| `role_id`           | integer | Positive. Subject to the assignment rule. |
| `subsidiary_id`     | integer | Positive. Only a Director (global permission) can change it. |

Responses:
- 200 `data`: `{ "employee": Employee }`.
- 400 `INVALID_REQUEST`: malformed body, no field to update, or an invalid value.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: the caller lacks the permission, or the target, new role or new site breaks the assignment rule.
- 404 `NOT_FOUND`: the employee or the new site does not exist, or the new room does not exist or is not in the employee's site.

### POST - Terminate
`POST /employee/{id}/termination`. Requires `write.employee.*`. Same access rule as the update. A Manager cannot terminate a Manager or a Director.

Request body:
| Field           | Type   | Required | Notes |
|-----------------|--------|----------|-------|
| `reason`        | string | yes      | Not blank. At most 255 characters. |
| `terminated_at` | string | no       | `YYYY-MM-DD`. Default today. Not before `hired_at`. |

Responses:
- 200 `data`: `{ "employee": Employee }` with `terminated_at` set. A terminated employee can no longer log in, and their tokens are rejected with 401.
- 400 `INVALID_REQUEST`: invalid body, date before `hired_at`, or the employee is already terminated.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: the caller lacks the permission, or cannot manage the target.
- 404 `NOT_FOUND`: the employee does not exist.

### DELETE - Reinstate
`DELETE /employee/{id}/termination`. Requires `write.employee.*`. Same access rule as the termination. No body. Clears the termination.

Responses:
- 200 `data`: `{ "employee": Employee }` with `terminated_at` `null`.
- 400 `INVALID_REQUEST`: the employee is not terminated, or `id` is not an integer.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: the caller lacks the permission, or cannot manage the target.
- 404 `NOT_FOUND`: the employee does not exist.

### PUT - Override permissions
`PUT /employee/{employee_id}/permissions`. Requires `write.employee_permission`, in addition to `write.employee.local` or `write.employee.global` (`x-permission: write.employee_permission`). Replaces the full set of permissions denied to a Coordinator, on top of the permissions their role already grants.

Access rule: the caller must hold `write.employee_permission` and a matching `write.employee.*` scope; a local caller may only target an employee of their own site. The target must be a Coordinator and must not be the caller themselves. Each submitted permission must exist, must belong to the Coordinator role's permissions, and must not be `write.attendance.local` (never deniable).

Request body:
| Field                 | Type            | Required | Notes |
|-----------------------|-----------------|----------|-------|
| `denied_permissions`  | array of string | yes      | Permission names to deny. May be empty (clears all denies) or contain duplicates. |

Responses:
- 200 `data`: `{ "permissions": { "write.attendance.local": true, "write.incident.local": false, ... } }`. One entry per permission the Coordinator role grants; `true` when still held, `false` when denied.
- 400 `INVALID_REQUEST`: malformed body, `employee_id` is not an integer, the target is not a Coordinator, the caller targets themselves, an unknown permission name, a permission outside the Coordinator role's permissions, or `write.attendance.local` submitted.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: the caller lacks `write.employee_permission` or `write.employee.*`, or a local caller targets another site.
- 404 `NOT_FOUND`: the employee does not exist or is terminated.

### GET - Own schedule
`GET /employee/me/schedule`. Requires authentication. Returns the caller's schedule.
Responses:
- 200 `data`: `{ "schedule": Schedule }`, same shape as an item of `GET /schedule`. `{ "schedule": null }` when the caller has no schedule.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 404 `NOT_FOUND`: caller no longer exists.
### POST - Register
`POST /employee`. Requires `write.employee.local` or `write.employee.global` (`x-permission: write.employee.*`). Creates an employee.

Access rule: a Manager can create an Employee or a Coordinator in their own site. A Director can create any role in any site. Employees and Coordinators get 403.

Request body:
| Field               | Type    | Required | Notes                                                                 |
|---------------------|---------|----------|-----------------------------------------------------------------------|
| `name`              | string  | yes      | Not blank.                                                            |
| `email`             | string  | yes      | Must contain `@`. Unique, ignoring case.                              |
| `password`          | string  | yes      | Not empty. Stored hashed (bcrypt).                                    |
| `role_id`           | integer | yes      | Positive. Must be an existing role.                                   |
| `personnel_type_id` | integer | yes      | Positive.                                                             |
| `room_id`           | integer | no       | Positive. Must belong to the target site.                             |
| `schedule_id`       | integer | no       | Positive.                                                             |
| `subsidiary_id`     | integer | no       | Positive. Defaults to the caller's site. Required for a Director.     |
| `hired_at`          | string  | no       | `YYYY-MM-DD`. Defaults to today.                                      |

Responses:
- 201 `data`: `{ "employee": Employee }` with `id`, `name`, `email`, `role_id`, `role_name`, `role_alias`, `personnel_type`, `subsidiary_id`, `room_id`, `schedule_id`, `hired_at`, `terminated_at`.
- 400 `INVALID_REQUEST`: malformed body, unknown `role_id`, unknown `personnel_type_id` or `schedule_id`, or `room_id` of another site.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: the role or site breaks the assignment rule.
- 404 `NOT_FOUND`: `subsidiary_id` or `room_id` does not exist.
- 409 `CONFLICT`: email already registered.
### PUT - Change password
`PUT /employee/me/password`. Requires authentication (`x-permission: auth`). Changes the caller's own password and revokes the token used, so the caller logs in again.
Request body:
| Field              | Type   | Required | Notes                         |
|--------------------|--------|----------|-------------------------------|
| `current_password` | string | yes      | Must match the stored password. |
| `new_password`     | string | yes      | At least 8 characters.        |
Responses:
- 200: no `data`.
- 400 `INVALID_REQUEST`: missing field or `new_password` shorter than 8 characters.
- 401 `UNAUTHENTICATED`: missing, invalid, expired or revoked token, or `current_password` is wrong.
- 404 `NOT_FOUND`: caller no longer exists.
## Catalog
Reference lists. Any authenticated caller may read them (`x-permission: auth`).
### GET - Personnel types, roles and schedules
`GET /personnel-type`, `GET /role` and `GET /schedule`. Items are ordered by id.
- `/personnel-type` 200 `data`: `{ "personnel_types": [{ "id": 0, "name": "Unspecified", "description": "..." }] }`. Includes the default type 0.
- `/role` 200 `data`: `{ "roles": [{ "id": 1, "name": "Employee", "description": null }] }`. Only the four assignable roles; the Null role is not listed.
- `/schedule` 200 `data`: `{ "schedules": [{ "id": 4, "name": "Morning", "days": [{ "day": "Mo", "entry_time": "06:00:00", "exit_time": "14:00:00" }] }] }`. Only active schedules. `day` is one of `Mo Tu We Th Fr Sa Su`.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
### GET - Incident types
`GET /incident/type`. Same rules as above. 200 `data`: `{ "incident_types": [{ "id": 2, "name": "Late arrival", "description": null }] }`. 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
## Attendance
### Attendance object
```json
{
  "id": 5,
  "employee_id": 12,
  "status": "ON_TIME",
  "registered_by": 10,
  "registered_at": "2025-01-01T12:00:00+00:00",
  "occurred_at": "2025-01-01T12:00:00+00:00",
  "work_date": "2025-01-01",
  "reason": null,
  "client_uuid": null
}
```
`occurred_at` is the device time of the event. `work_date` is its calendar day in the time zone of the employee's site. `reason` and `client_uuid` are `null` when not set.
### GET - List
`GET /attendance`. Requires `read.attendance.local` or `read.attendance.global`. Returns one flat list of the active employees in scope, each with their entries for the work date.

Rows per role: a Coordinator gets the employees of their own room, a Manager those of their site, a Director those of every site.

Query parameters (all optional):
- `date`: work date `YYYY-MM-DD`. Default: today in each site's time zone.
- `subsidiary_id`: a Manager may only pass their own site, a Coordinator may not pass another site.
- `room_id`: narrows to one room. A Coordinator may only pass their own room.

Responses:
- 200 `data`: `{ "employees": [Attendance row] }`, ordered by employee id.
- 400 `INVALID_REQUEST`: `date` is not `YYYY-MM-DD`, or an id is not a positive integer.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: the caller lacks the permission (an Employee), a Coordinator has no room, or the requested site or room is outside the caller's scope.
- 404 `NOT_FOUND`: the requested site does not exist, or the room does not exist or is not in the requested site.

Attendance row:
```json
{ "employee": Employee, "attendances": [Attendance] }
```
An employee without an entry has an empty `attendances`, and can have more than one entry (for example `EXITED` plus another). Staffing per room or site is in `GET /coverage`.
### GET - History
`GET /attendance/history`. Requires `read.attendance.local` or `read.attendance.global`. Returns a page of attendance entries with audit fields, newest work date first.
Rows per role: a Coordinator gets their own room only, a Manager their own site, a Director every site.
Query parameters:
- `from`, `to` (required): work dates `YYYY-MM-DD`, both included, `to` not before `from`, at most 92 days apart.
- `employee_id`, `status` (`ON_TIME`, `LATE`, `ABSENT`, `EXITED`), `room_id`, `subsidiary_id`: optional filters inside the caller's scope.
- `limit` (default 200, 1 to 1000) and `offset` (default 0).
Responses:
- 200 `data`: `{ "attendances": [History entry], "total": 120 }`. `total` counts all matches, not only the page.
- 400 `INVALID_REQUEST`: missing or malformed dates, range over 92 days, invalid id, status, `limit` or `offset`.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: the caller lacks the permission (an Employee), a Coordinator has no room, or the requested site or room is outside the caller's scope.
- 404 `NOT_FOUND`: the requested site or room does not exist.
History entry: the Attendance object plus `employee_name`, `room_id`, `schedule_id` and `registered_by_name` (name of the employee who registered the entry).
### GET - Coverage
`GET /coverage`. Requires `read.attendance.local` or `read.attendance.global`. Returns one row per site with its staffing for a work date, incomplete sites first. It runs a fixed number of queries whatever the number of sites.
Rows per role: a Coordinator and a Manager get their own site, a Director every site.
Query parameters (all optional):
- `date`: work date `YYYY-MM-DD`. Default: today in each site's time zone.
- `subsidiary_id`: narrows to one site. A Coordinator or Manager may only pass their own site.
Responses:
- 200 `data`: `{ "sites": [Site coverage] }`. Sites with `complete = false` come first, then ordered by site id.
- 400 `INVALID_REQUEST`: `date` is not `YYYY-MM-DD`, or `subsidiary_id` is not a positive integer.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: the caller lacks the permission (an Employee), or the requested site is not the caller's.
- 404 `NOT_FOUND`: the requested site does not exist.
Site coverage:
```json
{ "subsidiary_id": 2, "name": "Seed Puebla", "date": "2026-11-26", "required": 14, "assigned": 15, "absent": 3, "present": 11, "rooms_below_minimum": 1, "complete": false }
```
The numbers are the sums over the site's rooms (`available = assigned - absent`; a room is below minimum when `required > 0` and `available < required`). `complete` is `true` when no room is below its minimum, so a site with no minimums is complete. `assigned` uses the employees' current rooms, so a past `date` reflects today's room assignments.
### POST - Record
`POST /attendance`. Requires `write.attendance.local` (`x-permission: write.attendance.local`), and the role Coordinator or Manager. Records attendance for several employees at once. The operation is all or nothing: if any entry fails, nothing is saved. It runs in one transaction.

Access rule: a Coordinator can record only employees of their own room, a Manager any employee of their site. An Employee gets 403 and uses `POST /attendance/me`. A Director has no write permission and gets 403.

Request body:
| Field                    | Type    | Required | Notes |
|--------------------------|---------|----------|-------|
| `records`                | array   | yes      | Not empty. Each employee at most once. |
| `records[].employee_id`  | integer | yes      | Positive. Must exist and be in the caller's scope. |
| `records[].status`       | string  | yes      | `ON_TIME`, `LATE` or `ABSENT`. `EXITED` is rejected (use the exit endpoints). |
| `records[].reason`       | string  | for `ABSENT` | Not blank for `ABSENT`, optional for `LATE`. At most 255 characters. |
| `records[].occurred_at`  | string  | no       | ISO 8601 with time zone. Default: server time. At most 7 days in the past and 5 minutes in the future. |
| `records[].client_uuid`  | string  | no       | UUID that makes the item idempotent. |

The work date comes from `occurred_at` in the site's time zone. An employee cannot have two arrival records (`ON_TIME`, `LATE` or `ABSENT`) for the same work date. `registered_by` and `registered_at` come from the caller and the server clock.

Responses:
- 201 `data`: `{ "attendances": [Attendance], "duplicates": [employee_id] }`, in request order. `duplicates` lists the employees whose `client_uuid` was already stored, so nothing new was created for them.
- 200 `data`: same shape, when every item was a duplicate.
- 400 `INVALID_REQUEST`: malformed body, empty or repeated entries, invalid field or status, `ABSENT` without `reason`, or `occurred_at` outside the accepted window.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: the caller lacks the permission or is an Employee, or an employee belongs to another site, or (Coordinator) another room.
- 404 `NOT_FOUND`: a listed employee does not exist.
- 409 `CONFLICT`: an employee already has an arrival record for the work date, or a `client_uuid` belongs to another record.

### POST - Exit (group)
`POST /attendance/exit`. Same permission, access rule and scope as the group record. Records an `EXITED` entry for each listed employee, all or nothing.

Request body:
| Field           | Type  | Required | Notes |
|-----------------|-------|----------|-------|
| `employee_ids`  | array of integers | yes | Not empty, no repeated ids. |
| `occurred_at`   | string | no      | ISO 8601 with time zone, applies to every employee. Same window as above. |
| `client_uuids`  | array of strings | no | UUIDs, one per employee and as long as `employee_ids`. |

Responses:
- 201 `data`: `{ "attendances": [Attendance], "duplicates": [employee_id] }`. 200 when every item was a duplicate.
- 400 `INVALID_REQUEST`: malformed body, empty or repeated ids, invalid `client_uuids`, or `occurred_at` outside the window.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: the caller lacks the permission or is an Employee, or an employee is outside the caller's scope.
- 404 `NOT_FOUND`: a listed employee does not exist.
- 409 `CONFLICT`: an employee has no arrival (`ON_TIME` or `LATE`) that day, already has an exit, or a `client_uuid` belongs to another record.

### POST - Arrive (self)
`POST /attendance/me`. Requires `write.attendance.local`. Records an arrival for the caller only. The server computes the status: `ON_TIME` up to 10 minutes (`LATE_GRACE_MINUTES`) after the shift start of the caller's schedule for that weekday in the site's time zone, `LATE` after that. When the caller has no schedule, or the schedule has no entry for that weekday, the status is `ON_TIME` and `schedule_missing` is `true`.
Request body (optional, may be `{}`):
| Field         | Type   | Required | Notes                                                                 |
|---------------|--------|----------|-----------------------------------------------------------------------|
| `occurred_at` | string | no       | ISO 8601 with time zone. Default: server time. At most 7 days in the past and 5 minutes in the future. |
| `client_uuid` | string | no       | UUID that makes the request idempotent.                               |
Responses:
- 201 `data`: `{ "attendance": Attendance, "schedule_missing": boolean }`.
- 200 `data`: same shape, when `client_uuid` was already stored. Nothing new is created.
- 400 `INVALID_REQUEST`: `occurred_at` without time zone, not a date, or outside the accepted window; `client_uuid` not a UUID.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: the caller lacks `write.attendance.local` (a Director).
- 409 `CONFLICT`: the caller already has an arrival for that work date, or `client_uuid` belongs to another record.
### POST - Exit (self)
`POST /attendance/me/exit`. Requires `write.attendance.local`. Records an `EXITED` entry for the caller on the work date of `occurred_at`. Same body, 201 and 200 responses, and 400, 401 and 403 errors as the arrival. `data`: `{ "attendance": Attendance }`.
- 409 `CONFLICT`: the caller has no arrival (`ON_TIME` or `LATE`) that day, already has an exit, or `client_uuid` belongs to another record.
### GET - List own entries
`GET /attendance/me`. Requires authentication. Returns the caller's entries for `date` (`YYYY-MM-DD`, default today in the site's time zone), ordered by id.
Responses:
- 200 `data`: `{ "attendances": [Attendance] }`.
- 400 `INVALID_REQUEST`: `date` is not `YYYY-MM-DD`.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
## Sync
### POST - Upload offline records
`POST /sync`. Requires authentication (`x-permission: per item`). Uploads records made offline. Each item is processed on its own, by the same use case as its single endpoint, so the permission and scope rules are the same. Each item has its own transaction: a rejected item does not undo or stop the others.
Request body:
| Field                | Type   | Required | Notes                                                  |
|----------------------|--------|----------|--------------------------------------------------------|
| `items`              | array  | yes      | 1 to 500 objects (`SYNC_MAX_ITEMS`).                   |
| `items[].type`       | string | yes      | `attendance`, `attendance_self`, `attendance_exit` or `incident`. |
| `items[].client_uuid`| string | yes      | UUID. Required so that a retried upload never duplicates a record. |
| `items[].occurred_at`| string | no       | Device time, ISO 8601 with time zone. At most 7 days in the past and 5 minutes in the future. |

Item types and their other fields:
- `attendance`: one group entry, same fields as an element of `records` in `POST /attendance` (`employee_id`, `status`, `reason`). Same permission and scope as that endpoint.
- `attendance_self`: the caller's own arrival, same as `POST /attendance/me`.
- `attendance_exit`: the caller's own exit (`POST /attendance/me/exit`) or, with `employee_id`, another employee's exit (`POST /attendance/exit`).
- `incident`: same fields as `POST /incident` (`incident_type_id`, `employee_ids`, `description`).

The work date of each record comes from its `occurred_at`, so a record made on Monday and uploaded on Tuesday belongs to Monday.

Responses:
- 200 `data`: `{ "results": [Result] }`, one per item in request order. A `Result` is `{ "index": 0, "client_uuid": "...", "status": "created" | "duplicate" | "rejected", ... }`:
  - `created` and `duplicate` carry `data` with the stored record: `{ "attendance": Attendance }` (arrival also has `schedule_missing`) or `{ "incident": Incident }`. `duplicate` means the `client_uuid` was already stored, and nothing new was created.
  - `rejected` carries `error`: `{ "code": "FORBIDDEN", "message": "..." }`. The codes are those of the single endpoint: `INVALID_REQUEST`, `FORBIDDEN`, `NOT_FOUND`, `CONFLICT`, or `INTERNAL_ERROR`.
- 400 `INVALID_REQUEST`: `items` missing, empty, not an array or over 500 elements; an item that is not an object, has an unknown `type`, or has no `client_uuid`. Nothing is processed.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.

## Capacitation
### Capacitation object
```json
{
  "id": 3,
  "name": "Fire safety",
  "description": "Annual fire safety course",
  "subsidiary_id": 1,
  "starts_at": "2025-01-01",
  "due_at": "2025-02-01",
  "created_by": 10,
  "created_at": "2025-01-01T12:00:00+00:00"
}
```
`subsidiary_id` 0 is a Foundation-wide course, visible to every site. `starts_at` and `due_at` are `null` when not set. The list and detail responses add `created_by_name` (`null` when the creator no longer exists).
### GET - List
`GET /capacitation`. Requires `read.capacitation.local` or `.global`. A Coordinator or Manager gets the courses of their own site plus the Foundation-wide ones. A Director gets every course.

Query parameters:
| Parameter       | Type    | Notes |
|-----------------|---------|-------|
| `subsidiary_id` | integer | Optional. 0 selects Foundation-wide courses. A local caller may only name their own site. |

Responses:
- 200 `data`: `{ "capacitations": [Capacitation] }` ordered by `id`.
- 400 `INVALID_REQUEST`: `subsidiary_id` is not a non-negative integer.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: no read permission, or a local caller names another site.
- 404 `NOT_FOUND`: the requested site does not exist.
### GET - Detail
`GET /capacitation/{id}`. Same permission and visibility as the list.

Responses:
- 200 `data`: `{ "capacitation": Capacitation }`
- 400 `INVALID_REQUEST`: `id` is not a positive integer.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: no read permission, or the course belongs to another site.
- 404 `NOT_FOUND`: the course does not exist.
### POST - Create
`POST /capacitation`. Requires `write.capacitation.local` or `.global`. `created_by` and `created_at` come from the caller and the server clock.

Request body:
| Field           | Type    | Required | Notes |
|-----------------|---------|----------|-------|
| `name`          | string  | yes      | Not blank. At most 100 characters. |
| `description`   | string  | yes      | Not blank. At most 255 characters. |
| `starts_at`     | string  | no       | Date `YYYY-MM-DD`. |
| `due_at`        | string  | no       | Date `YYYY-MM-DD`. Not before `starts_at`. |
| `subsidiary_id` | integer | no       | 0 or greater. Omitted: a Director creates a Foundation-wide course (0), a local caller creates it in their own site. A local caller naming another site, or 0, gets 403. |

Responses:
- 201 `data`: `{ "capacitation": Capacitation }`
- 400 `INVALID_REQUEST`: malformed body or invalid field, including `due_at` before `starts_at`.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: no write permission, or a local caller names another site.
- 404 `NOT_FOUND`: the named site does not exist.
### POST - Assign
`POST /capacitation/assignment`. Requires `write.employee_capacitation.local` (`x-permission: write.employee_capacitation.local`), held by a Coordinator and a Manager. An Employee and a Director get 403. Marks a capacitation as required (pending) for an employee of the caller's site. The course must belong to the caller's site or be Foundation-wide. `assigned_by` and `assigned_at` come from the caller and the server clock. The caller may assign to themself. An employee who completed the course before can be assigned it again.

Request body:
| Field             | Type    | Required | Notes     |
|-------------------|---------|----------|-----------|
| `capacitation_id` | integer | yes      | Positive. Must exist. |
| `employee_id`     | integer | yes      | Positive. Must exist and belong to the caller's site. |
| `due_at`          | string  | no       | Date `YYYY-MM-DD`. Deadline of this assignment. It overrides the course's `due_at`. |

Assignment object:
```json
{
  "id": 8,
  "employee_id": 12,
  "capacitation_id": 3,
  "is_pending": true,
  "due_at": "2025-03-01",
  "assigned_by": 10,
  "assigned_at": "2025-01-01T12:00:00+00:00"
}
```
`due_at` is `null` when not set.

Responses:
- 201 `data`: `{ "assignment": Assignment }`
- 400 `INVALID_REQUEST`: malformed body or invalid field.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: no write permission, the employee belongs to another site, or the course belongs to another site and is not Foundation-wide.
- 404 `NOT_FOUND`: the employee or the capacitation does not exist.
- 409 `CONFLICT`: the employee already has this capacitation pending.

### GET - List assignments
`GET /capacitation/assignment`. Requires `read.employee_capacitation.local` or `.global` (`x-permission: read.employee_capacitation.*`). A Coordinator or Manager sees the assignments of employees of their own site. A Director sees every site. An Employee gets 403. Ordered by `id`.

Query parameters (all optional):
| Parameter         | Type    | Notes |
|-------------------|---------|-------|
| `subsidiary_id`   | integer | Site of the assigned employees. A Coordinator or Manager may only name their own site. |
| `capacitation_id` | integer | Positive. |
| `employee_id`     | integer | Positive. |
| `is_pending`      | boolean | `true` or `false`. |
| `overdue`         | boolean | `true`: pending and past the deadline. `false`: all others. |
| `limit`           | integer | 1 to 1000. Default 200. |
| `offset`          | integer | 0 or more. Default 0. |

An assignment is overdue when it is pending and its deadline is before today (server date). The deadline is the assignment's `due_at`, or the course's `due_at` when the assignment has none.

Each item is the Assignment object plus `accredited_at` (`null` while pending), `employee_name`, `capacitation_name`, `course_due_at` and `overdue`.

Responses:
- 200 `data`: `{ "assignments": [AssignmentView], "total": 12 }`. `total` counts all matches, not only the page.
- 400 `INVALID_REQUEST`: a filter is not valid, including a non-boolean `is_pending` or `overdue`, or a bad `limit` or `offset`.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: no read permission, or a local caller names another site.
- 404 `NOT_FOUND`: the requested site does not exist.
### GET - List own assignments
`GET /capacitation/me`. Requires authentication (`x-permission: auth`). Returns the caller's assignments ordered by `id`. Only pending ones by default, `pending=false` returns all.

Query parameters:
| Parameter | Type    | Notes |
|-----------|---------|-------|
| `pending` | boolean | `true` (default) or `false`. |

Each item is the same AssignmentView as in the assignment list.

Responses:
- 200 `data`: `{ "assignments": [AssignmentView] }`.
- 400 `INVALID_REQUEST`: `pending` is not `true` or `false`.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
### GET - Own assignment detail
`GET /capacitation/me/{id}`. Requires authentication (`x-permission: auth`). Returns one of the caller's assignments with the course name and deadline.

Responses:
- 200 `data`: `{ "assignment": AssignmentView }`.
- 400 `INVALID_REQUEST`: `id` is not a positive integer.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 404 `NOT_FOUND`: the assignment does not exist or belongs to another employee.
### POST - Complete own assignment
`POST /capacitation/me/{id}/completion`. Requires authentication (`x-permission: auth`). Marks the caller's pending assignment as completed. `is_pending` becomes `false` and `accredited_at` is the server time. No body.

Responses:
- 200 `data`: `{ "assignment": AssignmentView }`.
- 400 `INVALID_REQUEST`: `id` is not a positive integer.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 404 `NOT_FOUND`: the assignment does not exist or belongs to another employee.
- 409 `CONFLICT`: the assignment is not pending.
## Incident
### Incident object
```json
{
  "id": 4,
  "incident_type_id": 2,
  "description": "Spill in the kitchen",
  "employee_ids": [11, 12],
  "registered_by": 10,
  "registered_at": "2025-01-01T12:00:00+00:00",
  "occurred_at": "2025-01-01T11:55:00+00:00",
  "subsidiary_id": 1,
  "client_uuid": "6f1f4c1e-7d11-4a39-9a43-0f3b9e6c2a10"
}
```
`description` and `client_uuid` are `null` when not sent. `occurred_at` is the device time of the event, `registered_at` the server time.
The list adds `incident_type_name` and `registered_by_name` to each incident.
### GET - List
`GET /incident`. Requires `read.incident.local` or `read.incident.global` (`x-permission: read.incident.*`). A Coordinator or Manager sees their own site, a Director sees every site. An Employee gets 403. Newest `occurred_at` first.
Query parameters (all optional):
| Parameter          | Type    | Notes |
|--------------------|---------|-------|
| `subsidiary_id`    | integer | Narrows the list. A Coordinator or Manager may only ask for their own site. |
| `registered_by`    | integer | Employee who registered the incident. |
| `employee_id`      | integer | Incidents that involve this employee. |
| `incident_type_id` | integer | |
| `from`, `to`       | date `YYYY-MM-DD` | Date of `occurred_at` in the site's time zone, both included. |
| `limit`, `offset`  | integer | Default 200 and 0. `limit` from 1 to 1000. |
Responses:
- 200 `data`: `{ "incidents": [Incident], "total": 0 }`. `total` counts all matches, not only the page.
- 400 `INVALID_REQUEST`: invalid filter, date or page.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: the caller lacks the permission or asks for another site.
- 404 `NOT_FOUND`: `subsidiary_id` does not exist.
### POST - Record
`POST /incident`. Requires `write.incident.local` (`x-permission: write.incident.local`): only a Coordinator. Registers an incident involving one or more employees of the caller's site. `registered_by` and `registered_at` come from the caller and the server clock. The caller may be one of the implicated employees.
Request body:
| Field              | Type    | Required | Notes |
|--------------------|---------|----------|-------|
| `incident_type_id` | integer | yes      | Positive. Must exist. |
| `employee_ids`     | array of integers | yes | Not empty, no repeated ids. Each must be positive, exist and belong to the caller's site. |
| `description`      | string  | no       | At most 500 characters. |
| `occurred_at`      | string  | no       | ISO 8601 with time zone. Defaults to the server time. At most 7 days in the past and 5 minutes in the future. |
| `client_uuid`      | string  | no       | UUID. Makes the request idempotent. |
Responses:
- 201 `data`: `{ "incident": Incident }`
- 200 `data`: `{ "incident": Incident }`. The `client_uuid` was already stored by the caller. The stored incident is returned and nothing is created.
- 400 `INVALID_REQUEST`: malformed body or invalid field, or `occurred_at` outside the accepted window.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: the caller lacks the permission, or an employee belongs to another site.
- 404 `NOT_FOUND`: an employee or the incident type does not exist.
- 409 `CONFLICT`: the `client_uuid` belongs to an incident of another caller.
## Coordinator
Both endpoints require `read.coordinator.local` or `read.coordinator.global` (`x-permission: read.coordinator.*`). A Manager sees the coordinators of their own site, a Director sees every site. A Coordinator or an Employee gets 403.
### GET - List coordinators
`GET /coordinator`. Active employees with the Coordinator role, ordered by name. Terminated coordinators are left out.
Query parameters (all optional):
| Parameter         | Type    | Notes |
|-------------------|---------|-------|
| `subsidiary_id`   | integer | Narrows the list. A Manager may only ask for their own site. |
| `limit`, `offset` | integer | Default 200 and 0. `limit` from 1 to 1000. |
Responses:
- 200 `data`: `{ "coordinators": [Coordinator], "total": 0 }`. `total` counts all matches, not only the page. Each `Coordinator` is an Employee object plus `incident_count` (incidents the coordinator registered) and `last_incident_at` (newest `occurred_at` among them, ISO 8601, `null` without incidents). `role_alias` is the alias of the coordinator's own site.
- 400 `INVALID_REQUEST`: invalid `subsidiary_id` or page.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: the caller lacks the permission or asks for another site.
- 404 `NOT_FOUND`: `subsidiary_id` does not exist.
### GET - List incidents of a coordinator
`GET /coordinator/{id}/incident`. The incidents registered by that coordinator, newest `occurred_at` first, in the same shape as `GET /incident` (`incident_type_name` and `registered_by_name` included).
Query parameters (all optional): `limit` and `offset`, as above.
Responses:
- 200 `data`: `{ "incidents": [Incident], "total": 0 }`.
- 400 `INVALID_REQUEST`: invalid id or page.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: the caller lacks the permission, or the coordinator belongs to another site than a Manager's.
- 404 `NOT_FOUND`: the id does not exist or is not an employee with the Coordinator role.
## Report
`GET /report/{kind}`. Requires `read.report.local` or `read.report.global` (`x-permission: read.report.*`). A Manager sees their own site, a Director sees every site. A Coordinator or an Employee gets 403.
`kind` is `turnover`, `attendance`, `absences`, `incidents` or `personnel-changes`.
Query parameters:
| Parameter       | Type    | Notes |
|-----------------|---------|-------|
| `format`        | string  | `csv` or `json` (default). |
| `from`, `to`    | date    | `YYYY-MM-DD`, both included. Required, except for `turnover`, where both are optional and default to the previous calendar month (at most 24 months). `attendance` and `absences` allow at most 92 days. |
| `subsidiary_id` | integer | Narrows the report. A Manager may only ask for their own site. |
Responses:
- 200 with `format=json` or without `format`: `data`: `{ "rows": [Row] }`. Dates and timestamps are ISO 8601.
- 200 with `format=csv`: `text/csv; charset=utf-8`, no envelope. The file starts with a UTF-8 BOM and a header row, lines end with `\r\n`, fields with commas, quotes or line breaks are quoted, and dates are ISO 8601. A text field that starts with `=`, `+`, `-`, `@`, a tab or a carriage return gets a leading `'` so spreadsheets do not run it as a formula. Numbers are never changed. `Content-Disposition: attachment; filename="<kind>_<from>_<to>.csv"` (`turnover.csv` when the range is omitted). The file is streamed in chunks.
- 400 `INVALID_REQUEST`: missing or malformed date, range too long, unknown `format`, invalid `subsidiary_id`.
- 401 `UNAUTHENTICATED`.
- 403 `FORBIDDEN`: the caller lacks the permission, or asked for another site.
- 404 `NOT_FOUND`: unknown `kind`, or `subsidiary_id` does not exist.
Errors are always the JSON envelope, because they are detected before the stream starts.
Columns, in this order:
| `kind`              | Columns |
|---------------------|---------|
| `turnover`          | `subsidiary_id`, `subsidiary_name`, `month` (first day), `hires`, `departures`, `absent_days`, `headcount_start`, `headcount_end`, `turnover_rate` (departures divided by the average headcount, empty or `null` when it is 0) |
| `attendance`        | `work_date`, `occurred_at`, `status`, `reason`, `employee_id`, `employee_name`, `subsidiary_id`, `subsidiary_name`, `room_id`, `room_name` |
| `absences`          | `work_date`, `reason`, `employee_id`, `employee_name`, `subsidiary_id`, `subsidiary_name`, `room_id`, `room_name` |
| `incidents`         | `incident_id`, `occurred_at`, `subsidiary_id`, `subsidiary_name`, `incident_type`, `description`, `employee_id`, `employee_name`, `registered_by_name` (one row per implicated employee) |
| `personnel-changes` | `change_id`, `effective_date`, `change_type`, `employee_id`, `employee_name`, `from_subsidiary_id`, `from_subsidiary_name`, `to_subsidiary_id`, `to_subsidiary_name`, `from_role`, `to_role`, `changed_by_name`, `changed_at` |
### GET - General report
`GET /report` (no `kind`). Requires `read.report.*`, with the same site rules as `GET /report/{kind}`. JSON only.
Query parameters: `from` and `to` (`YYYY-MM-DD`, both required and included, at most 92 days apart) and `subsidiary_id` (optional, same rules as above).
Responses:
- 200 `data`: `{ "days": [Day], "total": Total }`, one `Day` for every calendar day from `from` to `to` in date order. Days without data are returned with all counts at 0. `Total` has the same four counts, each summed over all days of the range.
- 400 `INVALID_REQUEST`, 401 `UNAUTHENTICATED`, 403 `FORBIDDEN`, 404 `NOT_FOUND` (unknown `subsidiary_id`), as above.
```json
{ "date": "2025-01-06", "present": 42, "absences": 3, "additions": 1, "departures": 0 }
```
```json
{ "present": 126, "absences": 9, "additions": 3, "departures": 1 }
```
- `total.present` is the sum of the daily `present` values (person-days), not distinct employees across the range.
- `present`: distinct employees with an `ON_TIME` or `LATE` record whose `work_date` is the day.
- `absences`: `ABSENT` records whose `work_date` is the day.
- `additions`: employees whose `hired_at` is the day. `departures`: employees whose `terminated_at` is the day. A reinstated employee (`terminated_at` back to `NULL`) is no longer counted as a departure.
- Employees are matched to a site by their current site.
## Subsidiary and room
Site 0 (Null) and room 0 (Null) are never returned.
```json
{ "id": 1, "name": "Sede Norte", "timezone": "America/Mexico_City", "latitude": 25.6866, "longitude": -100.3161, "direction": "Av. Constitucion 100, Monterrey", "manager": { "id": 7, "name": "Ana Perez", "email": "ana.perez@example.com" } }
```
`latitude` and `longitude` are decimal degrees (WGS 84). Both are `null` when the site has no location. `direction` is the street address as a string, or `null` when not set.

`manager` is `{ "id", "name", "email" }` or `null`. It is the active (not terminated) employee with role Manager in the site; if several qualify, the one with the lowest `id`. It is `null` when no employee qualifies. The field is present in both `GET /subsidiary` and `GET /subsidiary/me`.
Room:
```json
{ "id": 3, "subsidiary_id": 1, "name": "Sala 1", "required_personal": 4, "assigned_count": 2 }
```
`assigned_count` is the number of active employees currently assigned to the room. It appears only in the list.
### GET - List sites
`GET /subsidiary`. Requires `read.employee.local` or `read.employee.global` (`x-permission: read.employee.*`). A local caller gets their own site, a global caller gets every site.
Responses:
- 200 `data`: `{ "subsidiaries": [Subsidiary] }`.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: the caller lacks the permission.
### GET - Get own site
`GET /subsidiary/me`. Requires a valid token and no permission (`auth`), so every role can call it. Returns the caller's own site.
Responses:
- 200 `data`: `{ "subsidiary": Subsidiary }`.
- 401 `UNAUTHENTICATED`.
- 404 `NOT_FOUND`: the caller has no site (a Director) or the site does not exist.
### GET - List rooms
`GET /room`. Requires `read.employee.*`. Rooms ordered by id.
Query:
- `subsidiary_id` (optional, positive integer). A local caller may only give their own site.
Responses:
- 200 `data`: `{ "rooms": [Room] }`.
- 400 `INVALID_REQUEST`: invalid `subsidiary_id`.
- 401 `UNAUTHENTICATED`.
- 403 `FORBIDDEN`: the caller lacks the permission, or asked for another site.
### POST - Create room
`POST /room`. Requires `write.employee.local` or `write.employee.global` (`x-permission: write.employee.*`).
Request body:
| Field               | Type    | Required | Notes                                                                 |
|---------------------|---------|----------|-----------------------------------------------------------------------|
| `name`              | string  | yes      | Not empty. Unique within the site.                                    |
| `required_personal` | integer | yes      | 0 or more.                                                            |
| `subsidiary_id`     | integer | no       | Positive. Defaults to the caller's site. Required for a Director.     |
Responses:
- 201 `data`: `{ "room": Room }` (without `assigned_count`).
- 400 `INVALID_REQUEST`: malformed body, or a Director without `subsidiary_id`.
- 401 `UNAUTHENTICATED`.
- 403 `FORBIDDEN`: the caller lacks the permission, or the site is not theirs (local permission).
- 404 `NOT_FOUND`: `subsidiary_id` does not exist.
- 409 `CONFLICT`: the site already has a room with this name.
### PATCH - Update room
`PATCH /room/{id}`. Requires `write.employee.*`. The site of a room cannot change.
Request body: `name` (string, not empty) and `required_personal` (integer, 0 or more). At least one is required.
Responses:
- 200 `data`: `{ "room": Room }`.
- 400 `INVALID_REQUEST`: malformed body or no field to update.
- 401 `UNAUTHENTICATED`.
- 403 `FORBIDDEN`: the caller lacks the permission, or the room belongs to another site (local permission).
- 404 `NOT_FOUND`: the room does not exist.
- 409 `CONFLICT`: the site already has a room with this name.
