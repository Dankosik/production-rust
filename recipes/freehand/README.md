# Minimalist Harness Recipe (Microsoft FreeHand / Bash-First Agents)

Bash-first harnesses like [FreeHand](https://github.com/microsoft/freehand) expose skills in `<skills>` as plain file paths that the model reads via shell commands. Because the model decides on its own whether to follow links inside `SKILL.md`, a tiny `AGENTS.md` note plus an optional deterministic `pre_bash`/`post_bash` hook guarantees that matching `SKILL.md` and `references/*.md` files are batch-read once before the first edit.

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

- Discovers installed `production-rust` skills (`engineering-craft`, `rust-*`) dynamically from `.agents/skills`, `.freehand/skills`, and `$FREEHAND_HOME/skills` (default `~/.freehand/skills`).
- Before the first `.rs` or `.sql` write in a session, blocks the command (exit `2`) only if the applicable `SKILL.md` / `references/*.md` files have not been read yet, printing the single batched `cat` command to load them.
- Once read, stays silent for the rest of the session. Set `PRODUCTION_RUST_SKIP_PREFLIGHT=1` to bypass for a one-off command.

For a known scope the coordinator can set `PRODUCTION_RUST_REFS` **for one FreeHand process**. Use comma-separated filenames without `.md` from the [rules and examples table](../../skills/rust-coder/SKILL.md#before-editing) and the [Tokio references](../../skills/rust-tokio/SKILL.md). An example also requires its rules. For instance, `PRODUCTION_RUST_REFS=ownership,execution-lifetime` selects permit lifetime guidance even if the command never mentions Tokio. Use `mechanical` alone only for a mechanical edit such as a typo. It requires the Rust entry point without the design references.

An unset, empty or unknown selection keeps the broad default, including all six topics and their examples. An explicit selection supersedes the manifest heuristic. Commands mentioning Tokio still trigger its skill, and test and SQL checks remain active. Reassess the scope when it changes. Read any newly relevant rules before editing, even if the hook is silent. Never persist a task selection in global configuration.

## 4. Running the Unified Pipeline in FreeHand (Zero Wrapper Scripts)

Use independent sessions inside isolated clones for fresh roles. For the author's post-green audit, continue the original session. Send the verified revision and new evidence, with paths to the raw logs and any independent tests. Avoid sending the design references twice. If the harness retains prior messages, count that history in the measured input.

```bash
# Set CLONE_A, CLONE_B, MODEL and EFFORT for the run.
(
(cd "${CLONE_A:?}" && env -u FREEHAND_SESSION freehand --model "${MODEL:?}" --effort "${EFFORT:?}" -p - < brief_a.md > a.out 2> a.err) &
a=$!
(cd "${CLONE_B:?}" && env -u FREEHAND_SESSION freehand --model "${MODEL:?}" --effort "${EFFORT:?}" -p - < brief_b.md > b.out 2> b.err) &
b=$!
status=0
wait "$a" || status=1
wait "$b" || status=1
exit "$status"
)
```
