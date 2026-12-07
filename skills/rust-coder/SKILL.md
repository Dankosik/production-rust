---
name: rust-coder
description: >-
  Write, design, or refactor production Rust (Edition 2024): deep modules, Deletion Test,
  Design It Twice, honest types, ownership, split-field borrows, error chains, and ergonomic APIs.
license: MIT OR Apache-2.0
---

# Rust Coder

Write calm, natural Rust that an experienced Rust engineer respects on a line-by-line read and can repair safely during an incident years later: **deep modules**, **honest types**, **flat visible control flow**, **explicit failure and abandonment semantics**, and **restraint** (`stay plain` wherever nothing varies — neither cryptic code-golf nor Java-flavored ceremony). Let `clippy::pedantic`, `clippy.toml`, and `rustfmt` hold the mechanical floor; use this skill for the **ceiling** — design taste, call-site clarity, and idiomatic Rust Edition 2024.

## Required References (Batch-Read Matching Files Before Editing)

| When the task touches… | Read before coding |
| --- | --- |
| Adding a parser, canonicalizer, wrapper, trait, utility, top-down layout, or deciding module placement | [responsibility.md](references/responsibility.md) |
| Domain newtypes, mode flags, positional tuples/results, `Deserialize`/decoder invariants, `NonZeroU*`, `checked_*`, state-local enums | [representation.md](references/representation.md) |
| Deep-module vocabulary, Deletion Test, Design It Twice, combinator chains vs flat `let ... else`, visible effects, Sans-I/O | [deep-seams.md](references/deep-seams.md) |
| Ownership, borrowing, split-field borrows, `get_mut`, `mem::replace`, streaming `Iterator` | [ownership.md](references/ownership.md) |
| Public traits (`FromStr`/`Display`/`Borrow`), `C-CONV`/`C-GETTER` naming, validate-before-allocate, `impl` bounds, sealing, `#[non_exhaustive]`, `use<..>` | [api-and-traits.md](references/api-and-traits.md) |
| Cohesive `C-GOOD-ERR` error enums, `#[source]` chains, payload return on `Err`, redaction | [error-chains.md](references/error-chains.md) |

## Core Craft Principles

- **Earn every public symbol and mechanism (stopping condition):** every new public type, trait impl, helper, or wrapper must earn its place through a live caller, an invariant, or a dependency boundary. Before authoring a parser, canonicalizer, or helper, check `std` and existing crate dependencies first; factor repetitive validated newtypes cleanly without losing distinct semantics or secret redaction, and omit tautological `///` walls or unused tokens/hooks with no live consumer.
- **One owner decides eligibility; prove invariants at every boundary (`Parse, Don't Validate`):** represent only outcomes callers can observe — replace swappable positional tuples and mode `bool`s with named structs or sum types (keep ordinary `Option<T>` and immediately destructured pairs like `split_once` plain). Reject illegal states across *all* construction paths (`try_new`, `Deserialize` via `#[serde(try_from = "...")]`, DB row decoders, `From`/`TryFrom`, private fields behind `const fn` getters when invariants couple fields). Prefer one exhaustive positive allowlist predicate over drifting denylists, place state-specific fields inside enum variants, keep domain arithmetic in `checked_*` (never `saturating_*` on ledgers, quotas, or refundable counters where clamping corrupts later refunds; reserve `saturating_*` for bounded backoff/metrics; prefer `Option` via `checked_add` for deadlines when saturation at `MAX` turns valid writes dead-on-arrival; keep monetary amounts in integer minor units with `i128` intermediates), keep internal housekeeping observationally invisible, and pin canonical wire/hash ordering (`BTreeMap` or sorted `Vec`, pinned with a permutation test).
- **Top-down rhythm, visible happy-path effects, abandonment guards, and brownfield locality:** write modules top-down (public contract first, mechanics below, blank lines between items and stages). Keep every required state transition directly beside its committing guard (never hide `.remove()`/`.take()`/`.push()` in `if ... && let` or `.and_then()`, and never hide happy-path publication inside `Drop`); prefer flat `let ... else` / `?` / explicit `match` over multi-stage combinator chains while keeping 1-step `opt.map(f)` plain. Own cleanup from claim publication and separate explicit completion from abnormal-exit cleanup (`std::mem::DropGuard` dismissed on finish) whenever success and abandonment outcomes differ (plain `impl Drop` suffices when every exit releases identically). Push `if`s up and `for`s down, and in brownfield edits trace the invariant across existing callers, decoders, and sibling paths (`PUT`/`DELETE`, `recover`/`scan`) — unify shared invariants behind one parameterized pipeline and stage aliased/coupled updates against a pre-mutation snapshot rather than mutating in place.
- **Call-site clarity, conscious ownership, and cohesive error boundaries:** make modes, ownership transfers, and consuming waits obvious at the call site — speak `C-CONV`/`C-GETTER` (`as_`/`to_`/`into_`/`try_`/`is_`, plain getters without `get_`), use domain-meaningful locals (keep `i`, `f`, `tx`, `rx` where immediate; drop empty wrappers/suffixes), store owned data in structs, validate borrowed views before allocating, move owned buffers when retaining them, and resolve borrow conflicts via split-field destructuring (`let Self { a, b, .. } = self;`). Return `Option<T>` / `Result<Option<T>, E>` for absence on read-only lookups; place operation-only bounds on `impl` blocks rather than type definitions; mark evolving public error/command enums `#[non_exhaustive]` while keeping closed outcome and state enums exhaustive. Own the crate's public error boundary with one cohesive `#[non_exhaustive]` error enum per crate/subsystem (no leaked third-party driver errors, bare status/string erasure, or per-field micro-error explosion breaking `?`), write concise lowercase `C-GOOD-ERR` messages without interpolating `#[source]` (or implicit `source` fields in `thiserror`; keep leaf errors flat without synthetic `source`), return expensive consumed payloads on `Err`, and redact secrets/PII across `Debug`, logs, deserialization errors, and `Error::source()`.
- **Write for human reading, not compiler token density:** humans do not parse files linearly — they scan visually in chunks and hold only a few concepts in working memory at once. Simplicity lives in fewer concepts, states, and branches, never in squeezed typography or abbreviated names; give items, methods, and logical phases (*validate → mutate → publish*) natural visual breathing room so an engineer opening one function cold during an incident sees inputs, invariants, state changes, and failure exits on a single screen — without decoding a compressed wall of text or chasing indirection across unnecessary wrappers.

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
- Top-down rhythm, visible effects, `C-CONV`/`C-GOOD-ERR` call-site ergonomics, and abnormal-exit guards read cleanly with zero hidden closure/guard mutations, zero double-rendered `#[source]`, zero secret/PII leakage, and every modified invariant failing a test when broken.
- `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings -W clippy::pedantic` (plus `--lib -W clippy::unwrap_used -W clippy::expect_used`), and `cargo test` pass cleanly.
