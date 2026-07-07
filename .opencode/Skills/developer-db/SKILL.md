---
name: developer-db
description: Practical patterns for database design — schema conventions, migrations, indexing, naming, and query best practices.
---

# Database Developer Skill

Practical database design and query patterns. Apply these when designing schemas, writing migrations, or optimizing queries.

## Naming Conventions

- Tables: plural snake_case (`users`, `order_items`)
- Columns: singular snake_case (`created_at`, `email`)
- Primary key: `id` (bigint or UUID) on every table
- Foreign key: `<singular_table>_id` (`user_id`, `order_id`)
- Indexes: `idx_<table>_<column>` (`idx_users_email`)
- Avoid reserved words as column names

## Schema Design

- Every table needs `id`, `created_at`, `updated_at`
- Use appropriate types: `timestamptz` not `timestamp`, `uuid` for IDs, `numeric(12,2)` for money
- Define foreign keys with `ON DELETE CASCADE` or `ON DELETE SET NULL` explicitly
- Add `CHECK` constraints for column-level invariants
- Use `ENUM` types for fixed sets of values (status, role, type)

## Migrations

- One migration file per logical change (add table, add column, create index)
- Migrations must be idempotent — use `IF NOT EXISTS` / `IF EXISTS`
- Never edit an already-applied migration — create a new one to reverse or change
- Test migrations against a copy of production data before deploying

## Indexing

- Index foreign key columns (automatic FK lookup performance)
- Index columns used in `WHERE`, `ORDER BY`, and `JOIN` conditions
- Use composite indexes for multi-column filters, order columns by selectivity
- Avoid over-indexing — each index adds write overhead
- Use `EXPLAIN ANALYZE` to verify index usage

## Query Patterns

- Prefer `JOIN` over nested subqueries where possible
- Use `LIMIT` / `OFFSET` for pagination or keyset pagination (`WHERE id > ?`)
- Batch inserts with `INSERT INTO ... VALUES (...), (...)` or `unnest()`
- Wrap DDL (schema changes) in transactions
- Set `statement_timeout` for application queries

## Security

- Use parameterized queries / prepared statements — never string interpolate user input
- Enable RLS on multi-tenant tables
- Grant least-privilege access: one DB user per application service
- Encrypt sensitive columns at the application level
