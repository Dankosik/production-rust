---
name: rust-postgres
description: >-
  Write or audit Rust PostgreSQL/SQLx code and SQL migrations: zero I/O in open transactions,
  Type-State RLS scopes, CommitUnknown recovery, PgBouncer/Odyssey pooling, and two-step migrations.
license: MIT OR Apache-2.0
---

# Rust PostgreSQL & SQL Boundaries

Protect database correctness, tenant isolation, connection pools, and zero-downtime migrations using types, transaction boundaries, and safe DDL choreography.

## Connection Pools, Type-State Scopes & Transaction Pooling

- **Encode tenant and privilege scope in types:** wrap raw pool/transaction handles behind scoped Type-State wrappers (`TenantTx`, `ReadOnlyTx`, `SystemTx`) so handlers cannot execute queries without establishing isolation at compile time.
- **Transaction pooling safety (PgBouncer / Odyssey):** under `TRANSACTION` pooling mode, keep every session setting and RLS variable strictly transaction-local (`SELECT set_config('app.tenant_id', $1, true)` inside an explicit transaction — never session-level `SET`). Run migration runners over a direct or session-affine DSN because they hold session-level `pg_advisory_lock`.
- **Zero external I/O or lock queuing inside a checked-out connection:** never make HTTP/gRPC calls, publish to remote brokers synchronously, or hold a scarce pool slot waiting behind a serialized lock/write-gate when you can queue before `acquire`. Prepare inputs before `BEGIN`, write atomically (using a transactional outbox for downstream events), and run external I/O only after `COMMIT`.

## Separating `CommitFailed`, `CommitUnknown` & Cancelled Commits

Distinguish three failure states on every mutating transaction:

1. **Confirmed rollback (`CommitFailed`):** pre-commit error or explicit DB rejection (`CHECK`, unique violation, serialization `40001`, deadlock `40P01`). Route transient serialization/deadlock errors to a bounded caller retry policy.
2. **Uncertain server outcome (`CommitUnknown`):** `tx.commit().await` fails with an I/O disconnect, timeout, or ambiguous SQLSTATE (`57014` query_canceled, `40003` statement_completion_unknown).
3. **Caller-dropped commit future:** `select!`, a timeout, or client disconnect drops `tx.commit().await` without returning `Err` — log the abandoned commit as unknown and never assume rollback.

Record an `Idempotency-Key` or deterministic operation ID **before** starting the transaction so retries after `CommitUnknown` or cancellation reconcile cleanly via idempotent insert or read-back.

## Zero-Downtime Migrations & Tenant Security

- **Two-step constraints under `lock_timeout`:** add `CHECK`, foreign-key, and `NOT NULL` constraints (PostgreSQL 18 supports `NOT NULL NOT VALID`) in two steps under a bounded `lock_timeout`: `ADD ... NOT VALID` first, then `VALIDATE CONSTRAINT` in a separate transaction/migration.
- **Concurrent index hazards:** run `CREATE INDEX CONCURRENTLY` and `DROP INDEX CONCURRENTLY IF EXISTS` outside a transaction block (place any runner directive such as `-- no-transaction` at byte 0, line 1 with no BOM or leading comments). A failed `CREATE INDEX CONCURRENTLY` leaves an `INVALID` index (`pg_index.indisvalid = false`) that blocks subsequent non-transactional migrations until explicitly dropped with `DROP INDEX CONCURRENTLY`.
- **Row-Level Security & views:** end every multi-tenant table definition with both `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY`. Define tenant views with `WITH (security_invoker = true)` (PostgreSQL 15+); avoid materialized views for tenant-scoped data; put explicit `LIMIT`/`FETCH FIRST` on `SECURITY DEFINER RETURNS SETOF` functions; protect append-only audit/ledger tables with `REVOKE UPDATE, DELETE, TRUNCATE`.

## Done When

- Zero network I/O or unnecessary lock waits occur inside open transactions or checked-out pool connections, and `CommitUnknown` / cancellation paths reconcile idempotently.
- Tenant isolation (`FORCE RLS` + transaction-local `set_config(..., true)`) is proven against a real local PostgreSQL instance, and migrations avoid long blocking locks.
