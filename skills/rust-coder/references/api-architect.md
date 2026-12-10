# Session 0 — API & Boundary Architect (Zero-Logic Public Surface, `cargo check` Green)

Open this reference **only** for a dedicated **Session 0** whenever a substantive Rust task introduces or changes a public API or wire contract **before** fresh implementation sessions write logic and tests. Leave this file closed on purely internal edits where `HEAD` already fixes the public API.

## Intent & Self-Contained Scope

Hand Session 1 a compact, honest, compiling contract where invalid inputs and states are unrepresentable, error variants match real caller reactions, ownership and async signatures fit the contract, and **zero** validation or runtime logic lives here so Session 1 implements and tests 100% of behavior with no blind trust.

This brief is self-contained: read only the task contract, `Cargo.toml`, and existing crate source — leave implementation, testing, and audit references (`deep-seams.md`, `ownership.md`, `rust-testing`, `post-green-audit.md`, `revision-pass.md`) closed so the session invests in API design and a cold-caller check.

## Strict Zero-Logic Rule (Skeleton Only)

- **Every non-trivial body MUST be `todo!()`** — including `try_new`, `FromStr`, `TryFrom`, `Deserialize`, parsers, evaluators, diffs, and runtime methods. Only `#[derive(...)]`, `#[error(...)]`, 1-line `const fn` getters, `Display`/`Debug`, `Borrow`/`AsRef`, and `is_empty()` may carry bodies.
- Keep new-crate skeletons compact (typically **< 220 production lines**; factor repeated identifier newtypes through a small `macro_rules!`, and never inflate with logic). Leave private fields minimal (`_private: ()` or minimal placeholders) so Session 1 freely chooses maps, locks, and algorithms; write zero loops, parsers, concurrency drivers, or tests.
- **Compiling opaque-return stubs:** use `#[allow(unreachable_code)] { todo!(); std::iter::empty() }` (or a named iterator when callers benefit from naming it) instead of `Box<dyn Iterator>`; use `async move { todo!() }` for call-time `fn -> impl Future<...> + Send + use<...>`.
- **Brownfield public-API evolution (when evolving a crate's public seam or adding a public subsystem):** keep all untouched files, existing passing bodies, and existing tests intact; edit or add only the evolved public types, error variants, and `todo!()` stubs for new or signature-changed methods.

## Design It Twice on Irreversible Public Seams

Before writing files, pause on the 1–2 hardest public seams that Session 1 and post-green revision cannot freely reshape later, and contrast a materially different design against your first instinct:

1. **Verify asymmetric semantics before writing docs:** test relation/inheritance direction, inclusive vs exclusive bounds (`<=`/`<`), call-time vs poll-time work, replay vs live-state precedence, and rollback rules on one concrete adversarial case before encoding them in `///` docs — a backwards doc comment misleads Session 1.
2. **Align wire & domain types and prune exports (Deletion Test):** shape domain enums/structs that cross a serialization boundary to match the wire contract directly (or keep internal wire DTOs private) so Session 1 avoids parallel DTO hierarchies with field-by-field translation. Re-export (`pub use`) only types external callers construct, pass, or inspect under the contract — keep internal wire helpers, storage types, and single-implementation traits private.
3. **Choose boundary ownership & call-time signatures intentionally:**
   - Store validated identifiers cloned into keys, snapshots, or spawned tasks in `Arc<str>` (or compact copyable handles) instead of `String`.
   - Keep read-only/preview `&self` methods separate from mutating `&mut self` methods (never merge behind a mode enum), and return `&[T]` or borrowed `impl Iterator<Item = &T> + '_` unless the contract requires owned collections.
   - Whenever an async operation must act **synchronously at call time** (sealing admission, capturing drain deadlines, failing/waking queued waiters, registering a barrier before polling) or avoid pinning a borrowed guard/handle across `.await` so callers can renew/release/drop it concurrently, declare `pub fn op(&self, ...) -> impl Future<Output = ...> + Send + use<...>` — never `pub async fn`, which runs zero code until first poll and borrows all references for the full future.

## Public Surface, Types & Error Taxonomy

1. **Crate root (`src/lib.rs`) as an index:** concise `//!` doc with a realistic usage sketch (`construct -> call -> boundary check -> teardown`) marked ```` ```no_run ```` only while bodies are `todo!()` (Session 1 removes `no_run`); private `mod`s + explicit named `pub use` (zero `pub use ...::*`).
2. **Unrepresentable invalid configs, records, secrets & call sites:**
   - Group **2+ adjacent parameters of the same scalar or `&str` type** (or 4+ coupled settings) into a passive named-field struct (`*Settings`, request/key struct) converted via `try_new` / `TryFrom` into an opaque validated type with private fields and `const fn` getters (never `pub` fields + `validate(&self)` retained in runtime state; keep 1–2 heterogeneous params plain). When the contract fixes a public input config struct signature, keep it and parse once at entry into private opaque validated limits + a redacted secret newtype (redacted `Debug`, constant-time `matches(&self, &[u8]) -> bool`).
   - Replace `bool` mode args, swappable `(T, T)` tuples, tuple key aliases, dual-meaning `None`, and parallel `Option`/`bool` state bags with named structs/enums and variant-local fields. Keep invariant-bearing returned records and snapshots opaque (private fields + getters) when callers must not forge inconsistent states. Prefer `BTreeSet` over `Vec` where order is irrelevant and duplicates are meaningless.
   - Match diff/report shapes to caller consumption: for **keyed maps**, use one `BTreeMap<K, EntryChange<V>>` (`Added | Removed | Changed { before, after }`) so contradictory entries for the same key are unrepresentable; use separate named category lists only for unkeyed sequences where the contract names distinct categories; use per-counter maps for metric diffs, plus `is_empty()`.
3. **Standard traits & clean diagnostics:**
   - Derive/implement `Debug`, `Clone`, `PartialEq`, `Eq` (plus `Copy`, `PartialOrd`, `Ord`, `Hash` where natural) on public values, identifiers, outcomes, diffs, and errors — **except** secrets and payload-carrying errors, which MUST use a manual redacted `Debug` (`[redacted]` or `payload_len` without raw bytes).
   - Implement `fmt::Display` (and `Borrow<str>` / `AsRef<str>` for borrowed lookups) on string-backed domain newtypes so `#[error(...)]` formats `{id}` cleanly with zero `{id:?}` `Debug` leaks.
4. **Disjoint, proportional error taxonomy:**
   - Split error enums by disjoint failure phases (config/construction vs startup/runtime environment vs per-operation rejections).
   - Give every distinct caller reaction (Rust error variants and wire/HTTP problem codes) its own stable variant/code carrying offending values, configured limits, both ends of broken references, and layered origin context (outer path + inner index/field). Zero `&'static str` field-name payloads, zero dataless merged capacity variants, and never interpolate `#[source]` into outer `Display`.
   - Mark evolving external error/rejection enums `#[non_exhaustive]`. Recover consumed owned payloads on `Err` via `into_payload(self)`.
   - **Proportionality & implementability:** every public type, variant, and trait must trace directly to a contract requirement or real caller reaction and be cleanly checkable with existing `Cargo.toml` dependencies — zero speculative variants, flat-struct builders, or custom parsers where `std` or `Cargo.toml` suffices.

## Verification, Cold-Caller Pass & Handoff to Fresh Session 1

- Keep `Cargo.toml` and `Cargo.lock` unchanged (unless creating a brand-new crate manifest).
- Run `cargo fmt --check`, `cargo check` (`--lib` on brownfield with pending test updates), and **`cargo test --doc`** so the `no_run` usage sketch compiles against real signatures (silence unused params inside `todo!()` with `let _ = ...;` without crate-wide `#![allow(...)]`). Defer `clippy` and unit tests to Session 1.
- Re-read every `src/*.rs` cold as both caller and implementer and run one fresh read-only reviewer API critique ([api-critic.md](api-critic.md) with a pointer brief — zero file stuffing) before committing to prune over-exported internals and catch any remaining seam, trait, diagnostic, or semantic-doc flaw.
- Commit the compiling skeleton with 3–5 concrete falsifiable contract invariants, and hand off to **fresh implementation sessions** in isolated clones to: (1) preserve the type-safety bar and public boundaries in `HEAD`, (2) verify subtle semantic rules (direction, edge bounds, precedence, rollback) directly against the task contract rather than treating S0 docs as infallible, (3) implement and exhaustively test 100% of behavior and remove `no_run` from crate doctests, and (4) finish the unified pipeline (`post-green-audit.md`, parallel synthesis, mutation triage, and an isolated cold revision pass `revision-pass.md`).
