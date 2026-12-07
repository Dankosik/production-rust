# Minimalist Harness Recipe (Microsoft FreeHand / Bash-First Agents)

Bash-first harnesses like [FreeHand](https://github.com/microsoft/freehand) expose skills in `<skills>` as plain file paths that the model reads via shell commands. Because the model decides on its own whether to follow links inside `SKILL.md`, a tiny `AGENTS.md` note plus an optional deterministic `pre_bash`/`post_bash` hook guarantees that matching `SKILL.md` and `references/*.md` files are batch-read once before the first edit.

## 1. Install the skills

Install into your project (`.agents/skills/`) or your FreeHand home (`~/.freehand/skills/`):

```bash
# Project-local (shared with Codex, Cursor, Copilot, Gemini CLI, FreeHand)
npx skills add Dankosik/production-rust

# Or user-global for FreeHand
mkdir -p ~/.freehand/skills
cp -R production-rust/skills/rust-* ~/.freehand/skills/
```

Verify discovery:

```bash
freehand skills
```

## 2. Add a minimal `AGENTS.md`

Append [AGENTS.md](AGENTS.md) to `~/.freehand/AGENTS.md` (or your project's `AGENTS.md`) so the agent batch-reads matching references in a single `cat` command instead of skipping them.

## 3. (Optional) Enable the deterministic pre-flight hook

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

- Discovers installed `rust-*` skills dynamically from `.agents/skills`, `.freehand/skills`, and `$FREEHAND_HOME/skills` (default `~/.freehand/skills`).
- Before the first `.rs` or `.sql` write in a session, blocks the command (exit `2`) only if the applicable `SKILL.md` / `references/*.md` files have not been read yet, printing the single batched `cat` command to load them.
- Once read, stays silent for the rest of the session. Set `PRODUCTION_RUST_SKIP_PREFLIGHT=1` to bypass for a one-off command.
