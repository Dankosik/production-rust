# Cold Review of the Public Contract

Start with a **fresh context window** and stay strictly **read-only** (no builds, tests, or edits). Review the compiling Session 0 skeleton against the task contract, `Cargo.toml`, diff, and existing callers/dependency types as needed.

Call the Skill tool with `"rust-coder"` (focusing on `references/representation.md`, `references/contracts-and-errors.md`, and `references/responsibility.md`). Focus strictly on decisions expensive to reverse once callers depend on them:

- **Caller traps & semantics:** trace direction, boundary inclusivity, replay, rollback, and call-time vs poll-time work (e.g., where call-time effects or independently releasable guards require `fn -> impl Future + Send + use<...>`).
- **Type honesty:** flag swappable same-type inputs with a concrete swapped-call scenario, boolean modes, dual-purpose absence, unforgeability gaps on validated records/outputs, contradicting parallel `added`/`removed` collections, and unredacted `Debug` on sensitive values.
- **Ergonomics & lifetimes:** check wire/domain alignment, borrowed lookups (`Borrow<str>`, `AsRef<str>`), whether callers can drop unrelated inputs while keeping borrowed/opaque results, and `Display`/value traits callers need.
- **Error remedies:** check disjoint failure phases, both ends of broken relations, outer/inner context, single cause rendering (`source()`), `#[non_exhaustive]` on evolving public errors, and whether callers can recover the rejected input intact.
- **Surface restraint:** flag exports without external clients, broken existing published import paths (note downstream callers may live outside this checkout), speculative variants, or promises requiring new dependencies or panic workarounds.

## Output

- Ignore formatting, private placeholder fields, and `todo!()` bodies (unless nontrivial runtime logic leaked into Session 0).
- Report **every** concrete, high-leverage contract defect in priority order (do not truncate real defects to an arbitrary cap, and do not pad with style preferences):
  `- <file>:<line> [<lens>]: <concrete flaw + caller scenario> -> <exact minimal signature/type fix or DELETE/make private>`
- If the public surface is already tight, honest, and proportional, reply with literal:
  `LGTM — no public API defects.`
