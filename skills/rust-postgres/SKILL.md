---
name: rust-postgres
description: >-
  Rust PostgreSQL and SQLx boundaries. Use when changing queries, transactions, RLS,
  PgBouncer/Odyssey pooling, CommitUnknown, or migrations.
license: MIT OR Apache-2.0
---

# Rust PostgreSQL

**Hard pointer:** before authoring or changing any migration (including generated DDL), read [zero-downtime migrations](references/migrations.md). Update offline query metadata (`.sqlx/`) whenever schema or `sqlx::query*!` macros change.

For every data-access change, answer two questions: *who owns the checked-out connection?* and *who determines the write outcome after a disconnect?*

## Connection and Tenant Ownership

- **Type-State scopes:** encode tenant and privilege scopes in Type-State pool/transaction wrappers (`TenantTx`, `ReadOnlyTx`, `SystemTx`) so handlers cannot query without establishing isolation at compile time. Retain pool lifecycle handles until shutdown and drain background tasks within the shutdown budget.
- **`TRANSACTION` pooling (PgBouncer / Odyssey):** set RLS and session parameters strictly transaction-locally (`SELECT set_config('app.tenant_id', $1, true)` inside an explicit transaction — never session-level `SET`, because another tenant can reuse the backend connection).
- **Zero external I/O inside open transactions:** acquire serialized locks before checking out a pool connection whenever possible, and keep all external network I/O outside open transactions and checked-out connections (preventing pool exhaustion and idle-in-transaction locks).

## Write Outcomes and Safe Retries

Record the operation key (`Idempotency-Key` or deterministic command ID) before starting a retryable write, and commit the domain mutation and replay record atomically. Validate inputs, replay state, and preconditions before invalidating caches; install any write fence (cache epoch / lease check) immediately before `COMMIT` under an owner that can resolve the outcome even if the caller disappears.

| Outcome | What happened | Required handling |
| --- | --- | --- |
| **`CommitFailed`** | Pre-commit error or explicit DB rejection (`CHECK`, unique violation, `40001` serialization, `40P01` deadlock) | Confirmed rollback — caller may apply bounded retries within deadline |
| **`CommitUnknown`** | `tx.commit().await` returns an I/O error, timeout, or ambiguous SQLSTATE (`57014`, `40003`) | Reconcile against source of truth by operation ID before retrying — never fire a blind duplicate |
| **Cancelled commit future** | `tx.commit().await` dropped inside `select!`, timeout, or client disconnect (yields no `Err`) | Treat and log as `CommitUnknown`, never as confirmed rollback |

Keep retryability distinct from opaque HTTP `503` responses that conflate transient refusal with `CommitUnknown`.

## Done When

- Migrations, offline `.sqlx/` metadata, and RLS/transaction isolation are verified against a real local PostgreSQL instance (and transaction pooler where deployed); mark unrun suites `pending CI`.
