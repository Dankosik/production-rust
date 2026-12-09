# Cancellation Safety, Pinned Timers, Claim Guards, and Unlock-Before-Wake

Use this reference when a `loop { tokio::select! }` mixes timers, channels, or shutdown signals, when an in-flight claim or local reservation needs explicit completion with unwind/cancel cleanup, or when mutex updates must drop buffers or notify waiters.

## Pinned timers and two-phase channel sends in `loop { select! }`

Creating `tokio::time::sleep` inside `loop { select! }` resets the timer on every received event; awaiting `tx.send(msg)` directly drops `msg` if another arm wins; an unbiased `select!` can let an expired deadline lose a tie; and `Instant::now() + idle_limit` panics on overflow. Pin the timer outside the loop with a clamped deadline helper, put `&mut deadline` first under `biased;`, and poll `tx.closed()` in phase 2 so holding a `Permit` during `rx.recv()` does not delay the receiver finishing its drain after `Receiver::close()`:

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

If multiple producers share `tx` and holding a `Permit` across `rx.recv()` would stall siblings, buffer one pending item in `Option<T>` across iterations and return it on clean exit (note that a task-local `Option<T>` does not survive task abort). For periodic ticks, use `tokio::time::interval` with an explicit `MissedTickBehavior`.

## Explicit completion, unwind `DropGuard`, and unlock-before-wake

Acquire cleanup ownership when publishing an in-flight claim (including before a spawned task's first poll). Make happy-path completion explicit by dismissing `std::mem::DropGuard`; let `DropGuard` handle panic/cancel/early `?` by retiring **only the claim this operation still owns** (using an unforgeable owner token or `same_channel`), releasing the mutex, and **then** waking followers outside the lock:

```rust
use std::collections::HashMap;
use std::collections::hash_map::Entry;
use std::mem::DropGuard;
use std::sync::{Arc, Mutex, mpsc};

#[derive(Clone, Copy)]
enum ClaimOutcome {
    Ready(u64),
    Aborted,
}

struct ActiveClaim {
    token: Arc<()>,
    followers: Vec<mpsc::SyncSender<ClaimOutcome>>,
}

struct ClaimSlot {
    shared: Arc<Mutex<HashMap<String, ActiveClaim>>>,
    key: String,
    token: Arc<()>,
}

struct ClaimGuard(DropGuard<ClaimSlot, fn(ClaimSlot)>);

enum ClaimResult {
    Leader(ClaimGuard),
    Follower(mpsc::Receiver<ClaimOutcome>),
}

fn retire_owned_claim(slot: ClaimSlot, outcome: ClaimOutcome) {
    let ClaimSlot { shared, key, token } = slot;
    let removed = {
        let mut map = shared
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner);
        if map.get(&key).is_some_and(|cur| Arc::ptr_eq(&cur.token, &token)) {
            map.remove(&key)
        } else {
            None
        }
    };
    if let Some(claim) = removed {
        for tx in claim.followers {
            let _ = tx.try_send(outcome);
        }
    }
}

fn abort_claim(slot: ClaimSlot) {
    retire_owned_claim(slot, ClaimOutcome::Aborted);
}

fn claim_or_join(shared: &Arc<Mutex<HashMap<String, ActiveClaim>>>, key: String) -> ClaimResult {
    let mut map = shared
        .lock()
        .unwrap_or_else(std::sync::PoisonError::into_inner);
    match map.entry(key.clone()) {
        Entry::Occupied(mut entry) => {
            let (tx, rx) = mpsc::sync_channel(1);
            entry.get_mut().followers.push(tx);
            ClaimResult::Follower(rx)
        }
        Entry::Vacant(slot) => {
            let token = Arc::new(());
            slot.insert(ActiveClaim {
                token: Arc::clone(&token),
                followers: Vec::new(),
            });
            drop(map);
            ClaimResult::Leader(ClaimGuard(DropGuard::new(
                ClaimSlot {
                    shared: Arc::clone(shared),
                    key,
                    token,
                },
                abort_claim,
            )))
        }
    }
}

impl ClaimGuard {
    fn complete(self, value: u64) {
        let slot = DropGuard::dismiss(self.0);
        retire_owned_claim(slot, ClaimOutcome::Ready(value));
    }
}
```

Keep local `DropGuard` rollback distinct from irreversible external commits: validate inputs, replay, and preconditions before installing a write fence (so rejected writes never evict warm cache entries), install the fence right before commit, and keep an independent owner holding the fence effective until the commit outcome resolves — whether `CommitUnknown` is returned or the caller disappears mid-commit (reconciling via pre-recorded operation ID).

**When to stay plain:** use a plain `impl Drop` when happy-path and abnormal-exit teardown are identical, and use a short `parking_lot::Mutex` rather than an Actor task + channel when shared state has no autonomous timers, batching, or non-`Sync` I/O.

Sources: [Oxide RFD 400: Cancel Safety in Async Rust](https://rfd.shared.oxide.computer/rfd/400), [Alice Ryhl, *Actors with Tokio*](https://ryhl.io/blog/actors-with-tokio/), and [Mara Bos, *Rust Atomics and Locks* (Ch. 1–4)](https://marabos.nl/atomics/).
