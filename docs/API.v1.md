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
Protected endpoints require `Authorization: Bearer <access_token>`, where the token comes from `POST /session`. The token is a JWT (HS256) with claims `sub` (employee id), `role` (role id), `jti` (token id), `iat` and `exp`. A missing, malformed, expired, or revoked token returns 401.

### Error codes
| HTTP | `error.code`         | Meaning                                              |
|------|----------------------|------------------------------------------------------|
| 400  | `INVALID_REQUEST`    | Body, query, or a field value is invalid. `message` names the field. |
| 401  | `UNAUTHENTICATED`    | Bad credentials, or missing, expired, or revoked token. |
| 403  | `FORBIDDEN`          | The caller may not act on a referenced resource.     |
| 404  | `NOT_FOUND`          | Referenced resource (or the route) does not exist.   |
| 405  | `METHOD_NOT_ALLOWED` | Method not supported on this route.                  |
| 409  | `CONFLICT`           | The resource already exists, or the operation duplicates an existing record. |
| 500  | `INTERNAL_ERROR`     | Unexpected failure. No internal details are exposed. |

### Employee object
```json
{
  "id": 12,
  "name": "Ana Lopez",
  "email": "ana@example.com",
  "role_id": 2,
  "subsidiary_id": 1,
  "room_id": null,
  "schedule_id": null
}
```
`password_hash` is never returned.

## Session

### GET - Info
Not implemented yet.

### POST - Login
`POST /session`. Public.

Request body:
| Field      | Type   | Required | Notes                      |
|------------|--------|----------|----------------------------|
| `email`    | string | yes      | Must contain `@`. Used as given, case-sensitive. |
| `password` | string | yes      | Not empty.                 |

Responses:
- 200 `data`: `{ "access_token": string, "token_type": "bearer", "expires_at": string, "profile": object }`. `profile` has `employee_id`, `name`, `email`, `role_id`, `role_name`, `role_alias`, `subsidiary_id`, `subsidiary_name`, `room_id`, `permissions` and `privacy_notice_accepted`.
- 400 `INVALID_REQUEST`: malformed body or invalid field.
- 401 `UNAUTHENTICATED`: unknown email, wrong password or terminated employee (same message for all).
- 429 `TOO_MANY_ATTEMPTS`: 5 failed attempts for the email within 15 minutes.

### GET - Profile
`GET /session`. Requires authentication (`x-permission: auth`). No body. Returns the caller's profile, the same object as `profile` in the login response.

Responses:
- 200 `data`: `profile` object with `employee_id`, `name`, `email`, `role_id`, `role_name`, `role_alias`, `subsidiary_id`, `subsidiary_name`, `room_id`, `permissions` and `privacy_notice_accepted`.
- 401 `UNAUTHENTICATED`: missing, invalid, expired or revoked token, terminated employee, or a role, site or room change after the token was issued.

### DELETE - Logout
`DELETE /session`. Requires authentication. No body. Revokes the presented token until it expires. A second call with the same token returns 401 because the token is already revoked.

Responses:
- 200: no `data`.
- 401 `UNAUTHENTICATED`: missing, invalid, or expired token.

## Employee

### GET - List
`GET /employee`. Requires authentication. Returns the employees of the caller's subsidiary.

Query:
- `subsidiary_id` (optional, positive integer). Lists that subsidiary instead.

Responses:
- 200 `data`: `{ "employees": [Employee] }` (empty list when there are none).
- 400 `INVALID_REQUEST`: invalid `subsidiary_id`.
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
- 201 `data`: `{ "employee": Employee }` with `id`, `name`, `email`, `role_id`, `role_name`, `role_alias`, `personnel_type_id`, `subsidiary_id`, `room_id`, `schedule_id`, `hired_at`, `terminated_at`.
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
## Attendance
### Attendance object
```json
{
  "id": 5,
  "employee_id": 12,
  "status": "ON_TIME",
  "registered_by": 10,
  "registered_at": "2025-01-01T12:00:00+00:00"
}
```
### GET - List
`GET /attendance`. Requires authentication. Returns every employee of the caller's room (the caller included) with the entries registered today (UTC date). Employees without an entry are listed with an empty `attendances`.

Responses:
- 200 `data`: `{ "employees": [{ "employee": Employee, "attendances": [Attendance] }] }`. An employee can have more than one entry in a day, for example `EXITED` plus another.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: the caller has no room.
- 404 `NOT_FOUND`: the caller no longer exists.

### POST - Record
`POST /attendance`. Requires authentication. Records today's attendance for several employees at once. The operation is all or nothing: if any entry fails, nothing is saved.

