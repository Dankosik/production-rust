# Capacity Belongs to the Execution It Bounds

Use this reference whenever a waiter can stop awaiting before its background or blocking work completes. Ownership separates the caller awaiting a result from the owner of actual execution.

## Moving `OwnedSemaphorePermit` into `spawn_blocking`

Acquire admission under a `Semaphore` **before** submitting blocking or CPU-heavy work, and move the `OwnedSemaphorePermit` into the `spawn_blocking` closure under a **named binding** (`let _capacity = permit;`, never `let _ = permit;`, which drops immediately):

```rust
use std::sync::Arc;
use tokio::sync::{AcquireError, Semaphore};
use tokio::task::JoinHandle;

async fn submit_blocking<I, O, F>(
    limiter: &Arc<Semaphore>,
    input: I,
    compute: F,
) -> Result<JoinHandle<O>, AcquireError>
where
    I: Send + 'static,
    O: Send + 'static,
    F: FnOnce(I) -> O + Send + 'static,
{
    let permit = Arc::clone(limiter).acquire_owned().await?;
    let handle = tokio::task::spawn_blocking(move || {
        let _capacity = permit;
        compute(input)
    });
    Ok(handle)
}
```

Moving the permit into the closure holds capacity for both queued and running work until the closure exits or unwinds. Keeping the permit in the caller's request future instead would release capacity immediately on request timeout or client disconnect while the started blocking closure keeps consuming a thread and memory. Retain the returned `JoinHandle` in a supervisor (`JoinSet` or lifecycle owner) so completion and panics remain observed even after a caller stops waiting.

Source: [Tokio `spawn_blocking` contract](https://docs.rs/tokio/latest/tokio/task/fn.spawn_blocking.html).
