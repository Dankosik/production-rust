# Rust Review & Standalone Module Audit Reference

Load this reference during [rust-review](../SKILL.md) when auditing a Rust PR, diff, or standalone crate/module.

## Audit Criteria

- **Read the module alongside its real callers:** never judge an isolated diff hunk in a vacuum; inspect reachable failure paths, resource ownership, and caller expectations.
- **Pull in domain risk skills when touched:**
  - [rust-coder](../../rust-coder/SKILL.md) — representation, ownership, deep seams, error chains, Edition 2024 APIs, Deletion Test
  - [rust-tokio](../../rust-tokio/SKILL.md) — `select!` cancel-safety, locks across `.await`, `spawn_blocking` permit custody, shutdown
  - [rust-http-api](../../rust-http-api/SKILL.md) — `FromRequestParts` precedence, RFC 9457 `Problem`, `Idempotency-Key`, SSE permits
  - [rust-postgres](../../rust-postgres/SKILL.md) — zero I/O in TX, Type-State RLS, `CommitUnknown`, two-step migrations
  - [rust-security](../../rust-security/SKILL.md) — fail-closed auth, JWT profiles, SSRF split, bounded decompression, redaction
  - [rust-performance](../../rust-performance/SKILL.md) — algorithmic/allocation regressions, `BufWriter` flushing, layout skew
  - [rust-testing](../../rust-testing/SKILL.md) — Mutation Mental Test, proving layers, real engines vs internal mocks
- **Audit behind the public seam (private types & helpers):** whenever a change touches private structs, enums, or helpers, check every construction path (`Deserialize`, `From`/`TryFrom`, `Default`, field visibility) for invariant bypasses, borrowed vs owned parameters per call, exhaustive `match` on closed enums, and whether `std` or an existing dependency already provides the helper.
- **Three mandatory falsifying questions (read with human-reviewer eyes):**
  - *Cancellation at every `.await`:* what remains in the database, cache, lock state, and memory if the caller's future drops right on `tx.commit().await` or mid-singleflight?
  - *Sibling copy drift and wire distrust:* do related operations (`PUT`/`DELETE`, `recover`/`scan`) share one pipeline or duplicate invariants that can diverge? Can a corrupted or extra field from disk or network (invalid length, unknown JSON field) silently truncate data or trigger a false idempotent replay?
  - *Six-month human readability and honesty:* is a required mutation tucked inside `if ... && let`, are local bindings cryptic single letters, is there a dead `CancellationToken`/hook with no listener, or does a third-party error type leak through a public seam?
- **Static inspection before speculative builds:** do not run exploratory builds when a compiler or runtime defect is already unambiguous from source code; run `cargo test` / `cargo clippy` only to prove or disprove a real question.
- **Evidence-backed findings:** every `Blocking` item carries `file:line`, a concrete failure trace or surviving mutant, and the minimal compilable fix under the `PASS` / `FAIL` verdict contract of [rust-review](../SKILL.md).
