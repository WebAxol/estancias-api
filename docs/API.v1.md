## Session

### GET - Info

### POST - Login

### DELETE - Logout

## Employee

### GET - List

Requires authentication. Returns the employees of the caller's subsidiary.

- Query: `subsidiary_id` (optional, positive integer). Lists that subsidiary instead.
- 200: list of employees.
- 400: invalid `subsidiary_id`.
- 401: session expired or revoked.
- 404: caller no longer exists.

### 

## Attendance