# Requirements Document

## Introduction

Today every Coordinator shares the permissions of the Coordinator role. This feature lets a Manager or Director revoke, and later re-enable, individual permissions of one Coordinator at a time.

Roles remain the only way to grant access. The feature adds a deny-only, per-employee record: a Deny_Override. The effective permissions of an employee are the role permissions minus the employee's denied permissions. A Deny_Override never grants a permission the role lacks, so it cannot raise privileges.

The feature adds two unscoped permissions, `read.employee_permission` and `write.employee_permission`. They deliberately depart from the `<capability>.<domain>.<scope>` format because they carry no scope. They act only as an additional gate. The scope of every request (own subsidiary or any subsidiary) always comes from the existing employee permissions `read.employee.local|global` and `write.employee.local|global`.

The feature has four parts:

1. Login computes effective permissions, so the access token carries the role permissions minus the denies.
2. The existing employee list use case gains an optional `withPermissions` flag that returns, for each listed Coordinator, a dictionary of the role's base permissions with true (active) or false (denied).
3. A new `employee/permission/override` use case and HTTP endpoint replaces the set of denied permissions of one Coordinator.
4. After an override, the Coordinator's existing sessions become invalid without the system knowing their tokens. The existing check of the newest employee change time against the token's issue time (one-second precision) performs the invalidation.

The feature applies only to employees with role id 2 (Coordinator). Other roles can be added later. The PostgreSQL migration is a later step. This document states only the data-level needs it must satisfy.

## Glossary

- **Permission_API**: The FastAPI service that exposes the employee and session endpoints.
- **Coordinator**: An employee whose role id is 2 (role name Coordinator).
- **Manager**: An employee whose role name is Manager.
- **Director**: An employee whose role name is Director.
- **Caller**: The authenticated employee making a request.
- **Target**: The employee whose permissions are read or changed by a request.
- **Role_Permissions**: The set of permissions that the role of an employee grants through the existing role-to-permission relation.
- **Deny_Override**: A record that denies one permission to one employee. It links an employee id, a permission id and an audit metadata record.
- **Denied_Set**: The set of permissions that have a Deny_Override for one employee.
- **Effective_Permissions**: Role_Permissions minus the Denied_Set.
- **Non_Deniable_Permission**: A permission that cannot be denied. Only `write.attendance.local` is a Non_Deniable_Permission, because it covers both the Coordinator's own check-in and group attendance.
- **Deniable_Permission**: A permission that belongs to the Role_Permissions of the Coordinator role and is not a Non_Deniable_Permission.
- **Permission_Map**: A dictionary whose keys are the Role_Permissions of the employee's role and whose values are true when the permission is in the Effective_Permissions and false when a Deny_Override denies it.
- **Employee_Permission_Reader**: The single unscoped permission `read.employee_permission`. It is an additional gate and carries no scope.
- **Employee_Permission_Writer**: The single unscoped permission `write.employee_permission`. It is an additional gate and carries no scope.
- **Employee_Read_Permission**: The existing permissions `read.employee.local` and `read.employee.global`. They define the scope of employee reads.
- **Employee_Write_Permission**: The existing permissions `write.employee.local` and `write.employee.global`. They define the scope of employee writes.
- **Login_Use_Case**: The existing use case that authenticates an employee and issues the access token.
- **List_Employees_Use_Case**: The existing `employee/list` use case.
- **Override_Use_Case**: The new `employee/permission/override` use case.
- **Authenticate_Use_Case**: The existing use case that validates the access token on every protected request.
- **Last_Change_At**: The newest employee change time that the Authenticate_Use_Case compares with the token issue time.
- **Access_Policy**: The pure domain functions that decide authorization and raise the uniform "access denied" error.
- **Deny_Override_Store**: The PostgreSQL table that holds Deny_Override records.
- **RBAC_Document**: The file docs/RBAC.md, the source of truth for permission names.

## Requirements

### Requirement 1: Deny-only override storage

**User Story:** As a Manager, I want per-Coordinator denies stored separately from the role, so that roles stay the only source of access and no one can gain extra privileges.

#### Acceptance Criteria

