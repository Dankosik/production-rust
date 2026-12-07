---
name: rust-coder
description: >-
  Write, design, or refactor production Rust (Edition 2024): deep modules, Deletion Test,
  Design It Twice, honest types, ownership, split-field borrows, error chains, and ergonomic APIs.
license: MIT OR Apache-2.0
---

# Rust Coder

Write Rust that a human engineer can review line-by-line and repair safely during an incident years later: **deep modules**, **honest types**, **explicit failure and abandonment semantics**, and **zero ceremony** (`stay plain` wherever nothing varies — optimizing for human cognitive load, never for character-count golf). Let `clippy::pedantic`, `clippy.toml`, and `rustfmt` hold the mechanical floor; use this skill for design judgment, readability, and idiomatic Rust Edition 2024.

## Required References (Batch-Read Matching Files Before Editing)

| When the task touches… | Read before coding |
| --- | --- |
| Adding a parser, canonicalizer, wrapper, trait, utility, or deciding module placement | [responsibility.md](references/responsibility.md) |
| Domain newtypes, `Deserialize`/decoder invariants, `NonZeroU*`, `checked_*`, state-local enums | [representation.md](references/representation.md) |
| Deep-module vocabulary, Deletion Test, Design It Twice, branching state machines, Sans-I/O | [deep-seams.md](references/deep-seams.md) |
| Ownership, borrowing, split-field borrows, `get_mut`, `mem::replace`, streaming `Iterator` | [ownership.md](references/ownership.md) |
| Public traits (`FromStr`/`Display`/`Borrow`), `impl` bounds, sealing, `#[non_exhaustive]`, `use<..>` | [api-and-traits.md](references/api-and-traits.md) |
| Error enums, `#[source]` chains, payload return on `Err`, redaction | [error-chains.md](references/error-chains.md) |

## Core Craft Principles

- **Earn every public symbol and mechanism (stopping condition):** every new public type, trait impl, helper, or wrapper must earn its place through a live caller, an invariant, or a dependency boundary. Before authoring a parser, canonicalizer, or helper, check `std` and existing crate dependencies first; factor repetitive validated newtypes with compact helpers or local macros rather than copy-pasting boilerplate, and omit doc walls or unused tokens/hooks with no live consumer.
- **One owner decides eligibility; prove invariants at every boundary (`Parse, Don't Validate`):** reject illegal states across *all* construction paths (`try_new`, `Deserialize` via `#[serde(try_from = "...")]`, DB row decoders, `From`/`TryFrom`, private fields behind `const fn` getters when invariants couple fields). Prefer one exhaustive positive allowlist predicate over drifting denylists, place state-specific fields inside enum variants, keep domain arithmetic explicit (`checked_*`/`saturating_*`; prefer `Option` via `checked_add` for deadlines when saturating at `MAX` turns valid writes dead-on-arrival; keep monetary amounts in integer minor units with `i128` intermediates), keep internal housekeeping observationally invisible, and pin canonical wire/hash ordering (`BTreeMap` or sorted `Vec`, pinned with a permutation test).
- **Explicit happy-path, abandonment guards, and brownfield locality:** keep required state transitions syntactically explicit (never tuck mutations such as `.remove()`/`.take()` into `if ... && let` guards, and never hide happy-path publication inside `Drop`); own cleanup from claim publication and separate explicit completion from abnormal-exit cleanup (`std::mem::DropGuard` dismissed on finish) whenever success and abandonment outcomes differ (plain `impl Drop` suffices when every exit releases identically). Push `if`s up and `for`s down, use domain-meaningful local names, and in brownfield edits trace the invariant across existing callers, decoders, and sibling paths (`PUT`/`DELETE`, `recover`/`scan`) — unify shared invariants behind one parameterized pipeline and stage aliased/coupled updates against a pre-mutation snapshot rather than mutating in place.
- **Conscious ownership and honest error boundaries:** keep owned data in long-lived structs and borrow at call boundaries; resolve borrow conflicts with split-field destructuring (`let Self { a, b, .. } = self;`) and return values rather than cloning keys or panicking lookups. Return `Option<T>` / `Result<Option<T>, E>` for absence on read-only lookups; place operation-only bounds on `impl` blocks rather than type definitions; own the crate's public error boundary with typed `#[non_exhaustive]` variants instead of leaking third-party driver errors directly or collapsing matchable causes into `&'static str`. Keep `Display` crisp without interpolating `#[source]` (or implicit `source` fields in `thiserror`), return expensive consumed payloads on `Err`, and redact secrets/PII across `Debug`, logs, and `Error::source()`.

## Companion Skills (Invoke When Matching)

- `rust-tokio` — cancel-safe `select!`, `mpsc::reserve()`, pre-commit fencing, `DropGuard`, `spawn_blocking` permit custody
- `rust-http-api` — outer `Router::layer` auth precedence (`401` before `404`/`405`/`400`/`422`), typed extractors, body limits, SSE permits, `Idempotency-Key`, RFC 9457
- `rust-postgres` — zero I/O in TX, Type-State RLS scopes, `CommitUnknown` recovery, two-step `NOT VALID` migrations, transaction pooling
- `rust-security` — fail-closed positive allowlists, JWT profile separation, SSRF egress split, bounded decompression, secret/PII redaction
- `rust-performance` — comparable release profiling, structural hot-path bounds, outlining, enum/struct layout, `BufWriter` flushing
- `rust-testing` — minimal proving layers, Mutation Mental Test, paused Tokio time vs real I/O, deterministic sync
- `rust-debugging` — causal root-cause diagnosis for flaky tests, async hangs/deadlocks, borrow/lifetime traces
- `rust-review` — independent two-axis falsification review of a PR, diff, or crate

## Done When

- Every illegal state fails at construction across all entry points, every public seam and utility earns its place under the Deletion Test, and brownfield callers/sibling paths share one invariant owner.
- Happy-path effects are explicit, abnormal exits release published claims cleanly, error chains preserve typed causes without double-rendering or secret leakage, and every modified invariant fails a test when broken.
- `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings -W clippy::pedantic` (plus `--lib -W clippy::unwrap_used -W clippy::expect_used`), and `cargo test` pass cleanly.
