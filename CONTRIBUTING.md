# Contributing to Production Rust

Every rule, example, and lint in this repository must earn its place in context.

## Guiding Principles

- **Observed failure bar:** add or keep a steering rule only for a real failure observed on current frontier models or an irreversible external risk — never for speculative "it would be better if" hedges.
- **Single source of truth:** give every rule one authoritative owner. Repeat leading words (`Deletion Test`, `Mutation Mental Test`, `CommitUnknown`, `seam`, `red`) as tokens rather than re-explaining the rule across files.
- **Mechanical-first ratchet:** if a rule can be caught deterministically by `rustc`, `clippy`, or `rustfmt`, put it in `lints/` and prove it fires in `lints/check/src/lib.rs` instead of restating it in prose.
- **Model-relative no-op pruning:** test sentences against what modern models already do by default; delete whole no-op sentences rather than trimming words, and settle disagreements by replaying on the same snapshot.
- **Self-contained skills:** invoke sibling model-invoked skills via the Skill tool (`Call the Skill tool with "<name>"`) rather than `../other-skill/` relative links so every skill works when installed standalone. Keep `disable-model-invocation: true` synced with `policy.allow_implicit_invocation: false` in `agents/openai.yaml`.
- **Zero uncompiled examples:** every `rust` block in `skills/` and docs must compile on Rust Edition 2024 under `scripts/check-examples.py` (with idiomatic examples passing `cargo clippy -- -D warnings -W clippy::pedantic`).

## Local Verification

Run all four checks before opening a pull request:

```bash
python3 scripts/check-skill.py
python3 scripts/check-examples.py
bash scripts/check-lints.sh
python3 scripts/check-leaks.py
```

## Licensing

Contributions are dual-licensed under **MIT OR Apache-2.0** (`LICENSE-MIT` and `LICENSE-APACHE`), matching the Rust ecosystem convention.
