# Rust Review & Standalone Module Audit Reference

Load this reference during [rust-review](../SKILL.md) when auditing a Rust PR, diff, or standalone crate/module. Cross-check domain boundaries against [rust-coder](../../rust-coder/SKILL.md) and the matching `rust-*` skills for any touched risk area.

## Audit Order

1. **Read the module alongside its real callers:** never judge an isolated diff hunk in a vacuum; inspect reachable failure paths, resource ownership, and caller expectations.
2. **Audit behind the public seam (private types, constructors, and brownfield code):** verify *every* construction path (`Deserialize`, DB decoders, `From`/`TryFrom`, field visibility) for invariant bypasses, borrowed vs owned parameters per call, exhaustive `match` on closed enums, and whether `std` or an existing dependency already owns the helper.
3. **Domain-conditional falsifying questions (apply the lenses matching the diff, with human-reviewer eyes):**
   - *Async, commit, and cache coherence:* what remains in DB, cache, locks, and memory if the caller drops on `tx.commit().await`, a background worker panics/aborts mid-flight, or a rejected write runs against a warm cache (does an early fence cause spurious eviction)?
   - *Capacity and lock hygiene:* does any waker (`Notify`/`watch`/`oneshot`) fire or any collection drop under a held mutex? Does a serialized writer hold a shared pool slot while waiting on an exclusive lock? Are state/preconditions rechecked after waiting, and are consecutive drain loops bounded?
   - *Eligibility, brownfield invariants, and wire distrust:* does one positive allowlist / exhaustive `match` govern eligibility rather than a drifting denylist? Do sibling flows (`PUT`/`DELETE`, `recover`/`scan`) share one pipeline? Can a corrupted or extra field from disk or network silently truncate data or trigger a false idempotent replay?
   - *Present consumer and readability:* does every new public type, trait impl, wrapper, or token earn its place via a live caller or invariant (no custom parser/canonicalizer over `std`/crates, no hidden mutations in `if ... && let` or happy-path `Drop`, no cryptic single-letter bindings, no leaked third-party errors)?
4. **Static inspection before speculative builds:** do not run exploratory builds when a compiler or runtime defect is already unambiguous from source code; run `cargo test` / `cargo clippy` only to prove or disprove a real question.
5. **Evidence-backed findings:** every `Blocking` item carries `file:line`, a concrete failure trace or surviving mutant, and the minimal compilable fix under the `PASS` / `FAIL` verdict contract of [rust-review](../SKILL.md).
