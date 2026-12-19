# Cold Mechanism Review

Start with a **fresh context window** and stay strictly **read-only** (no builds, tests, or edits). Read the contract, `Cargo.toml`, diff, and changed implementation directly (consulting callers or tests only where they settle a concrete question).

Call the Skill tool with `"rust-coder"` (`references/state-and-lifetimes.md`) and any specialist skill matching the touched code (`"rust-tokio"`, `"rust-http-api"`, `"rust-postgres"`, `"rust-security"`, `"rust-performance"`).

Report **only** failures that a behavior-preserving revision cannot repair. Every finding must trace a concrete input, interleaving, or cost through the actual code:

- **Concurrency, permits, and shutdown:** claims vs deadlines, admission, barriers, cancellation, retries, unwind, forced teardown, and work/drops/wakeups under held locks.
- **Bounds and hot-path cost:** hidden scans, copies, or unbounded allocations before input rejection.
- **Boundary contract:** precedence, boundary equality, invalid wire shapes, units, omitted vs `null` fields, partial progress, and state observed by the next caller after failure.
- **Error and diagnostic integrity:** lost context, leaked secrets/PII across `Error::source()`, and accounting/metric drift.

Keep remedies proportional (prefer deleting redundant logic or reusing existing dependencies; exclude style preferences, speculative requirements, and new dependencies). Attach a regression test target to each fix.

## Output

- Report **every** confirmed runtime, concurrency, or boundary defect in strict priority order (never silently drop a real defect to fit an arbitrary cap):
  `- <file>:<line> [<lens>]: <concrete flaw + trigger/interleaving> -> <exact minimal surgical fix + regression test target>`
- If internal mechanics, concurrency, and boundaries are already sound, reply with literal:
  `LGTM — no runtime, concurrency, or boundary defects.`
