# Contributing to Production Rust

Every rule, example, and lint in this repository must earn its place in context.

## Guiding Principles

- **Intent over choreography:** state the quality bar, real guardrails, and completion criteria without scripting cognitive checklists.
- **Mechanical-first ratchet:** if a rule can be caught deterministically by `rustc`, `clippy`, or `rustfmt`, put it in `lints/` and prove it fires in `lints/check/src/lib.rs` instead of restating it in prose.
- **Model-relative pruning:** before adding a sentence to a `SKILL.md` or `references/*.md`, verify it shifts behavior beyond what strong models already do by default.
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
