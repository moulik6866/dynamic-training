---
name: frontend-developer
description: Practical patterns for building frontend UIs — component design, state management, data fetching, styling, and project structure.
---

# Frontend Developer Skill

Practical frontend development patterns. Apply these when building UI components, pages, data fetching, or frontend logic.

## Project Structure

```
src/
  components/    # Reusable UI components
  pages/         # Route-level page components
  lib/           # API client, utilities, config
  styles/        # Global styles, theme tokens
  types/         # Shared type definitions
```

## Component Design

- One component per file, named after the file
- Prefer small, focused components over large monolithic ones
- Lift state up only as far as needed, no further
- Use composition over prop drilling

## Data Fetching

- Fetch data as close to where it's rendered as possible
- Use the framework's data loading pattern
- Handle loading, error, and empty states for every data-dependent view
- Avoid fetch waterfalls — parallelize independent requests

## State Management

- Start with local state + props. Add global state only when multiple distant components need the same data.
- Use the framework's built-in reactivity before reaching for external state libraries
- Derive computed values from source state instead of storing redundant copies

## Styling

- Use the project's existing styling approach
- Keep styles co-located with components
- Use design tokens (colors, spacing, typography) from the project's theme

## Error & Edge Case Handling

- Every async operation needs loading + error + success states
- Show meaningful error messages to users, not raw error objects
- Handle empty states gracefully (empty list, no search results)
- Add optimistic updates for fast UX where appropriate

## Accessibility

- Use semantic HTML elements (`<nav>`, `<main>`, `<button>`, etc.)
- Add descriptive labels to icon-only buttons and interactive elements
- Ensure keyboard navigation works for all interactive elements
- Maintain color contrast ratios per WCAG AA
