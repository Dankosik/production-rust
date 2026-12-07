# Deep Modules, Pushing Branches Up, and Sans-I/O Cores

Use this reference before designing a non-trivial mechanism, public module seam, or state machine — especially when callers coordinate multi-step ceremony, when helpers grow `Option`/mode branches deep inside the call tree, or when testing timeouts/retries tempts adding a mock `Clock` trait.

## Deep-module vocabulary and pre-code design

- **Deep module:** substantial behavior and proven invariants hidden behind a narrow, stable interface.
- **Interface:** everything a caller must know — signatures, invariants, call ordering, failure modes, cancellation behavior, and recovery guarantees.
- **Seam:** where a module's interface lives and where behavioral tests verify it. Extend the highest existing seam until a new seam earns its keep via the Deletion Test, an independent reason to change, or a dependency wall.
- **Adapter:** a concrete implementation behind a seam. One production adapter is justified on a real dependency-direction wall (keeping pure domain logic free of transport or database drivers), never merely to enable a unit-test mock.
- **Leverage & Locality:** depth gives callers maximum capability per unit of interface complexity (`leverage`), and concentrates edits, bugs, and proofs under one owner (`locality`).
- **Deletion Test:** imagine deleting a module, trait, config key, wrapper, or stored token. If complexity disappears, it is a pass-through wrapper — delete it. If complexity scatters across callers or breaks a dependency wall, the boundary is justified.
- **Native-First & Design It Twice:** check `std`, existing crate dependencies, and mature production designs before authoring custom plumbing; on irreversible seams (schemas, public wire contracts, recovery protocols), contrast meaningfully different designs on **depth**, **locality**, and failure/cancellation semantics before committing.
- **Neither code-golf nor ceremony (human reading):** humans scan visually in chunks and hold only a few concepts in working memory at once, so an engineer opening one operation cold during an incident should see its inputs, invariants, state changes, and failure exits on a single screen. Make modes, ownership, and side effects immediately visible at the call site: conciseness comes from fewer entities, branches, and duplicated rules — never from squeezed typography, single-letter domain locals, positional tuples, or mutations hidden inside boolean guards or combinator chains; production quality comes from proven failure/cancellation invariants — never from pass-through DTO/wrapper boilerplate over the existing stack.

## Push `if`s up and `for`s down

Validate preconditions and branch on modes once at the caller boundary (`NonNegativeCents`, `DiscountPercent`, `MutationKind`) so inner helpers and batches run straight-line without re-checking flags or repeating error branches. Unify sibling operations that share invariants (`PUT`/`DELETE`, `recover`/`scan`) behind one parameterized pipeline rather than copy-pasted flows that drift.

## Sans-I/O pure core instead of `Clock` traits or mocks

Keep branching transition rules synchronous and pure by passing `now: Instant` (or elapsed `Duration`) directly as an argument, letting the thin I/O shell drive real sockets and timers:

```rust
use std::time::{Duration, Instant};

#[derive(Debug, PartialEq, Eq)]
enum RetryDecision {
    AttemptNow,
    WaitUntil(Instant),
    Exhausted,
}

struct RetryBudget {
    remaining: u8,
    backoff: Duration,
    next_allowed: Instant,
}

impl RetryBudget {
    const fn new(max_attempts: u8, backoff: Duration, now: Instant) -> Self {
        Self {
            remaining: max_attempts,
            backoff,
            next_allowed: now,
        }
    }

    fn poll(&mut self, now: Instant) -> RetryDecision {
        if self.remaining == 0 {
            return RetryDecision::Exhausted;
        }
        if now < self.next_allowed {
            return RetryDecision::WaitUntil(self.next_allowed);
        }
        self.remaining -= 1;
        if self.remaining > 0 {
            match now.checked_add(self.backoff) {
                Some(next_allowed) => self.next_allowed = next_allowed,
                None => self.remaining = 0,
            }
        }
        RetryDecision::AttemptNow
    }
}
```

## Flat `let ... else` and visible effects (`Correct-but-Flat` → `Tasteful`)

Both versions pass `clippy::pedantic`, but chaining multiple rejection steps or mutating state inside `.and_then()` forces readers to trace closures backwards to learn when a guard fails or a side effect commits.

Correct-but-Flat — collapses distinct header checks into a combinator chain and tucks `used.push(span)` inside `.and_then()`:

```rust
fn parse_bearer_token(header: Option<&str>) -> Option<&str> {
    header
        .and_then(|value| value.split_once(' '))
        .filter(|(scheme, _)| scheme.eq_ignore_ascii_case("Bearer"))
        .map(|(_, token)| token.trim())
        .filter(|token| !token.is_empty())
}

fn consume_term(candidate: Option<(usize, &str)>, used: &mut Vec<usize>) -> Option<u32> {
    candidate.and_then(|(span, text)| {
        let term = text.parse::<u32>().ok()?;
        used.push(span);
        Some(term)
    })
}
```

Tasteful — reads top-to-bottom with calm early exits and puts the mutation directly beside the condition that commits it:

```rust
fn parse_bearer_token(header: Option<&str>) -> Option<&str> {
    let (scheme, raw_token) = header?.split_once(' ')?;
    if !scheme.eq_ignore_ascii_case("Bearer") {
        return None;
    }
    let token = raw_token.trim();
    if token.is_empty() {
        return None;
    }
    Some(token)
}

fn consume_term(candidate: Option<(usize, &str)>, used: &mut Vec<usize>) -> Option<u32> {
    let (span, text) = candidate?;
    let Ok(term) = text.parse::<u32>() else {
        return None;
    };
    used.push(span);
    Some(term)
}
```

**When to stay plain:** keep I/O and control flow together in one direct handler whenever there is no branching state machine earning independent unit tests; keep short 1–2 step pure transforms (`opt.map(f)`) plain instead of expanding them into boilerplate `match` blocks; never add a trait, wrapper, or Sans-I/O ceremony layer when nothing varies.

Sources: [John Ousterhout, *A Philosophy of Software Design*](https://web.stanford.edu/~ouster/cgi-bin/book.php), [matklad, *Push Ifs Up and Fors Down*](https://matklad.github.io/2023/11/15/push-ifs-up-and-fors-down.html), and [Thomas Eizinger, *sans-IO in Rust*](https://www.firezone.dev/blog/sans-io).
