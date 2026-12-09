# Actionable Error Boundaries Without Double Printing

Open when designing error enums/structs, attaching relational or layered origin context, chaining `Error::source()`, returning rejected payloads, or redacting secrets/PII.

## Variants follow caller reactions; preserve relational & layered context (`Correct-but-Flat` → `Tasteful`)

Both versions pass `clippy::pedantic`, but collapsing distinct remedies into a stringly `(id, &'static str)` variant, dropping the target of a broken reference or the outer file path on decode failure, and interpolating `source` into outer `Display` leave callers guessing and duplicate root causes in log chains.

Correct-but-Flat:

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

Tasteful — distinct remedies are variants carrying **both ends** of broken references and **layered origin context** (entry index, outer path when loading from disk — never raw untrusted input), `Display` stays concise lowercase without trailing punctuation, and `source()` owns the inner cause so chains print once:

```rust
use std::error::Error;
use std::fmt;
use std::path::PathBuf;

#[derive(Debug)]
#[non_exhaustive]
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

## Chain discipline, layered context, and payload recovery

- **Never interpolate `#[source]` into outer `Display`:** boundary renderers walk `Error::source()` (service logs, Problem mappers, error-chain formatters), including in `thiserror` where any field named `source` is wired automatically. Use `#[error(transparent)]` only on pure routing variants; never add `#[from]` for wide `std::io::Error` where `?` discards the path or operation.
- **Preserve outer context across layers:** when `load_from_path` delegates to `load_from_str`, attach the file path to decode/parse failures (not only I/O failures) while keeping inner entry location (`entries[i]` / line) and `source()` intact. When two values conflict (e.g., active vs candidate scope, child vs missing parent), carry both in the error variant rather than a fieldless unit variant or prose string.
- **Public enum vs opaque wrapper; scoping errors by operation:** commit to a public `#[non_exhaustive]` enum when caller reactions are part of the contract; wrap a private `Kind` enum behind query methods when internal taxonomy will evolve. Keep one cohesive error enum per subsystem pipeline, or separate disjoint operation errors (e.g. construction config vs runtime flush) when callers never mix them via `?`. Never leak third-party driver errors (`sqlx::Error`) across crate boundaries.
- **Redaction & payload recovery:** redact secrets, PII, and raw untrusted payloads across `Debug`, `Display`, deserialization errors, and `Error::source()`. Keep stable metric labels on a dedicated `as_str()` method, not `Display`. When a fallible enqueue/send consumes an expensive owned payload (`Bytes`, `Vec<u8>`, batch), return it in the error (`into_payload(self) -> T`) with a manual `Debug` that omits raw payload bytes and avoids a spurious `T: Debug` bound.
- **Boundary:** collapse internal failures that share one caller reaction behind one variant + `source`; omit `source()` on leaf validation errors.

Sources: [Sabrina Jewson, *Modular Errors in Rust*](https://sabrinajewson.org/blog/errors), [BurntSushi, *Error Handling in Rust*](https://blog.burntsushi.net/rust-error-handling/), [Rust API Guidelines (`C-GOOD-ERR`)](https://rust-lang.github.io/api-guidelines/).
