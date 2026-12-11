# Public API Naming, Trait Bounds, and Contracts

Open when naming public methods or conversions, bounding generics, choosing standard trait impls, or sealing traits.

## Naming, direction, and validate-before-allocate (`Correct-but-Flat` → `Tasteful`)

Both versions pass `clippy::pedantic`, but allocating on invalid `&str` wastes work on rejection, `get_` adds noise to plain getters, passive names (`reached`, `subscribe`) hide state mutation, and directionless verbs (`serialize`/`deserialize` on a wire wrapper) force callers to inspect the signature.

Correct-but-Flat — allocates before validating, uses `get_`, and hides a consuming state change behind a passive check name:

```rust
use std::str::FromStr;

#[derive(Clone, Debug, PartialEq, Eq)]
struct TenantId(String);

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct InvalidTenantId;

impl TenantId {
    #[must_use]
    fn get_value(&self) -> &str {
        &self.0
    }
}

impl FromStr for TenantId {
    type Err = InvalidTenantId;

    fn from_str(raw: &str) -> Result<Self, Self::Err> {
        let owned = raw.to_owned();
        if owned.is_empty() || !owned.bytes().all(|b| b.is_ascii_lowercase()) {
            return Err(InvalidTenantId);
        }
        Ok(Self(owned))
    }
}

struct OneShotGate {
    armed: bool,
}

impl OneShotGate {
    fn reached(&mut self) -> bool {
        std::mem::replace(&mut self.armed, false)
    }
}
```

Tasteful — validates borrowed input before allocating, speaks `C-CONV`/`C-GETTER`, and makes consumption visible at the call site:

```rust
use std::str::FromStr;

#[derive(Clone, Debug, PartialEq, Eq)]
struct TenantId(String);

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct InvalidTenantId;

impl TenantId {
    #[must_use]
    fn as_str(&self) -> &str {
        &self.0
    }
}

impl FromStr for TenantId {
    type Err = InvalidTenantId;

    fn from_str(raw: &str) -> Result<Self, Self::Err> {
        if raw.is_empty() || !raw.bytes().all(|b| b.is_ascii_lowercase()) {
            return Err(InvalidTenantId);
        }
        Ok(Self(raw.to_owned()))
    }
}

struct OneShotGate {
    armed: bool,
}

impl OneShotGate {
    fn take_signal(&mut self) -> bool {
        std::mem::replace(&mut self.armed, false)
    }
}
```

## Conventions, bounds, and Edition 2024 `use<..>`

- **Naming & zero explanatory comments:** `as_` borrows cheaply, `to_` converts, `into_` consumes ownership (pair borrowed `cause(&self)` with consuming `into_cause(self)` when callers need both); drop `get_` and redundant type-name repetition when unique on the receiver, and keep distinguishing prefixes when a type holds two siblings; name conversion direction unambiguously from the caller's viewpoint; avoid cryptic local type aliases and colliding nested names. Express call-time vs poll-time semantics, failure caching, and side effects in names, types, and tests — delete explanatory `//`, `///`, and `//!` comments outside the 3 allowed forms in [responsibility.md](responsibility.md#comment-hygiene).
- **Bounds & standard traits:** put operation-only bounds on `impl`, not `struct` (bound `struct` only for `T::Item`, `Drop`, or closed domain markers like `ScopedPool<R: DbRole>`). Return `Option<&T>` / `Result<Option<&T>, E>` for read-only absence; derive/implement `Debug` on public non-sensitive types; mark evolving error/command enums `#[non_exhaustive]` while keeping closed outcome/state enums exhaustive; factor repetitive validated newtypes with a small macro taking a named predicate (never a `bool` flag).
- **Sealing & precise capturing:** seal a trait only for a closed protocol invariant (prefer a `pub(crate)` enum when internal); pin critical `Send`/`Sync` or ABI layout with `const` assertions; use Edition 2024 `use<..>` when returning `impl Iterator` that excludes an unborrowed lifetime:

```rust
fn matching_lines<'a>(
    lines: &'a [&'a str],
    prefix: &str,
) -> impl Iterator<Item = &'a str> + use<'a> {
    let owned_prefix = prefix.to_owned();
    lines
        .iter()
        .copied()
        .filter(move |line| line.starts_with(&owned_prefix))
}
```

Sources: [Rust API Guidelines (`C-CONV`, `C-GETTER`, `C-STRUCT-BOUNDS`, `C-SEALED`, `C-DEBUG`)](https://rust-lang.github.io/api-guidelines/), [Rust Edition 2024 Precise Capturing](https://doc.rust-lang.org/edition-guide/rust-2024/rpit-lifetime-capture.html).
