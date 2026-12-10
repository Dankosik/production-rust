# Mechanical Mutation Triage (`mutants-triage`)

Drop-in, stdlib-only wrapper around `cargo-mutants` scoped to a branch diff (`--in-diff`) or package. Filters low-signal boilerplate (`Visitor::expecting`, non-security `fmt::Debug`/`Display`) while keeping every logic, boundary, cleanup, and redaction survivor for triage under [mutation-triage.md](../../skills/rust-coder/references/mutation-triage.md).

## Usage

```bash
# Mutate current branch + working-tree Rust diff relative to origin/main
python3 recipes/mutants-triage/mutants_triage.py --package my-crate --out /tmp/mutants.json

# Mutate an entire standalone crate offline
python3 recipes/mutants-triage/mutants_triage.py --package my-crate --all-package --offline --json
```

Pair the emitted report with [mutation-triage.md](../../skills/rust-coder/references/mutation-triage.md) before freezing behavior for cold structural revision (`recipes/revise/`).
