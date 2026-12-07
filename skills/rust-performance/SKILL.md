---
name: rust-performance
description: >-
  Profile, benchmark, or optimize Rust hot paths: comparable release measurement, tail latency,
  allocation rate, retained memory, enum/struct layout, monomorphization outlining, and BufWriter.
license: MIT OR Apache-2.0
---

# Rust Performance

Measure before optimizing, isolate one variable at a time, and keep the simpler implementation whenever runtime evidence is inconclusive.

## Required Reference (Read Before Optimizing)

| When the task touches… | Read before editing |
| --- | --- |
| Allocation-heavy hot paths, hit-heavy borrowed map updates, outlining generic entry points, boxing rare large variants, `BufWriter` flushing | [hot-path-idioms.md](references/hot-path-idioms.md) |

## Evidence & Comparable Measurement

- **Fix the baseline first:** state the target deliverable (static audit, measurement, or optimization), workload, resource bounds, target metric, and comparable baseline before changing code. Present static audits as candidate hypotheses and measurement plans until runtime numbers exist.
- **Measure release artifacts apples-to-apples:** separate p99 tail latency, throughput, allocation rate, retained heap, peak RSS, startup time, and binary size. Compare release-profile builds under matched toolchain, features, inputs, and host load while reporting variance (for example with `hyperfine` or Criterion). If `[profile.release]` sets `strip = true`, use a comparable optimized profiling build with `strip = "none"` and line-table debug info for native stack attribution.

## Hot-Path Idioms, Layout & Resource Bounds

- **Explicit buffering and flushing:** call `.flush()` on `std::io::BufWriter` (its `Drop` ignores flush errors), call `.flush().await` on `tokio::io::BufWriter` (its `Drop` silently discards buffered bytes), and call `.shutdown().await` only when owning stream EOF — never on a temporary wrapper around a borrowed or reused `TcpStream`, where it sends a TCP write half-close.
- **Curb monomorphization bloat and wasted allocations:** delegate large generic entry points (`impl AsRef<Path>`, `impl Into<T>`) immediately to a non-generic inner function when instantiated across many types. Use `get_mut` + `insert` over `entry` only for hit-heavy borrowed-key lookups (`entry` wins on owned keys or miss-heavy workloads). Reuse caller buffers (`clone_from`), stream via iterators or `std::fmt::from_fn`, and avoid temporary `Vec<String>` allocations on confirmed hot paths.
- **Inspect layout on high-volume types:** box rare large `enum` or `Result::Err` variants and large sub-futures (`Box::pin`) when variant skew bloats hot stack frames. Drop spare capacity on long-lived uniquely owned buffers with `Box<[T]>` or `Box<str>`, reserving `Arc<str>` for genuinely shared ownership.
- **Never trade memory bounds for latency:** keep queues, caches, buffers, and background fan-out explicitly bounded so throughput wins cannot trigger OOM or unbounded tail latency under overload.
- **Weigh build/runtime trade-offs honestly:** evaluate allocator choice, `lto = "fat"` vs `"thin"`, `codegen-units = 1`, and panic strategy (preserving unwind isolation where needed) against measured latency, binary size, and CI compile time; revert optimizations whose gain falls within noise.

## Done When

- Every optimization is backed by a matched release-mode before/after measurement showing a real improvement beyond variance, with zero regressions in correctness, cancellation safety, or memory bounds.
