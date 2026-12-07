# Trait Bounds, Sealing, and Static Assertions

Use this reference when generic type definitions over-constrain callers, when deciding whether to seal a trait, or when pinning `Send`, layout, or lifetime contracts at compile time.

## Bounds on `impl`, not on `struct`

Weak — forces `Ord` on construction, storage, and every unrelated method:

```rust
struct BoundedCache<K: Ord, V> {
    entries: Vec<(K, V)>,
}
```

Strong — keeps the type unconstrained and bounds only operations that require `Ord` (implement `Clone`/`Debug` manually or evaluate `educe` if a `#[derive]` adds unneeded bounds on type parameters):

```rust
struct BoundedCache<K, V> {
    entries: Vec<(K, V)>,
}

impl<K, V> BoundedCache<K, V> {
    const fn new() -> Self {
        Self { entries: Vec::new() }
    }
}

impl<K: Ord, V> BoundedCache<K, V> {
    fn sort_keys(&mut self) {
        self.entries.sort_by(|left, right| left.0.cmp(&right.0));
    }
}
```

**When to bound the type:** put a bound on a `struct` when field well-formedness requires it (an associated type like `T::Item` or a field wrapping a bounded inner type), a `Drop` invariant requires it, or the type intentionally encodes a closed domain marker (such as `ScopedPool<R: DbRole>`). Use `T: ?Sized` separately to relax the implicit `Sized` bound when storing unsized targets.

## Public seam idioms: absence, standard traits, and safe evolution

Separate absence from failure on read-only lookups: return `Option<&T>` (or `Result<Option<&T>, E>` when the query itself can fail) rather than `Err(NotFound)`. Put canonical parsing (`FromStr`/`TryFrom`), formatting (`Display`, round-tripping with `FromStr` when both exist), and zero-waste conversions (`TryFrom<Owned>`, `AsRef`, `Borrow`) on the owning domain type itself. Annotate pure constructors, accessors, and queries with `#[must_use]`, and mark public evolving error or command enums `#[non_exhaustive]` while keeping closed internal state-machine enums exhaustive so missing arms fail to compile:

```rust
use std::borrow::Borrow;
use std::collections::BTreeMap;
use std::error::Error;
use std::fmt;
use std::str::FromStr;

#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord, Hash)]
struct Key(String);

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
#[non_exhaustive]
enum KeyError {
    Empty,
}

impl fmt::Display for KeyError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Empty => f.write_str("key must not be empty"),
        }
    }
}

impl Error for KeyError {}

impl Key {
    #[must_use]
    fn as_str(&self) -> &str {
        &self.0
    }
}

impl AsRef<str> for Key {
    fn as_ref(&self) -> &str {
        &self.0
    }
}

impl Borrow<str> for Key {
    fn borrow(&self) -> &str {
        &self.0
    }
}

impl fmt::Display for Key {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.0)
    }
}

impl TryFrom<String> for Key {
    type Error = KeyError;

    fn try_from(value: String) -> Result<Self, Self::Error> {
        if value.is_empty() {
            return Err(KeyError::Empty);
        }
        Ok(Self(value))
    }
}

impl FromStr for Key {
    type Err = KeyError;

    fn from_str(s: &str) -> Result<Self, Self::Err> {
        Self::try_from(s.to_owned())
    }
}

struct Registry(BTreeMap<Key, u64>);

impl Registry {
    #[must_use]
    fn lookup(&self, key: &str) -> Option<u64> {
        self.0.get(key).copied()
    }
}
```

## Sealed traits, `const` assertions, and Edition 2024 `use<..>`

Seal a trait only to protect a closed protocol invariant (for example transaction isolation or row-level scope modes). Prefer `std::borrow::Borrow<T>`, `AsRef<T>`, or an inherent method whenever standard conversion semantics suffice. Pin critical `Send`/`Sync` and size guarantees with `const` assertions, and use Edition 2024 `use<..>` precise capturing when an `impl Iterator` return does not borrow a second parameter:

```rust
mod sealed {
    pub trait Sealed {}
}

pub trait TxMode: sealed::Sealed {
    const READ_ONLY: bool;
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct ReadOnly;
impl sealed::Sealed for ReadOnly {}
impl TxMode for ReadOnly {
    const READ_ONLY: bool = true;
}

struct ClientHandle {
    endpoint: String,
}

const _: () = {
    const fn assert_send_sync<T: Send + Sync>() {}
    assert_send_sync::<ClientHandle>();
    assert!(size_of::<ClientHandle>() <= 64);
};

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

**When to stay plain:** omit sealed traits for internal-only modules where a `pub(crate)` enum already closes the set of variants, and omit `const` size assertions on types whose layout is not performance- or ABI-sensitive.

Sources: [Rust API Guidelines (`C-STRUCT-BOUNDS`, `C-SEALED`, `C-DEBUG`)](https://rust-lang.github.io/api-guidelines/), [Jon Gjengset, *Rust for Rustaceans* (Ch. 2–3)](https://nostarch.com/rust-rustaceans), and [Rust Edition 2024 Precise Capturing](https://doc.rust-lang.org/edition-guide/rust-2024/rpit-lifetime-capture.html).
