# Module Responsibility, Crate Root, and Restraint

Open before adding a helper, wrapper, trait, parser, or module, or when deciding where a type or transition lives.

## Deletion Test, sub-owners, and traits

Every public symbol, wrapper, trait, stored token, or helper earns its place through a **live caller**, an **invariant**, or a **dependency boundary**. Check `std` and existing crate dependencies (for example, `serde_json::Value::sort_all_objects()` or your HTTP stack's typed query extractor) before rolling custom utilities; drop unused `CancellationToken`s and mock-only traits.

Keep independent fields directly accessible instead of routing everything through `&mut self` (here `Item` is the record and `Report::observe(&mut self, &Item)` accumulates into `report`):

```rust
struct Item;

struct Report {
    seen: usize,
}

impl Report {
    fn observe(&mut self, _item: &Item) {
        self.seen += 1;
    }
}

struct Batch {
    items: Vec<Item>,
    report: Report,
}

impl Batch {
    fn inspect(&mut self) {
        for item in &self.items {
            self.report.observe(item);
        }
    }
}
```

- Extract a sub-owner when a state cluster has its own transition rules, paired creation/cleanup (`Drop`), or projection built in multiple places; keep a free function or direct field access when a wrapper only renames two assignments.
- Introduce a trait only to protect a dependency wall (for example, a narrow `Probe` trait in a `health` crate whose concrete adapters live in database/broker crates) or serve multiple/heterogeneous adapters; otherwise prefer `std` traits, concrete types, or a closure. Keep `Arc<Inner>` only for genuine shared handles across tasks/routers, not unshared `.0` wrappers.

## Crate root as table of contents (`Correct-but-Flat` → `Tasteful`)

Interleaving `pub mod` with glob re-exports hides the public surface, leaks helpers, and exposes duplicate paths; placing private mechanics above the public entry point forces cold readers past plumbing.

Correct-but-Flat:

```rust
pub mod tariff {
    const fn round_up(cents: u64) -> u64 {
        cents.div_ceil(100) * 100
    }

    pub struct Tariff {
        monthly_cents: u64,
    }

    impl Tariff {
        #[must_use]
        pub const fn new(cents: u64) -> Self {
            Self {
                monthly_cents: round_up(cents),
            }
        }

        #[must_use]
        pub const fn monthly_cents(&self) -> u64 {
            self.monthly_cents
        }
    }
}

pub use tariff::*;
```

Tasteful — private modules, explicit named re-exports, public API before private helpers (inline `mod` stands in for a submodule file):

```rust
mod tariff {
    pub struct Tariff {
        monthly_cents: u64,
    }

    impl Tariff {
        #[must_use]
        pub const fn new(cents: u64) -> Self {
            Self {
                monthly_cents: round_up(cents),
            }
        }

        #[must_use]
        pub const fn monthly_cents(&self) -> u64 {
            self.monthly_cents
        }
    }

    const fn round_up(cents: u64) -> u64 {
        cents.div_ceil(100) * 100
    }
}

pub use tariff::Tariff;
```

**Boundary:** keep an already-published module public if external callers import it by path; in a small single-file crate keep everything in `lib.rs` with public items first.

## Comment hygiene

Express invariants, units, ownership, and failure contracts in types, names, assertions, and tests (including tests pinning any deviation from `std` or a dependency), never in explanatory prose. Reserve comments strictly for three forms: (1) product/operator output (`utoipa`/OpenAPI, CLI `clap` help, operator config notes), (2) a bare one-line pointer to an external constraint (RFC section, provider limit, upstream issue) — named without retelling, and (3) mechanical contracts (`// SAFETY:` for `unsafe`, `#[expect(lint, reason = "...")]`, and tool markers). Delete commented-out code and all other `//`, `///`, and `//!` comments in touched code.

Sources: [rust-analyzer Style — Order of Items](https://rust-analyzer.github.io/book/contributing/style.html), [Niko Matsakis on interprocedural conflicts](https://smallcultfollowing.com/babysteps/blog/2018/11/01/after-nll-interprocedural-conflicts/).
