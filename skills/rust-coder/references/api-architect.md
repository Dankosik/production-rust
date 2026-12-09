# Session 0 — API & Boundary Architect (Zero-Logic Public Surface, `cargo check` Green)

Open this reference **only** when running a dedicated **Session 0** to design a new Rust crate or a major public API/wire contract **before** a separate fresh engineering session implements all logic and writes tests. Leave this file closed on ordinary or brownfield edits.

## Intent

Hand Session 1 a compact, honest, compiling (`cargo check`) contract where invalid configs and states are unrepresentable, error variants match real caller reactions, read-only queries stay zero-copy and `&self`, and **zero** validation or runtime logic lives in Session 0 so Session 1 implements and tests 100% of behavior with no blind trust.

## Strict Zero-Logic Rule (Fast, Skeleton-Only)

- **Every non-trivial body MUST be `todo!()`** — including `try_new`, `FromStr::from_str`, `TryFrom::try_from`, `load_*`, `parse`, `evaluate`, `diff_*`, and all runtime methods. (Only `#[derive(...)]`, `#[error(...)]` attributes, trivial 1-line `const fn` field getters like `self.0`, and `is_empty()` may have bodies.)
- Target **< 220 production lines** total across `src/`. Never write validation loops, parsers, concurrency drivers, storage layouts, or tests here — leave private struct fields minimal (`_private: ()` or minimal placeholders) so Session 1 freely chooses optimal maps, locks, `Arc<str>`, and algorithms.

## Public & Boundary Design Rules

1. **Crate root (`src/lib.rs`) as a clean index:**
   - Concise `//!` crate doc with a short realistic usage sketch (marked ```` ```no_run ```` only while bodies are `todo!()` — Session 1 removes `no_run` to make it an executable doctest). Verify ergonomics firsthand on the sketch: construct -> call -> inspect key boundary behavior -> teardown.
   - Private `mod` declarations + explicit named `pub use` (zero `pub use mod::*`).
2. **Unrepresentable invalid configs, secrets & states:**
   - **Configs & secrets:** 1–3 coupled params -> fallible `try_new(...)`; 4+ params -> passive `pub struct *Settings` converted via `Config::try_new(settings)` / `TryFrom<Settings>` into an opaque validated `*Config` with private fields and `const fn` getters (never `pub struct *Config` + `validate(&self)` passed into runtime state). If the contract explicitly fixes an input `*Config` signature (e.g. `fn router(config: ServerConfig)`), keep that signature and define private opaque validated `Limits` + a redacted secret newtype (`Debug` redacted, constant-time `matches(&self, &[u8]) -> bool`).
   - **Call-site & state honesty:** replace `bool` mode args, swappable `(T, T)` tuples, tuple key aliases, dual-meaning `None`, and parallel `Option`/`bool` state bags with named structs/enums and variant-local fields. Use `BTreeSet` instead of `Vec` in domain/wire types where order is irrelevant and duplicates are meaningless.
3. **Read-only queries & contract-faithful diffs:**
   - **Never merge read-only and mutating operations behind a mode enum** (e.g., never `apply(&mut self, UpdateMode::DryRun)` — always separate `preview(&self)` from `commit(&mut self)` so `&self` proves non-mutation).
   - **Borrow instead of allocating:** read-only collection queries return `impl Iterator<Item = &T> + '_` (or `&[T]`) rather than allocating a fresh `Vec<&T>`, unless the contract explicitly asks for an owned collection.
   - **Match diff shape to the contract:** when the contract names distinct diff categories (such as `appeared`, `disappeared`, `changed`), expose those separate fields on a `Diff` struct instead of forcing callers to filter one mixed `Vec<Change>`; use `BTreeMap<K, EntryChange<V>>` for keyed map diffs and `BTreeMap<Metric, Change<u128>>` for named counter diffs.
4. **Disjoint, diagnostic error taxonomy:**
   - Separate disjoint lifecycle phases (`ConfigError` for invalid inputs vs `StartError` for missing runtime/startup failures — never mix runtime failures into `ConfigError`).
   - Variants follow caller reactions: carry offending values, both ends of broken references, and layered context (outer path + inner index/field). Zero `&'static str` field-name payloads, zero dataless merged capacity variants, and zero generic catch-all HTTP validation codes where callers distinguish causes.
   - Mark evolving external error/rejection enums `#[non_exhaustive]`. When a fallible call consumes an owned payload (`Bytes`, `Vec<u8>`), return it via `into_payload(self)` with a manual redacted `Debug`. Never interpolate `#[source]` into outer `Display`.
   - Pin `Send`/`Sync` or Edition 2024 `+ use<..>` bounds where async/iterator APIs require them, and add brief doc comments on non-obvious contract rules (call-time vs poll-time sealing, inclusive/exclusive bounds, inheritance direction, replay precedence).

## Proportionality & Restraint (Deletion Test)

- Every public type, variant, trait, and module must trace directly to a contract requirement or a real caller reaction.
- Zero speculative API bloat: no unrequested error variants, single-implementation traits, builders for flat settings structs, redundant wrapper newtypes, or custom parsers/canonicalizers where `std` or `Cargo.toml` crates match the contract.

## Verification & Handoff to Fresh Session 1

- Keep `Cargo.toml` and `Cargo.lock` unchanged (unless creating a brand-new crate manifest).
- Run `cargo fmt --check` and `cargo check` (zero errors; silence unused-param warnings inside `todo!()` stubs with `let _ = ...;` without crate-wide `#![allow(...)]`). Do not run `clippy` yet (Session 1 replaces every `todo!()` before running `clippy` and tests).
- Commit the compiling skeleton and hand off to a **fresh Session 1** with instructions to: (1) preserve all type-safety and API boundaries established in `HEAD`, (2) implement and exhaustively test 100% of validation, runtime, and concurrency internals freely, (3) remove `no_run` from crate doctests in `src/lib.rs`, and (4) run `post-green-audit.md` and a cold revision pass (`revision-pass.md`).
