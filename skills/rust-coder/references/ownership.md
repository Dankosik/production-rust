# Ownership, Lifetimes, and Lock Boundaries

Open when deciding between owned vs borrowed parameters, removing redundant `clone`/`Arc`, transferring permit custody to spawned tasks, resolving borrow conflicts, or swapping state under locks. For explicit completion + unwind `DropGuard` + unlock-before-wake, see [cancel-and-leases.md](../../rust-tokio/references/cancel-and-leases.md).

## Match ownership to work lifetime (`Correct-but-Flat` → `Tasteful`)

Two questions settle every `clone`, `Arc`, and owned parameter: **is this the last use?** and **can the consumer outlive this scope?** Move on last use, borrow read-only views (`&str`, `Option<&str>`, `&[T]`) when a function does not store the input, and move an owned guard/permit directly into the task that releases it instead of wrapping it in `Arc` or hand-counting across exits.

Correct-but-Flat — clones on last use, takes `Option<String>` just to read it, and tracks an in-flight slot manually across a spawned job:

```rust
use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};

trait Executor {
    fn spawn(&self, job: Box<dyn FnOnce() -> usize + Send + 'static>);
}

struct Entry {
    key: String,
    label: String,
}

fn format_tag(prefix: Option<String>, name: &str) -> Entry {
    let owned = name.trim().to_owned();
    let label = match prefix {
        Some(p) => format!("{p}:{owned}"),
        None => owned.clone(),
    };
    Entry {
        key: owned.clone(),
        label,
    }
}

fn spawn_work(exec: &impl Executor, in_flight: &Arc<AtomicUsize>, bytes: Vec<u8>) {
    in_flight.fetch_add(1, Ordering::AcqRel);
    let counter = Arc::clone(in_flight);
    exec.spawn(Box::new(move || {
        let len = bytes.len();
        counter.fetch_sub(1, Ordering::AcqRel);
        len
    }));
}
```

Tasteful — borrows read-only input, moves on last use, and moves an owned RAII permit into the worker (so early exit or panic still releases):

```rust
use std::sync::Arc;
use std::sync::atomic::{AtomicUsize, Ordering};

trait Executor {
    fn spawn(&self, job: Box<dyn FnOnce() -> usize + Send + 'static>);
}

struct Entry {
    key: String,
    label: String,
}

struct SlotPermit(Arc<AtomicUsize>);

impl Drop for SlotPermit {
    fn drop(&mut self) {
        self.0.fetch_sub(1, Ordering::AcqRel);
    }
}

fn format_tag(prefix: Option<&str>, name: &str) -> Entry {
    let owned = name.trim().to_owned();
    let label = match prefix {
        Some(p) => format!("{p}:{owned}"),
        None => owned.clone(),
    };
    Entry { key: owned, label }
}

fn spawn_work(exec: &impl Executor, in_flight: &Arc<AtomicUsize>, bytes: Vec<u8>) {
    in_flight.fetch_add(1, Ordering::AcqRel);
    let permit = SlotPermit(Arc::clone(in_flight));
    exec.spawn(Box::new(move || {
        let _permit = permit;
        bytes.len()
    }));
}
```

## Borrows, locks, and boundaries

- **Split-field borrows & hit-heavy maps:** prefer `&mut self` (or one `Mutex<Inner>`) over split locks; destructure disjoint fields (`let Self { totals, jobs } = self;`) instead of cloning keys to appease the borrow checker; check `get_mut` before cloning on hit-heavy updates; stream read-only views with `impl Iterator<Item = &T>`.
- **Prepare-then-commit outside locks:** prepare fallible work before locking, use `mem::take`/`mem::replace` only when the replacement state stays valid on every exit, drop freed collections and fire wakers only after unlocking.
- **Path generality & restraint:** accept `impl AsRef<Path>` on public boundaries with multiple caller types (delegating to a concrete `&Path` inner helper); keep concrete `&Path` internally. Keep owned handles (`String`, `Arc`) on stored state or `'static` spawns, do not churn a settled API to save one cheap clone, and provide an explicit async `close` alongside `Drop` when teardown can suspend or fail.

Sources: [Jon Gjengset, *Rust for Rustaceans* (Ch. 3)](https://nostarch.com/rust-rustaceans), [Mara Bos, *Rust Atomics and Locks* (Ch. 1)](https://marabos.nl/atomics/), [Oxide RFD 400](https://rfd.shared.oxide.computer/rfd/400).
