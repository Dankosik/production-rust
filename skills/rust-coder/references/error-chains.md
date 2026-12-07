# Error Chains Without Double Rendering or Lost Ownership

Use this reference when designing typed error enums/structs, chaining upstream `Error::source()` causes, or returning rejected owned payloads from fallible operations.

## Do not interpolate `#[source]` into `Display`

Boundary renderers walk `Error::source()` (service logs, Problem mappers, error-chain formatters), so interpolating `{source}` into the outer `Display` (`#[error("read config {path}: {source}")]`) duplicates the root cause at every layer — including in `thiserror`, where any field named `source` is implicitly wired as `Error::source()` even without `#[source]`/`#[from]`. Keep each layer's `Display` limited to its own context, preserve typed inner causes in `#[source]` / `source()` rather than flattening them into `String`, own the crate's public error boundary with typed `#[non_exhaustive]` variants instead of leaking third-party driver errors directly or collapsing matchable causes into `&'static str`, use `#[error(transparent)]` on pure routing variants that add no context, and never implement `#[from]` on a wide `std::io::Error` where `?` drops the path or operation:

```rust
use std::error::Error;
use std::fmt;
use std::path::PathBuf;

#[derive(Debug)]
struct ReadConfigError {
    path: PathBuf,
    source: std::io::Error,
}

impl fmt::Display for ReadConfigError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "read config file {}", self.path.display())
    }
}

impl Error for ReadConfigError {
    fn source(&self) -> Option<&(dyn Error + 'static)> {
        Some(&self.source)
    }
}
```

## Return expensive consumed payloads on `Err`

When a fallible send or encode takes ownership of an expensive payload (`Vec<u8>`, batch, or message), return it inside the error so callers can retry without re-allocating. Implement `Debug` manually (redacting the payload and avoiding a spurious `T: Debug` bound) alongside `Display` and `Error`:

```rust
use std::error::Error;
use std::fmt;

#[derive(PartialEq, Eq)]
struct QueueFullError<T> {
    payload: T,
    capacity: usize,
}

impl<T> QueueFullError<T> {
    fn into_payload(self) -> T {
        self.payload
    }
}

impl<T> fmt::Debug for QueueFullError<T> {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("QueueFullError")
            .field("capacity", &self.capacity)
            .finish_non_exhaustive()
    }
}

impl<T> fmt::Display for QueueFullError<T> {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "queue is full (capacity {})", self.capacity)
    }
}

impl<T> Error for QueueFullError<T> {}
```

## Diagnostic `C-GOOD-ERR` messages without erasure (`Correct-but-Flat` → `Tasteful`)

Both versions pass `clippy::pedantic`, but formatting raw PascalCase Rust type names (`"invalid TenantId"`), cramping `Display` into bare metric tokens (`"body_limit"`), or collapsing operational failures into a unit struct strips the context an on-call engineer needs. Distinguish library diagnostics (concise, lowercase, no trailing punctuation, naming the violated rule or operation without echoing untrusted input) from HTTP/wire boundaries where intentional coarsening protects callers. Keep stable metric labels on a dedicated `as_str()` method rather than `Display`.

Correct-but-Flat — formats an arbitrary `&'static str` and discards the underlying operational error:

```rust
use std::error::Error;
use std::fmt;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Invalid(&'static str);

impl fmt::Display for Invalid {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "invalid {}", self.0)
    }
}

impl Error for Invalid {}

#[derive(Debug)]
struct OpenError;

impl fmt::Display for OpenError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("open failed")
    }
}

impl Error for OpenError {}
```

Tasteful — groups related validation failures into one cohesive error enum with clear rule messages (no per-field error explosion, no synthetic `source`) and preserves the safe inner cause on operational errors without duplicating it in outer `Display`:

```rust
use std::error::Error;
use std::fmt;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
#[non_exhaustive]
enum ConfigError {
    EmptyTenantId,
    InvalidTenantIdCharacter,
}

impl fmt::Display for ConfigError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::EmptyTenantId => f.write_str("tenant id must not be empty"),
            Self::InvalidTenantIdCharacter => {
                f.write_str("tenant id must contain only lowercase ASCII letters")
            }
        }
    }
}

impl Error for ConfigError {}

#[derive(Debug)]
struct OpenStoreError {
    source: std::io::Error,
}

impl fmt::Display for OpenStoreError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("open subscription store")
    }
}

impl Error for OpenStoreError {
    fn source(&self) -> Option<&(dyn Error + 'static)> {
        Some(&self.source)
    }
}
```

**When to stay plain:** prefer one cohesive crate or subsystem error enum over separate micro-error enums per field/newtype (and keep closed outcome/decision enums exhaustive rather than `#[non_exhaustive]`); format the source chain at a standalone CLI's printing boundary rather than duplicating it in library `Display` impls; skip payload recovery on cheap `Copy` or borrowed inputs; omit `source()` on leaf validation errors that have no inner cause.

Sources: [Sabrina Jewson, *Modular Errors in Rust*](https://sabrinajewson.org/blog/errors), [BurntSushi, *Error Handling in Rust*](https://blog.burntsushi.net/rust-error-handling/), and [Rust API Guidelines (`C-INTERMEDIATE`, `C-GOOD-ERR`)](https://rust-lang.github.io/api-guidelines/).
