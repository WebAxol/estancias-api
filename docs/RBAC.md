# Role-Based Access Control (RBAC)

Status: DRAFT v3. Items marked **[OPEN: Qn]** depend on the open questions in section 9.

## 1. Overview

Access to the API is controlled by permissions. Permissions are grouped into roles, and each user has one role. Role permissions are static: they only change through a new release or data migration, not at runtime. Permissions are resolved once at login and carried in the access token (JWT). Endpoints authorize requests from the token claims without querying the role tables.

What changes dynamically is the user's role or session (for example a role reassignment or a closed session). These cases are handled by revoking tokens (section 7.4).

## 2. Permission format

Each permission is a string with three parts:

```
<capability>.<domain>.<scope>
```

| Part       | Values                                                                        |
|------------|-------------------------------------------------------------------------------|
| capability | `read`, `write`                                                               |
| domain     | `attendance`, `capacitation`, `employee_capacitation`, `employee`, `incident`, `role_alias` |
| scope      | `local`, `global`                                                             |

Scope:

- `local`: the caller can only access data of their own subsidiary (estancia).
- `global`: the caller can access data of any subsidiary.

Rules:

- Permissions are explicit. `write` does not imply `read`, and `global` does not imply `local`. A role holds exactly the permissions listed for it in section 6.
- Only the permissions in section 4 exist.

## 3. Roles

Roles come from the Sprint #1 use-case diagram (v1.0.0), which uses actor generalization.

| Role (diagram) | Requirements name   | Inherits from |
|----------------|---------------------|---------------|
| Empleado       | Employee            | none          |
| Coordinador    | Coordinator         | Empleado      |
| Responsable    | Site manager        | Empleado      |
| Director       | Foundation director | Responsable   |

Coordinador and Responsable are siblings. Responsable does not inherit from Coordinador because it lacks some Coordinador capabilities (see section 6).

Inheritance is a modelling convenience in the diagram. In the database each role stores its complete permission set, so the token holds the effective permissions.

## 4. Permission catalogue

| Permission                            | Description |
|---------------------------------------|-------------|
| `write.attendance.local`              | Register attendance in the caller's subsidiary: individual check-in/out, and attendance for the whole subsidiary or a subset of employees. |
| `read.attendance.local`               | Consult attendance and coverage of the caller's subsidiary. |
| `read.attendance.global`              | Consult attendance and coverage of all subsidiaries. |
| `write.employee.local`                | Register and modify staff of the caller's subsidiary. |
| `write.employee.global`               | Register staff in any subsidiary. Used by the Director to create employees assigned to specific subsidiaries. |
| `read.employee.local`                 | Consult staff and staff changes (hires, departures) of the caller's subsidiary. |
| `read.employee.global`                | Consult staff and staff changes of all subsidiaries. |
| `write.incident.local`                | Register incidents in the caller's subsidiary. |
| `read.incident.local`                 | Consult incidents of the caller's subsidiary. |
| `read.incident.global`                | Consult incidents of all subsidiaries. |
| `write.capacitation.local`            | Create training courses in the caller's subsidiary. |
| `write.capacitation.global`           | Create training courses in any subsidiary. **[OPEN: Q2]** |
| `write.employee_capacitation.local`   | Assign a course to employees of the caller's subsidiary. Required by `capacitation/assign`. |
| `read.capacitation.local`             | Consult courses of the caller's subsidiary. |
| `read.capacitation.global`            | Consult courses of all subsidiaries. |
| `read.employee_capacitation.local`    | Monitor course assignments and progress of the employees of the caller's subsidiary (RF-12). |
| `read.employee_capacitation.global`   | Monitor course assignments and progress in all subsidiaries. |
| `write.role_alias.local`              | Add and modify role aliases of the caller's subsidiary (RF-15). |

Changes from v1: `write.capacitation.local` is new. Courses are created per subsidiary, so Coordinador and Responsable do not receive the global permission.

