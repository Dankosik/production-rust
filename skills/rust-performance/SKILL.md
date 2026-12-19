---
name: rust-performance
description: >-
  Evidence-first Rust profiling. Use when benchmarking, diagnosing latency or RSS
  regressions, tuning layouts, or changing build profiles.
license: MIT OR Apache-2.0
---

# Rust Performance

## Phase 1: Establish a Comparable Baseline

Do not apply micro-optimizations or change representations until you record:

1. **Workload and target metric:** distinguish p99 tail latency, throughput, allocation count, retained memory, startup time, binary size, and peak RSS. When clients wait for the final byte, measure through body streaming rather than handler return.
2. **Release baseline with variance:** run repeated release-profile measurements on comparable hardware with identical inputs, toolchain, and Cargo features. Report variance, profiler overhead, and material side effects. For stripped release binaries, build an identically optimized profile with debug symbols (`strip = "none"` or line tables) for stack attribution.
3. **Memory diagnosis (`VmRSS` vs `RssAnon`):** on memory-mapped workloads, `VmRSS` growth can reflect page-cache `mmap` pages rather than heap leaks — check anonymous RSS (`RssAnon`) and heap profiles before diagnosing a leak (and remember anonymous growth alone does not prove an unbounded leak).
4. **Revert threshold:** state the regression threshold that would revert the change; label any static audit without measurements as a hypothesis.

## Phase 2: Optimize Without Breaking Bounds

- Preserve all queue, cache, buffer, and background-task bounds, backpressure, and panic isolation.
- Inspect scans, allocations, and buffer drops under held locks first.
- For a measured bottleneck, read [hot-path idioms and their costs](references/hot-path-idioms.md).
- Weigh allocator, LTO, `codegen-units`, and panic-strategy changes against compile time, binary size, and startup latency.
- Keep the simpler correct form whenever measurements are inconclusive.

## Done When

- Before/after release measurements on identical workload confirm the target improvement without eroding bounds or clarity (or inconclusive changes were reverted).
