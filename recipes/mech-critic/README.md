# Single-Shot Cold Runtime, Concurrency & Boundary Critic Recipe (`mech_critic.py`)

Even after a clean Session 0 public API and an adversarial first-green pass in Session 1, internal runtime mechanisms can still ship subtle flaws that a behavior-frozen structural revision (`revise.py`) cannot reshape: missing capacity reservation on FIFO handoff, coarse global `Notify` broadcasts waking unrelated keys, `O(N)` lock-held scans, panic-payload unwinds detaching workers, `Error::source()` redaction leaks, or subtle contract edge bugs.

Running **one cheap read-only cold critique (`1` model call, `0` tools)** on the green production `src/` right before committing for cold revision catches these defects while behavior can still be fixed cleanly with regression tests inside Session 1.

## How It Works

1. Session 1 finishes implementation, tests, and Step 1 of [post-green-audit.md](../../skills/rust-coder/references/post-green-audit.md) (all formatting, tests, and strict Clippy checks pass).
2. Before committing green for `revise.py`, run `scripts/mech_critic.py [CRATE_DIR] [--contract SPEC.md] [--brownfield] [--base REF]`.
3. `mech_critic.py` first runs a **0-token deterministic pre-check** (leftover ```` ```no_run ```` doctests in `src/lib.rs`, `pub use ...::*` globs, `&'static str` error tuples, `{:?}` Debug leaks or `{source}` double-prints inside `#[error(...)]`, and Cargo-invisible nested `tests/*/Cargo.toml`; also available standalone via `--check-only`).
4. It then sends the pre-check findings, `Cargo.toml`, optional `--contract`, and production `src/` (or branch `git diff` + touched `src/` files in `--brownfield` mode) to **one read-only cold model call (`0` tools)** using [mech-critic.md](../../skills/rust-coder/references/mech-critic.md), returning at most 4 proportional, surgical findings (or `LGTM — no runtime, concurrency, or boundary defects.`).
5. Session 1 triages each finding under the Refutation Bar in the same session, applies confirmed fixes with focused regression tests (rejecting speculative bloat or non-contractual custom parsers), re-verifies, commits green, and hands off to `revise.py`.

## Setup

Copy [mech_critic.py](mech_critic.py) into your repository (for example `scripts/mech_critic.py`) and wire a `just` target:

```just
# Run 0-token pre-check + single-shot cold runtime, concurrency & boundary critique on green src/ before `just revise`
[positional-arguments]
mech-critic *args:
    python3 scripts/mech_critic.py "$@"
```

## Supported Harnesses & Configuration

`mech_critic.py` uses Python 3.10+ stdlib only and auto-detects the active CLI harness:

| Harness | Auto-detected via | Invocation |
| --- | --- | --- |
| Claude Code | `CLAUDECODE` / `CLAUDE_CODE_ENTRYPOINT` / `claude` in `PATH` | `claude -p --tools "" --no-session-persistence` (strips nested `CLAUDECODE` env vars) |
| OpenAI Codex | `CODEX_THREAD_ID` / `CODEX_SANDBOX` / `codex` in `PATH` | `codex exec -s read-only --ephemeral -o <reply> -` |
| Microsoft FreeHand | `FREEHAND_SESSION` / `freehand` in `PATH` | `freehand --effort high --json -p -` |
| Custom CLI | `MECH_CRITIC_CMD` env var | Receives the prompt on stdin inside an empty temporary directory |

Useful flags and environment variables:

- `--contract FILE` — task contract or spec file reviewed alongside `src/`.
- `--brownfield` — diff-scoped mode reviewing `git diff -U6 <base>` (committed + working-tree edits) plus `src/lib.rs` and touched/untracked `src/*.rs` files.
- `--base REF` — base git ref for `--brownfield` (default: `merge-base origin/main HEAD`).
- `--check-only` — run only the 0-token deterministic pre-check (no LLM call; exits `1` if warnings exist).
- `--rubric FILE` — explicit path to `mech-critic.md` (auto-discovered in `.agents/skills/rust-coder/references/mech-critic.md` or `skills/rust-coder/references/mech-critic.md`).
- `MECH_CRITIC_AGENT`, `MECH_CRITIC_MODEL`, `MECH_CRITIC_EFFORT` (default `high`), `MECH_CRITIC_CMD`.
