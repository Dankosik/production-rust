# Deep Modules, Pushing Branches Up, and Sans-I/O Cores

Use this reference before designing a non-trivial mechanism, public module seam, or state machine — especially when callers risk coordinating multi-step ceremony, when helpers grow `Option`/mode branches deep inside the call tree, or when testing timeouts and retries tempts introducing a mock `Clock` trait.

## Deep-module vocabulary and pre-code design

Use these terms consistently when designing and reviewing seams:

- **Deep module:** substantial behavior and proven invariants hidden behind a narrow, stable interface.
- **Interface:** everything a caller must know — not just function signatures, but invariants, required call ordering, failure modes, cancellation behavior, and recovery guarantees.
- **Seam:** where a module's interface lives and where behavioral tests verify it. Extend the highest existing seam until a new seam earns its keep via the Deletion Test, independent reason to change, or a dependency wall.
- **Adapter:** a concrete implementation behind a seam (a role, not a size). One production adapter is justified on a real dependency-direction boundary (for example keeping a pure domain crate free of transport or database drivers), not merely to enable a unit-test mock.
- **Leverage & Locality:** depth gives callers maximum capability per unit of interface complexity (`leverage`), and gives maintainers concentration of edits, bugs, and proofs under one owner (`locality`).
- **Deletion Test:** imagine deleting a module, trait, config key, wrapper, or stored token. If complexity disappears, it is a pass-through wrapper — delete it. If complexity scatters across callers or breaks a dependency wall, the boundary is justified.
- **Native-First & prior art:** for solved mechanisms (parsers, batch writers, codecs, pools, rate limiters, sandboxes), investigate `std`, existing crate dependencies, and mature production designs before inventing custom plumbing.
- **Design It Twice on irreversible seams:** on database schemas, public wire contracts, recovery protocols, or cross-crate seams, contrast meaningfully different designs on **depth**, **locality**, and failure/cancellation semantics before committing to the first working shape.
- **Neither code-golf nor ceremony:** write for a human engineer reviewing line by line and debugging production six months later. Conciseness comes from fewer entities, branches, and duplicated rules — never from cryptic one-letter identifiers or side effects tucked inside boolean guards. Production-grade quality comes from proven failure and cancellation invariants — never from boilerplate wrappers, custom utilities over ready crates, or dead plumbing such as an unlistened `CancellationToken`.

## Push `if`s up and `for`s down

Weak — pushes mode checks and optional inputs down into a leaf helper, multiplying branches and forcing callers to guess preconditions:

```rust
struct DiscountInput {
    price_cents: i64,
    percent: Option<u8>,
    apply_discount: bool,
}

fn maybe_apply_discount(input: &DiscountInput) -> i64 {
    if !input.apply_discount {
        return input.price_cents;
    }
    let Some(percent) = input.percent else {
        return input.price_cents;
    };
    let clamped = i64::from(percent.min(100));
    let delta =
        (input.price_cents / 100) * clamped + ((input.price_cents % 100) * clamped) / 100;
    input.price_cents.saturating_sub(delta)
}
```

Strong — validates both inputs once at the boundary (`DiscountPercent` and `NonNegativeCents`) so the inner batch runs straight-line, atomically, and infallibly with overflow-free exact minor-unit division (truncating discount toward zero; for fallible billing math such as tax or markup addition, return a typed `Result` instead of silently skipping):

```rust
#[derive(Clone, Copy)]
struct NonNegativeCents(i64);

impl NonNegativeCents {
    const fn try_new(cents: i64) -> Option<Self> {
        if cents >= 0 {
            Some(Self(cents))
        } else {
            None
        }
    }

    const fn get(self) -> i64 {
        self.0
    }
}

#[derive(Clone, Copy)]
struct DiscountPercent(u8);

impl DiscountPercent {
    const fn try_new(percent: u8) -> Option<Self> {
        if percent <= 100 {
            Some(Self(percent))
        } else {
            None
        }
    }

    fn apply_all(self, prices: &mut [NonNegativeCents]) {
        let pct = i64::from(self.0);
        for price in prices {
            let delta = (price.0 / 100) * pct + ((price.0 % 100) * pct) / 100;
            price.0 -= delta;
        }
    }
}
```

## Sans-I/O pure core instead of `Clock` traits or mocks

Keep transition rules synchronous and pure by passing `now: Instant` (or elapsed `Duration`) directly as an argument, letting the thin I/O shell drive real sockets and timers:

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
            if let Some(next_allowed) = now.checked_add(self.backoff) {
                self.next_allowed = next_allowed;
            } else {
                self.remaining = 0;
            }
        }
        RetryDecision::AttemptNow
    }
}
```

**When to stay plain:** keep I/O and control flow together in a short single-purpose handler when there is no branching state machine to test independently; never introduce a trait or wrapper merely to mimic Sans-I/O ceremony.

Sources: [John Ousterhout, *A Philosophy of Software Design*](https://web.stanford.edu/~ouster/cgi-bin/book.php), [matklad, *Push Ifs Up and Fors Down*](https://matklad.github.io/2023/11/15/push-ifs-up-and-fors-down.html), and [Thomas Eizinger, *sans-IO in Rust*](https://www.firezone.dev/blog/sans-io).
