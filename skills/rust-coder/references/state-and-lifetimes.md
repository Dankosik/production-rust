# Shared State, Locks, Resource Lifetimes, and Visible Effects

For Tokio `select!`, channel permits, pinned timers, singleflight claims, and `spawn_blocking` permit custody, call the Skill tool with `"rust-tokio"`.

## Visible Transitions and Sans-IO

- **Show transition order at the coordinator:** put each state mutation next to the invariant it governs, keeping an operation's payload, quota/accounting charge, and retry state together. When two paths owe different cleanup after a failed handoff, keep that distinction visible instead of merging them behind a flag.
- **Control flow.** Use iterator chains for direct transformations. Prefer an explicit loop when readers need to see which effects run, where work stops, or what survives an early return. A search may stop at the first match. A broadcast may still owe every recipient a call.
- **Explicit effects.** Keep required calls and writes out of predicates, `.and_then()` chains, and lazy transformations. Write once when ordering permits. Record progress before a later fallible step when earlier effects must remain visible. Never publish success from `Drop`.
- **Sans-IO core:** separate pure state transitions from clocks, RNG, and I/O by passing time/IDs/seeds as parameters when deterministic unit testing matters.

## Lock Hygiene (Single Source of Truth)

- **Recheck under the lock:** validate eligibility, deadlines, capacity, epochs, and shutdown under the same critical section that claims work (preventing TOCTOU drift). Fix barrier or drain targets at creation so new arrivals cannot starve an in-progress barrier.
- **Keep critical sections short and pure:** prepare fallible work before locking; move retired buffers and wakeup channels (`Notify`, `watch`, `oneshot`, `Semaphore::close`) out of the critical section and drop/wake them **after unlocking**.
- **Edition 2024 scrutinee drop order:** temporary lifetime extension in an [`if let` / `match` scrutinee](https://doc.rust-lang.org/edition-guide/rust-2024/temporary-if-let-scope.html) can hold a temporary lock guard across the entire branch. Extract owned data in a separate `let` statement before `.await`.

## Ownership, Permits, and Teardown

- **Arm release guards before scheduling:** move capacity permits or `DropGuard` into the task/future before scheduling so cancellation before the first poll still releases capacity. Keep `take`/`replace` replacements valid on every exit path.
- **Explicit teardown and drop order:** specify whether `Drop` seals admission, aborts active work, or requires explicit async close (offer explicit async close whenever teardown can fail or suspend). Use `std::mem::DropGuard` (or a small RAII guard) when normal completion and abandonment differ. Remember struct fields drop in declaration order (unlike local variables, which drop LIFO)—declare consumers, guards, and observers before the pool or resource they depend on.
- **Initialize fallible clients explicitly:** pass initialized clients through constructors or state (or use `tokio::sync::OnceCell::get_or_try_init` when lazy async init is required) instead of caching `Result` inside a `static` `OnceLock` or `LazyLock` where one transient startup failure sticks for the process lifetime.
- **Sharing and monomorphization:** borrow disjoint fields directly (split borrows) under `&mut self` or one lock; use `Arc<str>` or compact handles for validated IDs shared across snapshots/tasks; outline `impl AsRef<Path>` boundaries to a concrete `&Path` inner function when generic fan-out inflates binary size.

## Which values survive the fallible call?

**Counterexample.** Both versions record a name only after parsing succeeds. Here the write hides inside a conversion and copies the last use of `name`.

```rust
fn record(name: String, raw: &str, accepted: &mut Vec<String>) -> Option<u32> {
    raw.parse().ok().map(|value| {
        accepted.push(name.clone());
        value
    })
}
```

The early return makes the unchanged failure state visible. Move the name into its sole remaining owner. If the caller still needs the name on failure, change the ownership contract to return it or borrow it and copy only on success.

```rust
fn record(name: String, raw: &str, accepted: &mut Vec<String>) -> Option<u32> {
    let value = raw.parse().ok()?;
    accepted.push(name);
    Some(value)
}
```

Sources: [Rust Edition 2024 `if let` Temporary Scope](https://doc.rust-lang.org/edition-guide/rust-2024/temporary-if-let-scope.html), [Mara Bos, *Rust Atomics and Locks* (Ch. 1)](https://marabos.nl/atomics/), [Thomas Eizinger, *sans-IO in Rust*](https://www.firezone.dev/blog/sans-io).