Added in v3 (migration `012-seed-new-permissions.sql`): the five course-reading and alias permissions. An employee reads their own courses (RF-13), and every user reads role aliases, with only a valid token and no permission, like "consultar horario". Not defined yet: any permission for "Controlar accesos de coordinadores", which is out of scope until the use case is defined.

## 5. Use case to permission mapping

| Use case (diagram)                          | Required permissions | Roles |
|---------------------------------------------|----------------------|-------|
| Login                                       | none (public endpoint) | any |
| Consultar horario y salón asignado          | authenticated; returns the caller's own schedule | Empleado and up |
| Registro individual de entrada/salida       | `write.attendance.local` | Empleado and up |
| Pase de asistencia en conjunto              | `write.attendance.local` | Coordinador |
| Registro de retardo o inasistencia (extend) | `write.attendance.local` | Coordinador |
| Pase de asistencia fuera de línea (extend)  | `write.attendance.local` | Coordinador |
| Registrar incidente                         | `write.incident.local` | Coordinador |
| Consultar resumen de cobertura              | `read.attendance.local` | Coordinador |
| Resumen de todas las estancias (extend)     | `read.attendance.global` | Director |
| Consultar reporte de asistencia, altas y bajas | `read.attendance.local`, `read.employee.local` | Coordinador, Responsable |
| Reporte de todas las estancias (extend)     | `read.attendance.global`, `read.employee.global` | Director |
| Exportar reportes como CSV (includes the report) | same permissions as the report being exported | Responsable, Director |
| Alta de personal                            | `write.employee.local` (`write.employee.global` for the Director) | Responsable, Director |
| Crear curso                                 | `write.capacitation.local` | Responsable, Coordinador **[OPEN: Q2]** |
| Asignar curso                               | `write.employee_capacitation.local` | Responsable, Coordinador **[OPEN: Q2]** |
| Controlar accesos de coordinadores          | undefined | out of scope |

Notes:

- The `extend` use cases apply when the caller holds the global permission. Without it the base use case returns only local data.
- "Caso nulo (para gerencia y coordinación)" in Consultar horario: Responsable, Coordinador and Director have no assigned room or schedule, so the endpoint returns an empty result instead of an error.
- Exporting inherits the report's scope. A caller can only export what they can view.
- Attendance has two modes: an employee registering their own check-in/out, and a coordinator registering attendance for the whole subsidiary or a subset. Which records a caller may write in each mode is decided by domain policies. The policies are implemented separately and are not part of this specification. RBAC only requires `write.attendance.local` and the subsidiary restriction. **[OPEN: Q1]**
- The Director may read any data globally. Use cases missing from the diagram, or exceptions, will be added to this table as they are defined.

## 6. Role to permission assignment (proposed)

| Permission                          | Empleado | Coordinador | Responsable | Director |
|-------------------------------------|:--------:|:-----------:|:-----------:|:--------:|
| `write.attendance.local`            | x        | x           | x           |          |
| `read.attendance.local`             |          | x           | x           |          |
| `read.attendance.global`            |          |             |             | x        |
| `write.employee.local`              |          |             | x           |          |
| `write.employee.global`             |          |             |             | x        |
| `read.employee.local`               |          | x           | x           |          |
| `read.employee.global`              |          |             |             | x        |
| `write.incident.local`              |          | x           |             |          |
| `read.incident.local`               |          | x           | x           |          |
| `read.incident.global`              |          |             |             | x        |
| `write.capacitation.local`          |          | x           | x           |          |
| `write.capacitation.global`         |          |             |             | x        |
| `write.employee_capacitation.local` |          | x           | x           |          |
| `read.capacitation.local`           |          | x           | x           |          |
| `read.capacitation.global`          |          |             |             | x        |
| `read.employee_capacitation.local`  |          | x           | x           |          |
| `read.employee_capacitation.global` |          |             |             | x        |
| `write.role_alias.local`            |          |             | x           |          |

Assumptions behind this table:

