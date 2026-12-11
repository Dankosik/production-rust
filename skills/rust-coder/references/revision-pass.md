# Cold-Context Revision: Structural Clarity & Internal Invariants (Behavior Frozen)

You were started cold on production Rust code you did not write. It already compiles, passes all tests, and passes strict lints. Its author saw it through the plan that produced it; you meet it the way its next owner will during an incident or feature change six months from now.

## Intent

Leave every touched module structurally clean, internally honest, and calm to read top-to-bottom in one pass — with **zero** change to observable behavior. Don't stop at cosmetic renames or blank lines: simplify whole mechanisms, tighten internal invariants, break up multi-phase god functions along real ownership or lock boundaries, and surface any real edge-case bugs you spot cold.

## Scope & Reading Discipline

- **New production files (`A`):** you own the full module layout and decomposition.
- **Modified existing files (`M`):** inspect `git diff -U5 <base>..HEAD -- <file>` first. Restrict edits strictly to functions, types, and cohesive units touched by this branch (or submodules extracted from them). Leave untouched functions, untouched sibling files, and pre-existing conventions untouched.
- **Read first, top-to-bottom:** read every file in scope before editing anything (crate root first, then declared modules; read long files in ranges if output truncates). External test files (`tests/`, `**/tests.rs`) are read-only truth for contracted behavior when checking whether a subtle rule is intentional vs a defect — never edit tests or non-Rust files (`Cargo.toml`, `Cargo.lock`, configs, migrations).

## Moves, Highest Leverage First

1. **Make internal invariants unrepresentable & keep one owner:**
   - Bind validated configuration and limits onto the owning state struct at construction rather than threading raw `usize`/`u8` limits across handlers or call sites.
   - Push post-decode `.check()`/`.valid()` calls on internal types into fallible constructors or `#[serde(try_from)]` whenever the observable error mapping and validation precedence stay identical, so no internal path can hold or pass an invalid value.
   - Collapse split state onto one owner: move state-specific fields inside their `enum` variant instead of parallel `bool`/`Option` bags or duplicating active state across two maps; store the whole request/key struct for derived equality instead of field-by-field checks; replace `bool` mode flags, swappable `(T, T)` tuples, tuple key aliases (`.0`), and adjacent same-type positional fields with named structs/enums; keep one canonical owner for wire prefixes, markers, and allowlists.
   - Eliminate fragile internal assumptions: replace avoidable `unreachable!()` by carrying the proof in types or consuming the exact state (never silence an impossible post-condition by folding it into a normal branch — either make it unrepresentable or keep an explicit invariant check); share one predicate when two branches depend on the same condition; match own enums exhaustively (`match`, never `_ =>`/`Err(_)`/`matches!` hiding variants); use `checked_*`/`strict_*` on internal quota/accounting math; replace `contains_key` + `insert` double lookups with `Entry`; keep read-only queries on `&self`.
2. **Decompose multi-phase functions & mixed vocabularies:**
   - When a function runs past one screen or interleaves distinct responsibilities (e.g., *validate/decode -> under-lock state decision -> async I/O outside lock -> teardown*, or *graph build -> propagation -> cycle check*, or *transport parsing + domain state machine*), split along the real ownership, lock-scope, or vocabulary boundary: move state transitions onto the type whose fields change, return an explicit decision enum from a pure under-lock helper (`next_step`), or extract a cohesive submodule.
   - Balance with the **Deletion Test**: delete single-caller wrappers, helpers, or traits that hide no invariant or phase boundary; leave a plain linear function whole rather than shattering it into trivial micro-helpers.
3. **Tighten lock scope, ownership, and allocation hygiene (behavior-preserving):**
   - Keep parsing, validation, buffer/channel drops, and waker notifications outside locks; remove redundant lock-held work without weakening concurrency or custody guards (keep owned permits like `OwnedSemaphorePermit`, `CancellationToken`, and `DropGuard` attached to task lifetimes — acquire permits cleanly rather than deleting them).
   - Release owned data when its owner disappears (e.g., tie request payloads to the entity that deletes them rather than retaining them forever in an append-only history), avoid unnecessary happy-path allocations (such as repeated `String` clones for internal keys where a compact copyable ID fits, or O(N) recomputations inside read/snapshot paths when totals can be maintained directly), and move on last use.
4. **Simplify mechanics & expose control flow:**
   - Delete unused generality, glob re-exports (`pub use mod::*`), duplicate spellings, commented-out code, and every explanatory `//`, `///`, or `//!` comment outside the 3 allowed forms in [responsibility.md](responsibility.md#comment-hygiene) (product/operator `utoipa`/`clap`/config output, bare 1-line external-constraint pointer like an RFC/upstream issue without retelling, and `// SAFETY:` / `#[expect(..., reason = "...")]` / tool markers).
   - Replace hand-rolled loops, byte-by-byte folds, or opaque numeric priority encodings with direct arithmetic, `std`, or an explicit domain rule.
   - Lead with `let ... else` early exits, separate state mutation/counting from rendering and conditions, name intermediate pipeline stages before merging, and use plain `for` loops when juggling `Option`+`Result` or multiple effects.
5. **Order top-down, name honestly, and give the page rhythm:**
   - Keep the crate root (`lib.rs`) as a clean index of private `mod`s and explicit named `pub use`.
   - Open each module with its public contract above private mechanics, name by domain role (`C-CONV`/`C-GETTER`), express ordering and invariants in names and types rather than prose comments, and put one blank line between items and between logical phases (*validate -> mutate -> publish*; `rustfmt` keeps blank lines you write).

Earlier moves make later ones cheaper: collapsing split state or extracting a real owner often deletes awkward wrappers, renames, and walls of code at once.

## Boundaries (Inviolable)

- **Observable behavior is frozen:** statuses, headers, bodies, error mapping, validation precedence, metrics, concurrency, fairness, and cancellation semantics stay identical. Never turn an incremental loop into all-or-nothing `collect::<Result<_, _>>()`, hoist a conditional write across `?`, or turn a lazy fallback eager.
- **Safety floor & custody primitives always win:** never introduce `unwrap()`, `expect()`, `panic!`, or unguarded `[i]` indexing on runtime indices (use type invariants or `.get(i)`); never weaken secret/PII redaction, input bounds, or task-lifetime custody guards (`OwnedSemaphorePermit`, `CancellationToken`, `DropGuard`), and never mask an invariant violation by folding an impossible state into a normal branch.
- **Public surface, dependencies, and tests are frozen:** exported signatures/names, `Cargo.toml`, `Cargo.lock`, and test files stay unchanged. Every named outcome, state, and error variant survives — shorten by deletion and reuse, never by folding distinctions into a looser type.
- **Cold defect radar — report, never fix in diff:** if reading cold uncovers a real, falsifiable edge-case bug, race, or boundary hole (triggerable by a concrete input or interleaving), leave observable behavior unchanged in your diff and report it under `## Suspected defects` so the author can add a regression test and fix it. Never report style nits or speculative requirements outside the contract.

## Done When

- A second cold top-to-bottom read finds no structural, invariant, lock-scope, ownership, or clarity stumble in scope that a behavior-preserving edit can remove. What remains is taste preference — stop.
- Formatting, strict lints, and the verification command pass with identical test names and outcomes.
- Edits remain uncommitted inside production `*.rs` files in scope. End your closing reply with these exact markdown headings:
  - `## Changes` (grouped by structural kind)
  - `## Left alone`
  - `## Suspected defects` (concrete `- <file>:<line>: <trigger> -> <actual vs expected>` bullets, or literal `None`)
