# Production Rust

Twelve modular [Agent Skills](https://agentskills.io) (11 model-invoked domain disciplines and 1 user-invoked delivery orchestrator), verified Rust Edition 2024 references, and drop-in async-safe lint configs for **production Rust systems and backend engineering**.

Built for the hard invariants that textbooks and generic style guides skip: deep modules readable by human engineers six months later, Deletion Test & Native-First engineering craft, honest types across every construction path, cancel-safe Tokio `select!` loops and pre-commit fencing, safe HTTP/PostgreSQL/security/dependency boundaries, falsifiable testing (Mutation Mental Test), phased red-loop debugging, and parallel independent two-axis code review.

- **Works across AI coding harnesses:** Claude Code, OpenAI Codex (`agents/openai.yaml`), Cursor, GitHub Copilot, Gemini CLI, Antigravity, and Microsoft FreeHand.
- **Low always-loaded context load:** sharp branch-triggered context pointers on the 11 model-invoked skills, zero context load on the user-invoked `/rust-deliver` orchestrator, and self-contained skills with zero cross-skill relative paths so standalone installs never break.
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

### Proportional Rust Delivery (`/rust-deliver`, User-Invoked)

[rust-deliver](skills/rust-deliver/SKILL.md) carries `disable-model-invocation: true` (and `policy.allow_implicit_invocation: false` in [agents/openai.yaml](skills/rust-deliver/agents/openai.yaml)) so multi-phase orchestration spends **zero** always-loaded context load until you invoke it:

- **Small mechanical edit:** implement directly, get green (`cargo fmt`, strict `clippy`, non-zero tests), and verify affected checks.
- **Standard substantive change (default):** implement with `rust-coder` + matching specialist skills and falsifiable tests (`rust-testing`), settle costly public/wire contracts first via [contract-skeleton.md](skills/rust-deliver/references/contract-skeleton.md) + cold [api-critic.md](skills/rust-deliver/references/api-critic.md), self-falsify risk boundaries, and finish with parallel two-axis [rust-review](skills/rust-review/SKILL.md).
- **High-stakes / irreversible seam:** run the phased workflow in [rust-deliver](skills/rust-deliver/SKILL.md) using native harness subagents (every subagent started with a fresh context window):
  1. **Interface Exploration & Contract Baseline:** explore radically different interfaces via parallel fresh subagents ([design-it-twice.md](skills/rust-deliver/references/design-it-twice.md)), then freeze a `cargo check`-green `todo!()` surface ([contract-skeleton.md](skills/rust-deliver/references/contract-skeleton.md)) audited by one fresh read-only [api-critic.md](skills/rust-deliver/references/api-critic.md).
  2. **Implementation + Parallel Independent Critique:** implement once against the frozen contract (`impl_sha`), then run a fresh [whitebox-test-author.md](skills/rust-deliver/references/whitebox-test-author.md) (under prod-freeze) || fresh read-only [mech-critic.md](skills/rust-deliver/references/mech-critic.md) in parallel and repair in one pass.
  3. **Mutation Triage -> Cold Revision -> Parallel Two-Axis Review:** run diff-scoped `cargo-mutants` ([mutation-triage.md](skills/rust-deliver/references/mutation-triage.md)), spawn one fresh [revision-pass.md](skills/rust-deliver/references/revision-pass.md) under test-freeze, and finish with parallel two-axis [rust-review](skills/rust-review/SKILL.md).

## Skills Included

Skills split on invocation mode: **Model-invoked** skills hold reusable domain disciplines and review (activated automatically by the agent or explicitly by you); **User-invoked** skills orchestrate multi-phase workflows with zero always-loaded context cost.

### Model-Invoked (Domain Disciplines & Review)

| Skill | Focus | Progressive-Disclosure References |
| --- | --- | --- |
| [engineering-craft](skills/engineering-craft/SKILL.md) | Deep-module design vocabulary, Native-First leverage, Deletion Test, Design It Twice, and native validators over wrapper scripts or glue unit tests | — |
| [rust-coder](skills/rust-coder/SKILL.md) | Edition 2024 Rust craft: parse-don't-validate, bounded decoding, RPIT `use<...>`, modular `Error::source()` chains, lock hygiene, visible effects, and comment hygiene | [representation](skills/rust-coder/references/representation.md), [contracts-and-errors](skills/rust-coder/references/contracts-and-errors.md), [state-and-lifetimes](skills/rust-coder/references/state-and-lifetimes.md), [responsibility](skills/rust-coder/references/responsibility.md) |
| [rust-dependencies](skills/rust-dependencies/SKILL.md) | Crate selection, `std` MSRV replacements, `[workspace.dependencies]`, minimal features, coupled families, `vendor/PATCHES.md`, toolchain/MSRV/edition alignment | — |
| [rust-tokio](skills/rust-tokio/SKILL.md) | Cancel-safe `select!`, pinned clamped timers, `mpsc::reserve()`, claims & `DropGuard`, `OwnedSemaphorePermit` custody, bounded fan-out, shutdown | [cancel-and-leases](skills/rust-tokio/references/cancel-and-leases.md), [execution-lifetime](skills/rust-tokio/references/execution-lifetime.md) |
| [rust-http-api](skills/rust-http-api/SKILL.md) | Axum `FromRequestParts` auth-before-decode (`401` before `400`/`422`), outer `Router::layer`, SSE permit custody, `Idempotency-Key`, RFC 9457 | — |
| [rust-postgres](skills/rust-postgres/SKILL.md) | Zero I/O inside transactions, Type-State RLS scopes, `CommitUnknown` recovery, PgBouncer/Odyssey pooling, zero-downtime migrations | [migrations](skills/rust-postgres/references/migrations.md) |
| [rust-security](skills/rust-security/SKILL.md) | Fail-closed auth, JWT profile separation (RFC 8725), SSRF egress split, `openat`/`O_NOFOLLOW` containment, bounded decompression, `Error::source()` redaction | — |
| [rust-performance](skills/rust-performance/SKILL.md) | Measurement-gated release profiling, `VmRSS` vs `RssAnon`, monomorphization outlining, hit-heavy lookups, boxing cold variants, `BufWriter` flushing | [hot-path-idioms](skills/rust-performance/references/hot-path-idioms.md) |
| [rust-testing](skills/rust-testing/SKILL.md) | Pre-agreed seams, vertical slices, Mutation Mental Test, Mock Drift prevention, `compile_fail` doctests, paused Tokio time vs real I/O, `nextest` traps | — |
| [rust-debugging](skills/rust-debugging/SKILL.md) | Phased red-loop diagnosis: tight red repro gate, minimisation, 3–5 falsifiable hypotheses, tagged `[DEBUG-...]` probes, mutant timeout isolation, seam regression | — |
| [rust-review](skills/rust-review/SKILL.md) | Parallel two-axis falsification review in fresh read-only context windows (`Axis 1` Spec/Tests \|\| `Axis 2` Invariants/Seams; `PASS`/`FAIL`/`NEEDS_PARENT`) | — |

### User-Invoked (Delivery Orchestrator)

| Skill | Focus | Progressive-Disclosure References |
| --- | --- | --- |
| [rust-deliver](skills/rust-deliver/SKILL.md) | Multi-phase delivery for substantive or irreversible Rust changes: Design It Twice, Session 0 skeleton + cold API critique, prod-freeze white-box tests \|\| mechanism critique, mutation triage, cold revision, and `rust-review` | [design-it-twice](skills/rust-deliver/references/design-it-twice.md), [contract-skeleton](skills/rust-deliver/references/contract-skeleton.md), [api-critic](skills/rust-deliver/references/api-critic.md), [whitebox-test-author](skills/rust-deliver/references/whitebox-test-author.md), [mech-critic](skills/rust-deliver/references/mech-critic.md), [mutation-triage](skills/rust-deliver/references/mutation-triage.md), [revision-pass](skills/rust-deliver/references/revision-pass.md) |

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
