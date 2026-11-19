---
inclusion: fileMatch
fileMatchPattern: "src/{domain/ports,infrastructure}/**/*.py"
---

# Ports and Adapters Conventions

## Ports (`src/domain/ports/`)

- Define each port as an `abc.ABC` with `@abstractmethod` methods. One port per file.
- Name methods in domain language (`find_by_id`, `save`, `list_by_employee`, `set_with_ttl`), not storage language (`select`, `insert`, `redis_set`).
- Signatures use domain models, value objects, and primitives. No ORM entities, cursors, HTTP types, or driver exceptions.
- Document expected behavior for missing data (return `None` or raise a domain error) in the docstring. Pick one per method and keep it consistent across ports.
- Ports hold no implementation and no state.

```python
from abc import ABC, abstractmethod

from src.domain.models.employee import Employee


class EmployeeRepository(ABC):
    @abstractmethod
    def find_by_id(self, employee_id: str) -> Employee | None:
        """Return the employee, or None when it does not exist."""

    @abstractmethod
    def save(self, employee: Employee) -> None: ...
```

## Adapters (`src/infrastructure/`)

- An adapter subclasses exactly one port and implements all its methods.
- It maps between storage records and domain models inside the adapter. Records never leak out.
- It translates driver exceptions into domain or application errors where the use case needs to react to them. Others propagate.
- Connections, clients, and configuration arrive through `__init__`. An adapter never reads environment variables or builds its own connection.
- Adapters do not contain business rules.

## Controllers and routes

- A controller receives use cases through `__init__`, builds the command from the request, calls `execute`, and builds the response.
- Controllers are the only place that catches application and domain errors and maps them to HTTP status codes.
- Routes only bind method and path to a controller method. They hold no logic.
- Request and response shapes must match `docs/API.v1.md`.
