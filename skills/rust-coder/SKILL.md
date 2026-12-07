---
name: rust-coder
description: >-
  Write, design, or refactor production Rust (Edition 2024): deep modules, Deletion Test,
  Design It Twice, honest types, ownership, split-field borrows, error chains, and ergonomic APIs.
license: MIT OR Apache-2.0
---

# Rust Coder

Write Rust that a human engineer can review line by line and maintain safely during an incident years later: **deep modules**, **honest types**, **straight-line inner flows**, **explicit failure semantics**, and **zero ceremony** (`stay plain` wherever nothing varies — optimizing for human cognitive load, never for character-count golf). Let `clippy::pedantic`, `clippy.toml`, and `rustfmt` hold the mechanical floor; use this skill to shape the **ceiling** — design craft, readability, and idiomatic Rust Edition 2024.

## Required References (Batch-Read Matching Files Before Editing)

When a task matches any row below, batch-read all relevant reference files in one turn before your first edit:

| When the task touches… | Read before coding |
| --- | --- |
| Domain newtypes, private invariants, `NonZeroU*`, `checked_*`, state-local enums | [representation.md](references/representation.md) |
| Ownership, borrowing, split-field borrows, `get_mut`, streaming `Iterator`, `DropGuard` | [ownership.md](references/ownership.md) |
| Deep-module vocabulary, Deletion Test, Design It Twice, branching state machines, Sans-I/O | [deep-seams.md](references/deep-seams.md) |
| Public APIs, `Option` absence, `FromStr`/`Display`/`Borrow`, `#[non_exhaustive]`, Edition 2024 `use<..>` | [api-and-traits.md](references/api-and-traits.md) |
| Error enums, `#[source]` chains, payload return on `Err`, redaction | [error-chains.md](references/error-chains.md) |
| Module boundaries, trait vs concrete choice, Deletion Test, comment hygiene | [responsibility.md](references/responsibility.md) |

## Core Craft Yardstick

