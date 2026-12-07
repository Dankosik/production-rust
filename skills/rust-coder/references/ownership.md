# Move, Borrow, or Share for a Reason

Use this reference when deciding between owned fields, borrowed call views, `mem::replace`, split-field borrows, or lock and drop boundaries. Ask whether data outlives the call and what happens on every failure, cancellation, or unwind exit.

## Stored state versus transient call views

Keep owned fields (`String`, `Vec<T>`, `Arc<T>`) on stored state or values crossing `'static` `tokio::spawn` boundaries. Give per-call descriptors — queries, options, or write rows consumed within one call — borrowed views (`Cow<'a, str>`, `&'a [T]`, `AsRef<T>`, or `Borrow<T>` when `Eq`/`Ord`/`Hash` equivalence is required) so callers avoid cloning on every invocation.

Weak — forces every caller to allocate `String` keys and values:

```rust
struct OwnedQuery {
    sql: String,
    params: Vec<(String, String)>,
}
```

Strong — borrows literals with zero allocation while redacting parameter values in `Debug`, and binds a concrete target type on `Borrow<Row>` so callers never need turbofish (prefer `AsRef<T>` when `Eq`/`Ord`/`Hash` consistency is not needed):

```rust
use std::borrow::{Borrow, Cow};
use std::fmt;

struct Query<'a> {
    sql: Cow<'a, str>,
    params: Vec<(Cow<'a, str>, Cow<'a, str>)>,
}

impl fmt::Debug for Query<'_> {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("Query")
            .field("sql", &self.sql)
            .field("param_count", &self.params.len())
            .finish()
    }
}

struct Row {
    id: u64,
}

fn sum_row_ids<R: Borrow<Row>>(rows: &[R]) -> u64 {
    rows.iter().map(|row| row.borrow().id).sum()
}
```

## Exclusive `&mut self`, single lock scope, and zero-waste insert

Drop unnecessary `Rc<RefCell<T>>` or split `Mutex` wrappers to plain `&mut self` (or one `Mutex<Inner>` when concurrent `&self` access is required) so coupled state and audit logs never race. On fallible inserts, avoid double-cloning keys and return the rejected value inside `Err`, naming read-only accessors without a `get_` prefix.

Weak — splits coupled state across two locks, double-clones the key on insert, drops the caller's `Session` on error, and uses a `get_` prefix:

```rust
use std::collections::HashMap;
use std::sync::Mutex;

struct LegacySession {
    id: String,
    ttl_secs: u32,
}

struct SplitRegistry {
    sessions: Mutex<HashMap<String, LegacySession>>,
    audit_log: Mutex<Vec<String>>,
}

impl SplitRegistry {
    fn register(&self, session: LegacySession) -> Result<(), String> {
        let mut sessions = self
            .sessions
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner);
        let id = session.id.clone();
        if sessions.contains_key(&id) {
            return Err(id);
        }
        sessions.insert(id.clone(), session);
        drop(sessions);
        self.audit_log
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner)
            .push(id);
        Ok(())
    }

    fn get_session(&self, id: &str) -> Option<u32> {
        self.sessions
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner)
            .get(id)
            .map(|s| s.ttl_secs)
    }
}
```

Strong — uses plain `&mut self` (keeping state and log consistent without locking), clones the key once only on success, returns the rejected `Session` in `Err`, and borrows `&str` via `session()`:

```rust
use std::collections::{BTreeMap, VecDeque};

struct Session {
    id: String,
    ttl_secs: u32,
}

struct DuplicateSession(Session);

struct SessionRegistry {
    sessions: BTreeMap<String, Session>,
    audit_log: VecDeque<String>,
}

impl SessionRegistry {
    fn register(&mut self, session: Session) -> Result<(), DuplicateSession> {
        if self.sessions.contains_key(&session.id) {
            return Err(DuplicateSession(session));
        }
        self.audit_log.push_back(format!("registered:{}", session.id));
        self.sessions.insert(session.id.clone(), session);
        Ok(())
    }

    fn session(&self, id: &str) -> Option<&Session> {
        self.sessions.get(id)
    }
}
```

## Split-field borrows, update-before-clone, and zero-panic lookups

Never work around the borrow checker by cloning keys, looking up the same map twice, or indexing across coupled collections with `map[&id]` or `.expect()` on production paths. Destructure disjoint struct fields (`let Self { totals, jobs } = self;`), check `get_mut` before cloning a borrowed key for insert on hit-heavy updates (prefer `entry(key)` when the key is already owned or misses dominate), compare ASCII in place (`eq_ignore_ascii_case`) rather than allocating a lowercased `String`, and stream read-only views via `impl Iterator<Item = &T>` (adding Edition 2024 `+ use<'a>` when excluding an unborrowed lifetime) instead of cloning into a `Vec`.

Weak — clones `owner` unconditionally on update, clones `job.owner` to escape `&mut self`, and indexes `self.jobs[&id]` / `.expect()` across collections:

