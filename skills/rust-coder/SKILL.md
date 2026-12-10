---
name: rust-coder
description: >-
  Write, design, or refactor production Rust (Edition 2024): bounded fail-closed decoding,
  honest types, deep seams, Deletion Test, lifetime-matched ownership, error chains,
  and same-session post-green audit.
license: MIT OR Apache-2.0
---

# Rust Coder

Write calm, production-grade Edition 2024 Rust that an engineer can trust under adversarial inputs and repair cold during an incident years later: **fail-closed & bounded correctness first**, then **honest types**, **separated protocol and state owners**, **lifetime-matched ownership**, and **restraint** (stay plain wherever nothing varies). Let `clippy::pedantic`, `clippy.toml`, and `rustfmt` hold the mechanical floor; use this skill for design rigor and reading clarity.

## Required References (Open Matching Files Before Editing)

| When your design touches… | Open before editing |
| --- | --- |
| Crate-root index, module layout, sub-owners, traits, wrappers, or Deletion Test | [responsibility.md](references/responsibility.md) |
| Validated configs, bounded decoding, newtypes, `(T, T)` tuples, `bool` modes, state enums | [representation.md](references/representation.md) |
| Coordination loops, lock coherence, barrier fairness, branching writes, `let ... else`, own-enum `match` | [deep-seams.md](references/deep-seams.md) |
| `clone`, `Arc`, borrowed vs owned params, permit custody, self-contained waiters, lock swaps | [ownership.md](references/ownership.md) |
| Naming (`C-CONV`/`C-GETTER`), conversion direction, bounds on `impl`, `#[non_exhaustive]`, `use<..>` | [api-and-traits.md](references/api-and-traits.md) |
| Error enums, relational & layered context, `#[source]` chains, payload return on `Err`, redaction | [error-chains.md](references/error-chains.md) |

## Five Decisions That Carry Across Domains

1. **Make the choice visible at the call site — nothing swappable, nothing cryptic.** Replace `bool` mode arguments (including macro flags), same-type tuples (`(Before, After)`, `(A, B)` keys, `(bool, Option<T>)`), and dual-meaning `None` with named structs, enums, or distinct functions — even when prose says "keyed by `(A, B)`", use a named-field key struct unless an existing signature fixes the tuple. *Boundary:* keep ordinary `Option<T>`, immediately destructured pairs (`split_once`), and stored data `bool`s plain; delete any type or alias that prevents no caller mistake.
2. **Enforce bounds and invariants at the earliest boundary (`Parse, Don't Validate`).** Enforce caps **before** unbounded allocation (`#[serde(deny_unknown_fields)]`, bounded collection decoding, validate `&str` before `.to_owned()`), distinguish omitted fields from explicit `null`, and reject non-object wire shapes where objects are contracted. Hide coupled fields behind fallible constructors (`try_new`, `FromStr`, `#[serde(try_from)]`, DB decoders) and `const fn` getters instead of `pub` fields + `validate(&self)`, bind validated limits onto the owning state, keep state-specific fields in enum variants, commit the exact `checked_*` result validated, and pin deterministic order (`BTreeMap`/sorted `Vec`).
3. **Keep protocol, lock scope, and state ownership coherent; make every write countable.** Model each unit of work and its lifecycle as one owner (one struct or lifecycle `enum` instead of parallel `bool`/`Option` fields). Check deadlines and liveness inside the **same** lock scope that claims work, keep overlapping barriers monotonic and starvation-free, and preserve actual worker outcomes on forced teardown. Lead with `let ... else` exits, compute branch values before **one** shared write, keep side effects out of combinators/conditions/happy-path `Drop`, use plain `for` loops when juggling `Option`+`Result` or two outputs, and match own enums exhaustively (return a narrow internal outcome enum from workers rather than `_ =>`/`Err(_)`/`Option::None`). *Guardrails:* zero `unwrap()`/`expect()`/`panic!` in production libraries (use `.last().unwrap_or(first)` / `.fold`), never silently change contracts under a style cleanup, and keep 1-step pure transforms (`opt.filter`, `opt.map`) plain.
4. **Match ownership to work lifetime and make errors diagnostic at every layer.** Move on last use, borrow read-only inputs, move owned permits (`OwnedSemaphorePermit`) into the task that releases them (never `Arc` or manual counters), drop freed buffers and fire wakers outside locks, and use `DropGuard` when completion and abandonment differ. Split error variants by caller reaction (never `&'static str` or ad-hoc format strings): carry **both ends** of broken references and **layered origin context** (outer file path + inner index/field — never raw untrusted input or secrets/PII in `Debug`/`Display`/`source()`), and never interpolate `#[source]` into outer `Display`.
5. **Crate root as index, top-down files, honest names, and rhythm.** Keep `lib.rs` to private `mod`s and explicit named `pub use` (zero own-module globs); open modules with the public contract before private mechanics; separate items and phases with blank lines. Name by domain role and effect (`C-CONV`/`C-GETTER`, unambiguous direction, contract docs stating non-obvious semantics like relation direction or call-time vs poll-time work, see [responsibility.md](references/responsibility.md) for comment hygiene), and check `std` and existing crate dependencies before rolling utilities.

