# Global Rust Agent Instructions (FreeHand / Bash-First Harnesses)

- Before editing Rust or SQL, read the matching `SKILL.md` files and open only the `references/*.md` rows matching the boundaries you are changing. Open `rust-deliver` phase briefs only when running that phase.
- Start every review, critic, test-author, and cold-revision subagent with a fresh session (never reuse or fork the author's context).
- Before handing back code, verify `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, and non-zero executed tests (`cargo test` / `cargo test --doc` where applicable). Reuse a prior result only when tree, base, command, features, and toolchain all match.
