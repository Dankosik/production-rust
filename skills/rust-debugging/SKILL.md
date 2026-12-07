---
name: rust-debugging
description: >-
  Diagnose failing or flaky Rust tests, async hangs/deadlocks, wrong responses, borrow/lifetime
  traces, startup rejections, or teardown overruns through causal falsification.
license: MIT OR Apache-2.0
---

# Rust Debugging

Find the causal owner before editing production code; never stack retries, sleeps, or `.clone()` workarounds on top of an unproven guess.

## Causality, Failure Boundary & Smallest Reproducer

- **Separate symptom, evidence, hypothesis, and repair:** locate the earliest observable divergence between intended and actual behavior, then design one observation capable of falsifying the leading explanation.
- **Match the probe to the failure class:** use compiler and lint diagnostics for static errors, and inspect boundary-level state (wire bytes, status codes, lock ownership, task progress, structured `Error::source()` chains) for decoding rejections, panics, deadlocks, missed wakeups, resource exhaustion, or uncertain external effects. Remember that a stalled executor can coexist with configured timeouts or task supervisors.
- **Narrow the blast radius first:** reproduce at the cheapest layer preserving the failure — pure function, paused-clock async test, mounted router, local loopback peer, or binary process — recording exit status, event order, and discriminating timestamps. If `[profile.dev]` sets `debug = "line-tables-only"`, rebuild into a separate target directory with full debuginfo only when stepping through locals in `lldb`/`gdb`; respect production panic-hook redaction as an intentional security boundary.

## Async Stall, Ownership & Controlled Repair

- **Test concrete async stall mechanisms:** admission/pool starvation (e.g., writers queued inside a shared DB pool), dropped futures losing partial progress in `select!`, abandoned claims missing unwind `DropGuard`, missed `Notify` permits (calling `notify_waiters()` before a waiter pins/enables `notified()`), `tokio::time::pause()` virtual timeouts racing real blocking I/O or `SystemTime`, detached tasks holding senders open, lock contention or sync guards across `.await`, `buffer_unordered(0)`, or blocking syscalls starving async workers.
- **Trace ownership before cloning:** trace true data flow and borrow spans (split-field borrows, scoped blocks, `mem::take`/`replace`, returning owned values) before reaching for `.clone()`, `Arc`, or `Mutex`.
- **Controlled iteration:** vary one causal input at a time while preserving secret redaction and separating pre-existing failures. When a hypothesis is falsified, replace it rather than layering retries or longer sleeps; once proven, fix the causal owner, replay the original reproducer, keep a deterministic regression test, and remove all temporary probes.

## Done When

- Root cause is verified by an observation that explains the failure, the minimal fix resolves the original reproducer, a deterministic regression test guards against recurrence, and zero temporary debug probes remain.
