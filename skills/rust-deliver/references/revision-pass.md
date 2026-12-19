# Cold Revision Pass (Test-Freeze)

Start with a **fresh context window**. You are the next maintainer reading working Rust that already passes its tests. Start at a real call site: *which reasonable assumption about the next operation could fail, and where can a maintainer see why?*

Call the Skill tool separately with `"rust-coder"` and `"engineering-craft"` for design, lock-hygiene, error, and comment rules.

## Scope and Freeze Contract

- Read every file in scope from the crate root down before editing. For new production files you own the full structure; for existing files inspect `git diff -U5 <base>..HEAD -- <file>` and restrict edits to changed functions, types, and cohesive units (including extracted submodules).
- **Strict test & contract freeze:** treat all tests (including inline `#[cfg(test)]` modules) as read-only evidence. Keep exported names/signatures, named outcomes, states, error variants, dependencies, and non-Rust files fixed.
- **Exact behavioral parity:** preserve validation precedence, HTTP statuses/headers/bodies, diagnostics, metrics, cancellation, fairness, partial progress, lazy fallback, bounds, and redaction.

## What Earns a Change

- Apply `"rust-coder"` and `"engineering-craft"` strictly where a concrete simplification improves call-site honesty, gives a shared invariant one owner (based on shared contracts, not coincidental syntax), trims lock scope, removes `Deletion Test` wrappers/speculative generality, puts the public contract before private mechanics, or cleans comment hygiene.
- **Restraint:** leave sound code alone; stop once remaining ideas are matters of taste.
- **Suspected defects:** never silently change behavior inside this revision diff — report reproducible defects under `## Suspected defects` so the coordinator fixes them separately with a failing regression test first.

## Handoff

Re-read the final diff cold once more. Run assigned checks and leave edits uncommitted in production `*.rs` only (the coordinator verifies test freeze and identical sorted test inventory). End with these exact headings:

- `## Changes` (grouped by structural change)
- `## Left alone`
- `## Suspected defects` (`<file>:<line> <trigger> -> <actual vs expected>` or literal `None`)