```rust
use std::collections::BTreeMap;

struct Job {
    owner: String,
    weight: u64,
}

struct Scheduler {
    totals: BTreeMap<String, u64>,
    jobs: BTreeMap<u64, Job>,
}

impl Scheduler {
    fn set_baseline(&mut self, owner: &str, base: u64) {
        *self.totals.entry(owner.to_owned()).or_insert(0) = base;
    }

    fn settle(&mut self, id: u64) -> Option<u64> {
        let owner = self.jobs.get(&id)?.owner.clone();
        let weight = self.jobs[&id].weight;
        let total = self.totals.get_mut(&owner).expect("owner exists");
        *total = total.saturating_add(weight);
        Some(weight)
    }
}
```

Strong — updates existing keys with zero allocation, uses split-field borrowing across `jobs` and `totals` with a single lookup and zero panics, and returns a streaming iterator:

```rust
use std::collections::BTreeMap;

struct Job {
    owner: String,
    weight: u64,
}

struct Scheduler {
    totals: BTreeMap<String, u64>,
    jobs: BTreeMap<u64, Job>,
}

impl Scheduler {
    fn set_baseline(&mut self, owner: &str, base: u64) {
        if let Some(total) = self.totals.get_mut(owner) {
            *total = base;
        } else {
            self.totals.insert(owner.to_owned(), base);
        }
    }

    fn settle(&mut self, id: u64) -> Option<u64> {
        let Self { totals, jobs } = self;
        let job = jobs.get(&id)?;
        let total = totals.get_mut(job.owner.as_str())?;
        *total = total.saturating_add(job.weight);
        Some(job.weight)
    }

    fn jobs_for<'a>(&'a self, owner: &'a str) -> impl Iterator<Item = &'a Job> {
        self.jobs.values().filter(move |job| job.owner == owner)
    }
}
```

## Prepare-then-commit and dropping outside locks

Borrow retained fields in place for inspection rather than extracting them. Reserve `mem::take` or `mem::replace` for true ownership transfer whose replacement state remains valid on every exit — prepare fallible work first, then commit atomically, and move freed collections or notifications out of the mutex scope before dropping them.

Bind cancel-safe rollback of a slot, leader claim, or permit to `std::mem::DropGuard` when cancellation diverges from happy-path completion (if both paths are identical, a plain `impl Drop` is simpler and smaller). Below, `OperationLease` acquires a tracked slot with `#[must_use]` so early returns, panics, or dropped futures run `abort` while `complete` dismisses the guard (`Relaxed` suffices only for independent counters without payload publication), and `reload_items` prepares fallible state before swapping via `mem::replace` and dropping the old buffer outside the lock:

```rust
use std::mem::{DropGuard, replace};
use std::sync::Mutex;
use std::sync::atomic::{AtomicUsize, Ordering};

struct SlotTracker {
    active: AtomicUsize,
    aborted: AtomicUsize,
}

struct ActiveSlot<'a>(&'a SlotTracker);

impl<'a> ActiveSlot<'a> {
    fn acquire(tracker: &'a SlotTracker) -> Self {
        tracker.active.fetch_add(1, Ordering::Relaxed);
        Self(tracker)
    }

    fn abort(self) {
        self.0.aborted.fetch_add(1, Ordering::Relaxed);
        self.0.active.fetch_sub(1, Ordering::Relaxed);
    }

    fn finish(self) {
        self.0.active.fetch_sub(1, Ordering::Relaxed);
    }
}

#[must_use = "the operation is aborted if this lease is dropped before complete()"]
struct OperationLease<'a>(DropGuard<ActiveSlot<'a>, fn(ActiveSlot<'a>)>);

impl<'a> OperationLease<'a> {
    fn start(tracker: &'a SlotTracker) -> Self {
        Self(DropGuard::new(ActiveSlot::acquire(tracker), ActiveSlot::abort))
    }

    fn complete(self) {
        let slot = DropGuard::dismiss(self.0);
        slot.finish();
    }
}

enum ReloadError<E> {
    Prepare(E),
    Poisoned,
}

fn reload_items<E>(
    shared: &Mutex<Vec<String>>,
    prepare: impl FnOnce() -> Result<Vec<String>, E>,
) -> Result<(), ReloadError<E>> {
    let prepared = prepare().map_err(ReloadError::Prepare)?;
    let previous = {
        let mut guard = shared.lock().map_err(|_| ReloadError::Poisoned)?;
        replace(&mut *guard, prepared)
    };
    drop(previous);
    Ok(())
}
```

**When to keep owned or explicit:** switch back to owned handles when state crosses `'static` spawns or needs an independent snapshot, do not change a settled borrowing contract merely to avoid a cheap clone, and add an explicit async `close` alongside `Drop` whenever teardown can fail or suspend.

Sources: [Jon Gjengset, *Rust for Rustaceans* (Ch. 3)](https://nostarch.com/rust-rustaceans), [Mara Bos, *Rust Atomics and Locks* (Ch. 1)](https://marabos.nl/atomics/), [Rust Design Patterns on `mem::replace`](https://rust-unofficial.github.io/patterns/idioms/mem-replace.html), and [Oxide RFD 400](https://rfd.shared.oxide.computer/rfd/400).
