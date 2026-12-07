---
name: rust-testing
description: >-
  Write or audit Rust tests: minimal proving layers, Mutation Mental Test, falsifiable behavioral
  assertions, paused Tokio time vs explicit wall-clock, and deterministic async synchronization.
license: MIT OR Apache-2.0
---

# Rust Testing

Write tests that prove observable behavior at the narrowest honest seam and fail reliably whenever a guarded invariant breaks.

## Minimal Proving Layer

Choose the cheapest layer that exercises the real risk without mocking the boundary under test:

| Dependency / Risk | Proving Layer |
| --- | --- |
| Pure domain logic, codecs, state machines, arithmetic | Unit tests (`#[cfg(test)]` / `tests.rs`) passing `now: Instant`, IDs, or seeds as arguments — no mock `Clock`/`Rng` traits |
| HTTP middleware, extractors, auth precedence, RFC 9457 errors | Mounted Axum `Router` driven via `tower::ServiceExt::oneshot` |
| TCP/TLS framing, idle timeouts, stream cancellation | Local loopback (`127.0.0.1:0`) listener/client |
| Database RLS, constraints, transactions, broker delivery | Real local engine (PostgreSQL / pooler / broker) — never mock internal repositories |
| External third-party HTTP wire protocols | Local HTTP stub (`wiremock` / loopback server) exercising the real client adapter |

Keep production code free of test-only traits or hooks; move substantial test suites into sibling `tests.rs` or `tests/` files so production modules stay clean to read.

## Falsifiability & Mutation Mental Test

- **Mutation Mental Test:** for every guarded branch, boundary condition, or error path, verify mentally (or with `cargo-mutants` on critical paths) that inverting the condition or deleting the guard breaks at least one test.
- **Independent expected values:** derive expected outputs from the specification, not by duplicating the production formula inside the test.
- **Never weaken defensive tests:** never relax assertions on auth precedence, tenant isolation, SSRF, money/overflow arithmetic, cancellation rollback, or secret redaction to make a failing run green.
- **Pin ordering and negative paths:** add permutation tests wherever canonical output or hashing depends on key order, and add explicit negative tests for rejected inputs, invalid deserialization (`#[serde(try_from)]`), and error-chain non-duplication.

## Determinism & Async Synchronization

- **Paused Tokio time vs wall-clock:** `tokio::time::pause()` advances only monotonic `tokio::time::Instant` — pass wall-clock timestamps explicitly instead of calling `SystemTime::now()` inside timed logic.
- **Synchronize on events, never wall-clock sleeps:** coordinate async tests using `oneshot`, `watch`, `Barrier`, `Notify`, or observable state transitions instead of `sleep(Duration::from_millis(...))`.
- **Clean teardown:** cancel and join every task spawned by a test before the test returns so leaked tasks cannot mask panics or flake adjacent tests.

## Done When

- Every modified invariant is tested at its minimal honest proving layer, survives the Mutation Mental Test, and passes deterministically without sleeps, real network calls, or hash-order assumptions.
