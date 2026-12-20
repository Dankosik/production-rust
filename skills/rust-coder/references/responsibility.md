# Seams, Module Layout, and Comment Hygiene

For deep-module vocabulary and build/CI script discipline, call the Skill tool with `"engineering-craft"`. For crate and `std` checks, call `"rust-dependencies"`.

## Module Structure and Responsibility

- **Apply the `Deletion Test`.** Extract a common owner for related transitions, paired cleanup or a shared projection when callers would otherwise coordinate them. Prefer concrete types, closures or standard traits over single-adapter traits. Reserve `Arc<Inner>` for genuine shared handles.
- **Public contract first:** place public types, error enums, and entry-point signatures before private mechanics so maintainers read the contract before implementation details.
- **Crate layout.** A small cohesive crate can stay in `lib.rs`. When responsibilities change independently, use private modules and explicit named `pub use` re-exports. Give each new export one canonical path and preserve published import paths.

## Which fields does the operation need?

**Counterexample.** Borrowing the entire report for each write forces the caller to snapshot the labels before iteration.

```rust
struct Report {
    labels: Vec<String>,
    output: String,
}

impl Report {
    fn append_labels(&mut self) {
        for label in self.labels.clone() {
            self.append_line(&label);
        }
    }

    fn append_line(&mut self, label: &str) {
        self.output.push_str(label);
        self.output.push('\n');
    }
}
```

Borrow the two fields independently. If several callers share a formatting policy, extract a function taking `&mut String` and `&str`.

```rust
struct Report {
    labels: Vec<String>,
    output: String,
}

impl Report {
    fn append_labels(&mut self) {
        for label in &self.labels {
            self.output.push_str(label);
            self.output.push('\n');
        }
    }
}
```

## Comment Hygiene (Single Source of Truth)

Carry invariants, units, ownership, and failure contracts in types, names, assertions, and tests. Pin deliberate deviations from `std` or a dependency with tests.

Keep a concise rationale where a future maintainer could undo a non-obvious decision. Explain the constraint or trade-off behind a deliberate copy, compatibility choice, or ordering requirement. Link the external rule when it matters. Remove commented-out code and narration that repeats the implementation.

Preserve public rustdoc, OpenAPI descriptions, CLI help, and operator guidance. Keep them accurate when contracts change. Retain required `// SAFETY:` justifications for `unsafe`, lint reasons, and tool directives.

Sources: [rust-analyzer Style — Order of Items](https://rust-analyzer.github.io/book/contributing/style.html), [Niko Matsakis on interprocedural conflicts](https://smallcultfollowing.com/babysteps/blog/2018/11/01/after-nll-interprocedural-conflicts/).
