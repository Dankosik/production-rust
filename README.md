# Production Rust

Nine modular [Agent Skills](https://agentskills.io), verified Rust Edition 2024 references, and drop-in async-safe lint configs for **production Rust systems and backend engineering**.

Built for the hard invariants that textbooks and generic style guides skip: deep modules readable by human engineers six months later (neither code-golf nor boilerplate ceremony), honest types across every construction path, cancel-safe Tokio `select!` loops and pre-commit fencing, safe HTTP/PostgreSQL/security boundaries, falsifiable testing (Mutation Mental Test), and independent two-axis code review.

- **Works across AI coding harnesses:** Claude Code, OpenAI Codex, Cursor, GitHub Copilot, Gemini CLI, Antigravity, and Microsoft FreeHand.
- **Low always-loaded context load:** nine orthogonal, front-loaded skills (~250 tokens total in context) with explicit `## Required References` tables so even bash-first harnesses batch-read matching references in one turn.
- **Mechanically verified in CI:** every Rust snippet compiles on **Rust Edition 2024** (idiomatic examples pass strict `clippy::pedantic`), and `lints/check/` proves every configured lint fires on current stable `rustc`.

## What It Changes

Generic code often compiles and passes happy-path tests while silently dropping messages on timeout, double-rendering `Error::source()`, or releasing `spawn_blocking` capacity when a caller cancels.

```rust
// Without the skill: timer resets on every message, tx.send() drops msg if timeout wins,
// and Instant::now() + idle_limit panics on Duration::MAX.
async fn naive_forward(
    mut rx: tokio::sync::mpsc::Receiver<String>,
    tx: tokio::sync::mpsc::Sender<String>,
    idle_limit: std::time::Duration,
) {
    loop {
        tokio::select! {
            () = tokio::time::sleep(idle_limit) => break,
            Some(msg) = rx.recv() => {
                if tx.send(msg).await.is_err() {
                    break;
                }
            }
        }
    }
}
```

```rust
// With production-rust: pinned clamped deadline ahead of channels under `biased;`,
// two-phase reserve/send preserving `msg`, and `tx.closed()` so a held permit never hangs shutdown.
use std::time::Duration;

fn next_deadline(idle_limit: Duration) -> tokio::time::Instant {
    const MAX_IDLE: Duration = Duration::from_hours(24 * 365 * 30);
    tokio::time::Instant::now() + idle_limit.min(MAX_IDLE)
}

async fn forward_with_idle_timeout(
    mut rx: tokio::sync::mpsc::Receiver<String>,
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
cp -R production-rust/skills/rust-* .agents/skills/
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

### Context-Isolated Workflow & Quality-Max Recipes (Optional)

For substantial new Rust crates or major brownfield public-seam evolutions, separating orthogonal concerns across fresh model-first contexts (zero Python Rust-parsing or code stuffing — each read-only critic reads `Cargo.toml`, `src/`, `git diff`, and callers directly) avoids budget competition inside one session:
1. **Session 0 — Zero-Logic API Architect ([api-architect.md](skills/rust-coder/references/api-architect.md)) + Model-First Cold API Critic ([recipes/cold-critic/README.md](recipes/cold-critic/README.md)):** drafts a `cargo check` + `cargo test --doc` green `todo!()` public API & boundary skeleton, runs one read-only cold critique ([api-critic.md](skills/rust-coder/references/api-critic.md)) to catch frozen-surface traps before Session 1, and commits the skeleton.
2. **Session 1 — Fresh Implementer (`rust-coder` + [post-green-audit.md](skills/rust-coder/references/post-green-audit.md)) + Cold Runtime Critic ([recipes/cold-critic/README.md](recipes/cold-critic/README.md)) + Mechanical Mutation Triage ([recipes/mutants-triage/README.md](recipes/mutants-triage/README.md)):** puts 100% of its budget into runtime mechanics, concurrency, memory lifecycle, executable doctests, and adversarial edge-case tests; on substantial diffs (`>= 40` lines), runs one model-first cold critique ([mech-critic.md](skills/rust-coder/references/mech-critic.md)) and then triages surviving high-signal `cargo-mutants` ([mutation-triage.md](skills/rust-coder/references/mutation-triage.md)) — killing uncovered branches, fixing hidden bugs, or deleting dead code — before freezing behavior.
3. **Optional Quality-Max (Parallel Design-It-Twice + Cross-Test Oracle, [recipes/design-synth/README.md](recipes/design-synth/README.md)):** for high-stakes new crates or complex concurrent subsystems, run two parallel branches from the Session 0 commit — a standard `S1 + mech-critic` branch and an impl-first branch attacked cold by [whitebox-test-author.md](skills/rust-coder/references/whitebox-test-author.md) under prod-freeze — then mechanically cross-test them and select/synthesize the stronger core via [design-synthesizer.md](skills/rust-coder/references/design-synthesizer.md) before `mutants-triage` and `revise`.
4. **Session 2 — Cold-Context Structural Revision ([recipes/revise/README.md](recipes/revise/README.md)):** a drop-in, zero-dependency `revise.py` command that hands committed green production Rust changes (`>= 40` lines) to one cold-context structural pass ([revision-pass.md](skills/rust-coder/references/revision-pass.md)) inside an isolated temporary `git worktree` and accepts edits as a separate commit only when formatting, Clippy, and exact test names/outcomes match (exiting `4` when cold `Suspected defects` require triage).

## Skills Included

| Skill | Focus | Progressive-Disclosure References |
| --- | --- | --- |
| [rust-coder](skills/rust-coder/SKILL.md) | Bounded decoding, honest types, deep seams, Deletion Test, lifetime-matched ownership, error chains, Session 0 API architect & model-first cold critics, mechanical mutation triage, Design-It-Twice synthesis, post-green audit & cold revision | [representation](skills/rust-coder/references/representation.md), [ownership](skills/rust-coder/references/ownership.md), [deep-seams](skills/rust-coder/references/deep-seams.md), [api-and-traits](skills/rust-coder/references/api-and-traits.md), [error-chains](skills/rust-coder/references/error-chains.md), [responsibility](skills/rust-coder/references/responsibility.md), [api-architect](skills/rust-coder/references/api-architect.md), [api-critic](skills/rust-coder/references/api-critic.md), [mech-critic](skills/rust-coder/references/mech-critic.md), [mutation-triage](skills/rust-coder/references/mutation-triage.md), [whitebox-test-author](skills/rust-coder/references/whitebox-test-author.md), [design-synthesizer](skills/rust-coder/references/design-synthesizer.md), [post-green-audit](skills/rust-coder/references/post-green-audit.md), [revision-pass](skills/rust-coder/references/revision-pass.md) |
| [rust-tokio](skills/rust-tokio/SKILL.md) | Cancel-safe `select!`, pinned clamped timers, `mpsc::reserve()`, pre-commit fencing, `DropGuard`, `OwnedSemaphorePermit` | [cancel-and-leases](skills/rust-tokio/references/cancel-and-leases.md), [execution-lifetime](skills/rust-tokio/references/execution-lifetime.md) |
| [rust-http-api](skills/rust-http-api/SKILL.md) | Axum `FromRequestParts` auth-before-decode (`401` before `400`/`422`), SSE permit custody, `Idempotency-Key`, RFC 9457 | — |
| [rust-postgres](skills/rust-postgres/SKILL.md) | Zero I/O inside transactions, Type-State RLS scopes, `CommitUnknown` recovery, PgBouncer/Odyssey pooling, two-step migrations | — |
| [rust-security](skills/rust-security/SKILL.md) | Fail-closed auth, JWT profile separation (RFC 8725), SSRF egress split, bounded decompression, `Error::source()` redaction | — |
| [rust-performance](skills/rust-performance/SKILL.md) | Comparable release measurement, monomorphization outlining, hit-heavy lookups, boxing cold variants, `BufWriter` flushing | [hot-path-idioms](skills/rust-performance/references/hot-path-idioms.md) |
| [rust-testing](skills/rust-testing/SKILL.md) | Minimal proving layers, Mutation Mental Test, paused Tokio time vs explicit wall-clock, deterministic sync | — |
| [rust-debugging](skills/rust-debugging/SKILL.md) | Causal diagnosis, smallest reproducers, async stall hypotheses, borrow/lifetime tracing | — |
| [rust-review](skills/rust-review/SKILL.md) | Independent two-axis falsification review in fresh read-only context (`PASS`/`FAIL` verdict) | [rust-audit](skills/rust-review/references/rust-audit.md) |

## Drop-In Mechanical Floor (`lints/`)

Enforce the machine-checkable rules directly in `rustc`, `clippy`, and `rustfmt`:

- [lints/clippy.toml](lints/clippy.toml) — blocks synchronous `std::fs` / `std::net` / `std::thread::sleep` / `std::process` on async workers, bans `tracing::span::Entered` and `arc_swap::Guard` across `.await`, bans `rustls::*::dangerous`, `jsonwebtoken::dangerous::insecure_decode*`, archive/decompression bombs (`zstd::decode_all`, `tar::Archive::unpack`, `lz4_flex::block::decompress_size_prepended`, single-member `GzDecoder`), and flags boolean parameters (`max-fn-params-bools = 0`).
- [lints/lints.toml](lints/lints.toml) — strict `[lints.rust]`, `[lints.rustdoc]`, and `[lints.clippy]` (`pedantic` + zero-panic production paths + `#[expect(..., reason = "...")]`). Copy into `Cargo.toml` (or `[workspace.lints.*]`).
- [lints/rustfmt.toml](lints/rustfmt.toml) — stable Rust Edition 2024 formatting.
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
