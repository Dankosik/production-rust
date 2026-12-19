---
name: rust-deliver
description: Multi-phase delivery workflow for substantive or irreversible Rust changes.
disable-model-invocation: true
license: MIT OR Apache-2.0
---

# Rust Deliver

Orchestrate Rust changes with rigor matched to stakes — using native harness subagents and deterministic checks rather than wrapper scripts. Record the integration base SHA before substantive work.

Every subagent dispatched by this workflow must **start with a fresh context window** (do not fork the parent conversation). Pass only primary sources: the contract, base SHA, paths, brief, and raw verification receipts — never author rationale or self-review.

## Choose the Tier

1. **Small mechanical edit** (typo, rename, constant, formatting, local non-behavioral tweak): implement directly, get green, and verify affected checks.
2. **Standard substantive change (default):**
   - Call the Skill tool with `"rust-coder"` (and matching specialist skills) to implement with falsifiable tests (call `"rust-testing"`).
   - If the public API or wire contract changes and is costly to reverse, settle the compiling skeleton first via [Contract Skeleton](references/contract-skeleton.md) and one fresh read-only [API Critic](references/api-critic.md).
   - Once green, self-falsify your own diff at the riskiest boundaries (bounds before allocation, lock/cancel/TOCTOU invariants, post-failure state for the next caller), add targeted [Mutation Triage](references/mutation-triage.md) where risk warrants it, and close with an independent two-axis review (`Call the Skill tool with "rust-review"`).
3. **High-stakes / irreversible seam** (public/wire/persistence/concurrency protocol with real design trade-offs): run the phased sequence below. If scope grows into this tier mid-task, restart cleanly from the recorded base SHA.

## High-Stakes Sequence

### Phase 1 — Public Contract & Interface Exploration

- When an irreversible public/wire seam has materially different shapes, run [Design It Twice](references/design-it-twice.md) (3+ parallel fresh subagents exploring contrasting interfaces) before writing code and settle the chosen interface with the user.
- If the public Rust API or wire contract changes, run [Contract Skeleton](references/contract-skeleton.md) once to produce a compiling `todo!()` surface, review it with one fresh read-only [API Critic](references/api-critic.md), resolve confirmed findings, recheck, and commit the frozen contract SHA.

### Phase 2 — Implementation & Parallel Independent Critique

1. Implement the production code against the frozen contract (calling `"rust-coder"` and matching specialist skills), get compiling, and commit `impl_sha`.
2. On `impl_sha`, launch two fresh subagents **in parallel** (isolated checkout or worktree):
   - [White-Box Test Author](references/whitebox-test-author.md) under production freeze (`git diff --name-only <impl_sha>` must touch tests only).
   - Read-only [Mechanism Critic](references/mech-critic.md) on a clean view of `impl_sha`.
3. Retain valid `red` tests exposing genuine defects, combine test failures and confirmed critic findings into one repair pass, and get green.

### Phase 3 — Diff-Scoped Mutation Triage

Cover **every changed production package** with diff-scoped `cargo mutants --in-diff <patch> -p <pkg>` (using `lints/mutants.toml` in `.cargo/mutants.toml` and coordinating concurrency via `CARGO_MUTANTS_JOBS`). Follow [Mutation Triage](references/mutation-triage.md) and recheck affected mutations after repairs.

### Phase 4 — Cold Revision Pass (Test-Freeze)

Commit the green tree (`green_sha`) and record the sorted test inventory by name. Dispatch one fresh implementer in an isolated clone at `green_sha` with [Cold Revision](references/revision-pass.md). Accept edits only after verifying test freeze (`git diff --name-only <green_sha>` touches production `*.rs` only), identical sorted test inventory, unchanged contract, and green checks. Resolve any reported suspected defects separately with a failing regression test first.

### Phase 5 — Independent Two-Axis Review

Call the Skill tool with `"rust-review"` on the assembled diff from the integration base SHA. Apply the refutation bar to every finding, recheck repairs on the delta, and run the repository's pre-push gate once on the final candidate.

## Verification Reuse Rule

**Green** means `cargo fmt --check`, strict Clippy, and passing non-zero tests for affected packages and required features (including `cargo test --doc` when doctests apply). Reuse a prior verification result only when tree, base, command, package/feature scope, dependencies, config, toolchain, and environment all match; otherwise re-run.

## Done When

- Final candidate passes the repository pre-push gate with verified non-zero test counts.
- `rust-review` returns `PASS` (or every remaining gap is explicitly escalated / marked `pending CI`).
- Final report summarizes behavioral fixes, structural improvements, mutation triage outcomes, review verdict, and any `pending CI` checks.
