# Public Contracts, Edition 2024 Captures, and Modular Errors

## API Signatures, Traits, and Precise Captures

- **Validate before copying:** check borrowed input before allocating owned storage so invalid calls stay allocation-free.
- **Borrowed views and lookups:** return optional references through `Option<&T>` or `Result<Option<&T>, E>`. Implement `AsRef<str>` for string views and `Borrow<str>` on map key types (with matching `Eq`, `Ord`, and `Hash`) so callers can look up via `&str`.
- **Edition 2024 RPIT precise captures (`use<...>`):** exclude unrelated input lifetimes when callers must release or reuse an input while keeping an opaque iterator or future.
- **Call-time effects vs poll-time futures:** expose `fn -> impl Future<...> + Send + use<...>` when admission changes, deadline capture, barrier registration, or immediate wakeups must occur at call time rather than on first poll.
- **Trait bounds and sealing:** place bounds on methods/impls rather than structs (unless required for associated types, `Drop`, or a closed domain). Seal closed protocols with a private `Sealed` supertrait, preferring a private enum inside the crate. Pin critical `Send + Sync` and ABI promises with const assertions. Mark evolving public errors and command enums `#[non_exhaustive]`.
- **Names reveal cost and effect.** Use `as_` for a cheap borrowed view, `to_` for conversion from a borrow and `into_` for consuming conversion. Prefer `name()` over `get_name()`. A query like `reached()` should leave the signal intact. Name consumption `take_signal(&mut self)`.

## Modular Errors and Redaction (Single Source of Truth)

- **Separate caller remedies:** give each disjoint failure phase and caller action its own variant (or stable wire code). Group internal causes sharing one remedy; use an opaque error wrapper when callers only query predicates. Keep driver errors private inside the crate.
- **Complete context, rendered once:** preserve both ends of a broken relation (e.g., entry ID and missing target) and carry outer context (file path, operation) alongside inner location (line, field). Let `Error::source()` own the underlying cause and omit it from outer `Display` so reporters walking the chain render each cause once. Use `#[error(transparent)]` only when adding zero context, and construct contextual variants explicitly instead of blanket `#[from]` conversions that hide which operation failed.
- **Recoverable payloads.** Return the original input without copying. When callers match on the remedy, variants can carry the input directly. When callers recover it independently of the reason, an accessor such as `into_payload(self)` lets them do so in one place. Redact `Debug` without requiring `T: Debug`.
- **Full-chain redaction:** exclude secrets, PII, and raw untrusted values from `Display`, `Debug`, panic hooks, and every inner `Error::source()` (including third-party parser errors).

## Examples

### Validate Before Copying and Precise Captures (`use<...>`)

**Counterexample.** Parsing allocates before checking validity, and `reached` hides state consumption.

```rust
use std::str::FromStr;

#[derive(Clone, Debug, PartialEq, Eq)]
struct TenantId(String);

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct InvalidTenantId;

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

Validate borrowed input before allocating, name consuming transitions explicitly, and use Edition 2024 `use<'rows, 'text>` so callers can drop or reuse `prefix` while iterating:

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

fn matching_lines<'rows, 'text>(
    lines: &'rows [&'text str],
    prefix: &str,
) -> impl Iterator<Item = &'text str> + use<'rows, 'text> {
    let owned_prefix = prefix.to_owned();
    lines
        .iter()
        .copied()
        .filter(move |line| line.starts_with(&owned_prefix))
}
```

### Broken Relations and Single Cause Rendering

**Counterexample.** A free-form reason string hides the broken relation, and `Display` prints the `io::Error` that `source()` already exposes.

```rust
use std::error::Error;
use std::fmt;

#[derive(Debug)]
enum RoutingError {
    Invalid { id: String, reason: &'static str },
    Io(std::io::Error),
}

impl fmt::Display for RoutingError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Invalid { id, reason } => write!(f, "invalid entry {id}: {reason}"),
            Self::Io(err) => write!(f, "read routing table: {err}"),
        }
    }
}

impl Error for RoutingError {
    fn source(&self) -> Option<&(dyn Error + 'static)> {
        match self {
            Self::Invalid { .. } => None,
            Self::Io(err) => Some(err),
        }
    }
}
```

Retain both ends of the broken link, the duplicate index, and the file path, leaving the `io::Error` strictly in `source()`:

```rust
use std::error::Error;
use std::fmt;
use std::path::PathBuf;

#[derive(Debug)]
enum RoutingError {
    DuplicateEntry {
        index: usize,
        id: String,
    },
    UnknownTarget {
        entry_id: String,
        missing_target: String,
    },
    ReadFile {
        path: PathBuf,
        source: std::io::Error,
    },
}

impl fmt::Display for RoutingError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::DuplicateEntry { index, id } => {
                write!(f, "duplicate routing entry `{id}` at index {index}")
            }
            Self::UnknownTarget {
                entry_id,
                missing_target,
            } => write!(
                f,
                "routing entry `{entry_id}` references unknown target `{missing_target}`"
            ),
            Self::ReadFile { path, .. } => write!(f, "read routing table {}", path.display()),
        }
    }
}

impl Error for RoutingError {
    fn source(&self) -> Option<&(dyn Error + 'static)> {
        match self {
            Self::ReadFile { source, .. } => Some(source),
            Self::DuplicateEntry { .. } | Self::UnknownTarget { .. } => None,
        }
    }
}
```

Sources: [Rust Edition 2024 Precise Capturing](https://doc.rust-lang.org/edition-guide/rust-2024/rpit-lifetime-capture.html), [Sabrina Jewson, *Modular Errors in Rust*](https://sabrinajewson.org/blog/errors), [Rust API Guidelines](https://rust-lang.github.io/api-guidelines/).
