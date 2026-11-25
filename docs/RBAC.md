# Role-Based Access Control (RBAC)

Each permission is represented as a string containing capability, domain and scope as follows:

- (read/write).domain.(local/global)

A local scope allows API callers to interact with data limited to their subsidiary, whereas the global scope grants cross-subsidiary access.

## Attendance

- write.attendance.local
- read.attendance.local
- read.attendance.global

## Capacitation

- write.capacitation.global
- write.employee_capacitation.local: Required for capacitation/assign

## Employee

- write.employee.local
- write.employee.global
- read.employee.local
- read.employee.global

## Attendance

- write.attendance.local 
- read.attendance.local
- read.attendance.global

## Incident

- write.incident.local
- read.incident.local
- read.incident.global