1. THE Deny_Override_Store SHALL hold one row per denied permission of one employee, with an id, a non-null employee id that references the employee, a non-null permission id that references the permission, and a non-null unique audit metadata id that references the record metadata.
2. IF an insert into the Deny_Override_Store repeats an existing pair of employee id and permission id, THEN THE Deny_Override_Store SHALL reject the insert and SHALL keep the existing row unchanged.
3. IF an insert into the Deny_Override_Store names an employee whose role is not Coordinator, THEN THE Deny_Override_Store SHALL reject the insert and SHALL add no row.
4. IF an insert into the Deny_Override_Store names a permission that is not in the Role_Permissions of the employee's role, THEN THE Deny_Override_Store SHALL reject the insert and SHALL add no row.
5. IF an insert into the Deny_Override_Store names an employee id, a permission id or an audit metadata id that does not exist in the referenced table, THEN THE Deny_Override_Store SHALL reject the insert and SHALL add no row.
6. THE Deny_Override_Store SHALL hold only rows whose permission is in the Role_Permissions of the role of the employee in that row, so that the Effective_Permissions of an employee never contain a permission outside the Role_Permissions.
7. WHEN the role of an employee changes from Coordinator to another role, THE Permission_API SHALL delete all Deny_Override records of that employee in the same transaction as the role change.
8. WHEN an employee is deleted from the employee table, THE Deny_Override_Store SHALL hold zero Deny_Override records for that employee after the deletion completes.

### Requirement 2: New permissions

**User Story:** As a Foundation administrator, I want dedicated permissions for reading and changing employee permissions, so that only the right roles can use the feature.

#### Acceptance Criteria

1. THE Permission_API SHALL define exactly two new permissions: `read.employee_permission` and `write.employee_permission`, and SHALL add no other permission as part of this feature.
2. THE Permission_API SHALL define the two new permissions without a scope suffix, as a deliberate exception to the `<capability>.<domain>.<scope>` format.
3. THE Permission_API SHALL assign `read.employee_permission` and `write.employee_permission` to the Manager role.
4. THE Permission_API SHALL assign `read.employee_permission` and `write.employee_permission` to the Director role.
5. THE Permission_API SHALL assign neither `read.employee_permission` nor `write.employee_permission` to the Employee role or the Coordinator role.
6. WHEN a use case checks `read.employee_permission` or `write.employee_permission`, THE Permission_API SHALL derive the scope (own subsidiary only, or any subsidiary) only from the Employee_Read_Permission or the Employee_Write_Permission of the Caller. A Caller who holds one of the two new permissions and no Employee_Read_Permission or Employee_Write_Permission of the matching capability SHALL be denied with the uniform access denied error.
7. THE RBAC_Document SHALL list the two new permissions in the permission catalogue, the use case mapping and the role assignment matrix, so that each of the three sections contains both permission names.
8. THE RBAC_Document SHALL state that `read.employee_permission` and `write.employee_permission` carry no scope, depart from the `<capability>.<domain>.<scope>` format on purpose, and act only as an additional gate on top of the employee permissions that decide the scope.
9. THE RBAC_Document SHALL contain a section for each of the following topics: the Deny_Override, the Effective_Permissions rule, the Non_Deniable_Permission (naming `write.attendance.local`), and the session invalidation after an override (including the one-second precision limit).

### Requirement 3: Effective permissions at login

**User Story:** As a Manager, I want a Coordinator's denied permissions to be missing from the token, so that the denies take effect.

#### Acceptance Criteria

1. WHEN the Login_Use_Case authenticates an employee with valid credentials, THE Login_Use_Case SHALL embed the Effective_Permissions of the employee in the issued token, with each permission name appearing exactly once.
2. WHEN an employee has no Deny_Override, THE Login_Use_Case SHALL embed exactly the Role_Permissions, with no permission added or omitted.
3. WHEN a Coordinator has a Deny_Override for a permission, THE Login_Use_Case SHALL omit that permission from the token and SHALL embed every other permission of the Role_Permissions.
4. THE Login_Use_Case SHALL embed no permission outside the Role_Permissions.
5. WHEN the Login_Use_Case returns a successful login response, THE Login_Use_Case SHALL return in the profile the same set of permission names that it embedded in the token.
6. IF the Login_Use_Case cannot read the Denied_Set of the employee, THEN THE Login_Use_Case SHALL reject the login with an error indicating that the service failed, SHALL NOT issue a token, and SHALL NOT fall back to the Role_Permissions.
7. THE Permission_API SHALL read the Denied_Set through a domain port, separate from the role repository, that the Login_Use_Case and the List_Employees_Use_Case receive by constructor injection.

