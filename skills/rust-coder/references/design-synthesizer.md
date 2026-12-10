# Cold Read-Only Design-It-Twice Selector & Synthesizer

Two independent, green Rust implementations (`branch_a/` and `branch_b/`) were built against the same fixed public API (from Session 0 or existing `HEAD`) and task contract, and their integration test suites were cross-tested against each other (`cross_tests.json`).

You are **strictly read-only** against `branch_a/` and `branch_b/`: read the task contract, `cross_tests.json`, and the relevant `Cargo.toml`, `src/`, and `tests/` files in both branches directly, then emit your synthesis plan matching the JSON schema below (to stdout, or to `SYNTHESIS_PLAN.json` when explicitly instructed).

## Intent & Selection Bar

1. **Pick the stronger architectural base (`winner` — `branch_a` or `branch_b`, zero positional bias):**
   - Judge on **core engineering strength**: lock scope (keeping `O(N)` clones, drops, callbacks, and heavy comparisons outside mutexes), task/cancellation/unwind ownership, asymptotic complexity and memory bounds (`O(1)`/`O(log N)` vs linear scans), honest state modeling, and clean delegation to existing `Cargo.toml` dependencies.
   - **Balance depth against over-engineering:** do NOT pick a weaker core simply because it has fewer lines or one fewer cross-test failure when the other branch has materially cleaner lock boundaries or data structures; conversely, do NOT pick a bloated core built on bespoke hand-rolled parsers, per-poll custom wakers, or speculative layers when the other branch delegates cleanly.
2. **Select at most 3 highest-leverage surgical transfers from the loser (`transfers`):**
   - Prioritize core runtime, concurrency, lock-scope, complexity, memory-bound, or redaction advantages in the losing branch that materially harden `winner` without importing bloated or speculative machinery.
   - Explicitly list in `do_not_import` any complex, redundant, or over-engineered machinery from the losing branch that the synthesizer must leave behind.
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
  "do_not_import": ["concrete mechanism in loser to leave out and why"],
  "transfers": [
    {
      "source": "<loser>/src/...:line",
      "target": "<winner>/src/...:line",
      "why": "concrete runtime/concurrency/lock-scope/complexity/redaction gain",
      "minimal_change": "surgical change description"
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
