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

Carry invariants, units, ownership, and failure contracts in types, names, assertions, and tests (including tests pinning any deviation from `std` or a dependency). Write comments strictly for three purposes:

1. **User- or operator-facing docs:** `utoipa`/OpenAPI descriptions, `clap` CLI help, public crate rustdoc, and operator config notes.
2. **Irreducible non-local constraints:** a one-line link to an external constraint (RFC section, provider limit, upstream issue) or a one-line concurrency/ordering invariant (lock order, `Ordering::Release`/`Acquire` pairing, cancel-safety) that types and tests cannot encode.
3. **Mechanical contracts:** `// SAFETY:` on `unsafe`, `#[expect(lint, reason = "...")]`, and tool directives.

Delete commented-out code and explanatory prose comments (`//`, `///`, `//!`) in touched code.

Sources: [rust-analyzer Style — Order of Items](https://rust-analyzer.github.io/book/contributing/style.html), [Niko Matsakis on interprocedural conflicts](https://smallcultfollowing.com/babysteps/blog/2018/11/01/after-nll-interprocedural-conflicts/).