- Responsable lacks Coordinador's incident registration (`write.incident.local`). It keeps `read.incident.local` (RF-14) and the report permissions. **[OPEN: Q4]**
- Director holds Responsable's capabilities at global scope instead of the local permissions, since the Director belongs to no single subsidiary. **[OPEN: Q5]**

## 7. Permission handling

### 7.1 Login

1. The client sends credentials to the login use case.
2. The system validates the credentials and loads the user's role and subsidiary.
3. The system queries the role to permission relation in the database and obtains the role's permission strings.
4. The system issues an access token containing the permissions.

### 7.2 Token claims

| Claim         | Description |
|---------------|-------------|
| `sub`         | User identifier. |
| `jti`         | Unique token identifier. Used for revocation. |
| `role`        | Role name. |
| `subsidiary`  | Subsidiary identifier of the user. Used to enforce `local` scope. Absent or null for the Director. **[OPEN: Q5]** |
| `permissions` | Array of permission strings. |
| `iat`, `exp`  | Issue and expiry time. `exp` is `iat` + 1 hour. |

Example:

```json
{
  "sub": "42",
  "jti": "b1f0c2e4-6a43-4c1c-9d6a-5d1f3a0e7a10",
  "role": "coordinador",
  "subsidiary": 7,
  "permissions": [
    "write.attendance.local",
    "read.attendance.local",
    "write.incident.local",
    "read.incident.local",
    "read.employee.local",
    "write.capacitation.local",
    "write.employee_capacitation.local"
  ],
  "iat": 1763000000,
  "exp": 1763003600
}
```

### 7.3 Request authorization

For every protected endpoint:

1. Verify the token signature and expiry. Failure returns `401`.
2. Check that the token's `jti` is not in the revoked-token cache. A revoked token returns `401`.
3. Check that `permissions` contains the permission the endpoint requires. Failure returns `403`.
4. For `local` permissions, restrict the operation to the `subsidiary` claim. Access to another subsidiary returns `403`. The subsidiary comes from the token, never from the request body or query.
5. For `global` permissions, no subsidiary restriction applies.
6. When an endpoint accepts either scope (for example `read.attendance.local` or `read.attendance.global`), the global permission takes precedence.
7. Domain policies (section 5 notes) run after these checks.

### 7.4 Token lifetime and revocation

- Access tokens last 1 hour.
- Role permissions are static, so a token's `permissions` stay valid for its whole life.
- When a user's role or session changes (role reassignment, logout, forced session close), the system adds the token's `jti` to the revoked-token cache. The cache entry only needs to live until the token's `exp`.
- The user then logs in again and receives a token with the new role's permissions.
- The token is signed, not encrypted. Permissions must not contain sensitive data.

## 8. Changes from the previous version

- Removed the duplicated `Attendance` section and fixed the missing line break at the end of the file.
- Added `write.capacitation.local`. `write.capacitation.global` is now only for the Director.
- Added the permission format table, roles, use case mapping, role assignment, token claims and authorization flow.

## 9. Open questions

| ID | Question |
|----|----------|
| Q1 | `write.attendance.local` covers both own check-in/out and group attendance. Domain policies decide which one a caller may do. Is it acceptable that Empleado and Coordinador hold the same permission, with the policy telling them apart by role? |
| Q2 | Does the Director create courses in any subsidiary (`write.capacitation.global`)? Should Coordinador also create and assign courses? RF-12 says yes, but the diagram is unclear. |
| Q3 | Answered in v3 as an assumption: employees read their own courses with only a token. Coordinador and Responsable get `read.capacitation.local` and `read.employee_capacitation.local` to monitor progress. Confirm. |
| Q4 | Which capabilities does Responsable lack compared with Coordinador? I assumed only registering incidents. Group attendance, coverage summary and the report are also drawn on the Coordinador side. |
| Q5 | The Director inherits from Responsable, but local permissions need a subsidiary. I gave the Director global permissions only and no `subsidiary` claim. Is that correct? |
