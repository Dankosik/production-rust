# Mechanical Mutation Triage (Pre-Freeze Hardening)

`cargo-mutants` (filtered to high-signal logic, boundary, cleanup, and redaction survivors) found mutations that did not break any test. Inspect each cited `src/` location directly alongside the task contract before editing.

## Intent & Triage Bar

For every surviving high-signal mutant, choose the honest engineering action:

1. **Uncovered real invariant or branch (`Drop`/cleanup guard, boundary `<=`/`<`, parser/wire edge, concurrency/cancellation/unwind path, redaction):**
   - Add a crisp, deterministic, **falsifiable** test that fails when that mutation is applied.
   - Place public-contract and observable-behavior tests in `tests/`. Add focused `#[cfg(test)]` unit tests in `src/` only for private internal algorithms, invariants, or ceilings unreachable through the public API.
2. **Hidden defect in `src/`:**
   - If inspecting the survivor reveals that the production condition or branch is wrong, apply the minimal surgical fix in `src/` **and** add a regression test proving the fix.
3. **Dead, unreachable, or redundant production code (Deletion Test):**
   - If a mutant survives because the guard, fallback, or branch cannot meaningfully affect behavior, **delete the dead production code** instead of inventing a contrived test.
   - For a genuinely unobservable internal performance optimization (such as shrinking buffer capacity below a ratio), either cover it with a focused white-box `#[cfg(test)]` check or leave it untouched with a one-line justification.

## Guardrails

- Keep the public API surface, `Cargo.toml`, `Cargo.lock`, and any immutable paths unchanged.
- Never weaken or delete an existing valid test, and never use wall-clock sleeps.

## Done When

- Every surviving high-signal mutant in the report has been triaged (killed by a falsifiable test, defect fixed, dead code deleted, or justified as equivalent).
- Formatting, full tests, and strict Clippy pass cleanly, and the closing summary records the triage outcome.