### Requirement 4: Employee list with permissions

**User Story:** As a Manager, I want the employee list to show which permissions each Coordinator holds, so that I can decide whom to activate or deactivate.

#### Acceptance Criteria

1. WHERE the `withPermissions` flag is supplied, THE List_Employees_Use_Case SHALL accept it as a boolean, and WHEN the flag is absent, THE List_Employees_Use_Case SHALL treat it as false.
2. WHILE `withPermissions` is false or absent, THE List_Employees_Use_Case SHALL return the same employee entries, order and paging values as before this feature, with no `permissions` field in any entry, and SHALL NOT require `read.employee_permission`.
3. IF `withPermissions` is true and the Caller does not hold `read.employee_permission`, THEN THE List_Employees_Use_Case SHALL raise the uniform access denied error, return no employee data, and query no Denied_Set.
4. IF `withPermissions` is true and the Caller holds `read.employee_permission` but holds neither `read.employee.local` nor `read.employee.global`, THEN THE List_Employees_Use_Case SHALL raise the uniform access denied error and return no employee data.
5. WHEN `withPermissions` is true and the Caller holds `read.employee_permission` and at least one Employee_Read_Permission, THE List_Employees_Use_Case SHALL include a `permissions` entry (a Permission_Map or null, per criterion 13) in every employee entry of the returned page.
6. WHILE `withPermissions` is true and the Caller holds `read.employee.local` but not `read.employee.global`, THE List_Employees_Use_Case SHALL return only employees whose subsidiary equals the subsidiary of the Caller, taken from the token.
7. WHILE `withPermissions` is true and the Caller holds `read.employee.global`, THE List_Employees_Use_Case SHALL return employees of any subsidiary that match the filters.
8. WHEN `withPermissions` is true, THE List_Employees_Use_Case SHALL apply the same filters, ordering, page size limits and error responses as when `withPermissions` is false, so that the employees in the page are identical in both modes for the same Caller and parameters.
9. THE List_Employees_Use_Case SHALL derive the scope of the result only from the Employee_Read_Permission, so that a Caller with `read.employee_permission` and `read.employee.local` never receives employees of another subsidiary.
10. WHEN `withPermissions` is true, THE Permission_Map of a Coordinator SHALL contain exactly one key for each permission in the Role_Permissions of the Coordinator role, and no other keys.
11. WHEN `withPermissions` is true and a permission of a Coordinator is in the Effective_Permissions, THE Permission_Map SHALL hold the value true for that permission.
12. WHEN `withPermissions` is true and a permission of a Coordinator is in the Denied_Set, THE Permission_Map SHALL hold the value false for that permission.
13. WHEN `withPermissions` is true and a listed employee is not a Coordinator, THE List_Employees_Use_Case SHALL set the `permissions` value of that employee to null.
14. WHEN `withPermissions` is true, THE List_Employees_Use_Case SHALL load the Denied_Sets of all Coordinators in the returned page with a single query, regardless of the page size.
15. THE Permission_API SHALL expose `withPermissions` as an optional boolean query parameter of the employee list endpoint, and SHALL return the Permission_Map as a `permissions` object in each employee entry.
16. IF the `withPermissions` query parameter is not a valid boolean value, THEN THE Permission_API SHALL reject the request with a validation error and return no employee data.

### Requirement 5: Override endpoint

**User Story:** As a Manager, I want to set the denied permissions of one Coordinator, so that I can revoke or re-enable access individually.

#### Acceptance Criteria

