# Honest Representation, Bounded Decoding, and Call-Site Clarity

Open when defining validated configs, bounded decoders/deserializers, domain newtypes, state enums, diff/composite structs, or function/macro flags.

## Carry proven types; eliminate swappable tuples and `bool` modes (`Correct-but-Flat` → `Tasteful`)

Both versions pass `clippy::pedantic`, but `pub` fields with `validate(&self)` allow unvalidated construction and post-check mutation; same-type tuples (`(u64, u64)`, `(String, String)`) force readers to guess slot order; and `bool` selectors (including macro flags) hide which rule a call chose.

Correct-but-Flat — public fields with `validate(&self)`, tuple key alias, `(T, T)` diff, and magic `bool`:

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

Tasteful — private fields behind a fallible constructor flowing onward, named composite key, named `before`/`after` record, and self-documenting mode:

```rust
use std::num::NonZeroUsize;
use std::time::Duration;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum RetryConfigError {
    ZeroBaseDelay,
    MaxDelayBelowBase,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct RetryConfig {
    max_attempts: NonZeroUsize,
    base_delay: Duration,
    max_delay: Duration,
}

impl RetryConfig {
    const fn try_new(
        max_attempts: NonZeroUsize,
        base_delay: Duration,
        max_delay: Duration,
    ) -> Result<Self, RetryConfigError> {
        if base_delay.is_zero() {
            return Err(RetryConfigError::ZeroBaseDelay);
        }
        if max_delay.as_nanos() < base_delay.as_nanos() {
            return Err(RetryConfigError::MaxDelayBelowBase);
        }
        Ok(Self {
            max_attempts,
            base_delay,
            max_delay,
        })
    }

    const fn max_attempts(&self) -> NonZeroUsize {
        self.max_attempts
    }
}

#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord)]
struct AccountKey {
    tenant: String,
    code: String,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Change<T> {
    before: T,
    after: T,
}

struct PriceDiff {
    changed: Vec<(AccountKey, Change<u64>)>,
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

## Entry-point invariants, bounded decoding, and restraint

- **Bound and reject *before* allocating:** when deserializing untrusted collections with a configured cap, enforce the cap incrementally during decode (e.g. via `DeserializeSeed` / bounded `SeqAccess`) so an oversized payload fails on the first excess element without allocating the entire vector. Keep the wire schema readable — delegate per-element decoding to concise derived structs rather than hand-rolling giant visitors.
- **Strict wire semantics (`omitted != null`, object-only shapes):** pair `TryFrom<Raw>` with `#[serde(try_from = "Raw")]` and `#[serde(deny_unknown_fields)]`; where omitting an optional field differs from sending explicit `null`, reject explicit `null` rather than letting plain `Option<T>` swallow it; where a JSON object is contracted (including internally tagged enums), verify an object shape rather than accepting array encodings. Enforce the same constructors in DB decoders and never discard the constructed type after checking.
- **State-local variants & allowlists:** put state-specific fields inside their enum variant only when states are mutually exclusive; prefer one exhaustive positive allowlist (`is_payable`) over drifting denylists; manually redact secrets/PII in `Debug`.
- **Checked domain math & invisible maintenance:** use `checked_*` on ledgers, quotas, capacities, and deadlines, committing the exact validated result rather than recomputing; keep sweeps and cache eviction observationally invisible.
- **Boundary:** keep `pub` fields on passive DTOs or large input parameter structs validated at construction (binding the validated form inside the owning state); keep ordinary `Option<T>`, immediately destructured pairs (`split_once`), and stored data `bool`s plain; when two modes are always literal and run distinct logic, split into two functions (`is_plain_code`, `is_dotted_code`) instead of an enum; drop redundant aliases/types that prevent no caller mistake, and omit `Default` when no neutral state exists.

Sources: [Alexis King, *Parse, Don't Validate*](https://lexi-lambda.github.io/blog/2019/11/05/parse-don-t-validate/), [Rust API Guidelines (`C-CUSTOM-TYPE`)](https://rust-lang.github.io/api-guidelines/type-safety.html#arguments-convey-meaning-through-types-not-bool-or-option-c-custom-type), [Serde `#[serde(try_from)]`](https://serde.rs/container-attrs.html#serdetry_from--fromtype).
