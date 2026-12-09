# Single-Shot Cold Session 0 API Critic Recipe (`api_critic.py`)

When designing a new Rust crate or evolving a major public seam during **Session 0**, the hardest defects to undo later are frozen public signatures: borrowed guards held across `.await`, backwards semantic doc comments, adjacent swappable parameters, wire-vs-domain duplication, or over-exported internals. Running one cheap read-only cold critique (`1` model call, `0` tools) on the compiling `todo!()` skeleton before Session 1 starts catches these flaws without spending Session 1's implementation budget.

## How It Works

1. Session 0 follows [api-architect.md](../../skills/rust-coder/references/api-architect.md) and produces a `cargo fmt --check`, `cargo check`, and `cargo test --doc` green `todo!()` skeleton (on brownfield public-seam evolutions, untouched files, passing bodies, and existing tests stay intact).
2. Before committing the skeleton, run `scripts/api_critic.py [CRATE_DIR] [--contract SPEC.md] [--brownfield]`.
3. `api_critic.py` first runs a **0-token deterministic surface pre-check** (glob re-exports, `&'static str` error tuples, `{:?}` Debug leaks inside `#[error(...)]`, missing `#[non_exhaustive]`, `>= 2` adjacent same-type scalar/`&str`/`Duration` parameters, `pub async fn` on call-time operations, and logic loops in greenfield Session 0 skeletons; also available standalone via `--check-only`).
4. It then sends the pre-check findings, `Cargo.toml`, optional `--contract`, and `src/*.rs` to **one read-only cold model call (`0` tools)** using [api-critic.md](../../skills/rust-coder/references/api-critic.md), returning at most 6 surgical findings (or `LGTM — no public API defects.`).
5. Session 0 applies accepted contract-grounded fixes (rejecting anything speculative), re-verifies `cargo fmt --check && cargo check && cargo test --doc`, and commits the skeleton for fresh Session 1.

## Setup

Copy [api_critic.py](api_critic.py) into your repository (for example `scripts/api_critic.py`) and wire a `just` target:

```just
# Run 0-token surface check + single-shot cold Session 0 API critique on a crate's src/
[positional-arguments]
api-critic *args:
    python3 scripts/api_critic.py "$@"
```

## Supported Harnesses & Configuration

`api_critic.py` uses Python 3.10+ stdlib only and auto-detects the active CLI harness:

| Harness | Auto-detected via | Invocation |
| --- | --- | --- |
| Claude Code | `CLAUDECODE` / `CLAUDE_CODE_ENTRYPOINT` / `claude` in `PATH` | `claude -p --tools "" --no-session-persistence` (strips nested `CLAUDECODE` env vars) |
| OpenAI Codex | `CODEX_THREAD_ID` / `CODEX_SANDBOX` / `codex` in `PATH` | `codex exec -s read-only --ephemeral -o <reply> -` |
| Microsoft FreeHand | `FREEHAND_SESSION` / `freehand` in `PATH` | `freehand --effort high --json -p -` |
| Custom CLI | `API_CRITIC_CMD` env var | Receives the prompt on stdin inside an empty temporary directory |

Useful flags and environment variables:

- `--contract FILE` — task contract or spec file reviewed alongside `src/`.
- `--brownfield` — brownfield public-seam mode (skips greenfield S0 loop check and instructs the critic to flag unintended breakage to untouched public APIs).
- `--check-only` — run only the 0-token deterministic surface pre-check (no LLM call; exits `1` if warnings exist).
- `--rubric FILE` — explicit path to `api-critic.md` (auto-discovered in `.agents/skills/rust-coder/references/api-critic.md` or `skills/rust-coder/references/api-critic.md`).
- `API_CRITIC_AGENT`, `API_CRITIC_MODEL`, `API_CRITIC_EFFORT` (default `high`), `API_CRITIC_CMD`.
