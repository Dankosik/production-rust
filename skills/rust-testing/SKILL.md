---
name: rust-testing
description: >-
  Write or audit Rust tests: minimal proving layers, Mutation Mental Test, falsifiable behavioral
  assertions, paused Tokio time vs real I/O, and deterministic async synchronization.
license: MIT OR Apache-2.0
---

# Rust Testing

Write tests that prove observable behavior at the narrowest honest seam and fail reliably whenever a guarded invariant breaks.

## Minimal Proving Layer

Choose the cheapest layer that exercises the real risk without mocking the boundary under test:

| Dependency / Risk | Proving Layer |
| --- | --- |
| Pure domain logic, codecs, state machines, arithmetic | Unit tests (`#[cfg(test)]` / `tests.rs`) passing `now: Instant`, IDs, or seeds directly — no mock `Clock`/`Rng` traits |
| HTTP middleware, extractors, auth precedence, RFC 9457 errors | Mounted Axum `Router` driven via `tower::ServiceExt::oneshot` |
| TCP/TLS framing, idle timeouts, stream cancellation | Local loopback (`127.0.0.1:0`) listener/client |
| Database RLS, constraints, transactions, broker delivery | Real local engine (PostgreSQL / SQLite / pooler / broker) — never mock internal repositories |
| External third-party HTTP wire protocols | Local HTTP stub (`wiremock` / loopback server) exercising the real client adapter |

Keep production code free of test-only traits; move substantial test suites into sibling `tests.rs` or `tests/` files so production modules stay clean to read.

## Falsifiability, Mutation Mental Test & Determinism

- **Mutation Mental Test:** for every guarded branch, boundary condition, or error path, verify mentally (or with `cargo-mutants` on critical paths) that inverting or deleting the guard breaks at least one test — including proving that rejected mutations do not evict warm cache/state and that a panicking/aborted leader does not wedge waiting followers.
- **Independent expected values & non-weakening:** derive expected outputs from the specification, never by mirroring production code. Never weaken assertions on auth precedence, tenant isolation, SSRF, money/overflow arithmetic, cancellation rollback, or secret redaction. Pin canonical key ordering with permutation tests and test invalid `Deserialize` / error-chain non-duplication negatively.
- **Paused Tokio time vs wall-clock & real I/O:** `tokio::time::pause()` advances only monotonic `tokio::time::Instant` and auto-advances virtual timers (including DB pool `acquire_timeout` / connection pings) while real blocking I/O runs in wall-clock time. Keep real I/O setup (pool initialization, socket handshakes) outside virtual-time deadline assertions or avoid pool ping races (`test_before_acquire(false)` where appropriate), pass wall-clock timestamps explicitly instead of calling `SystemTime::now()` inside timed logic, synchronize on observable events (`oneshot`, `watch`, `Barrier`, `Notify` with permit-safe signaling) rather than `sleep`, and join all test-owned tasks on exit.
- **Tests as living specifications:** hide repetitive transport wiring in a small local helper that returns the real response, and keep the discriminating input, event order, and independent expected outcome visible directly in the test body (no dozens of copy-pasted `Request::builder()` blocks and no opaque DSLs such as `fixture.rejects()` that hide what is being proved).

## Done When

- Every modified invariant is tested at its minimal honest proving layer, survives the Mutation Mental Test, and passes deterministically without sleeps, real network calls, or hash-order assumptions.
