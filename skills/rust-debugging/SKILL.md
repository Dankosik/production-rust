---
name: rust-debugging
description: >-
  Diagnose failing or flaky Rust tests, async hangs/deadlocks, wrong responses, borrow/lifetime
  traces, startup rejections, or teardown overruns through causal falsification.
license: MIT OR Apache-2.0
---

# Rust Debugging

Find the causal owner before editing production code; never stack retries, sleeps, or `.clone()` workarounds on top of an unproven guess.

## Causality & Failure Boundaries

- **Separate symptom, evidence, hypothesis, and repair:** locate the earliest observable divergence between intended and actual behavior, then design one observation capable of falsifying the leading explanation.
- **Match the probe to the failure class:** use compiler and lint diagnostics for static errors, and inspect boundary-level state (wire bytes, status codes, lock ownership, task progress, structured `Error::source()` chains) for decoding rejections, panics, deadlocks, missed wakeups, resource exhaustion, or uncertain external effects. Remember that a stalled executor can coexist with configured timeouts or task supervisors.

## Smallest Reproducer

- **Narrow the blast radius first:** reproduce at the cheapest layer that preserves the failure — pure function, paused-clock async test, mounted router, local loopback peer, or binary process — recording exit status, event order, and discriminating timestamps.
- **Debuginfo & panic-hook awareness:** if `[profile.dev]` sets `debug = "line-tables-only"`, rebuild into a separate target directory with full debuginfo only when stepping through local variables in `lldb`/`gdb`. Respect production panic hooks that redact payloads and backtraces as an intentional security boundary — never weaken them to debug locally.

## Async Stall & Ownership Hypotheses

- **Test concrete async stall mechanisms:** admission/semaphore exhaustion, dropped futures losing partial progress in `select!`, missed `Notify` permits (notified before listener registered), `tokio::time::pause()` vs `SystemTime` mismatch, detached tasks holding channel senders open, lock contention or sync guards held across `.await`, `buffer_unordered(0)`, or blocking syscalls starving async worker threads.
- **Trace ownership before cloning:** for borrow-checker or lifetime errors, trace the exact data flow and borrow spans first (split-field borrows, scoped blocks, `mem::take`/`replace`, returning owned values) before reaching for `.clone()`, `Arc`, or `Mutex`.

## Controlled Repair

- Vary one causal input at a time while preserving secret redaction and separating pre-existing baseline failures.
- When a hypothesis is falsified, replace it rather than layering retries, caught panics, or longer timeouts.
- Once proven, fix the causal owner, replay the original reproducer, keep a focused deterministic regression test, and delete all temporary diagnostic probes.

## Done When

- Root cause is verified by an observation that explains the failure, the minimal fix resolves the original reproducer, a deterministic regression test guards against recurrence, and zero temporary debug probes remain.
