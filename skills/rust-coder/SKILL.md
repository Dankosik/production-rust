---
name: rust-coder
description: >-
  Edition 2024 Rust craft. Use when writing or refactoring Rust types, boundary parsing,
  ownership, locks, error chains, or crate APIs.
license: MIT OR Apache-2.0
---

# Rust Coder

Write Edition 2024 Rust that keeps invariants, ownership, and failure outcomes explicit at the call site. Fail closed on invalid input and bound work before allocating. Keep sound existing code intact when a path match does not alter its contract.

If the repository has `GLOSSARY.md` or ADRs covering this area, match the project's domain vocabulary for types, variants, and modules.

## Read the Reference Matching Your Change

Load only the reference whose trigger matches the boundary you are changing:

| When your change touches... | Read |
| --- | --- |
| Public types, untrusted input, limits, `serde`/DB decoding, or state enums | [Boundary types](references/representation.md) |
| Public API signatures, traits, Edition 2024 `use<...>` captures, errors, or redaction | [Contracts and errors](references/contracts-and-errors.md) |
| Shared state, locks, resource lifetimes, `Drop`/teardown, or visible effect order | [State and lifetimes](references/state-and-lifetimes.md) |
| Module layout, new helpers/traits/wrappers, crate exports, or comments | [Seams and responsibility](references/responsibility.md) |

## Specialist Skills

Invoke matching specialist skills via the Skill tool (one separate call per skill) whenever the change crosses their boundary:

| Boundary touched | Skill |
| --- | --- |
| Nontrivial module seam, `Deletion Test`, or build/CI glue | `"engineering-craft"` |
| Adding, upgrading, or auditing crates, features, MSRV, or edition | `"rust-dependencies"` |
| Async `select!`, channels, timers, claims, `spawn_blocking`, or task shutdown | `"rust-tokio"` |
| Axum routes, extractors, auth precedence, `Idempotency-Key`, SSE, or OpenAPI | `"rust-http-api"` |
| SQLx queries, PostgreSQL transactions, RLS, pooling, or migrations | `"rust-postgres"` |
| Auth/JWT, dynamic outbound HTTP (SSRF), untrusted paths/archives/subprocesses | `"rust-security"` |
| Benchmarking, profiling, or hot-path memory/layout optimization | `"rust-performance"` |
| Writing or auditing tests, doctests, or `cargo-mutants` suites | `"rust-testing"` |
| Diagnosing failing/flaky tests, hangs, or borrow/lifetime errors | `"rust-debugging"` |
| Independent two-axis review of a finished diff | `"rust-review"` |

For high-stakes or irreversible changes needing Session 0 contract review, parallel interface design, mutation triage, and cold revision, tell the user to run `/rust-deliver`.

## Mechanical Floor

When the repository uses strict Clippy (`lints/lints.toml` + `lints/clippy.toml`), rely on `rustc`/`clippy` for zero-panic production paths (`unwrap`/`expect`/`panic!`), boolean parameters, and banned blocking/security calls. In unlinted repositories, keep production library paths panic-free and follow the referenced boundary rules directly.

## Done When

- Every touched boundary satisfies its matching reference above and any invoked specialist skill.
- Before handing back, verify modified crates with `cargo fmt --check`, strict `cargo clippy` (pedantic and no-panic lints where configured), and non-zero executed tests covering each changed contract branch.