1. THE Permission_API SHALL expose the Override_Use_Case through an HTTP endpoint that takes the Target employee id and a list of denied permission names.
2. WHEN the Override_Use_Case succeeds, THE Override_Use_Case SHALL replace the Denied_Set of the Target with the submitted set, so that the Denied_Set afterwards contains exactly the submitted permissions and no others.
3. WHEN the submitted list is empty, THE Override_Use_Case SHALL remove all Deny_Override records of the Target and return success.
4. WHEN the submitted set equals the current Denied_Set, THE Override_Use_Case SHALL leave the Deny_Override records unchanged, create no audit metadata, and return success.
5. WHEN the Override_Use_Case succeeds, THE Override_Use_Case SHALL return the Permission_Map of the Target, reflecting the Denied_Set as stored after the replacement.
6. WHEN the Override_Use_Case creates a Deny_Override record, THE Override_Use_Case SHALL record the audit metadata of the Caller, including the Caller's employee id and the creation time.
7. THE Override_Use_Case SHALL apply the replacement of the Denied_Set, including all creations and removals of Deny_Override records, in one database transaction.
8. IF the transaction of the Override_Use_Case fails, THEN THE Override_Use_Case SHALL roll back all changes, leave the Denied_Set of the Target unchanged, and return an error indicating that the override failed.
9. IF the submitted list contains the same permission name more than once, THEN THE Override_Use_Case SHALL treat the duplicates as one entry.
10. WHEN two override requests for the same Target run at the same time, THE Override_Use_Case SHALL apply them one after the other, so that the stored Denied_Set equals the submitted set of exactly one of the two requests.

### Requirement 6: Override authorization and isolation

**User Story:** As a Foundation administrator, I want overrides gated by the employee write permissions and restricted by subsidiary, so that a Manager cannot change employees of another subsidiary.

#### Acceptance Criteria

1. IF the Caller does not hold `write.employee_permission`, THEN THE Override_Use_Case SHALL raise the uniform access denied error and SHALL NOT change any Deny_Override record or employee change record.
2. IF the Caller holds `write.employee_permission` and holds neither `write.employee.local` nor `write.employee.global`, THEN THE Override_Use_Case SHALL raise the uniform access denied error and SHALL NOT change any Deny_Override record or employee change record.
3. WHILE the Caller holds `write.employee_permission` and `write.employee.global`, THE Override_Use_Case SHALL allow the Caller to change a Target in any subsidiary.
4. WHILE the Caller holds `write.employee_permission` and `write.employee.local` but not `write.employee.global`, THE Override_Use_Case SHALL allow the Caller to change a Target only when the subsidiary id of the Target equals the subsidiary id of the Caller.
5. IF the Caller holds `write.employee_permission` and `write.employee.local` but not `write.employee.global`, and the subsidiary id of the Target differs from the subsidiary id of the Caller, THEN THE Override_Use_Case SHALL raise the uniform access denied error and SHALL NOT change any Deny_Override record or employee change record.
6. THE Override_Use_Case SHALL take the scope of the change only from the Employee_Write_Permission and never from `write.employee_permission`.
7. IF the Caller has passed the permission check and no employee exists with the Target id, THEN THE Override_Use_Case SHALL raise the not found error for employees and SHALL NOT change any Deny_Override record.
8. IF the Caller has passed the permission and subsidiary checks and the Target is terminated, THEN THE Override_Use_Case SHALL raise the not found error for employees and SHALL NOT change any Deny_Override record.
9. THE Access_Policy SHALL contain the authorization rules of the Override_Use_Case as pure functions that first require `write.employee_permission` and then apply the existing `require_site(principal, "employee", "write", target_subsidiary_id)` pattern.
10. THE Override_Use_Case SHALL take the subsidiary id of the Caller from the access token and SHALL ignore any subsidiary id in the request.

### Requirement 7: Override validation

**User Story:** As a Manager, I want invalid overrides rejected, so that the data stays consistent.

#### Acceptance Criteria

1. IF the Target is not a Coordinator, THEN THE Override_Use_Case SHALL reject the request with a validation error indicating the Target role is not supported, and SHALL NOT change any Deny_Override record of the Target.
2. IF the submitted set contains a permission name that does not exist in the permission catalogue, THEN THE Override_Use_Case SHALL reject the request with a validation error identifying each unknown permission name, and SHALL NOT change any Deny_Override record of the Target.
3. IF the submitted set contains a permission that exists but is not in the Role_Permissions of the Coordinator role, THEN THE Override_Use_Case SHALL reject the request with a validation error identifying each such permission name, and SHALL NOT change any Deny_Override record of the Target.
4. IF the submitted set contains a Non_Deniable_Permission, THEN THE Override_Use_Case SHALL reject the request with a validation error identifying `write.attendance.local` as not deniable, and SHALL NOT change any Deny_Override record of the Target.
5. IF the Caller is the Target, THEN THE Override_Use_Case SHALL reject the request with a validation error indicating that a Caller cannot change their own permissions, and SHALL NOT change any Deny_Override record of the Target.
6. IF the request is rejected by any validation error of this requirement, THEN THE Override_Use_Case SHALL leave the Denied_Set of the Target and the Last_Change_At of the Target unchanged.
7. THE Override_Use_Case SHALL evaluate checks in this order: Caller authorization, Target existence, Target role and self-change, then the submitted permissions. If more than one check of the same step fails, THE Override_Use_Case SHALL report only the first failing check, so that validation errors reveal nothing to an unauthorized Caller.

