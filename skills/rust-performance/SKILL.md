---
name: rust-performance
description: >-
  Profile, benchmark, or optimize Rust hot paths: comparable release measurement, structural bounds,
  tail latency, allocation rate, retained memory, enum/struct layout, outlining, and BufWriter.
license: MIT OR Apache-2.0
---

# Rust Performance

Measure before optimizing, isolate one variable at a time, and keep the simpler implementation whenever runtime evidence is inconclusive.

## Required Reference (Read Before Optimizing)

| When the task touches… | Read before editing |
| --- | --- |
| Allocation-heavy hot paths, hit-heavy borrowed map updates, outlining generic entry points, boxing rare large variants, `BufWriter` flushing | [hot-path-idioms.md](references/hot-path-idioms.md) |

## Evidence & Comparable Measurement

- **Fix the baseline first:** state the target deliverable (static audit, measurement, or optimization), workload, resource bounds, target metric, and comparable baseline before changing code. Treat static audits as hypotheses until runtime numbers exist.
- **Measure release artifacts apples-to-apples:** separate p99 tail latency, throughput, allocation rate, retained heap, peak RSS, startup time, and binary size. Compare release builds under matched toolchain, features, inputs, and host load while reporting variance (for example with `hyperfine` or Criterion). If `[profile.release]` sets `strip = true`, profile with a comparable optimized build using `strip = "none"` and line-table debug info for native stack attribution.

## Structural Hot-Path Bounds & Build Trade-Offs

- **Avoid `O(N)` scans and heap churn inside hot critical sections:** when capacity, contention, or complexity bounds matter, maintain an ordered eviction index rather than scanning a `HashMap` under a mutex, and pre-encode hot cached wire payloads when reads dominate. Keep queues, caches, buffers, and background fan-out explicitly bounded so latency wins never trade away memory or backpressure control.
- **Apply targeted idioms only where hot:** follow [hot-path-idioms.md](references/hot-path-idioms.md) for outlining generic entry points, hit-heavy `get_mut` + `insert`, boxing cold large variants/sub-futures, `Box<[T]>`/`Box<str>`, and explicit `BufWriter` flushing.
- **Weigh build/runtime trade-offs honestly:** evaluate allocator choice, `lto = "fat"` vs `"thin"`, `codegen-units = 1`, and panic strategy (preserving unwind isolation where needed) against measured latency, binary size, and compile time; revert optimizations whose gain falls within noise.

## Done When

- Every optimization is backed by a matched release-mode before/after measurement beyond variance, with zero regressions in correctness, cancellation safety, or memory bounds.
