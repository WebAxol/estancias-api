# Project Structure

```
docs/API.v1.md                      HTTP API contract
docs/RBAC.md                        Permissions, roles, token claims
docs/DATA-PROTECTION.md             Personal data, protection measures, ARCO procedure
src/
  main.py                           Composition root (the only place that wires things together)
  domain/
    models/                         Entities and value objects: employee, attendance_entry, session
    policies/                       Pure domain rules that span or refine models
    ports/                          Abstract contracts implemented by infrastructure
  application/
    <area>/<usecase>/
      <usecase>_command.py          Command: actor input + precondition validation
      <usecase>_usecase.py          Use case: single public method `execute(command)`
  infrastructure/
    repository/                     Adapters for repository ports
    controllers/                    Inbound adapters: HTTP request -> command -> use case -> response
    routes/                         URL/method to controller mapping
```

Areas today (folders under `src/application/`):
- `session/{authenticate,login,logout,profile}`
- `employee/{register,list,get,update,room,terminate,reinstate,password,schedule}`
- `attendance/{record,exit,me,list,history,coverage}`
- `incident/{record,list}`
- `capacitation/{create,list,get,assign,assignment,me}`
- `report/{attendance,absences,incidents,personnel_changes,turnover}`
- `coordinator/{list,incidents}`
- `catalog/list`, `subsidiary/{list,rooms}`
- `POST /sync` has no area: its controller (`infrastructure/controllers/sync_http.py`) calls the single-record attendance and incident use cases once per item.
Planned by the api-gap-closure spec and not in the tree yet: `alias`, `privacy`, `arco/{create,list_mine,list,resolve}`. Add them here when created.

## Layout rules

- One folder per use case under `application/<area>/`, containing exactly one command file and one use case file.
- File names follow `<usecase>_command.py` and `<usecase>_usecase.py`. Class names must be unique across the project because `list` exists in two areas. Use `ListEmployeesCommand`, `ListEmployeesUseCase`, `ListAttendanceCommand`, `ListAttendanceUseCase`, not `ListCommand`.
- One port per file in `domain/ports/`, named after the contract in snake_case (`employee_repository.py` holds `EmployeeRepository`).
- Adapters in `infrastructure/` are named after the technology plus the port, for example `sql_employee_repository.py` or `redis_revoked_token_cache.py`.
- A port that is not a repository (for example `RevokedTokenCache`) has no matching folder yet. When its first adapter is written, put it in a new `infrastructure/cache/` folder and tell the user.
- Shared exceptions: `src/domain/errors.py` for domain errors and `src/application/errors.py` for command and use case errors. Create them when first needed.
- There are no `__init__.py` files yet. Add them to every package once code is written, and import with absolute paths from the repository root (`from src.domain.ports.employee_repository import EmployeeRepository`). Run the app from the repository root.
- Add dependencies to `requirements.txt` with pinned versions when the first one is needed. The web framework has not been chosen. Ask the user before choosing one.
