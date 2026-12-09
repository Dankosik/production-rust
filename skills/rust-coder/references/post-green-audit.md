# Post-Green Adversarial Audit & Reading Polish (Same Session)

Open this reference **only after** `cargo fmt`, `cargo test`, and strict `clippy` pass for the first time. Stay in this session — never spawn a subagent for this pass.

Run the two steps below **in strict order** (correctness and isolation always outrank polish). Read every touched `src/` file cold from line 1 (crate root first, then each module it declares). In brownfield crates, leave untouched neighbors alone.

## Step 1 — Adversarial Edge-Case Falsification (Fix Defects + Add Tests FIRST!)

Never assume first-green code is edge-case tight. Try to break each touched boundary on the defects tests commonly miss:

1. **Bounded & strict input boundaries:** Can an oversized input allocate an unbounded collection before hitting a configured cap? Does plain `Option<T>` silently treat explicit `null` as omitted/unlimited where the two differ? Can a non-object JSON shape (such as an array) pass where an object is contracted? Do errors preserve **both ends** of broken references, the failing entry index, and the outer path/source across wrapper loaders — without duplicating `#[source]` in `Display` or echoing raw payloads/secrets?
2. **Concurrency, lock coherence, barriers & teardown:** Can overlapping callers starve or reset an earlier waiter's barrier instead of each waiting on a fixed monotonic target? Is any deadline, liveness, or capacity check performed *outside* the mutex that claims work? Does `Drop` of a coordinator/handle abort promptly rather than inheriting an old long drain timeout? On forced teardown timeout, are in-flight tasks joined with their actual outcomes recorded before marking remaining queued work cancelled? Are O(N) scans, buffer allocations, drops, or wakers happening under a held mutex?
3. **Accounting & contract subtleties:** Does every checked-arithmetic update commit the exact validated result with zero drift across retry, panic, cancel, and error exits? Do asymmetric rules (inheritance/dependency direction, boundary inequalities `<=` vs `<`, call-time vs poll-time sealing, non-mutating read/preview paths) match the contract and have a concise doc note + falsifiable test?
4. **Test strength, partial progress & unreachable ceilings:** On rejected updates, do tests assert **both** the error **and** that prior state seen by the next caller is untouched? For arithmetic or capacity ceilings unreachable via public calls alone (such as `u64::MAX` version exhaustion), add a focused `#[cfg(test)] mod tests` unit test inside the module (never glue `#[path = "../tests/..."]` into `src/lib.rs`). On partial failures, verify what was already written and whether later input is consumed.

Fix every concrete defect found and add a regression test that fails without the fix.

## Step 2 — Reading & Representation Polish (Behavior Frozen)

Once Step 1 leaves no concrete defect, make **one** calm, behavior-preserving pass over touched `src/` files:

1. **Separate protocol from state owners:** keep coordination loops readable in one screen while cohesive units (work item, lifecycle phase, state transitions, RAII cleanup) live on the types whose fields change; keep `lib.rs` a clean index (private `mod`s + explicit named `pub use`, zero glob re-exports) and public contracts above private mechanics.
2. **Make call sites, shapes, and names honest:** replace un-mandated `(T, T)` tuples, tuple key aliases (`.0`), `bool` mode flags, parallel `bool`+`Option` state bags, and `_ =>`/`Err(_)`/`Option::None` catch-all arms hiding own enum variants (narrow internal worker outcomes); keep read-only operations on `&self` rather than forcing `&mut self` through a shared mode dispatcher; drop one-caller wrappers with no invariant.
3. **Flatten flow, match lifetimes, and add rhythm:** compute branch values before one shared write (only when timing, count, and error-path visibility match — never turn incremental loops into all-or-nothing `collect::<Result<_, _>>()`, hoist a conditional write across an error, or turn a lazy fallback eager), lead with `let ... else` exits, use plain `for` loops for side effects or `Option`+`Result`, remove trailing `.clone()` and `Arc<Permit>`/`Option::take` ceremony, keep waiter futures self-contained where practical, and place one blank line between items and logical phases (*validate → mutate → publish*).

## Boundaries

- **Production safety floor always wins:** never introduce `unwrap()`/`expect()`/`panic!` (even on `.last()` — use `.unwrap_or(first)` or `.fold(...)`), prefer type invariants or `.get(i)` over unguarded `[i]` indexing on runtime indices, and never weaken secret/PII redaction.
- **Verify and stop:** re-run `cargo fmt --check`, full tests, and strict `clippy`, and summarize both the Step 1 edge-case findings/fixes and the Step 2 reading cleanups in your closing note.
