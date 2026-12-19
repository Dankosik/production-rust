---
name: rust-testing
description: >-
  Falsifiable Rust testing. Use when writing or auditing Rust tests, compile_fail doctests,
  Tokio time tests, or cargo-mutants suites.
license: MIT OR Apache-2.0
---

# Rust Testing

Apply the **Mutation Mental Test**: *which plausible contract violation would turn this test red?* Keep the decisive input, event order, and an expected result derived independently of the implementation visible in the test body.

If the repository has `GLOSSARY.md` or ADRs for this area, match test names and assertions to the project's domain vocabulary.

## Seams and Vertical Slices

- **Pre-agree seams before writing bulk tests:** name the public seam(s) under test and what each seam catches or misses, then target testing effort at those seams rather than reaching into internals.
- **Work in vertical slices:** write one failing test (`red`), implement the minimal behavior to pass (`green`), and repeat. Avoid horizontal slicing (dumping speculative test suites upfront before implementation behavior is concrete).
- **Avoid the three test anti-patterns:**
  - *Implementation-coupled:* breaks on behavior-preserving refactors because it asserts private internals or side channels.
  - *Tautological:* recomputes expected values with the same formula as the code under test instead of an independent literal, worked example, or spec rule.
  - *Mock drift:* fakes an HTTP, DB, or stream boundary with behavior the real dependency never produces.

## Pick the Narrowest Honest Layer

| What you are verifying | Proving layer |
| --- | --- |
| Pure domain / state-machine logic | Direct call passing clocks, IDs, or seeds as parameters (skip mock `Clock`/`Rng` traits) |
| Public crate contract | Integration test in `tests/` through the public API or client |
| HTTP middleware, extractors, auth precedence | Mounted Axum `Router` via `tower::ServiceExt::oneshot` |
| Sockets, framing, cancellation | Local loopback (`127.0.0.1:0`) |
| DB RLS, constraints, transactions, pooling | Real local PostgreSQL engine / pooler |
| Private algorithms or unreachable internal ceilings | Focused inline `#[cfg(test)]` unit test |
| Compile-time misuse / typestate boundaries | `compile_fail` doctests (`cargo test --doc -p <pkg>`) |
| Utility scripts, CI, infra, test helpers | Native validators and live runs — call the Skill tool with `"engineering-craft"` |

A small local helper may hide transport boilerplate as long as it returns the real response. Respect role boundaries and file freezes.

## Rust-Specific Test Invariants

- **Post-failure state:** verify what the *next* caller observes after rejection, leader panic, follower departure, or rollback (e.g., rejected mutations preserve warm cache entries). Keep assertions exact on RLS, DB constraints, overflow/money arithmetic, auth order, SSRF, rollback, and redaction.
- **`tokio::time::pause()` vs real I/O:** `pause()` freezes Tokio's monotonic clock, which can auto-advance past acquire timeouts while real blocking I/O is still running. Synchronize with observable events (`oneshot`, `watch`, `Barrier`, `Notify`) instead of wall-clock sleeps, test deadlines deterministically, and join all test-owned tasks before exiting.
- **Zero-test and doctest traps:** filtered `cargo test <filter>` and `cargo nextest run <filter>` exit `0` even when `0` tests run — always verify executed test names and non-zero counts. `cargo nextest`, `--tests`, and `--lib` skip doctests; run `cargo test --doc -p <pkg>` explicitly for `compile_fail` checks.
- **Mutation checks:** when uncertain a test catches a real defect, confirm breaking the invariant turns it `red`, or run targeted `cargo mutants --package <pkg> --file <path>`.

## Done When

- Every changed contract branch has a falsifiable test at the narrowest honest seam with independent expected values.
- Executed test output confirms non-zero test counts (plus `cargo test --doc` when doctests apply) with zero wall-clock sleeps or weakened security/isolation assertions.
