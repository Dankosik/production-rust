# Cold-Context Reading Revision Recipe (`revise.py`)

Asking an authoring agent in prose to "spawn a fresh reader" fails in practice: the author skips it, writes a bloated brief that mixes bug-hunting with polish, or edits on top of the revision. Turning that pass into a deterministic project command fixes all three failure modes.

## How It Works

1. The author finishes implementation and `post-green-audit.md` Step 1 (edge-case falsification + regression tests), passes the local verification floor, and commits a clean green state.
2. On substantial production Rust changes (`>= 40` changed lines by default), the author runs `scripts/revise.py` (or `just revise`).
3. `revise.py` verifies `HEAD`, creates a **detached temporary `git worktree`** at `HEAD` (sharing `CARGO_TARGET_DIR` for warm incremental builds), and runs one fresh, cold-context agent session with the fixed brief [revision-pass.md](../../skills/rust-coder/references/revision-pass.md).
4. Before accepting anything, `revise.py` enforces two mechanical gates:
   - **Scope gate:** only production `*.rs` files in branch scope may change (zero edits to `tests/`, `**/tests.rs`, `Cargo.toml`, `Cargo.lock`, configs, or untouched sibling files).
   - **Behavior-equivalence gate:** formatting, Clippy, and tests (`cargo test` or `cargo nextest`) must exit `0` with the **exact same test names and outcomes** as before.
5. On pass, the clean polish diff is cherry-picked onto the branch as a separate commit (`Revise for reading: clean-context reread of <sha>`). On any failure, the temporary worktree is simply removed — the author's working tree is never touched or reset.

## Setup

Copy [revise.py](revise.py) into your repository (for example `scripts/revise.py`) and wire a `just` target + one line in your project `AGENTS.md`:

```just
# Hand committed green production Rust changes (>=40 lines) to one cold-context reading revision
[positional-arguments]
revise *args:
    python3 scripts/revise.py "$@"
```

In your project `AGENTS.md`:

```markdown
- **Cold-context polish (>=40 prod Rust lines):** once formatting, Clippy, and tests pass, commit green and run `just revise` (re-run if it reports still running) before pushing; skip on trivial edits.
```

## Supported Harnesses & Configuration

`revise.py` uses Python 3.10+ stdlib only and auto-detects the active CLI harness:

| Harness | Auto-detected via | Invocation |
| --- | --- | --- |
| Claude Code | `CLAUDECODE` / `CLAUDE_CODE_ENTRYPOINT` / `claude` in `PATH` | `claude -p --permission-mode acceptEdits --tools Read,Edit,Write,Glob,Grep,Bash --allowedTools ... --no-session-persistence` (strips nested `CLAUDECODE` env vars) |
| OpenAI Codex | `CODEX_THREAD_ID` / `CODEX_SANDBOX` / `codex` in `PATH` | `codex exec -s workspace-write --ephemeral --add-dir <CARGO_TARGET_DIR> --add-dir <worktree-git-dir> -o <reply> -` |
| Microsoft FreeHand | `FREEHAND_SESSION` / `freehand` in `PATH` | `freehand --model <author> --effort <author> -p -` (auto `--wait 100` under FreeHand's 120s shell timeout; re-run to keep waiting) |
| Custom CLI | `REVISE_CMD` env var | Receives the prompt on stdin inside the temporary worktree |

Exit codes: `0` accepted or skipped (including small `< --min-lines` follow-up fixes after an accepted revision), `1` agent CLI / baseline verify failure, `2` dirty author working tree, `3` worker still running, `4` revision accepted **and** cold reviser reported concrete `Suspected defects` requiring author triage.

Useful flags and environment variables:

- `--base REF` — base ref for diff scope (defaults to `merge-base` with `origin/main` or root commit).
- `--min-lines N` — skip cold-context revision below `N` changed production Rust lines (default `40`).
- `--force` — bypass `--min-lines` and cached production tree-hash check.
- `--verify CMD` / `REVISE_VERIFY_CMD` — custom read-only verification command (defaults to `scripts/verify.sh`, or `cargo fmt --check && cargo nextest/test && cargo clippy`).
- `REVISE_AGENT`, `REVISE_MODEL`, `REVISE_EFFORT` — explicit harness/model selection.
