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

- **Encode tenant and privilege scope in types:** wrap raw pool/transaction handles behind scoped Type-State wrappers (for example `TenantTx`, `ReadOnlyTx`, `SystemTx`) so handlers cannot execute queries without establishing the required isolation context at compile time.
- **Transaction pooling safety (PgBouncer / Odyssey):** under `TRANSACTION` pooling mode, every session setting and RLS variable must be strictly transaction-local (`SELECT set_config('app.tenant_id', $1, true)` inside an explicit transaction — never session-level `SET` or connection-affine assumptions). Run migration tools over a direct or session-affine DSN because migration runners hold session-level `pg_advisory_lock`.
- **Zero external network I/O inside an open transaction:** never make HTTP/gRPC calls, publish to remote brokers synchronously, or wait on unbounded work while holding a database transaction or checked-out pool connection. Prepare inputs before `BEGIN`, write atomically (using a transactional outbox if downstream messaging is needed), and perform external I/O only after `COMMIT`.

## Separating `CommitFailed`, `CommitUnknown` & Cancelled Commits

Distinguish three failure states on every mutating transaction:

1. **Confirmed rollback (`CommitFailed`):** pre-commit error or explicit database rejection (`CHECK`, unique violation, serialization `40001`, deadlock `40P01`) where the transaction is guaranteed not committed. Route transient serialization/deadlock errors to a bounded caller retry policy.
2. **Uncertain server outcome (`CommitUnknown`):** `tx.commit().await` fails with an I/O disconnect, timeout, or ambiguous SQLSTATE (`57014` query_canceled, `40003` statement_completion_unknown). The server may have committed after the packet left.
3. **Caller-dropped commit future:** if `select!`, a timeout, or client disconnect drops the future while `tx.commit().await` is in flight, no `Err` returns to the caller — log the abandoned commit as unknown and never assume rollback.

Record an `Idempotency-Key` or deterministic operation ID **before** starting the transaction so retries after `CommitUnknown` or cancellation reconcile cleanly via idempotent insert or read-back instead of duplicating writes.

## Zero-Downtime Migrations & Tenant Security

- **Two-step constraints under `lock_timeout`:** add `CHECK`, foreign-key, and `NOT NULL` constraints (PostgreSQL 18 supports `NOT NULL NOT VALID`) in two steps under a bounded `lock_timeout`: first `ADD ... NOT VALID` (short `ACCESS EXCLUSIVE` metadata lock), then `VALIDATE CONSTRAINT` in a separate transaction/migration (`SHARE UPDATE EXCLUSIVE`, non-blocking for reads/writes).
- **Concurrent index hazards:** run `CREATE INDEX CONCURRENTLY` and `DROP INDEX CONCURRENTLY IF EXISTS` outside a transaction block. If `CREATE INDEX CONCURRENTLY` fails midway, PostgreSQL leaves an `INVALID` index (`pg_index.indisvalid = false`) that blocks healthy rebuilds — detect invalid indexes in migration pre-flight checks and drop them explicitly before retrying.
- **Row-Level Security & views:** terminate every multi-tenant table definition with both `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY` (so table owners cannot bypass policies accidentally). Define tenant views with `WITH (security_invoker = true)` (PostgreSQL 15+) so caller RLS applies; avoid materialized views for tenant-scoped data (they bypass RLS); put explicit `LIMIT`/`FETCH FIRST` on `SECURITY DEFINER RETURNS SETOF` functions; keep append-only audit/ledger tables protected with `REVOKE UPDATE, DELETE, TRUNCATE`.

## Done When

- Zero network I/O runs inside an open transaction or held pool connection, and `CommitUnknown` / cancellation paths reconcile idempotently rather than retrying blindly.
- Tenant isolation (`FORCE RLS` + transaction-local `set_config(..., true)`) is proven against a real local PostgreSQL instance (not mocks), and schema migrations avoid long blocking locks.
