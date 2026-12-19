---
name: rust-review
description: >-
  Parallel two-axis Rust falsification review. Use when reviewing a Rust PR, diff, crate,
  or module for spec/test gaps and invariants.
license: MIT OR Apache-2.0
---

# Rust Falsification Review

Perform an independent, read-only, two-axis review of a fixed Rust diff, PR, crate, or module:

- **Axis 1 — Spec & Test Falsifiability:** does the change fulfill the contract and fail under mutations?
- **Axis 2 — Production Invariants & Seam Depth:** does it hold real runtime/boundary invariants and pass the `Deletion Test`?

Run both axes as **parallel read-only subagents, each started with a fresh context window** (do not fork the parent conversation, and never pass author rationale or self-review). If the harness cannot spawn subagents, execute Axis 1 and Axis 2 as two strictly separate passes without merging or cross-ranking.

## 1. Prepare Scope (Coordinator)

1. Pin the fixed diff or target module and confirm it is non-empty (`git diff --merge-base <base>` + untracked files, or the target crate paths).
2. Gather only primary sources: the original spec/contract, file paths, raw verification receipts (exact commands + outputs), and any repo `CODING_STANDARDS.md`, `GLOSSARY.md`, or ADRs.
3. Map which specialist skills the touched diff activates so Axis 2 loads only what applies:
   - Async/locks/channels/timers → `"rust-tokio"`
   - Axum/HTTP/extractors/SSE/OpenAPI → `"rust-http-api"`
   - SQLx/Postgres/RLS/migrations → `"rust-postgres"`
   - Auth/JWT/SSRF/paths/archives/subprocesses/secrets → `"rust-security"`
   - Dependencies/`Cargo.toml`/MSRV → `"rust-dependencies"`
   - Profiling/hot-path optimizations → `"rust-performance"`

## 2. Spawn Both Axes in Parallel

Give every subagent **a fresh context window** and stay read-only (no edits; no exploratory builds when a defect is already proven in source).

### Axis 1 Subagent — Spec & Test Falsifiability

Pass the diff/paths, spec/contract, and raw verification receipts. Brief:
- Check missed requirements, scope drift, silent error swallowing (`let _ =`, discarded `Result`), and broken `Producer <-> Pipeline <-> Consumer` parity across types, routes, schemas, and metrics.
- Apply the **Mutation Mental Test** (call the Skill tool with `"rust-testing"` when auditing test strategy): inverting or deleting each guarded branch must break a test. Require independent expected values, real boundary testing (no mocking the boundary under test or mock drift), deterministic synchronization, intact security/isolation assertions, and verified non-zero executed test counts (plus `cargo test --doc` for `compile_fail` boundaries).
- Quote the spec or contract line for each finding.

### Axis 2 Subagent — Production Invariants & Seam Depth

Pass the diff/paths, repo standards/`GLOSSARY.md`/ADRs, and the matched specialist skill list from step 1. Brief:
- Call the Skill tool separately for `"rust-coder"`, `"engineering-craft"`, and each matched specialist skill from step 1.
- **Read alongside real callers:** trace reachable failure paths, resource ownership, and brittle seams through actual call sites.
- **Inspect behind the public seam:** verify every construction path (`Deserialize`, DB decoders, `From`/`TryFrom`, field visibility) preserves invariants, check exhaustive `match` on closed outcomes, and check `std`/existing dependencies before keeping custom utilities.
- **Answer the mandatory Axis 2 question:** *who now has to know step order, cancellation, and recovery, and across how many callers is that knowledge duplicated?*
- Flag `Deletion Test` / `Middle Man` wrappers, `Divergent Change`, `Shotgun Surgery`, multiple owners of one rule, speculative generality, comment-hygiene violations (`rust-coder` `references/responsibility.md`), and glue/script unit-test violations (`engineering-craft`).
- **Judgement rules:** documented repo standards override skill defaults; skip anything `rustc`, `clippy`, or `rustfmt` already enforces mechanically; for duplication findings, identify the shared contract requiring both paths to change together.

## 3. Aggregate and Issue Verdict

Present `## Axis 1` and `## Axis 2` side-by-side without collapsing or cross-ranking findings between them. Within each axis, separate:

- **`Blocking`:** `<file>:<line>` + reachable counterexample (or two independently edited copies of one rule) + minimal compilable fix.
- **`Advisory`:** non-blocking improvements kept separate from blockers.

Apply the **refutation bar** when acting on results: reproduce every confirmed finding `red` before editing and refute false positives with direct code evidence. End with exactly one verdict:

- **`PASS`** — `0` Blocking findings across both axes and sufficient evidence (a complete, high-value outcome).
- **`FAIL`** — `>= 1` anchored Blocking finding.
- **`NEEDS_PARENT`** — missing spec, policy, or authority (name the decision owner).

Mark unexecuted checks `pending CI`.
