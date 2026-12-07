# Cancellation Safety, Pinned Timers, Rollback Leases, and Unlock-Before-Drop

Use this reference when a `loop { tokio::select! }` mixes timers, channels, or shutdown signals, when local state requires synchronous rollback on cancellation, or when state updates inside a lock must trigger cleanup or notifications.

## Pinned timers and two-phase channel sends in `loop { select! }`

Creating `tokio::time::sleep` inside `loop { select! }` resets the timer on every received event, starving the timeout. Awaiting `tx.send(msg)` directly inside `select!` drops `msg` if another arm wins. In a non-`biased` `select!`, an already-expired `&mut deadline` can lose a tie to a ready channel arm and get reset, while `Instant::now() + idle_limit` panics on overflow unlike `sleep()`'s internal clamp. Pin the timer outside the loop with one shared clamped deadline helper, place `&mut deadline` first under `biased;`, and poll `tx.closed()` in phase 2 so holding a `Permit` during `rx.recv()` does not block downstream `Receiver::close()`:

```rust
use std::time::Duration;

fn next_deadline(idle_limit: Duration) -> tokio::time::Instant {
    const MAX_IDLE: Duration = Duration::from_hours(24 * 365 * 30);
    tokio::time::Instant::now() + idle_limit.min(MAX_IDLE)
}

async fn forward_with_idle_timeout(
    mut rx: tokio::sync::mpsc::Receiver<String>,
    tx: tokio::sync::mpsc::Sender<String>,
    idle_limit: Duration,
) {
    let mut deadline = std::pin::pin!(tokio::time::sleep_until(next_deadline(idle_limit)));

    loop {
        let permit = tokio::select! {
            biased;
            () = &mut deadline => break,
            permit = tx.reserve() => match permit {
                Ok(permit) => permit,
                Err(_) => break,
            },
        };
        let msg = tokio::select! {
            biased;
            () = &mut deadline => break,
            () = tx.closed() => break,
            msg = rx.recv() => match msg {
                Some(msg) => msg,
                None => break,
            },
        };
        permit.send(msg);
        deadline.as_mut().reset(next_deadline(idle_limit));
    }
}
```

If multiple producers share `tx` and holding a `Permit` across `rx.recv()` would stall siblings, buffer the single pending message in `Option<T>` across iterations and return any unsent item explicitly on clean exit (note that a task-local `Option<T>` does not survive task abort). For periodic ticks, use `tokio::time::interval` with an explicit `MissedTickBehavior`.

## Release locks before dropping collections or notifying waiters

Swap evicted buffers or wakeup channels out in `O(1)` without allocating inside the critical section via `std::mem::take`, drop the mutex guard, and drop buffers or fire notifications outside the lock (use `drain(..)` only when measurements prove retaining the `VecDeque` allocation matters):

```rust
use std::collections::VecDeque;
use std::sync::Mutex;

struct QueueState {
    items: VecDeque<Vec<u8>>,
}

struct AfterUnlock {
    evicted: VecDeque<Vec<u8>>,
}

fn clear_queue(shared: &Mutex<QueueState>) -> usize {
    let after = {
        let mut guard = shared
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner);
        AfterUnlock {
            evicted: std::mem::take(&mut guard.items),
        }
    };
    after.evicted.len()
}
```

## Synchronous rollback leases with `std::mem::DropGuard`

Bind local synchronous rollback (in-flight counters, slot reservations, or permit bookkeeping) to `std::mem::DropGuard` so early returns, panics, or dropped futures undo local state automatically, dismissing the guard only once the transition succeeds:

```rust
use std::mem::DropGuard;
use std::sync::atomic::{AtomicUsize, Ordering};

struct SlotPool {
    in_flight: AtomicUsize,
}

impl SlotPool {
    fn reserve_then_commit<E>(&self, work: impl FnOnce() -> Result<(), E>) -> Result<(), E> {
        self.in_flight.fetch_add(1, Ordering::AcqRel);
        let rollback = DropGuard::new((), |()| {
            self.in_flight.fetch_sub(1, Ordering::AcqRel);
        });
        work()?;
        DropGuard::dismiss(rollback);
        Ok(())
    }
}
```

Keep local `DropGuard` rollback distinct from external commits whose outcome becomes uncertain on cancellation: dropping an in-flight database commit future cannot prove rollback. Install any local cache fence *before* committing, and reconcile uncertain commits idempotently under a pre-recorded operation ID.

**When to stay plain:** use a short synchronous `Mutex` rather than an Actor task + channel when shared state has no autonomous timers, batching, or non-`Sync` I/O. Only add a background task when an independent loop owns real lifecycle work.

Sources: [Oxide RFD 400: Cancel Safety in Async Rust](https://rfd.shared.oxide.computer/rfd/400), [Alice Ryhl, *Actors with Tokio*](https://ryhl.io/blog/actors-with-tokio/), and [Mara Bos, *Rust Atomics and Locks* (Ch. 1–4)](https://marabos.nl/atomics/).
