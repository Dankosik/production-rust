---
name: rust-coder
description: >-
  Edition 2024 Rust craft. Use when writing or refactoring Rust types, boundary parsing,
  ownership, locks, error chains, or crate APIs.
license: MIT OR Apache-2.0
---

# Rust Coder

Write Edition 2024 Rust that a maintainer can read forward. After a call they should know what changed, what they still own, and what a failure leaves behind. Fail closed on invalid input and bound work before allocating.

## Engineering Judgment

- Start with a real caller's ordinary operation and recovery path. Choose the simplest representation that makes both clear.
- Keep behavior with the data whose meaning it defines. Give each invariant one owner, and search sibling modules and workspace crates before writing a new validator, client, or harness. Share implementation when the same contract requires the paths to change together.
- Borrow for inspection and move on last use. Clone when independent owners still need the value. Preserve a settled API if changing it would save only a cheap clone.
- Judge a simplification by what becomes easier to verify, such as which writes precede a fallible call. Leave sound code alone when the remaining difference is stylistic.

If the repository has `GLOSSARY.md` or ADRs covering this area, match the project's domain vocabulary for types, variants, and modules.

## Read the Reference Matching Your Change

Load only the references for decisions you face. Keep sound code intact when its contract is unchanged.

| When your change touches... | Read |
| --- | --- |
| Public types, option structs, mode enums, untrusted input, limits, `serde`/DB decoding, or state enums | [Boundary types](references/representation.md) |
| API names, signatures, traits, Edition 2024 `use<...>` captures, errors, or redaction | [Contracts and errors](references/contracts-and-errors.md) |
| Ownership, shared state, locks, resource lifetimes, `Drop`/teardown, loops, iterator chains, or visible effect order | [State and lifetimes](references/state-and-lifetimes.md) |
| Module layout, new helpers/traits/wrappers, crate exports, or comments | [Seams and responsibility](references/responsibility.md) |

## Specialist Skills

Invoke matching specialist skills via the Skill tool (one separate call per skill) whenever the change crosses their boundary:

| Boundary touched | Skill |
| --- | --- |
| Nontrivial mechanism or public boundary, `Deletion Test`, or build/CI glue | `"engineering-craft"` |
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
- After substantive changes pass, reread from a real call site as the next maintainer. Could they mistake acceptance for completion, miss a partial write, or need to update the same rule twice? Remove machinery that carries no decision, preserve observable behavior, and recheck affected tests, formatting, and lints after edits. Self-review catches local clarity issues but misses own blind spots—call the Skill tool with `"rust-review"` in a fresh read-only context when modifying trust, concurrency, persistence, or irreversible public contracts.
