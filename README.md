# Production Rust

Eleven modular [Agent Skills](https://agentskills.io), verified Rust Edition 2024 references, and drop-in async-safe lint configs for **production Rust systems and backend engineering**.

Built for the hard invariants that textbooks and generic style guides skip: deep modules readable by human engineers six months later (neither code-golf nor boilerplate ceremony), Deletion Test & Native-First engineering craft, honest types across every construction path, cancel-safe Tokio `select!` loops and pre-commit fencing, safe HTTP/PostgreSQL/security/dependency boundaries, falsifiable testing (Mutation Mental Test), and independent two-axis code review.

- **Works across AI coding harnesses:** Claude Code, OpenAI Codex, Cursor, GitHub Copilot, Gemini CLI, Antigravity, and Microsoft FreeHand.
- **Low always-loaded context load:** eleven orthogonal, decision-routed skills with explicit pre-edit reference links and tables so even bash-first harnesses batch-read matching references in one turn.
- **Mechanically verified in CI:** fenced Rust examples in the skills and this README compile on **Rust Edition 2024**. Positive examples pass strict `clippy::pedantic`. [Lint fixtures](lints/check/src/lib.rs) exercise selected diagnostics on stable Rust.

## What It Changes

Forward to a dedicated output until a positive idle limit elapses between handoffs (capped here at 30 years). Include time waiting for output capacity. Leave unread input with the caller. With a full output, even input EOF can wait until the deadline.

**Counterexample.** Fill the output and queue one input. Once the receive branch wins, the timer is gone and the send can wait forever. Cancelling then loses the dequeued value.

```rust
// Without the skill, only the receive is timed.
async fn naive_forward(
    rx: &mut tokio::sync::mpsc::Receiver<String>,
    tx: tokio::sync::mpsc::Sender<String>,
    idle_limit: std::time::Duration,
) {
    const MAX_IDLE: std::time::Duration = std::time::Duration::from_hours(24 * 365 * 30);
    loop {
        tokio::select! {
            () = tokio::time::sleep(idle_limit.min(MAX_IDLE)) => break,
            msg = rx.recv() => {
                let Some(msg) = msg else { break };
                if tx.send(msg).await.is_err() {
                    break;
                }
            }
        }
    }
}
```

Reserve first and poll the same timer in both waits. A ready timer wins the poll. No suspension separates receipt from handoff. A receiver can still disappear after reservation. Use an acknowledgment for processing guarantees and [a different order for shared output](skills/rust-tokio/references/cancel-and-leases.md#sending) where an idle reservation can starve peers.

```rust
use std::time::Duration;

fn next_deadline(idle_limit: Duration) -> tokio::time::Instant {
    const MAX_IDLE: Duration = Duration::from_hours(24 * 365 * 30);
    tokio::time::Instant::now() + idle_limit.min(MAX_IDLE)
}

async fn forward_with_idle_timeout(
    rx: &mut tokio::sync::mpsc::Receiver<String>,
    tx: tokio::sync::mpsc::Sender<String>,
    idle_limit: Duration,
) {
    let mut deadline = std::pin::pin!(tokio::time::sleep_until(next_deadline(idle_limit)));

    loop {
        let permit = tokio::select! {
            biased;
            () = &mut deadline => break,
            permit = tx.reserve() => match permit {
                Ok(permit) => permit,
                Err(_) => break,
            },
        };
        let msg = tokio::select! {
            biased;
            () = &mut deadline => break,
            () = tx.closed() => break,
            msg = rx.recv() => match msg {
                Some(msg) => msg,
                None => break,
            },
        };
        permit.send(msg);
        deadline.as_mut().reset(next_deadline(idle_limit));
    }
}
```

## Install

### Any agent (one command via Skills CLI)

Requires Node.js >= 22.20 for the installer (the installed skills are pure Markdown):

```bash
npx skills add Dankosik/production-rust
```

Install specific skills or target a single harness:

```bash
npx skills add Dankosik/production-rust --skill rust-coder --skill rust-tokio --skill rust-review
npx skills add Dankosik/production-rust -a codex    # or -a cursor, -a claude-code, -a gemini-cli
```

### Claude Code

```bash
claude plugin install production-rust --marketplace Dankosik/production-rust
```

Or inside an interactive session:

```text
/plugin marketplace add Dankosik/production-rust
/plugin install production-rust@production-rust
```

### OpenAI Codex

```bash
codex plugin marketplace add Dankosik/production-rust
codex plugin add production-rust@production-rust
```

### GitHub Copilot

With GitHub CLI 2.90+:

```bash
gh skill install Dankosik/production-rust rust-coder
gh skill install Dankosik/production-rust rust-tokio
gh skill install Dankosik/production-rust rust-review
```

### Gemini CLI

```bash
gemini skills install https://github.com/Dankosik/production-rust --path skills/rust-coder
gemini skills install https://github.com/Dankosik/production-rust --path skills/rust-tokio
```

### Cursor, Antigravity & Shared `.agents/skills/`

Clone and copy the skills into your project or user skills directory:

```bash
git clone https://github.com/Dankosik/production-rust
mkdir -p .agents/skills
cp -R production-rust/skills/* .agents/skills/
```

| Harness | User directory | Project directory |
| --- | --- | --- |
| Claude Code | `~/.claude/skills/` | `.claude/skills/` |
| OpenAI Codex | `~/.agents/skills/` | `.agents/skills/` |
| Cursor | `~/.cursor/skills/` or `~/.agents/skills/` | `.cursor/skills/` or `.agents/skills/` |
| GitHub Copilot | `~/.copilot/skills/` or `~/.agents/skills/` | `.github/skills/` or `.agents/skills/` |
| Gemini CLI | `~/.gemini/skills/` or `~/.agents/skills/` | `.gemini/skills/` or `.agents/skills/` |
| Antigravity | `~/.gemini/antigravity/skills/` | `.agents/skills/` |
| Microsoft FreeHand | `~/.freehand/skills/` | `.agents/skills/` or `.freehand/skills/` |

### Microsoft FreeHand (Optional Minimalist Harness Recipe)

See [recipes/freehand/README.md](recipes/freehand/README.md) for a minimal `AGENTS.md` and an optional universal `pre_bash`/`post_bash` hook that ensures matching `SKILL.md` and `references/*.md` files are batch-read before the first `.rs` or `.sql` edit.

### Unified Maximum-Quality Rust Workflow (Harness-Native & Share-Nothing)

Rather than guessing whether a substantive feature deserves an "ordinary" or "high-stakes" process — or maintaining Python wrapper scripts that spawn agents from inside agents — the coordinator follows [pipeline.md](skills/rust-coder/references/pipeline.md) for every substantive Rust change (`>= 40` production lines or any non-trivial logic, concurrency, or boundary change), using **native harness subagents**, **share-nothing isolated clones** (`git clone --local` or native `workspace: "branch"`, zero shared `.git` lock contention, retired with `rm -rf`), and **pure deterministic verifiers** (`cargo fmt`, `clippy`, `cargo-mutants` via `lints/mutants.toml`, and freeze checks):

1. **Contract Baseline (Session 0 when public API changes):** when adding or changing a public API or wire contract, draft a `cargo check`-green `todo!()` surface ([api-architect.md](skills/rust-coder/references/api-architect.md)), pass it through one fresh read-only reviewer subagent ([api-critic.md](skills/rust-coder/references/api-critic.md)), and commit the skeleton. On purely internal edits, `HEAD` already fixes the shared contract.
2. **Two Parallel Isolated-Clone Branches with Contrasting Stances:** when the task has a load-bearing internal design trade-off, assign **Branch A** and **Branch B** contrasting, equally idiomatic architectural directions (both delegating solved mechanics to `Cargo.toml` dependencies and `std` without hand-rolled replacements) and spawn them concurrently in **two separate isolated clones** from the exact contract SHA: Branch A (integrated `S1` + fresh read-only [mech-critic.md](skills/rust-coder/references/mech-critic.md)) and Branch B (`Impl-First` `src/` -> **in parallel on frozen `impl_sha`**: fresh [whitebox-test-author.md](skills/rust-coder/references/whitebox-test-author.md) under prod-freeze || fresh read-only `mech-critic.md` -> one unified repair pass).
3. **Cross-Test Oracle & Design-It-Twice Synthesis:** mechanically cross-test `branch_b/tests` on `branch_a` and `branch_a/tests` on `branch_b` in parallel isolated temp dirs (replacing `<crate_dir>/tests` in throwaway copies, zero tokens, never mutating branch `target/`), run one fresh read-only reviewer subagent ([design-synthesizer.md](skills/rust-coder/references/design-synthesizer.md)) reading both clones directly to adopt the stronger coherent core whole and `<= 3` orthogonal structural transfers, apply valid cross-tests and confirmed transfers (deleting superseded code) in the winning clone under the Refutation Bar, and immediately delete the losing clone (`rm -rf`).
4. **Mechanical Mutation Triage -> Cold Reading Revision:** run native diff-scoped `cargo-mutants` (copy [lints/mutants.toml](lints/mutants.toml) to `.cargo/mutants.toml`) under [mutation-triage.md](skills/rust-coder/references/mutation-triage.md), commit green, and spawn one fresh subagent in an isolated clone on [revision-pass.md](skills/rust-coder/references/revision-pass.md). Accept its edits only when tests stay frozen and verification matches identically, commit the accepted revision, triage any `## Suspected defects` from its reply, and delete the temp clone (`rm -rf`).

For a small mechanical edit, the coordinator reads [routing and completion](skills/rust-coder/references/pipeline.md) and follows both [in-session audit steps](skills/rust-coder/references/post-green-audit.md). The [full workflow](skills/rust-coder/references/implementation.md) stays closed unless triggered. The [decision table](skills/rust-coder/SKILL.md#before-editing) separates the rules from the compilable examples.

An explicit [single-implementation experiment](skills/rust-coder/references/implementation.md#implementation-choice) is available for strictly local changes with a fixed contract. It keeps B and its independent tests and critique. It forgoes cross-testing and selection. Two implementations remain the default for substantive work.

## Skills Included

| Skill | Focus | Progressive-Disclosure References |
| --- | --- | --- |
| [engineering-craft](skills/engineering-craft/SKILL.md) | Deep-module design vocabulary, Native-First leverage, Deletion Test, Design It Twice, zero scripts-on-scripts, zero unit tests on scripts/CI/infra/tests | — |
| [rust-coder](skills/rust-coder/SKILL.md) | Bounded decoding, honest types, deep seams, Deletion Test, lifetime-matched ownership, error chains, unified coordinator workflow, Session 0 API architect & cold critics, mechanical mutation triage, Design-It-Twice synthesis, post-green audit & cold revision | [pipeline](skills/rust-coder/references/pipeline.md), [representation](skills/rust-coder/references/representation.md), [ownership](skills/rust-coder/references/ownership.md), [deep-seams](skills/rust-coder/references/deep-seams.md), [api-and-traits](skills/rust-coder/references/api-and-traits.md), [error-chains](skills/rust-coder/references/error-chains.md), [responsibility](skills/rust-coder/references/responsibility.md), [api-architect](skills/rust-coder/references/api-architect.md), [api-critic](skills/rust-coder/references/api-critic.md), [mech-critic](skills/rust-coder/references/mech-critic.md), [mutation-triage](skills/rust-coder/references/mutation-triage.md), [whitebox-test-author](skills/rust-coder/references/whitebox-test-author.md), [design-synthesizer](skills/rust-coder/references/design-synthesizer.md), [post-green-audit](skills/rust-coder/references/post-green-audit.md), [revision-pass](skills/rust-coder/references/revision-pass.md) |
| [rust-dependencies](skills/rust-dependencies/SKILL.md) | Crate selection, `std` replacements, `[workspace.dependencies]`, minimal features, coupled families, `vendor/PATCHES.md`, toolchain/MSRV/edition alignment | — |
| [rust-tokio](skills/rust-tokio/SKILL.md) | Cancel-safe `select!`, pinned clamped timers, `mpsc::reserve()`, pre-commit fencing, `DropGuard`, `OwnedSemaphorePermit` | [cancel-and-leases](skills/rust-tokio/references/cancel-and-leases.md), [execution-lifetime](skills/rust-tokio/references/execution-lifetime.md) |
| [rust-http-api](skills/rust-http-api/SKILL.md) | Axum `FromRequestParts` auth-before-decode (`401` before `400`/`422`), SSE permit custody, `Idempotency-Key`, RFC 9457 | — |
| [rust-postgres](skills/rust-postgres/SKILL.md) | Zero I/O inside transactions, Type-State RLS scopes, `CommitUnknown` recovery, PgBouncer/Odyssey pooling, zero-downtime migrations | [migrations](skills/rust-postgres/references/migrations.md) |
| [rust-security](skills/rust-security/SKILL.md) | Fail-closed auth, JWT profile separation (RFC 8725), SSRF egress split, path/subprocess containment, bounded decompression, `Error::source()` redaction | — |
| [rust-performance](skills/rust-performance/SKILL.md) | Comparable release measurement, monomorphization outlining, hit-heavy lookups, boxing cold variants, `BufWriter` flushing | [hot-path-idioms](skills/rust-performance/references/hot-path-idioms.md) |
| [rust-testing](skills/rust-testing/SKILL.md) | Minimal proving layers, Mutation Mental Test, `compile_fail` doctests, paused Tokio time vs real I/O, deterministic sync | — |
| [rust-debugging](skills/rust-debugging/SKILL.md) | Causal diagnosis, smallest reproducers, mutant timeout triage, async stall hypotheses, borrow/lifetime tracing | — |
| [rust-review](skills/rust-review/SKILL.md) | Independent two-axis falsification review in fresh read-only context (`PASS`/`FAIL`/`NEEDS_PARENT` verdict) | [rust-audit](skills/rust-review/references/rust-audit.md) |

## Drop-In Mechanical Floor (`lints/`)

Enforce the machine-checkable rules directly in `rustc`, `clippy`, `rustfmt`, and `cargo-mutants`:

- [lints/clippy.toml](lints/clippy.toml) — blocks synchronous `std::fs` / `std::net` / `std::thread::sleep` / `std::process` on async workers, bans `tracing::span::Entered` and `arc_swap::Guard` across `.await`, bans `rustls::*::dangerous`, `jsonwebtoken::dangerous::insecure_decode*`, archive/decompression bombs (`zstd::decode_all`, `tar::Archive::unpack`, `lz4_flex::block::decompress_size_prepended`, single-member `GzDecoder`), and flags boolean parameters (`max-fn-params-bools = 0`).
- [lints/lints.toml](lints/lints.toml) — strict `[lints.rust]`, `[lints.rustdoc]`, and `[lints.clippy]` (`pedantic` + zero-panic production paths + `#[expect(..., reason = "...")]`). Copy into `Cargo.toml` (or `[workspace.lints.*]`).
- [lints/rustfmt.toml](lints/rustfmt.toml) — stable Rust Edition 2024 formatting.
- [lints/mutants.toml](lints/mutants.toml) — drop-in `.cargo/mutants.toml` for native diff-scoped `cargo-mutants` triage (`nextest`, `--locked`, `copy_vcs = false`, `copy_target = false`, boilerplate filter that preserves redaction checks).
- [lints/check/](lints/check/Cargo.toml) — live Edition 2024 crate compiled by `scripts/check-lints.sh` in CI to prove every configured lint fires and nothing unexpected fires.

## Verification

```bash
python3 scripts/check-skill.py      # Frontmatter, reference coverage, relative links, 4 plugin manifests
python3 scripts/check-examples.py   # Compile all Rust Edition 2024 blocks + strict clippy::pedantic
bash scripts/check-lints.sh         # Prove lints/check fires every lint + rustfmt + table parity
python3 scripts/check-leaks.py      # Zero private paths, non-English prose, or secrets (+ gitleaks)
```

## License

Dual-licensed under either of:

- [MIT License](LICENSE-MIT)
- [Apache License, Version 2.0](LICENSE-APACHE)

at your option.
