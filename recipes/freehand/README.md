# Minimalist Harness Recipe (Microsoft FreeHand / Bash-First Agents)

Bash-first harnesses like [FreeHand](https://github.com/microsoft/freehand) expose skills in `<skills>` as plain file paths that the model reads via shell commands rather than a native Skill tool. A tiny `AGENTS.md` note plus an optional deterministic `pre_bash`/`post_bash` hook guarantees the matching `SKILL.md` entry points are batch-read before the first `.rs` or `.sql` edit without force-dumping every reference file upfront.

## 1. Install the skills

Install into your project (`.agents/skills/`) or your FreeHand home (`~/.freehand/skills/`):

```bash
# Project-local (shared with Codex, Cursor, Copilot, Gemini CLI, FreeHand)
npx skills add Dankosik/production-rust

# Or user-global for FreeHand
mkdir -p ~/.freehand/skills
cp -R production-rust/skills/* ~/.freehand/skills/
```

Verify discovery:

```bash
freehand skills
```

## 2. Add a minimal `AGENTS.md`

Append [AGENTS.md](AGENTS.md) to `~/.freehand/AGENTS.md` (or your project's `AGENTS.md`) so the agent reads matching skills and opens branch-specific references on demand.

## 3. (Optional) Enable the lightweight pre-flight hook

Copy [skill-preflight-hook.py](skill-preflight-hook.py) to `~/.freehand/hooks/skill-preflight-hook.py` and make it executable:

```bash
mkdir -p ~/.freehand/hooks
cp recipes/freehand/skill-preflight-hook.py ~/.freehand/hooks/
chmod +x ~/.freehand/hooks/skill-preflight-hook.py
```

Register it in `~/.freehand/config.json`:

```json
{
  "hooks": {
    "pre_bash": [
      { "command": "~/.freehand/hooks/skill-preflight-hook.py", "timeout_s": 5 }
    ],
    "post_bash": [
      { "command": "~/.freehand/hooks/skill-preflight-hook.py", "timeout_s": 5 }
    ]
  }
}
```

How it works:

- Discovers installed `production-rust` skills dynamically from `.agents/skills`, `.freehand/skills`, and `$FREEHAND_HOME/skills` (default `~/.freehand/skills`).
- Before the first `.rs` write, checks only that `rust-coder/SKILL.md` (plus `rust-tokio/SKILL.md` when Tokio is present and `rust-testing/SKILL.md` when editing tests) was read, leaving progressive disclosure intact for `references/*.md`. Before the first `.sql` write, requires `rust-postgres/SKILL.md` and `migrations.md`.
- Once read, stays silent for the rest of the session. Set `PRODUCTION_RUST_SKIP_PREFLIGHT=1` to bypass for a one-off command.

When a coordinator knows the exact boundary up front, it can optionally pin specific references for one process via `PRODUCTION_RUST_REFS` using comma-separated stems from [rust-coder](../../skills/rust-coder/SKILL.md#read-the-reference-matching-your-change) (`representation`, `contracts-and-errors`, `state-and-lifetimes`, `responsibility`) and [rust-tokio](../../skills/rust-tokio/SKILL.md#read-the-matching-reference-first) (`cancel-and-leases`, `execution-lifetime`), or `mechanical` for trivial edits. Never persist `PRODUCTION_RUST_REFS` globally.

## 4. Running Parallel Fresh Roles in FreeHand

Launch independent read-only or test-author roles (such as parallel `Axis 1` and `Axis 2` in [rust-review](../../skills/rust-review/SKILL.md), or `whitebox-test-author` and `mech-critic` in [rust-deliver](../../skills/rust-deliver/SKILL.md)) as clean un-forked FreeHand processes:

```bash
# Set WORKDIR, MODEL, and EFFORT for the run.
(
(cd "${WORKDIR:?}" && env -u FREEHAND_SESSION freehand --model "${MODEL:?}" --effort "${EFFORT:?}" -p - < axis1_brief.md > axis1.out 2> axis1.err) &
a=$!
(cd "${WORKDIR:?}" && env -u FREEHAND_SESSION freehand --model "${MODEL:?}" --effort "${EFFORT:?}" -p - < axis2_brief.md > axis2.out 2> axis2.err) &
b=$!
status=0
wait "$a" || status=1
wait "$b" || status=1
exit "$status"
)
```
