# Trait Bounds, Sealing, and Static Assertions

Use this reference when generic type definitions over-constrain callers, when deciding which traits a public type actually needs, when sealing a trait, or when pinning `Send`/layout/lifetime contracts.

## Bounds on `impl`, not on `struct`

Keep generic types unconstrained and place operation-only bounds on `impl` blocks (implement `Clone`/`Debug` manually or evaluate `educe` if `#[derive]` adds spurious bounds on `T`):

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

**When to bound the type:** put a bound on a `struct` only when field well-formedness requires it (e.g., `T::Item`), `Drop` requires it, or the type intentionally encodes a closed domain marker (such as `ScopedPool<R: DbRole>`).

## Consumer-driven public traits and absence

Separate absence from failure on read-only lookups (`Option<&T>` or `Result<Option<&T>, E>` instead of `Err(NotFound)`). Implement `Debug` on every public non-sensitive type (so downstream wrappers can `#[derive(Debug)]`), annotate pure getters/constructors `#[must_use]`, and mark public evolving error/command enums `#[non_exhaustive]` (keeping closed internal state enums exhaustive). Add `Borrow<str>`, `AsRef<str>`, `Display`, `FromStr`, or `TryFrom<String>` **when a caller needs that specific semantic** (and when `Display` is the canonical text form alongside `FromStr`, ensure formatting round-trips); when several validated string newtypes share the same conversions, factor them with a compact local macro instead of repeating 60-line impl blocks per type:

```rust
use std::borrow::Borrow;
use std::collections::BTreeMap;

#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord, Hash)]
struct Key(String);

impl Borrow<str> for Key {
    fn borrow(&self) -> &str {
        &self.0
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

Seal a trait only to protect a closed protocol invariant (such as transaction isolation or RLS scope modes). Pin critical `Send`/`Sync` and ABI/hot layout guarantees with `const` assertions, and use Edition 2024 `use<..>` precise capturing when an `impl Iterator` return excludes an unborrowed lifetime:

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

**When to stay plain:** omit sealed traits when a `pub(crate)` enum already closes the set, and omit `const` size assertions on types whose layout is not performance- or ABI-sensitive.

Sources: [Rust API Guidelines (`C-STRUCT-BOUNDS`, `C-SEALED`, `C-DEBUG`)](https://rust-lang.github.io/api-guidelines/), [Jon Gjengset, *Rust for Rustaceans* (Ch. 2–3)](https://nostarch.com/rust-rustaceans), and [Rust Edition 2024 Precise Capturing](https://doc.rust-lang.org/edition-guide/rust-2024/rpit-lifetime-capture.html).
