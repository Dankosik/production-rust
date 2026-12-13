# Global Rust Agent Instructions (FreeHand / Bash-First Harnesses)

- **Read matched skills and pre-edit references before your first edit:** when a task matches a skill in `<skills>`, read its `SKILL.md` and every matching reference linked from its `SKILL.md` / `## Before editing` table before modifying source files (keep each command output compact so long files are not middle-truncated, and keep coordinator/phase briefs such as `pipeline.md`, `post-green-audit.md`, and `revision-pass.md` closed outside their assigned role/phase).
- **Batch shell work cleanly:** group related reads, edits, and checks instead of spending turns on single-file peeks.
- **Verify mechanically before finishing:** run `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, and `cargo test` on modified crates before handing back code.
