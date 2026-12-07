# Move, Borrow, or Share for a Reason

Use this reference when deciding between owned fields, borrowed call views, split-field borrows, or prepare-before-swap lock boundaries. For explicit completion + unwind `DropGuard` + unlock-before-wake, see [cancel-and-leases.md](../../rust-tokio/references/cancel-and-leases.md).

## Stored state versus transient call views

Keep owned fields (`String`, `Vec<T>`, `Arc<T>`) on stored state or values crossing `'static` `tokio::spawn` boundaries. Give per-call descriptors borrowed views (`Cow<'a, str>`, `&'a [T]`, `AsRef<T>`, or `Borrow<T>` when `Eq`/`Ord`/`Hash` equivalence is required) so callers avoid cloning per call:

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

## Split-field borrows, update-before-clone, and zero-panic lookups

Prefer plain `&mut self` (or one `Mutex<Inner>` when concurrent `&self` mutation is required) over split locks that can race. Never dodge the borrow checker by cloning keys, double-looking up maps, or indexing `map[&id]` / `.expect()` on production paths. Destructure disjoint struct fields (`let Self { totals, jobs } = self;`), check `get_mut` before cloning a borrowed key on hit-heavy updates, compare ASCII with `eq_ignore_ascii_case`, and stream read-only views via `impl Iterator<Item = &T>`:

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

Reserve `mem::take` / `mem::replace` for true ownership transfer whose replacement state remains valid on every exit: prepare fallible work first, swap atomically inside a narrow lock scope, and drop freed collections outside the lock:

```rust
use std::mem::replace;
use std::sync::Mutex;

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

**When to stay plain:** keep owned handles when state crosses `'static` spawns or needs an independent snapshot, do not churn a settled borrowing API to save one cheap clone, and provide an explicit async `close` alongside `Drop` when teardown can suspend or fail.

Sources: [Jon Gjengset, *Rust for Rustaceans* (Ch. 3)](https://nostarch.com/rust-rustaceans), [Mara Bos, *Rust Atomics and Locks* (Ch. 1)](https://marabos.nl/atomics/), and [Oxide RFD 400](https://rfd.shared.oxide.computer/rfd/400).
