---
name: best-practices
description: General coding conventions and project quality standards — naming, structure, error handling, logging, and code organization.
---

# Best Practices Skill

General coding conventions and quality standards. Apply these across all implementation work.

## Naming

- Functions/methods: verbs or verb phrases (`getUser`, `validateEmail`, `handleError`)
- Variables: nouns or adjective + noun (`userList`, `isValid`, `errorMessage`)
- Booleans: prefix with `is`, `has`, `can`, `should` (`isActive`, `hasPermission`)
- Constants: `UPPER_SNAKE_CASE` for module-level constants
- Avoid abbreviations except for widely-known ones (`id`, `url`, `html`)

## File Organization

- One exported primary thing per file (component, function, class)
- Group related files by domain/feature, not by type
- Keep files under 300 lines — split when they grow beyond

## Functions

- Do one thing. If a function needs "and" in its name, split it.
- Keep parameters to 3 or fewer — use an options object for more
- Return early for guard clauses; avoid deep nesting
- Pure functions are preferred — same input always produces same output

## Error Handling

- Handle errors at the boundary where they can be meaningfully recovered or reported
- Don't catch errors you can't handle — let them propagate
- Use typed/custom errors instead of generic `Error` for different failure modes
- Log errors with enough context to debug (request ID, operation, input)

## Logging

- Use structured logging (JSON) in production — not `console.log`
- Log levels: debug (dev details), info (normal operations), warn (unexpected but handled), error (failure needing attention)
- Include correlation IDs across services for request tracing

## Code Quality

- Prefer readability over cleverness — code is written once, read many times
- Avoid premature abstraction — wait for 3+ occurrences before generalizing
- Keep dependencies explicit and minimal — don't import entire libraries for one helper
- Add tests for public API surface and critical logic paths
- No dead code — delete commented-out blocks and unused exports
