# Architecture: DDD with Ports and Adapters

## Dependency rule

Dependencies point inward only:

```
infrastructure  ->  application  ->  domain
```

- `domain` imports nothing from `application` or `infrastructure`, and no framework, database driver, or HTTP library.
- `application` imports from `domain` only (models, policies, ports). It never imports an adapter or a framework.
- `infrastructure` may import from `application` and `domain`.
- Only `src/main.py` knows concrete adapter classes and instantiates use cases.

## Request flow

```
HTTP request
  -> route
  -> controller          builds a Command from the request data
  -> Command             validates preconditions, raises on violation
  -> UseCase.execute()   orchestrates domain models and ports
  -> Port (abstract)     implemented by an infrastructure adapter
  -> result back to the controller, which builds the HTTP response
```

## Layers

### Domain (`src/domain`)
- `models/`: entities and value objects that hold their own invariants and behavior.
- `policies/`: business rules that do not belong to a single model. Pure functions or small classes, no I/O.
- `ports/`: abstract contracts (`abc.ABC`) for anything the application needs from the outside world. Ports are data exchange contracts. They accept and return domain models or primitives, never ORM rows, HTTP objects, or driver types.

### Application (`src/application`)
- One use case per business operation, with its own command.
- Use cases depend on ports through constructor injection. They contain orchestration, not infrastructure details.
- See `usecase-and-command.md` for the exact conventions.

### Infrastructure (`src/infrastructure`)
- `repository/`: adapters that implement repository ports against the chosen storage.
- `controllers/` and `routes/`: inbound HTTP adapters. They translate between HTTP and commands, and contain no business logic.
- Adapters implement exactly one port each and subclass it explicitly.

## Composition root (`src/main.py`)

- Instantiate adapters, inject them into use cases, inject use cases into controllers, register routes, and start the app. All in this file, or in functions it calls.
- No service locator, no global singletons, and no module-level instantiation of adapters elsewhere.
- Configuration (connection strings, secrets, token TTL) is read from environment variables here and passed down as constructor arguments. Never hard-code secrets.

## Error handling

- Commands raise on invalid input. Domain models raise domain errors on broken invariants. Use cases let these propagate.
- Controllers are the only place that maps exceptions to HTTP status codes (invalid command -> 400/422, not found -> 404, unauthenticated -> 401, forbidden -> 403, conflict -> 409). Unknown exceptions become 500 without leaking internals.

## Testing

- Domain and commands: plain unit tests, no mocks.
- Use cases: test with in-memory fakes of the ports, not with the real adapters.
- Adapters: integration tests against the real technology.
- Mirror the `src/` layout under `tests/`.
