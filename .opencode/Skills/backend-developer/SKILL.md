---
name: backend-developer
description: Practical patterns for building backend APIs — route design, validation, error handling, service layer, testing, and project structure.
---

# Backend Developer Skill

Practical backend development patterns. Apply these when implementing API endpoints, services, or backend logic.

## Project Structure

```
src/
  routes/        # HTTP handlers + route definitions (thin layer)
  services/      # Business logic (no HTTP concerns)
  validations/   # Request schema validation
  middlewares/   # Cross-cutting: auth, error handler, logging
  utils/         # Shared helpers, custom errors
  config/        # Env vars, DB client init
```

## Route Design

- One file per resource/domain (`routes/users.ts`, `routes/orders.ts`)
- Handlers parse request input, call services, return response
- Keep handlers thin — no business logic

## Service Layer

- Business logic lives in services, not routes
- One service per domain (`services/user-service.ts`)
- Services throw typed errors; routes catch and map to HTTP status

## Validation

- Validate request input at the route boundary (Zod for TS, Pydantic for Python, etc.)
- Reject early with clear error messages
- Never trust raw request bodies in service logic

## Error Handling

- Use a custom error class with status code and message
- Centralized error middleware catches thrown errors and maps to HTTP responses
- Never catch errors just to log and re-throw the same type

## Testing

- Unit test services (mock DB/HTTP)
- Integration test routes (real HTTP calls, test DB)
- Test happy path, validation errors, auth failures, and edge cases

## API Patterns

- RESTful resource naming: `POST /resources`, `GET /resources/:id`
- Consistent response shapes: `{ data: ... }` for success, `{ error: ... }` for failures
- Pagination: `?cursor=..&limit=..` or `?page=..&per_page=..`
- Idempotency key on mutating endpoints where feasible
