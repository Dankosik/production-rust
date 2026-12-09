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

Once Step 1 leaves no concrete defect, either:
- **Substantial diff (`>= 40` changed production Rust lines) when your repo wires a deterministic cold-context command (`recipes/revise/revise.py` / `just revise`):** commit your green Step 1 state and run that command, which executes [revision-pass.md](revision-pass.md) in an isolated fresh worktree and accepts the polish commit only when verification and exact test outcomes match (review any `Suspected defects` in its report).
- **Small diff (`< 40` lines) or standalone repo without a revise command:** make **one** calm, behavior-preserving pass in this session over touched `src/` files in priority order (*delete -> simplify -> honest types -> expose flow -> split owners -> top-down -> names -> rhythm*):

1. **Delete & simplify first, then separate protocol from state owners:** drop one-caller wrappers with no invariant and duplicate prefix/marker spellings (keep one owner such as `Kind::marker`/`PREFIX`); replace hand-rolled loops where direct arithmetic or `std` expresses the spec plainly; split a file that mixes two vocabularies (wire parsing vs state machine, label scanning vs checksums) into cohesive submodules and move state transitions onto the type whose fields change; keep `lib.rs` a clean index (private `mod`s + explicit named `pub use`, zero glob re-exports) and public contracts above private mechanics.
2. **Make call sites, shapes, and names honest:** replace un-mandated `(T, T)` tuples, adjacent same-type positional fields, tuple key aliases (`.0`), `bool` mode flags, parallel `bool`+`Option` state bags, and `_ =>`/`Err(_)`/`Option::None`/`matches!` catch-all arms hiding own enum variants (use exhaustive `match` on own enums so new variants fail to compile; narrow internal worker outcomes); bind validated limits onto the owning state; keep read-only operations on `&self` rather than forcing `&mut self` through a shared mode dispatcher.
3. **Flatten flow, match lifetimes, and add rhythm:** separate side effects from rendering/conditions, name intermediate streams before merging, replace opaque numeric priority pairs with an explicit rule, add a one-line "why" comment on non-obvious ordering invariants, compute branch values before one shared write (only when timing, count, and error-path visibility match — never turn incremental loops into all-or-nothing `collect::<Result<_, _>>()`, hoist a conditional write across an error, or turn a lazy fallback eager), lead with `let ... else` exits, use plain `for` loops for side effects or `Option`+`Result`, remove trailing `.clone()` and `Arc<Permit>`/`Option::take` ceremony, keep waiter futures self-contained where practical, and place one blank line between items and logical phases (*validate -> mutate -> publish*).

## Boundaries

- **Production safety floor always wins:** never introduce `unwrap()`/`expect()`/`panic!` (even on `.last()` — use `.unwrap_or(first)` or `.fold(...)`), prefer type invariants or `.get(i)` over unguarded `[i]` indexing on runtime indices, and never weaken secret/PII redaction.
- **Distinctions survive:** every named outcome, state, and error variant that existed before exists after — shorten code only by deletion and reuse, never by collapsing named distinctions into a looser type.
- **Verify and stop:** re-run `cargo fmt --check`, full tests, and strict `clippy`, and summarize both the Step 1 edge-case findings/fixes and the Step 2 reading cleanups (or revise command outcome) in your closing note.
