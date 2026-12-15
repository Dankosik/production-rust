# Which work does the caller pay for?

**Counterexample.** Parsing copies even an invalid nonempty ID. `get_value` hides the borrowed view and `reached` silently consumes the signal.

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

These internal IDs are nonempty lowercase ASCII, bounded upstream and safe to print. Validate before copying. Only the first call to `take_signal` on an armed gate returns true.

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

## Precise captures

The caller reuses the query buffer while iterating. Copy the prefix and use `use<'a>` to exclude that borrow from the Edition 2024 return type. Borrow the prefix directly if it lives long enough.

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
