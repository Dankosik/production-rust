# Boundary Types, Parsing, and State Honesty

**Parse, don't validate:** convert untrusted input once into an opaque type with private fields and getters (`const fn` where compatible) so illegal states cannot exist past the boundary. Route wire decoders (`serde`) and DB decoders through the same validated constructor.

## Construction and Bounds

- **Bound before allocating:** enforce collection and payload limits incrementally during streaming deserialization (custom `serde::de::Visitor`) so the first excess element is rejected before allocating an unbounded `Vec<T>`. Reuse derived element decoders inside the visitor.
- **Close wire shapes:** apply `#[serde(deny_unknown_fields)]` on closed request/config shapes (without `#[serde(flatten)]`) and reject non-object inputs where required.
- **Omission vs explicit `null`:** on partial updates (`PATCH`), distinguish omitted fields from explicit `null` using a tri-state enum (`Missing` / `Null` / `Value(T)`) or `Option<Option<T>>`.
- **Consume the checked value:** bind limits to the state they govern and commit the exact validated result to ledgers, quotas, capacities, and deadlines (preventing TOCTOU drift). Protect cross-field relationships against post-construction mutation.
- **Wrap secrets privately:** encapsulate sensitive values in dedicated types with redacted `fmt::Debug` and constant-time comparison.

## Clear Call Sites and State Modeling

- **Make roles explicit at call sites:** use named enums for behavioral modes (or distinct operations for fixed modes), and named struct fields for swappable same-type pairs or groups of four or more coupled settings. Keep passive input structs, ordinary `Option`s, stored flags, and immediately unpacked heterogeneous pairs plain.
- **State on variants:** attach phase-specific fields directly to their enum variant (`Running(Handle)` / `Finished(Outcome)`). Represent mutually exclusive per-key transitions in one map (`Map<K, Change<V>>`) rather than parallel `added`/`removed` collections that can contradict each other.
- **Deterministic order:** use `BTreeMap` / `BTreeSet` (or sorted vectors) when snapshot, diff, or wire iteration order matters (`IndexMap` only when insertion/removal history is part of the contract). Include `is_empty()` on custom containers and diff types.
- **Exhaustive closed decisions:** express eligibility with one positive exhaustive allowlist and `match` closed outcome enums exhaustively wherever a future variant requires an explicit accounting, retry, or recovery decision.

## Example: Constructor Invariants and Explicit Roles

**Counterexample.** After `validate`, a caller can still mutate `base_delay` to zero; a tuple key, raw price pair, and `bool` mode leave call sites ambiguous.

```rust
use std::time::Duration;

type AccountKey = (String, String);

#[derive(Clone, Copy, Debug)]
struct RetryConfig {
    pub max_attempts: usize,
    pub base_delay: Duration,
    pub max_delay: Duration,
}

impl RetryConfig {
    fn validate(&self) -> Result<(), &'static str> {
        if self.max_attempts == 0 || self.base_delay.is_zero() || self.max_delay < self.base_delay {
            return Err("invalid retry config");
        }
        Ok(())
    }
}

struct PriceDiff {
    changed: Vec<(AccountKey, (u64, u64))>,
}

fn check_code(raw: &str, allow_dot: bool) -> bool {
    !raw.is_empty() && raw.bytes().all(|b| b.is_ascii_lowercase() || (allow_dot && b == b'.'))
}
```

Keep the validated wrapper inside a private module so only `try_new` constructs it (comparing exact nanoseconds only when `const fn` is required; at runtime prefer `max_delay < base_delay`), and name swappable pairs and behavioral modes explicitly:

```rust
use std::num::NonZeroUsize;
use std::time::Duration;

#[derive(Clone, Copy, Debug)]
struct RetrySettings {
    max_attempts: NonZeroUsize,
    base_delay: Duration,
    max_delay: Duration,
}

mod retry {
    use super::RetrySettings;

    #[derive(Clone, Copy, Debug)]
    pub(super) struct RetryConfig(RetrySettings);

    #[derive(Clone, Copy, Debug, PartialEq, Eq)]
    pub(super) enum RetryConfigError {
        ZeroBaseDelay,
        MaxDelayBelowBase,
    }

    impl RetryConfig {
        pub(super) const fn try_new(settings: RetrySettings) -> Result<Self, RetryConfigError> {
            if settings.base_delay.is_zero() {
                return Err(RetryConfigError::ZeroBaseDelay);
            }
            if settings.max_delay.as_nanos() < settings.base_delay.as_nanos() {
                return Err(RetryConfigError::MaxDelayBelowBase);
            }
            Ok(Self(settings))
        }

        pub(super) const fn settings(&self) -> &RetrySettings {
            &self.0
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
struct AccountKey {
    tenant: String,
    code: String,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct PriceChange {
    before: u64,
    after: u64,
}

struct PriceDiff {
    changed: Vec<(AccountKey, PriceChange)>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum CodeGrammar {
    Plain,
    Dotted,
}

fn is_valid_code(raw: &str, grammar: CodeGrammar) -> bool {
    if raw.is_empty() {
        return false;
    }
    match grammar {
        CodeGrammar::Plain => raw.bytes().all(|b| b.is_ascii_lowercase()),
        CodeGrammar::Dotted => raw.bytes().all(|b| b.is_ascii_lowercase() || b == b'.'),
    }
}
```

Sources: [Alexis King, *Parse, Don't Validate*](https://lexi-lambda.github.io/blog/2019/11/05/parse-don-t-validate/), [Rust API Guidelines (`C-CUSTOM-TYPE`)](https://rust-lang.github.io/api-guidelines/type-safety.html#arguments-convey-meaning-through-types-not-bool-or-option-c-custom-type), [Serde `#[serde(try_from)]`](https://serde.rs/container-attrs.html#serdetry_from--fromtype).