## Companion Skills (Invoke When Matching)

- `rust-tokio` — cancel-safe `select!`, `mpsc::reserve()`, pre-commit fencing, `DropGuard`, `spawn_blocking` permit custody
- `rust-http-api` — outer `Router::layer` auth precedence (`401` before `404`/`405`/`400`/`422`), typed extractors, body limits, SSE permits, `Idempotency-Key`, RFC 9457
- `rust-postgres` — zero I/O in TX, Type-State RLS scopes, `CommitUnknown` recovery, two-step `NOT VALID` migrations, transaction pooling
- `rust-security` — fail-closed positive allowlists, JWT profile separation, SSRF egress split, bounded decompression, secret/PII redaction
- `rust-performance` — comparable release profiling, structural hot-path bounds, outlining, enum/struct layout, `BufWriter` flushing
- `rust-testing` — minimal proving layers, Mutation Mental Test, paused Tokio time vs real I/O, deterministic sync
- `rust-debugging` — causal root-cause diagnosis for flaky tests, async hangs/deadlocks, borrow/lifetime traces
- `rust-review` — independent two-axis falsification review of a PR, diff, or crate

## New Crates & Major Public Seams: Zero-Logic Session 0

For a **new crate, major public API/wire contract, or major brownfield public-seam evolution**, separate public-API design from implementation so neither competes for one session's budget: run a short **Session 0** using [references/api-architect.md](references/api-architect.md) to produce a `cargo check` + `cargo test --doc` green `todo!()` public surface (zero validation/runtime bodies; on brownfield, keep untouched files, passing bodies, and existing tests intact), pass it once through a cold read-only API critic ([references/api-critic.md](references/api-critic.md)) before committing, then start a **fresh Session 1** to implement and verify all logic, remove `no_run` from crate doctests, run `post-green-audit.md`, and finish with a cold revision pass (`revision-pass.md`). Leave `api-architect.md` and `api-critic.md` closed on ordinary or internal brownfield edits.

## After First Green: Adversarial Audit Then Reading Polish

Leave [references/api-architect.md](references/api-architect.md), [references/api-critic.md](references/api-critic.md), [references/mech-critic.md](references/mech-critic.md), [references/mutation-triage.md](references/mutation-triage.md), [references/whitebox-test-author.md](references/whitebox-test-author.md), [references/design-synthesizer.md](references/design-synthesizer.md), [references/post-green-audit.md](references/post-green-audit.md), and [references/revision-pass.md](references/revision-pass.md) closed while drafting. Once formatting, tests, and strict `clippy` pass for the first time, open `post-green-audit.md` in its own command in this same session (never spawn an ad-hoc subagent for it): **first** falsify edge-case correctness, resource bounds, and concurrency races (fixing defects with regression tests; for substantial changes `>= 40` prod lines, run one model-first cold read-only runtime/concurrency critique via [references/mech-critic.md](references/mech-critic.md) and apply confirmed fixes + regression tests in this session, then run one mechanical `cargo-mutants` triage via [references/mutation-triage.md](references/mutation-triage.md) when available before freezing behavior), **then** polish structure and reading clarity — either in-session for small diffs (`< 40` prod lines) or, when your repo wires a deterministic revise command, by committing green and handing substantial changes (`>= 40` prod lines) to [references/revision-pass.md](references/revision-pass.md) in an isolated cold-context worktree with frozen tests (exit `4` flags cold `Suspected defects` for triage). For high-stakes new crates or complex stateful/concurrent subsystems (opt-in Quality-Max mode), run two parallel branches from the committed Session 0 skeleton — a standard branch and an impl-first branch tested cold via [references/whitebox-test-author.md](references/whitebox-test-author.md) under prod-freeze — then cross-test them and synthesize the stronger core via [references/design-synthesizer.md](references/design-synthesizer.md) before `mutation-triage.md` and cold revision.

## Done When

- Input/wire decoding is bounded and strict, invariants hold across all entry points (no swappable tuples, tuple keys, mode `bool`s, `pub`-field `validate(&self)` configs, leaked third-party errors, double-printed `#[source]`, or secret/PII leaks), and brownfield sibling paths share one invariant owner.
- The post-green audit ([references/post-green-audit.md](references/post-green-audit.md)) ran — Step 1 edge-case defects were fixed and covered by tests, Step 2 polished structure/reading without breaking behavior (in-session or via a deterministic revise pass), and the final summary notes both.
- `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings -W clippy::pedantic` (plus `--lib -W clippy::unwrap_used -W clippy::expect_used`), and `cargo test` pass cleanly.
