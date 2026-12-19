---
name: rust-dependencies
description: >-
  Rust crates and Cargo toolchains. Use when adding, upgrading, or auditing dependencies,
  workspace features, vendor forks, MSRV, or edition.
license: MIT OR Apache-2.0
---

# Rust Dependencies

## Reuse Before Adding

1. Inspect `std`, `Cargo.toml`, and resolved versions in `Cargo.lock` before adding a crate or writing a non-domain utility. Enabling one feature on an already-pinned crate often closes the gap.
2. Prefer standard-library facilities over redundant crates within your crate's MSRV:
   - `std::sync::OnceLock` / `LazyLock` (Rust 1.70 / 1.80) over `once_cell` / `lazy_static`
   - `core::fmt::from_fn` (Rust 1.93+) for zero-alloc streaming formatters
   - `std::mem::DropGuard` (Rust 1.100+) over `scopeguard`
3. Prefer a maintained crate for non-trivial generic mechanics while keeping domain policy local.

## Workspace, Features, and Forks

- **Workspace pinning:** declare shared versions once in `[workspace.dependencies]` with `default-features = false` where supported, enabling only required features per consumer crate.
- **Coupled families:** upgrade coupled crate families together (`aws-*`, `opentelemetry*` + `tracing-opentelemetry*`, `prost` + `tonic`, `ra_ap_*` + `rowan`, `serde` + `serde_json`).
- **Build/dev isolation:** keep code generators and heavyweight maintainer tools in a separate manifest or `xtask` package so they stay out of production dependency trees.
- **Vendor forks:** for any fork in `vendor/`, maintain `PATCHES.md` recording upstream commit, reviewed upstream version, reason, patch scope, and removal condition.

## Toolchain, MSRV, and Supply Chain

- When changing the Rust toolchain, `rust-version` (MSRV), or `edition`, align `rust-toolchain.toml`, `Cargo.toml`, CI workflows, and container build definitions in one reviewed change and verify runtime behavior beyond Cargo metadata.
- Review advisories, license compatibility, transitive bloat, build scripts, and proc-macros in proportion to trust impact.

## Done When

- `Cargo.lock` diff is reviewed, builds/tests pass with `--locked`, and configured supply-chain/unused-dep checks (`cargo deny check`, `cargo-shear` / `cargo-udeps`) pass; mark unexecuted CI checks `pending CI`.
