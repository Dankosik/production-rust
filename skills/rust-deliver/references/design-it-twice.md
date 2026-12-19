# Design It Twice (Parallel Interface Exploration)

Use this pattern before writing implementation code when an irreversible public, wire, persistence, or concurrency seam has genuine design trade-offs. Based on Ousterhout's *Design It Twice*: your first interface is rarely the deepest one.

Call the Skill tool with `"engineering-craft"` for the shared vocabulary (**deep module**, **interface**, **seam**, **adapter**, **leverage**, **locality**).

## 1. Frame the Problem Space

Write a concise user-facing summary of the seam to be designed:
- Hard constraints every candidate interface must satisfy (invariants, cancellation/failure guarantees, existing dependencies).
- What sits behind the seam and which callers sit in front of it.
- A tiny illustrative caller snippet grounding the constraints (not a finished proposal).

Present this to the user and immediately launch Step 2.

## 2. Spawn Parallel Fresh Subagents

Spawn **3+ subagents in parallel**, each with a **fresh context window** (never fork the parent conversation). Give each subagent the technical brief (file paths, constraints, `GLOSSARY.md`/ADRs if present, and `"engineering-craft"` vocabulary) plus a distinct design constraint so candidates are radically different:

- **Agent 1 (Minimal surface):** "Aim for 1–3 entry points max. Maximize `leverage` per entry point and hide all state/coordination behind the seam."
- **Agent 2 (Explicit typestate / protocol):** "Encode legal call order, ownership transfers, and failure recovery statically in Rust types so misuse fails at compile time."
- **Agent 3 (Common-caller ergonomics):** "Optimize for the 90% call site — make the default path trivial and hard to misuse while keeping escape hatches clean."
- **Agent 4 (optional, when external I/O crosses the seam):** "Design a sans-IO state core with narrow ports/adapters at the dependency boundary."

Require each subagent to return:
1. Rust interface sketch (types, signatures, invariants, ordering, cancellation, and error modes).
2. Realistic caller usage snippet (including error/cancel handling).
3. What complexity stays hidden behind the seam.
4. Trade-offs: where `leverage` and `locality` are strong, and where they thin out.

## 3. Compare and Recommend

Present each design cleanly, then compare them on **depth (`leverage`)**, **locality**, **seam placement**, and **failure/cancellation resilience**. End with an **opinionated recommendation** (or concrete hybrid) explaining which trade-off fits the project's constraints best, so the user can approve one design before moving to implementation.
