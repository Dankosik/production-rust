---
name: rust-debugging
description: >-
  Phased red-loop Rust diagnosis. Use when debugging failing/flaky tests, async hangs,
  mutant timeouts, wrong responses, or borrow errors.
license: MIT OR Apache-2.0
---

# Rust Debugging

Follow a strict phased loop so you never guess fixes from code inspection alone. If the repository has `GLOSSARY.md` or ADRs for this area, read them for module vocabulary. Redact every secret (`<REDACTED>`) in commands, logs, and outputs.

## Phase 1: Build a Tight Red Loop

Do not theorize or edit production code until you have **one fast, deterministic command** that reproduces the exact reported symptom (`red`).

- **Mutant timeouts:** verify the test actually started before classifying a hang — CPU oversubscription (`-j`) or build-scheduler queuing consumes timeout budget. Reproduce at the same scope under adequate resources first.
- **Flaky / async bugs:** raise the reproduction rate (repeat loop, stress concurrency, narrow timing windows) until it fails reliably enough to debug.
- **Blocked locally:** if you cannot build a local red loop, stop, list what you tried, and ask for the missing environment, redacted trace, or instrumentation permission.

**Phase 1 done when:** one redacted command has been executed and observed failing (`red`) on the user's exact symptom.

## Phase 2: Minimise and Hypothesise

1. **Minimise:** cut inputs, callers, config, and steps one at a time, re-running the loop after each cut, until removing any remaining element turns the loop green. Separate pre-existing baseline failures from current regressions.
2. **Hypothesise:** write **3–5 ranked falsifiable hypotheses** before probing or editing:
   > `If <X> is the cause, changing <Y> will <observable prediction>.`
3. Apply the matching Rust diagnostic lens:

| Failure class | First distinction to observe |
| --- | --- |
| Async hang / stall | Last completed event: who holds the permit or pool slot, whether the timer is polled, who wakes waiters on leader cancel/panic; separate `tokio::time::pause()` virtual time from real blocking I/O |
| Lost reply / dropped commit | Determine the actual server/storage outcome before retrying (see `"rust-postgres"` for `CommitUnknown`) |
| Startup / request error | Walk the full `Error::source()` chain and panic hook installation (preserving redaction); build into a separate `--target-dir` with full debuginfo only if stepping locals in `lldb`/`gdb` |
| Borrow / lifetime error | Trace the last use of each value across every owner before introducing `.clone()`, `Arc`, or shared locks |

## Phase 3: Probe, Fix, and Lock

1. **Probe one variable at a time:** tag every temporary debug log with a unique prefix (`[DEBUG-<id>]`) so cleanup is a single grep. For performance regressions, call the Skill tool with `"rust-performance"` and measure a baseline before changing code. When a hypothesis is falsified, replace it rather than stacking retries or longer sleeps.
2. **Lock at the real seam:** turn the minimised reproducer into a failing regression test at the real public seam **before** fixing. If no honest seam exists to lock the bug down, record that architectural gap explicitly.
3. **Fix and verify:** repair the causal owner where the wrong decision is made, watch the regression test turn green, and re-run the original un-minimised Phase 1 command.

## Done When

- Original un-minimised Phase 1 command is green (or blocker explicitly reported).
- Focused regression test passes (or missing seam documented).
- All `[DEBUG-...]` probes removed (verified via grep) and throwaway harnesses cleaned up.
- Summary states clearly what is proven, what remains unknown, and the confirmed root cause for the commit/PR message.
