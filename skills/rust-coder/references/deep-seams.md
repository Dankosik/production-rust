# Deep Seams, Protocol Coherence, and Visible Effects

Open when writing a coordination/async loop, barrier or shutdown protocol, branching state transitions, combinator chains, or brownfield multi-path updates.

## Protocol coherence, state owners, and Sans-I/O cores

- **Deep modules, Deletion Test & Design It Twice:** hide substantial behavior and proven invariants behind a narrow, stable seam; delete any wrapper, trait, or helper whose removal makes complexity disappear rather than scatter; on irreversible seams (schemas, public wire contracts, recovery protocols), contrast meaningfully different designs on depth, locality, and cancellation semantics before committing.
- **Model the unit of work and its lifecycle cleanly:** keep a work item/batch's payload, accounting charge, and retry state together in one struct rather than parallel vectors or counts; express lifecycle transitions as one explicit enum (`Open | Draining { deadline }`, `Idle | InFlight | Retry(item)`, `Running(handle) | Finished(outcome)`) instead of coordinated `bool` + `Option` fields.
- **One lock scope for decision + transition; starvation-free barriers:** check deadlines, shutdown flags, and eligibility inside the **same** lock scope that claims or mutates state (never test a deadline outside the lock and act inside it). Give overlapping flush/sync callers fixed monotonic targets (e.g., sequence/watermark IDs) so later arrivals can never starve an earlier caller; prefer O(1) watermark/flag updates inside mutexes over O(N) scans or allocations; on forced shutdown timeout, join in-flight workers and record their actual outcomes before cancelling remaining queued work; on `Drop` of a coordinator handle, seal with an immediate deadline rather than keeping an old long drain window.
- **Separate protocol from state-transition owners:** keep top-level coordination loops readable as a short decision sequence (*validate → decide → act/wait outside locks*), moving cohesive transitions and paired creation/cleanup onto the owning type and unifying shared sibling lifecycles behind one helper. Push precondition `if`s up and loops down.
- **Sans-I/O pure core:** pass `now: Instant` (or elapsed `Duration`) directly instead of inventing a `Clock` trait; stay direct whenever there is no branching state machine earning independent unit tests.

## Countable writes, flat exits, and exhaustive matches (`Correct-but-Flat` → `Tasteful`)

Both versions pass `clippy::pedantic`, but duplicating a write across branches, hiding a mutation inside `.and_then()`/`.map()`, and collapsing two remaining variants of a wide public enum under `_ =>` obscure how often state changes and silence compiler checks on future variants.

Correct-but-Flat:

```rust
#[derive(Clone, Copy)]
enum Priority {
    Normal,
    Expedited,
}

#[derive(Clone, Copy)]
enum JobError {
    Rejected,
    Failed,
    Panicked,
    Cancelled,
}

struct Counters {
    failed: u64,
    panicked: u64,
    cancelled: u64,
}

fn push_priority(priority: Priority, out: &mut Vec<&'static str>) {
    match priority {
        Priority::Normal => out.push("normal"),
        Priority::Expedited => out.push("expedited"),
    }
}

fn record_term(candidate: Option<&str>, used: &mut Vec<u32>) -> Option<u32> {
    candidate.and_then(|text| {
        let term = text.parse::<u32>().ok()?;
        used.push(term);
        Some(term)
    })
}

fn count_job_error(err: JobError, counters: &mut Counters) {
    match err {
        JobError::Failed => counters.failed += 1,
        JobError::Panicked => counters.panicked += 1,
        _ => counters.cancelled += 1,
    }
}
```

Tasteful — branches compute a value for **one** write, `let ... else` exits before mutating at outer indent, and the internal failure enum is matched exhaustively:

```rust
#[derive(Clone, Copy)]
enum Priority {
    Normal,
    Expedited,
}

#[derive(Clone, Copy)]
enum RunFailure {
    Failed,
    Panicked,
    Cancelled,
}

struct Counters {
    failed: u64,
    panicked: u64,
    cancelled: u64,
}

fn push_priority(priority: Priority, out: &mut Vec<&'static str>) {
    let label = match priority {
        Priority::Normal => "normal",
        Priority::Expedited => "expedited",
    };

    out.push(label);
}

fn record_term(candidate: Option<&str>, used: &mut Vec<u32>) -> Option<u32> {
    let text = candidate?;
    let Ok(term) = text.parse::<u32>() else {
        return None;
    };

    used.push(term);
    Some(term)
}

fn count_run_failure(err: RunFailure, counters: &mut Counters) {
    match err {
        RunFailure::Failed => counters.failed += 1,
        RunFailure::Panicked => counters.panicked += 1,
        RunFailure::Cancelled => counters.cancelled += 1,
    }
}
```

## Loops, combinators, and boundaries

- Prefer a plain `for` loop with `?` whenever a loop carries side effects, updates two outputs, or juggles `Option` and `Result` (`filter_map` juggling `Err`/`Ok(None)`/`Ok(Some)` hurts reading).
- Reject multi-line `map_or_else` closures (reversed branch order, hidden seam); use `if let ... else` or `match`. Keep 1-step pure transforms on a value in hand (`opt.filter(pred)`, `opt.map(f)`, `opt.map_or(default, f)`) plain, with state writes on their own line afterward.
- Never hide happy-path publication inside `Drop`, and never wrap an already-present value in `Option` just to `.take()` it inside a closure when you can move it directly. Keep `_ =>` for foreign or numeric types only.

Sources: [John Ousterhout, *A Philosophy of Software Design*](https://web.stanford.edu/~ouster/cgi-bin/book.php), [matklad, *Push Ifs Up and Fors Down*](https://matklad.github.io/2023/11/15/push-ifs-up-and-fors-down.html), [Thomas Eizinger, *sans-IO in Rust*](https://www.firezone.dev/blog/sans-io).
