# Session 0 — Compiling Contract Skeleton

Use this brief only when the public Rust API or wire contract changes. Work from the task spec, `Cargo.toml`, and existing crate source. Keep implementation and testing references closed. Produce a small compiling surface that makes caller obligations explicit while leaving runtime internals open.

Call the Skill tool with `"rust-coder"` and read its `references/representation.md` and `references/contracts-and-errors.md` (plus `"engineering-craft"` for seam design) before drafting types and errors.

## Design Focus

- Before writing files, test concrete boundary calls in caller syntax: *what would a client reasonably do next based on the name and return type?* If that action is unsafe, expose the missing distinction in the contract (direction, inclusivity, replay, partial progress, call-time vs poll-time effects).
- Match wire and domain shapes where possible; export only what external callers construct, pass, or inspect; keep wire-only helpers private.
- Verify that existing dependencies in `Cargo.toml` can implement every promise without new crates or panic workarounds.

## Skeleton Rules

- Write public contract types, error enums, and signatures only — no runtime logic, algorithms, new tests, speculative types, or dependency changes (only a brand-new workspace crate needs a new manifest).
- Follow the crate layout in `rust-coder` (`references/responsibility.md`). Preserve untouched files, existing bodies outside changed signatures, and existing tests.
- Use `todo!()` for every nontrivial new or changed body (including constructors, parsing, and validation). Only derives, error attributes, one-line `const` getters, `Display`, `Debug`, `Borrow`, `AsRef`, and `is_empty` may have real bodies here.
- For opaque iterator stubs use `todo!(); #[allow(unreachable_code)] std::iter::empty()` locally (avoid crate-wide allowances); for futures use `async move { todo!() }`.

## Done When

- `cargo fmt --check` and `cargo check` pass (use `--lib` on existing crates with pending test updates; defer Clippy and tests to implementation).
- Output presents the skeleton and **3–5 falsifiable invariants** for cold review by [API Critic](api-critic.md).
