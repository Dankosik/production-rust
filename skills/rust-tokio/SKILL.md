---
name: rust-tokio
description: >-
  Cancel-safe Tokio concurrency. Use when writing select! loops, channels, timers, async
  locks, claims, spawn_blocking, or task shutdown.
license: MIT OR Apache-2.0
---

# Rust Tokio

Every async change must preserve two answers: *when may the next unit of work be accepted?* and *who can still write or publish a result after the caller cancels?*

## Read the Matching Reference First

| When your change touches... | Read |
| --- | --- |
| `select!`, channels (`mpsc::reserve`), pinned timers, claims, `DropGuard`, or `Notify`/`watch` wakeups | [Cancellation and leases](references/cancel-and-leases.md) |
| `spawn_blocking`, `OwnedSemaphorePermit`, or background work outliving the caller | [Execution lifetime](references/execution-lifetime.md) |
| Database writes, pool connections, or `CommitUnknown` recovery | Call the Skill tool with `"rust-postgres"` |

## Core Runtime Invariants

- **Admission and blocking isolation:** bound work before launching it. Move synchronous I/O, `Condvar` waits, and CPU-heavy work off async worker threads (also enforced mechanically by `lints/clippy.toml`).
- **Lock and pool ordering:** wait behind serialized exclusive locks before acquiring a shared pool connection whenever possible. Recheck admission, cache state, and epoch after waiting.
- **Claim lifecycle:** the instant other tasks can observe a claimed key or singleflight slot, arm RAII / `DropGuard` cleanup — before the task's first poll. On failure, cancel, or unwind, retire only the claim this task still owns and give waiting followers either a terminal outcome or a clean retry.
- **Critical-section hygiene:** move retired buffers and waiter wakeups (`Notify`, `watch`, `oneshot`, `Semaphore::close`) outside the lock. Keep invariants intact across every `.await`, never await shared shutdown while holding a mutex, and recover a poisoned `std::sync::Mutex` only when invariants survive unwind.
- **Atomics:** use `Relaxed` for independent counters, `Release`/`Acquire` to publish related state, and `SeqCst` only when multiple atomics require one global order.
- **Bounded tasks and drains:** cap consecutive ready-event drains so timers and shutdown still run. Bound concurrent tasks before spawning (`buffer_unordered(limit)` with `limit >= 1` — `0` is unbounded — or `JoinSet` + `Semaphore`), reap completions continuously, distinguish unexpected worker exit/panic from requested shutdown, and stop or join task producers before `TaskTracker::close()`.

## Done When

- Every touched `select!`, timer, permit, claim, and shutdown path is cancel-safe, preserves permit custody across abandon/unwind, and has deterministic tests covering pre-first-poll cancel or teardown where applicable.
