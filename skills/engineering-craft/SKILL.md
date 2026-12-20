---
name: engineering-craft
description: >-
  Deep-module design vocabulary and minimal tooling. Use when designing module seams,
  applying the Deletion Test, or writing build/CI scripts.
license: MIT OR Apache-2.0
---

# Engineering Craft

Design **deep modules** and stable **seams** before writing code. For Rust implementation details, call the Skill tool with `"rust-coder"`; for crate/feature selection, call `"rust-dependencies"`; for two-axis code review, call `"rust-review"`.

If the repository has `GLOSSARY.md` or ADRs covering this area, align module, type, and error vocabulary with them.

## Shared Design Vocabulary

Use these terms consistently across design, implementation, and review:

- **Deep module:** substantial behavior and enforced invariants hidden behind a narrow, stable interface.
- **Interface:** everything a caller must know — types, invariants, step order, failure modes, cancellation, and recovery guarantees.
- **Seam:** where a module's interface lives and where tests observe it. Extend the highest existing seam until a new one earns its place via the `Deletion Test`, an independent reason to change, or a dependency boundary.
- **Adapter:** a concrete implementation sitting at a seam (a role, not a size). One production adapter earns a seam on a real dependency boundary (third-party parser, database, external transport); add traits for dependency walls or multiple adapters, never solely for a test mock.
- **Leverage & Locality:** depth is caller capability per unit of interface complexity (`leverage`) and concentration of edits under one owner (`locality`), not a line-count ratio.
- **Deletion Test:** remove the abstraction mentally. What must each caller now know, validate, sequence or recover? Starting at a failure, can a maintainer decide whether to retry without reconstructing the internals? Keep the abstraction when it owns a real decision, protects an invariant or isolates a dependency. Every new public item needs a consumer or a contract it enforces.

## Utility Scripts and Verification

- **Native tools over wrapper scripts:** invoke native tools directly (`cargo`, `git`, `docker compose`, `hyperfine`, `rg`, `jq`). Add a custom script or task target only when the native command cannot cover a live maintainer or CI scenario.
- **Native validators over unit tests on glue:** verify scripts, CI workflows, infrastructure, and test helpers with native validators (`actionlint`, `zizmor`, `shellcheck`, `ruff`, `cargo clippy`, `docker compose config`), real product tests, and live smoke runs on real inputs. Keep glue free of mock/unit tests, fake clocks, or DI hooks added solely to test harness code. When deleting glue, remove its fixtures, flags, and callers in the same change.

## Design Order Before Code

1. **Native-First & Single Owner.** Check `std`, platform/DB primitives, `Cargo.toml`, and existing workspace owners first (call the Skill tool with `"rust-dependencies"`). Converge consumers onto one owner per invariant. For unfamiliar or consequential designs, inspect how a mature implementation handles the same failure or ownership problem. Identify the constraint behind its choice before adopting it locally.
2. **Narrow Seam & Positive Admission:** decide validity with one exhaustive positive allowlist at the boundary and pass the proven type inward so callers never coordinate hidden step order or resource lifetimes; verify at the narrowest honest seam (call the Skill tool with `"rust-testing"`).
3. **Design It Twice on Irreversible Seams:** for database schemas, public/wire contracts, recovery protocols, or cross-module seams with real trade-offs, compare materially different interfaces on `leverage`, `locality`, and failure/cancellation resilience before implementing.
4. **Zero Residue & Mechanical Ratchet:** split files only by independent reasons to change, delete superseded code in the same change, and promote recurring mechanical defects into Clippy lints (`lints/clippy.toml`, `lints/lints.toml`) or CI checks instead of prose rules.

## Done When

- Every new module, seam, or script passes the `Deletion Test` with one owner per invariant, builds on native primitives or existing dependencies, and has falsifiable verification at its public seam.