- **Honest representation (`Parse, Don't Validate`):** make the compiler hold every invariant across **every** construction path (`try_new`, `Deserialize` via `#[serde(try_from = "...")]`, `From`/`TryFrom`, `Default`, field visibility). Keep fields private behind constructors and `const fn` accessors whenever a type carries cross-field or lifecycle invariants; keep `pub` fields only on plain records whose fields are mutually independent. Put state-specific fields inside the `enum` variant where they have meaning, strictly positive limits in `NonZeroU*`, distinct primitives in domain newtypes, and domain arithmetic in `checked_*`/`saturating_*` (prefer `Option` via `checked_add` for deadlines when saturation at `MAX` would turn valid writes dead-on-arrival; store monetary amounts in integer minor units with `checked_*` and `i128` intermediates). Keep internal housekeeping (sweeps, cache eviction, compaction) observationally invisible, and fix canonical wire/hash key order explicitly (`BTreeMap` or sorted `Vec` + deterministic tie-breakers, pinned with a permutation test).
- **Ownership, borrowing, and zero-panic seams:** store owned data in long-lived structs so lifetimes stay contained, and borrow (`&T`, `&str`, `&[T]`, `Cow<'a, str>`) on lookups, comparisons, and updates. Update hit-heavy borrowed keys in place via `get_mut` before cloning for insert; stream read-only collection views as `impl Iterator<Item = &T>` (adding Edition 2024 `+ use<'a>` when excluding an unborrowed lifetime) rather than cloning into a `Vec`. Work *with* the borrow checker via split-field borrows (`let Self { a, b, .. } = self;`) and helper return values instead of cloning keys, double-looking up maps, or indexing with `map[&k]` / `.unwrap()` / `.expect()` on production paths. Prefer `&mut self` over interior mutability; when `&self` mutation is required, group coupled mutable fields under one `Mutex<Inner>`, prepare fallible work before `mem::replace`/`swap`, drop lock guards before freeing collections or notifying waiters, and anchor cancel-safe rollback to `std::mem::DropGuard`.
- **Deep seams and straight-line flow (`push if up, for down`):** validate preconditions and branch on modes at the caller boundary so inner helpers and batches run straight-line. Keep side effects syntactically explicit (never tuck required mutations like `.remove()` or `.take()` inside compound `if ... && let` guards), use domain-meaningful local names (reserve single-letter bindings for trivial indices or short closures), and unify sibling operations that share invariants behind one pipeline parameterized by a closed `enum` rather than copy-pasted flows that drift. Enumerate closed `enum` matches explicitly so new variants surface at compile time. Extract a pure **Sans-I/O** state machine (passing `now: Instant` rather than introducing a mock `Clock` trait) whenever branching state earns independent unit tests.
- **Ergonomic APIs, traits, and Edition 2024 idioms:** return `Option<T>` (or `Result<Option<T>, E>`) for absence on read-only lookups instead of `Err(NotFound)`; implement `Debug` on every public non-sensitive type; place canonical parsing (`FromStr`/`TryFrom`), formatting (`Display`, round-tripping with `FromStr`), and zero-waste conversions (`TryFrom<Owned>`, `AsRef`, `Borrow`) on the owning domain type. Mark pure getters/constructors/queries `#[must_use]` and public evolving error/command enums `#[non_exhaustive]` while keeping closed internal state enums exhaustive. Place operation-only generic bounds on `impl` blocks or methods rather than `struct`/`enum` definitions (exceptions: field well-formedness, `Drop` invariants, and closed domain markers), seal traits only to protect closed protocol invariants, pin critical `Send`/`Sync` and layout contracts with `const` assertions, and use Edition 2024 `use<..>` precise capturing when excluding unborrowed lifetimes.
- **Explicit error semantics and redaction:** separate input errors, partial effects, uncertain commits, and cleanup. Own the crate's public error boundary with typed `#[non_exhaustive]` variants rather than leaking third-party errors directly or collapsing matchable causes into `&'static str`. Preserve typed inner causes via `#[source]` / `source()` rather than flattening them into `String`, while keeping outer `Display` limited to its own layer without double-rendering the cause; return expensive consumed payloads on `Err`; redact secrets and PII across the full `Error::source()` chain and implement redacted `Debug` manually on sensitive types.
- **Structural responsibility and native-first reuse:** read the owning module and its real callers before changing code. Check `std`, existing crate dependencies, and mature ecosystem primitives before authoring new non-domain mechanics. Apply the **Deletion Test** to every wrapper, module, trait, token, or hook — keep only boundaries earning real leverage or enforcing a dependency wall, and `stay plain` everywhere else.

## Companion Skills (Invoke When Matching)

- `rust-tokio` — `select!` cancel-safety, `mpsc::reserve()`, pre-commit fencing, `DropGuard`, `spawn_blocking` permit custody
- `rust-http-api` — Axum `FromRequestParts` auth precedence (`401` before `400`/`422`), SSE permits, `Idempotency-Key`, RFC 9457
- `rust-postgres` — Type-State scoped transactions/RLS, `CommitUnknown` recovery, two-step `NOT VALID` migrations, transaction pooling
- `rust-security` — fail-closed auth, JWT profile separation, SSRF egress split, bounded decompression, secret/PII redaction
- `rust-performance` — comparable profiling, tail latency, allocation rate, outlining, enum/struct layout, `BufWriter` flushing
- `rust-testing` — minimal proving layers, Mutation Mental Test, paused Tokio time, deterministic sync
- `rust-debugging` — causal root-cause diagnosis for flaky tests, async hangs/deadlocks, borrow/lifetime traces
- `rust-review` — independent two-axis falsification review of a PR, diff, or crate

## Done When

- Every illegal state is rejected across all construction paths; invariant-bearing types keep fields private and state-local; every public seam passes the Deletion Test and stays plain where nothing varies.
- Ownership, split-field borrows, error chains, and Edition 2024 idioms read cleanly to a human reviewer with zero production `unwrap`/`expect`/`[]` panics, zero hidden guard side effects, zero dead plumbing, zero double-rendered `#[source]`, and zero secret/PII leakage.
- Every modified invariant fails a test when broken, and `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings -W clippy::pedantic` (plus `--lib -W clippy::unwrap_used -W clippy::expect_used`), and `cargo test` pass cleanly.