### Requirement 8: Session invalidation after an override

**User Story:** As a Manager, I want a Coordinator to lose revoked access immediately, so that the denies do not wait for the token to expire.

#### Acceptance Criteria

1. WHEN the Override_Use_Case changes the Denied_Set of a Target, THE Override_Use_Case SHALL write one employee change record for the Target in the same database transaction as the Denied_Set replacement, so that Last_Change_At of the Target becomes the time of the change.
2. IF the transaction of the Override_Use_Case fails or is rolled back, THEN THE Override_Use_Case SHALL leave both the Denied_Set and the employee change records of the Target unchanged, and SHALL return an error to the Caller.
3. WHEN the submitted set equals the current Denied_Set, THE Override_Use_Case SHALL NOT write an employee change record, and Last_Change_At of the Target SHALL remain unchanged.
4. WHEN the Authenticate_Use_Case receives a token of the Target whose issue time, truncated to whole seconds, is earlier than Last_Change_At truncated to whole seconds, THE Authenticate_Use_Case SHALL reject the token with the authentication error.
5. WHEN the Authenticate_Use_Case receives a token of the Target whose issue time, truncated to whole seconds, is equal to or later than Last_Change_At truncated to whole seconds, THE Authenticate_Use_Case SHALL NOT reject the token because of the override.
6. WHEN the Override_Use_Case changes the Denied_Set of a Target, THE Permission_API SHALL reject every token of the Target issued before the change, without the Override_Use_Case reading, storing or listing the token ids of those sessions.
7. WHEN the Target logs in after the override, THE Login_Use_Case SHALL issue a token whose permissions are the new Effective_Permissions, and THE Authenticate_Use_Case SHALL accept that token.
8. WHEN the Override_Use_Case changes the Denied_Set of a Target, THE Permission_API SHALL keep valid every token of all other employees, including tokens of the Caller.
9. THE employee change type written by the Override_Use_Case SHALL be a distinct type, different from the types used for hires, departures and role changes, so that the existing change reports can count and filter override changes separately from those three.
10. THE RBAC_Document SHALL state that a token issued in the same second as an override is not invalidated by this rule.

### Requirement 9: Preserved behavior

**User Story:** As a maintainer, I want existing behavior preserved, so that current clients and tests keep working.

#### Acceptance Criteria

1. THE Permission_API SHALL keep the existing permissions, role assignments and token claims unchanged, except for two changes: the addition of `read.employee_permission` and `write.employee_permission` to the Manager and Director roles, and the omission of denied permissions from the token of a Coordinator with a Deny_Override.
2. WHEN an employee has no Deny_Override, THE Permission_API SHALL return the same response body, response status and error outcome for the employee list, login and authentication as before this feature, apart from the two added permissions in the tokens and login profiles of Managers and Directors.
3. THE Permission_API SHALL keep `write.attendance.local` in the token of every Coordinator, including a Coordinator whose submitted Denied_Set was rejected by the Override_Use_Case because it contained `write.attendance.local`.
4. THE Permission_API SHALL instantiate the Deny_Override_Store port and the Override_Use_Case in the application composition root, and SHALL inject the Deny_Override_Store port into the Login_Use_Case and the List_Employees_Use_Case.
5. THE Permission_API SHALL document in the API documentation the `withPermissions` query parameter (type, default false), the `permissions` field of each employee entry (object of permission name to boolean, or null), and the override endpoint with its request body, success response and one error entry for each of these cases: access denied, employee not found, validation error and authentication error.