Request body:
| Field                  | Type    | Required | Notes                                              |
|------------------------|---------|----------|----------------------------------------------------|
| `records`              | array   | yes      | Not empty. Each employee at most once.             |
| `records[].employee_id`| integer | yes      | Positive. Must exist and belong to the caller's subsidiary and room. |
| `records[].status`     | string  | yes      | `ON_TIME`, `LATE` or `ABSENT`. `EXITED` is reserved and rejected. |

An employee cannot have two records on the same day (UTC date), unless one of them is `EXITED`. `registered_by` and `registered_at` come from the caller and the server clock.

Responses:
- 201 `data`: `{ "attendances": [Attendance] }`, in request order.
- 400 `INVALID_REQUEST`: malformed body, empty or repeated entries, invalid field or status.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: the caller has no room, or an employee belongs to another subsidiary or room.
- 404 `NOT_FOUND`: the caller or a listed employee does not exist.
- 409 `CONFLICT`: an employee already has a non-`EXITED` record today.

## Capacitation
### Capacitation object
```json
{
  "id": 3,
  "name": "Fire safety",
  "description": "Annual fire safety course",
  "created_by": 10,
  "created_at": "2025-01-01T12:00:00+00:00"
}
```
### POST - Create
`POST /capacitation`. Requires authentication. Creates a capacitation. `created_by` and `created_at` come from the caller and the server clock.

Request body:

| Field         | Type   | Required | Notes                          |
|---------------|--------|----------|--------------------------------|
| `name`        | string | yes      | Not blank. At most 100 characters. |
| `description` | string | yes      | Not blank. At most 255 characters. |

Responses:
- 201 `data`: `{ "capacitation": Capacitation }`
- 400 `INVALID_REQUEST`: malformed body or invalid field.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 404 `NOT_FOUND`: caller no longer exists.

### POST - Assign
`POST /capacitation/assignment`. Requires authentication. Marks a capacitation as required (pending) for an employee of the caller's subsidiary. `assigned_by` and `assigned_at` come from the caller and the server clock. The caller may assign to themself.

Request body:

| Field             | Type    | Required | Notes     |
|-------------------|---------|----------|-----------|
| `capacitation_id` | integer | yes      | Positive. Must exist. |
| `employee_id`     | integer | yes      | Positive. Must exist and belong to the caller's subsidiary. |

Assignment object:
```json
{
  "id": 8,
  "employee_id": 12,
  "capacitation_id": 3,
  "is_pending": true,
  "assigned_by": 10,
  "assigned_at": "2025-01-01T12:00:00+00:00"
}
```

Responses:
- 201 `data`: `{ "assignment": Assignment }`
- 400 `INVALID_REQUEST`: malformed body or invalid field.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: the employee belongs to another subsidiary.
- 404 `NOT_FOUND`: the caller, the employee, or the capacitation does not exist.
- 409 `CONFLICT`: the employee already has this capacitation pending.
## Incident
### Incident object
```json
{
  "id": 4,
  "incident_type_id": 2,
  "employee_ids": [11, 12],
  "registered_by": 10,
  "registered_at": "2025-01-01T12:00:00+00:00"
}
```
### GET - List
`GET /incident`. Requires authentication. Returns every incident registered by an employee of the caller's subsidiary, oldest first.

Responses:
- 200 `data`: `{ "incidents": [Incident] }`. Empty array when there are none.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 404 `NOT_FOUND`: the caller no longer exists.
### POST - Record
`POST /incident`. Requires authentication. Registers an incident involving one or more employees. `registered_by` and `registered_at` come from the caller and the server clock. The caller may be one of the implicated employees.

Request body:
| Field              | Type    | Required | Notes |
|--------------------|---------|----------|-------|
| `incident_type_id` | integer | yes      | Positive. Must exist. |
| `employee_ids`     | array of integers | yes | Not empty, no repeated ids. Each must be positive, exist and belong to the caller's subsidiary. |

Responses:
- 201 `data`: `{ "incident": Incident }`
- 400 `INVALID_REQUEST`: malformed body or invalid field.
- 401 `UNAUTHENTICATED`: session missing, expired, or revoked.
- 403 `FORBIDDEN`: an employee belongs to another subsidiary.
- 404 `NOT_FOUND`: the caller, an employee, or the incident type does not exist.

## Subsidiary and room
Site 0 (Null) and room 0 (Null) are never returned.
```json
{ "id": 1, "name": "Sede Norte", "timezone": "America/Mexico_City" }
```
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
