# Global Rust Agent Instructions (FreeHand / Bash-First Harnesses)

- Before editing, read the matching skills and rules for the decisions in scope. Read examples for the cases named in the table. Preserve project requirements, even when the hook asks for fewer files. Only the coordinator reads the workflow. Open a phase brief when assigned that phase.
- **Batch shell work cleanly:** group related reads, edits, and checks instead of spending turns on single-file peeks.
- **Verify mechanically before finishing:** run `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, and `cargo test` on modified crates before handing back code.
