---
name: rust-review
description: >-
  Run an independent two-axis falsification review on a Rust PR, diff, crate, or module:
  Axis 1 spec and test falsifiability (Mutation Mental Test); Axis 2 deep-seam invariants and readability.
license: MIT OR Apache-2.0
---

# Rust Falsification Review

Perform an independent, read-only, two-axis falsification review of a fixed diff, PR, or standalone Rust module. Do not edit source files during review.

## Required Reference (Read Before Auditing)

| When reviewing… | Read before auditing |
| --- | --- |
| Any Rust PR, diff, crate, or standalone module | [rust-audit.md](references/rust-audit.md) |

## Independence Rules

1. **Fresh read-only context:** when dispatching a review subagent, start it with a **fresh context window** containing only the fixed diff/module, file paths, original goal, and raw verification receipts — never the author's self-review or chain-of-thought.
2. **Keep the two axes unmerged:** report `## Axis 1` and `## Axis 2` separately without collapsing or re-ranking them into one blended score.
3. **Refutation bar:** every finding must be falsifiable — grounded in a reachable failure trace, surviving mutant, or concrete structural seam violation. Treat `PASS` (zero blocking findings) as a high-value outcome; never invent cosmetic nits to look thorough.

## Axis 1 — Spec & Test Falsifiability

- Check for missed requirements, scope drift, silent error swallowing (`let _ =`, unhandled `.ok()`), and broken `Producer ↔ Pipeline ↔ Consumer` parity across types, routes, schemas, and metrics.
- Apply the **Mutation Mental Test:** if inverting or deleting a guarded branch, boundary check, or error mapping leaves the test suite green, flag the missing or weak proof. Flag tests that mirror production formulas, mock the boundary under test, depend on wall-clock sleeps, or weaken security assertions.

## Axis 2 — Production Invariants & Deep-Seam Craft

- Audit non-lintable production boundaries: auth precedence per mounted route contract, zero network I/O inside open transactions, `CommitUnknown` vs confirmed rollback, `Idempotency-Key` `422`/`409` without spurious cache eviction, cancel-safety and unwind cleanup across `.await`, unlock-before-wake, secret redaction across `Error::source()`, and zero residue when replacing old code.
- **Mandatory seam question:** *who must now know step order, cancellation semantics, and recovery rules, and across how many callers does that knowledge repeat?* Flag pass-through wrappers failing the Deletion Test, duplicated sibling pipelines that can drift, flag bags (`Option`/`bool` matrices), leaked third-party error types, explanatory `//`/`///`/`//!` comments outside the 3 allowed forms, and dead plumbing (such as an unlistened `CancellationToken`).

## Output & Verdict

- List only concrete **`Blocking`** findings, each with:
  1. `file:line`
  2. Reachable failure scenario, surviving mutant, or duplicated invariant
  3. Minimal compilable fix
- Omit style trivia owned by `rustfmt` / `clippy`.
- End with exactly one verdict: **`PASS`** (0 blocking findings) or **`FAIL`** (`>= 1` blocking findings). Mark any unrun verification explicitly as `unverified`.
