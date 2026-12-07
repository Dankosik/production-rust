# Global Rust Agent Instructions (FreeHand / Bash-First Harnesses)

- **Batch-read matched skills and references before your first edit:** when a task matches a skill in `<skills>`, read its `SKILL.md` and every matching `references/*.md` listed in its `## Required References` table in one `cat` command before modifying source files.
- **Batch shell work cleanly:** group related reads, edits, and checks instead of spending turns on single-file peeks.
- **Verify mechanically before finishing:** run `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, and `cargo test` on modified crates before handing back code.
