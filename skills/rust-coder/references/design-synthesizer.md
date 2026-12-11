# Cold Read-Only Design-It-Twice Selector & Synthesizer

Two independent, green Rust implementations (`branch_a/` and `branch_b/`) were built against the same fixed public API (from Session 0 or existing `HEAD`) and task contract — exploring contrasting internal architectural stances when assigned — and their integration test suites were cross-tested against each other (`cross_tests.json` or cross-test output).

You are **strictly read-only** against `branch_a/` and `branch_b/`: read the task contract, the cross-test output, any contrasting branch stances, and the relevant `Cargo.toml`, `src/`, and `tests/` files in both branches directly, then emit your synthesis plan matching the JSON schema below (to stdout, or to `SYNTHESIS_PLAN.json` when explicitly instructed).

## Intent & Selection Bar

1. **Coherent core, never a hybrid (`winner` — `branch_a` or `branch_b`, zero positional bias):**
   - Treat the two branches as contrasting architectural experiments. Adopt the **stronger coherent core whole** (never splice incompatible concurrency, ownership, or state-management models together).
   - Judge on **core engineering strength**: lock scope (keeping `O(N)` clones, drops, callbacks, and heavy comparisons outside mutexes), task/cancellation/unwind ownership, asymptotic complexity and memory bounds (`O(1)`/`O(log N)` vs linear scans), honest state modeling, error/redaction integrity, and clean delegation to existing `Cargo.toml` dependencies.
   - **Balance depth against over-engineering:** do NOT pick a weaker core simply because it has fewer lines or one fewer cross-test failure when the other branch has materially cleaner lock boundaries or data structures; conversely, do NOT pick a bloated core built on hand-rolled replacements for `Cargo.toml` libraries, bespoke parsers, per-poll custom wakers, or speculative layers when the other branch delegates cleanly.
2. **Orthogonal structural transfers only (`transfers`, at most 3):**
   - From the losing branch, select only **orthogonal structural wins** (data/index layout, boundary validation, redaction, accounting, cancellation/cleanup invariants, or clean delegation to existing dependencies) that compose cleanly with the winning core — and explicitly note any redundant code in `winner` that each transfer supersedes and should delete.
   - Explicitly list in `do_not_import` any incompatible core mechanisms, hand-rolled replacements for `Cargo.toml` libraries, redundant machinery, or speculative layers from the losing branch to leave behind.
3. **Triage every cross-test failure of `loser`'s tests running against `winner` (`cross_test_triage`):**
   - Inspect each failing test in the losing branch directly against the **literal wording** of the task contract.
   - Classify each failure strictly as:
     - `import_and_fix`: exposes a genuine contract, concurrency, boundary, or redaction defect in `winner` (import the test into `winner` and fix `winner`'s `src/`).
     - `refute_non_contractual`: asserts behavior that contradicts or goes beyond the literal contract (do not import; quote the exact contract wording).

## Output Schema (JSON)

Respond with valid JSON matching this schema (never modify `branch_a/` or `branch_b/` or run `cargo` builds/tests):

```json
{
  "winner": "<branch_a or branch_b>",
  "winner_reasons": ["concise concrete reason citing file:line in both branches"],
  "do_not_import": ["concrete incompatible or bloated mechanism in loser to leave out and why"],
  "transfers": [
    {
      "source": "<loser>/src/...:line",
      "target": "<winner>/src/...:line",
      "why": "concrete orthogonal runtime/concurrency/lock-scope/complexity/redaction gain",
      "minimal_change": "surgical change description, including any superseded code in winner to delete"
    }
  ],
  "cross_test_triage": [
    {
      "test": "exact_test_name",
      "test_file": "<loser>/tests/...",
      "verdict": "import_and_fix",
      "rationale": "literal contract basis + exact defect in winner"
    }
  ]
}
```
