# Cold Read-Only Critics (`api` & `mech`, Model-First)

Drop-in, stdlib-only launcher for cold read-only Rust critiques (`api` for Session 0 skeletons and `mech` for pre-freeze runtime/concurrency/boundary reviews).

Instead of parsing Rust in Python or stuffing truncated files into stdin, `cold_critic.py` sends a short pointer-only brief so the fresh read-only agent reads `Cargo.toml`, `src/`, `git diff`, workspace callers, and dependency types directly, while verifying via SHA-256 working-tree digest that the repository stays untouched.

## Usage

```bash
# Session 0 API critique (greenfield or brownfield)
python3 recipes/cold-critic/cold_critic.py api [CRATE_DIR] [--contract SPEC.md] [--brownfield]

# Pre-freeze runtime, concurrency & boundary critique
python3 recipes/cold-critic/cold_critic.py mech [CRATE_DIR] [--contract SPEC.md] [--brownfield] [--base origin/main]
```

Supports `freehand`, `claude`, and `codex` automatically (override with `API_CRITIC_AGENT` / `MECH_CRITIC_AGENT` / `CRITIC_AGENT`, `*_MODEL`, `*_EFFORT`, or `*_CMD`). In harnesses with native read-only subagents, invoke a fresh read-only reviewer directly with a pointer brief to [api-critic.md](../../skills/rust-coder/references/api-critic.md) or [mech-critic.md](../../skills/rust-coder/references/mech-critic.md).
