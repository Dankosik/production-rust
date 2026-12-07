---
name: rust-tokio
description: >-
  Write or audit Tokio async Rust: tokio::select! cancel-safety, pinned timers, mpsc::reserve(),
  pre-commit fencing, lock discipline, DropGuard leases, and spawn_blocking OwnedSemaphorePermit.
license: MIT OR Apache-2.0
---

# Rust Tokio

Design async execution so every task has an explicit owner, every `.await` preserves invariants under cancellation, and every queue, lock, and blocking pool stays bounded. Let `clippy.toml` ban blocking std I/O and invalid await-held guards mechanically; apply this skill to runtime ownership and cancellation semantics.

## Required References (Batch-Read Matching Files Before Editing)

| When the task touches… | Read before coding |
| --- | --- |
| `tokio::select!`, pinned timers, `mpsc::reserve()`, singleflight/claim `DropGuard`, unlock-before-wake | [cancel-and-leases.md](references/cancel-and-leases.md) |
| Bounding `spawn_blocking` or detached execution with `OwnedSemaphorePermit`, bounded fan-out | [execution-lifetime.md](references/execution-lifetime.md) |

## Core Concurrency Invariants

- **Whoever makes an operation visible owns its completion and abandonment:** acquire cleanup ownership (`std::mem::DropGuard` when success and abandonment differ, or plain `impl Drop` when every exit releases identically) *at publication* of any in-flight claim, slot, fence, or reservation — including before a spawned future's first poll. Keep happy-path completion explicit; on cancel, panic, or early `?`, retire *only* the claim this operation still owns (`same_channel` / unforgeable token) and leave followers with a terminal outcome or retry.
- **Fence at the irreversible commit boundary (no premature side effects):** separate local undoable reservations from irreversible external commits (`Transaction::commit().await`). Validate inputs, replay, and preconditions *before* installing a write fence or evicting cache state so rejected operations cause zero observable side effects; install the fence/invalidation immediately before committing and keep an independent owner holding the fence effective until commit resolves — whether `CommitUnknown` is returned or the caller disappears mid-commit (reconciling via pre-recorded operation ID).
- **Wait where waiting consumes the least scarce capacity, and recheck after waiting:** never hold a scarce shared pool slot (DB pool connection, worker thread, bulkhead permit) while queuing behind an exclusive or serialized resource (e.g., single-writer lock) when unrelated readers or peers could use that capacity. After waking or claiming leadership, recheck whether the cache entry, epoch, or precondition changed while you waited, and cap consecutive ready/drain iterations so timers and shutdown still run.
- **Unlock before dropping or waking:** prefer one short synchronous `parking_lot::Mutex<Inner>` over split locks or channel-actor overhead when no autonomous background loop exists. Publish coherent state, take ownership of evicted buffers or wakeup channels (`std::mem::take`), **drop the mutex guard**, and only *then* drop freed collections or fire **any** waker (`Notify`, `watch::Sender`, `oneshot::Sender`, `Semaphore::close`). Never hold a `tokio::sync::MutexGuard` across `.await` with a broken invariant or shared join/shutdown (broadcast completion via `watch` instead). With `std::sync::Mutex`, recover via `PoisonError::into_inner` only if invariants survive unwind.
- **Cancel-safe `select!`, fairness, and timers:** never race unguarded partial-progress futures (`read_exact`/`write_all`, open DB queries, `Transaction::commit()`). Use two-phase `tx.reserve().await` + synchronous `permit.send(msg)` (polling `tx.closed()` while holding a permit), and pin `reserve()` or `Mutex::lock()` across iterations when FIFO fairness matters. Pin timers outside `loop { select! }` with a clamped deadline helper and `biased;` with `&mut deadline` first (or `interval` with explicit `MissedTickBehavior`); use `CancellationToken::run_until_cancelled` only where its completion bias is acceptable. Prefer `watch::Receiver::wait_for` for state+wakeup over polling or stateless `Notify`.
- **Blocking custody, supervision, and bounded fan-out:** move complete blocking operations (including synchronous DB/file/lock scopes and `Condvar::wait` loops) off async workers; acquire `OwnedSemaphorePermit` *before* `spawn_blocking` and move a named binding (`let _capacity = permit;`) inside the closure so caller cancellation cannot release capacity early. Bound fan-out with `buffer_unordered(limit)` (`limit >= 1`, never `0`) or `JoinSet` + `Semaphore` — acquiring admission *before* spawning, reaping completions continuously while serving traffic, and distinguishing unexpected worker exits/panics from a requested drain (using `JoinSet::shutdown` when aborting an uninspected set). Stop or join producers before `TaskTracker::close()`.
- **Atomics:** use `Relaxed` for independent counters, `Acquire`/`Release` to publish state, and `SeqCst` only when global ordering across multiple atomics is required.

## Done When

- Published claims own unwind/cancel cleanup explicitly, write fences install only at the commit boundary after preconditions, and every lock releases before collection drops or waker notifications.
- Every `loop { select! }` arm is cancel-safe, blocking work holds a named `OwnedSemaphorePermit` for its full execution lifetime, scarce pools never queue behind serialized locks, and every spawned task has an explicit supervisor and clean shutdown path.
