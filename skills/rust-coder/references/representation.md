# Represent the Relationship

Use this reference when a struct accumulates `Option`/`bool` fields, repeated `is_valid_*` checks, raw primitives with distinct meanings, or denylists that can drift.

## Mode-coupled fields, positive bounds, and redacted `Debug`

Represent mutually exclusive modes as enums, strictly positive bounds as `NonZeroU*`, and credentials with manual redacted `Debug`:

```rust
use std::fmt;
use std::num::NonZeroU64;
use std::path::PathBuf;

#[derive(PartialEq, Eq)]
enum Auth {
    Unauthenticated,
    Password(String),
}

impl fmt::Debug for Auth {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Unauthenticated => f.write_str("Unauthenticated"),
            Self::Password(_) => f.write_str("Password(<redacted>)"),
        }
    }
}

#[derive(Debug, PartialEq, Eq)]
enum Transport {
    Plaintext,
    Tls { root_ca_path: Option<PathBuf> },
}

#[derive(Debug, PartialEq, Eq)]
struct Options {
    auth: Auth,
    transport: Transport,
    max_rows: NonZeroU64,
}
```

Keep `pub` fields direct only on passive DTOs whose fields are mutually independent. Any record with cross-field invariants or lifecycle state hides its fields behind fallible constructors and `const fn` getters, moves state-specific fields into the enum variant where they exist, and owns one exhaustive positive eligibility predicate (for example `InvoiceStatus::is_payable` matching `Open => true` rather than a denylist that lets a new `Draft` state slip through).

## Parse once across all entry points

A bare `#[derive(Deserialize)]` populates private fields directly and bypasses `try_new`, so pair `TryFrom<Raw>` with `#[serde(try_from = "Raw")]` on deserialized invariant types, and enforce the same constructor in database row decoders:

```rust
const MAX_WIRE_SCALE: u8 = 38;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct InvalidWireScale(u8);

struct RawWireDecimal {
    unscaled: i128,
    scale: u8,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct WireDecimal {
    unscaled: i128,
    scale: u8,
}

impl WireDecimal {
    #[must_use]
    const fn try_new(unscaled: i128, scale: u8) -> Option<Self> {
        if scale <= MAX_WIRE_SCALE {
            Some(Self { unscaled, scale })
        } else {
            None
        }
    }
}

impl TryFrom<RawWireDecimal> for WireDecimal {
    type Error = InvalidWireScale;

    fn try_from(raw: RawWireDecimal) -> Result<Self, Self::Error> {
        Self::try_new(raw.unscaled, raw.scale).ok_or(InvalidWireScale(raw.scale))
    }
}
```

Wrap distinct primitives in single-field newtypes whenever swapping arguments would compile silently. Keep domain arithmetic explicitly `checked_*` or `saturating_*` (prefer `Option` via `checked_add` for deadlines when saturation at `MAX` makes valid writes dead-on-arrival; keep money in `i64` minor units with `i128` intermediates). Keep internal maintenance (sweeps, cache eviction, compaction) observationally invisible so callers see identical results and error variants before and after cleanup.

**When to stay plain:** skip newtypes for local indices or single-helper values, and omit `Default` when no neutral value exists.

Sources: [Alexis King, *Parse, Don't Validate*](https://lexi-lambda.github.io/blog/2019/11/05/parse-don-t-validate/), [Effective Rust, Item 1](https://www.lurklurk.org/effective-rust/use-types.html), and [Serde `#[serde(try_from)]`](https://serde.rs/container-attrs.html#serdetry_from--fromtype).
