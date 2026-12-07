# Error Chains Without Double Rendering or Lost Ownership

Use this reference when designing typed error enums or structs, chaining upstream `Error::source()` causes, or returning rejected owned payloads from fallible operations.

## Do not interpolate `#[source]` into `Display`

When a boundary renderer walks `Error::source()` (such as structured service logs, HTTP error mappers, or error-chain formatters), interpolating the inner error into the outer `Display` (for example `#[error("read config {path}: {source}")]`) duplicates the root cause at every layer. Keep each layer's `Display` limited to its own context, preserve typed inner errors in `#[source]` / `source()` rather than flattening them into opaque `String` fields, own the crate's public error boundary with typed `#[non_exhaustive]` variants instead of leaking third-party errors (such as driver errors) directly or collapsing matchable causes into `&'static str`, and never implement `#[from]` on a wide `std::io::Error` where `?` drops the path or operation name.

In `thiserror` 2.x, use `#[error(transparent)]` on pure routing variants that add no context so `Display` and `source()` forward directly. On ordinary derived variants and structs, `thiserror` implicitly treats any field named `source` as `Error::source()` even without `#[source]`/`#[from]`, so interpolating `{source}` inside `#[error("...")]` silently duplicates the cause whenever callers walk the chain.

Weak — embeds the underlying `io::Error` text inside `Display` while also returning it from `source()`:

```rust
use std::error::Error;
use std::fmt;
use std::path::PathBuf;

#[derive(Debug)]
struct DuplicateReadError {
    path: PathBuf,
    source: std::io::Error,
}

impl fmt::Display for DuplicateReadError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "failed to read {}: {}", self.path.display(), self.source)
    }
}

impl Error for DuplicateReadError {
    fn source(&self) -> Option<&(dyn Error + 'static)> {
        Some(&self.source)
    }
}
```

Strong — attaches operation context in `Display`, exposes the cause solely through `source()`, and scopes the error to the specific operation:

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

When a fallible send or encode takes ownership of an expensive payload (`Vec<u8>`, batch, or message), return the unconsumed payload inside the error so callers can retry or inspect without re-allocating. Implement `Debug` manually (omitting the payload to avoid leaking PII or large buffers and avoiding a spurious `T: Debug` bound on the impl) alongside `Display` and `Error` so the error integrates cleanly with error-chain loggers:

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

**When to stay plain:** if a standalone CLI prints only `{err}` without walking `source()`, format the cause explicitly at the printing boundary rather than duplicating it inside library `Display` impls; skip payload recovery on cheap `Copy` or borrowed inputs.

Sources: [Sabrina Jewson, *Modular Errors in Rust*](https://sabrinajewson.org/blog/errors), [BurntSushi, *Error Handling in Rust*](https://blog.burntsushi.net/rust-error-handling/), [Rust API Guidelines (`C-INTERMEDIATE`)](https://rust-lang.github.io/api-guidelines/flexibility.html#functions-expose-intermediate-results-to-avoid-duplicate-work-c-intermediate), and [`C-GOOD-ERR`](https://rust-lang.github.io/api-guidelines/interoperability.html#error-types-are-meaningful-and-well-behaved-c-good-err).
