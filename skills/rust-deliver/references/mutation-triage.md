# Diff-Scoped Mutation Triage

Call the Skill tool with `"rust-testing"` for layer selection and deterministic test rules.

## Triage Protocol

1. **Partition results:** separate `caught`, `missed`, `timeout`, and `unviable` mutants in the diff-scoped report (`cargo mutants --in-diff <patch> -p <pkg>`). A failing baseline proves nothing — fix baseline first.
2. **Isolate timeouts before diagnosing hangs:** reproduce timeouts at the same single-mutant scope with adequate CPU resources (ruling out `-j` oversubscription or scheduler queuing). Investigate persistent hangs and list unresolved timeouts separately.
3. **Act on every significant survivor:**
   - Missing contract coverage → add a deterministic test (in `tests/`, or `#[cfg(test)]` only for unreachable internal ceilings) that turns `red` under that mutant.
   - Wrong production behavior → fix the causal owner and keep the regression test.
   - Dead guard or unreachable branch → delete the dead code.
   - Equivalent mutant → record a concise justification.
   - Behavior-invisible optimization → cover with a focused internal check or record why it stays untouched.

Preserve valid existing tests, public API, manifests, locks, and immutable paths.

## Done When

- Affected tests (non-zero executed counts), `cargo fmt --check`, strict Clippy, and rerun of affected mutations pass.
- Report records every survivor decision, any unresolved timeouts, and any incomplete runs.
