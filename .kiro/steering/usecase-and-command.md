---
inclusion: fileMatch
fileMatchPattern: "src/application/**/*.py"
---

# Use Case and Command Conventions

## Command (`<usecase>_command.py`)

A command carries the data the actor provided and checks the preconditions that must hold before the use case runs.

- Immutable: `@dataclass(frozen=True)`.
- Holds only primitives or domain value objects. No HTTP request objects, no ports, no behavior beyond validation.
- Commands of protected operations take `principal: Principal` (not a raw token or `Session`), so a command cannot be built without authentication. The use case authorizes with `AccessPolicy` from that `Principal`. Public operations (for example login) and `AuthenticateCommand` have no `principal`.
- Validates in `__post_init__` and raises on any violation. Never return a boolean or an error list.
- Validates only invariant preconditions that need no external state: required fields, formats, ranges, enum membership, date ordering. Checks that need a repository (for example "email already registered") belong in the use case.
- Raises a dedicated exception type (for example `InvalidCommandError`, defined in `src/application/errors.py`) with a message that names the offending field.
- Does not normalize silently. If trimming or lowercasing is needed, do it explicitly and document it.

```python
from dataclasses import dataclass

from src.application.errors import InvalidCommandError


@dataclass(frozen=True)
class RegisterEmployeeCommand:
    name: str
    email: str

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise InvalidCommandError("name must not be empty")
        if "@" not in self.email:
            raise InvalidCommandError("email is not valid")
```

## Use case (`<usecase>_usecase.py`)

- One class per file, named `<Verb><Subject>UseCase`.
- Exactly one public method: `execute(self, command: <Name>Command)`. It takes only the command and nothing else.
- Everything else is private (leading underscore). Do not add other public methods or public attributes.
- Dependencies are domain ports, received through `__init__` and stored privately. Never construct an adapter, read environment variables, or import `infrastructure` inside a use case.
- Annotate constructor parameters with the port type, not a concrete adapter.
- Does not know about HTTP, status codes, or serialization. It returns a domain model, a value object, or a small result dataclass, never a dict shaped for the response.
- Raises domain or application errors for business failures (not found, conflict, unauthorized). Does not catch exceptions just to re-raise or log them.
- Does not call other use cases. Share logic through domain models or policies. One exception: `AuthenticateUseCase` (`application/session/authenticate/`). A controller calls it first on every protected request, then calls the operation's use case in the same request. It returns a `Principal`, and the controller puts that `Principal` in the command. Controllers never call two other use cases in one request, except `POST /sync`, which calls the single-record use cases once per item.

```python
from src.application.employee.register.register_command import RegisterEmployeeCommand
from src.domain.models.employee import Employee
from src.domain.ports.employee_repository import EmployeeRepository


class RegisterEmployeeUseCase:
    def __init__(self, employees: EmployeeRepository) -> None:
        self._employees = employees

    def execute(self, command: RegisterEmployeeCommand) -> Employee:
        ...
```

## Checklist for a new use case

1. Create `application/<area>/<usecase>/` with the command and use case files.
2. Add any new port to `domain/ports/` before using it.
3. Implement the port in `infrastructure/` if no adapter exists.
4. Add a controller method and a route.
5. Wire everything in `src/main.py`.
6. Document the endpoint in `docs/API.v1.md`.
7. Add tests: command validation, use case with fakes.
