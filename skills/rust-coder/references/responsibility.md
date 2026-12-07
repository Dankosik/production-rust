# Structure That Carries a Current Responsibility

Use this reference when a borrow conflict, helper, trait, or module split raises an unresolved placement question. The **Deletion Test** asks what becomes harder to preserve if the proposed structure is removed. Apply the same test to stored tokens, hooks, and custom utilities: every stored `CancellationToken` or hook must have a live consumer (unused plumbing misleads human reviewers about cancellation guarantees), and before authoring a parser, canonicalizer, or helper, check whether `std` or an existing crate dependency already owns it (for example `serde_json::Value::sort_all_objects()` or `axum::extract::Query`).

## Disjoint responsibilities and borrow independence

In this fragment, `Item` is the input record and `Report::observe(&mut self, &Item)` owns report accumulation. The two fields have independent access:

```rust
struct Item;

struct Report {
    seen: usize,
}

impl Report {
    fn observe(&mut self, _item: &Item) {
        self.seen += 1;
    }
}

struct Batch {
    items: Vec<Item>,
    report: Report,
}

impl Batch {
    fn inspect(&mut self) {
        for item in &self.items {
            self.report.observe(item);
        }
    }
}
```

Calling a method requiring all of `&mut self` inside that loop would hide this independence. A report owner is justified if its fields and operations belong together and multiple decisions must preserve that relationship. If it merely packages two nearby assignments, direct field access or a free function taking the required fields is clearer. Check the next accepted change: does the structure let its rule change in one place, or force the reader to visit more places for the same operation? Do not redesign an entire object for a single borrow-checker diagnostic.

## Traits, concrete types, and Rule of Two

Establish the required dependency direction and variation before introducing a trait. For example, a `health` crate can accept provider-defined checks without depending on database or broker crates by defining a narrow `Probe` trait whose concrete adapters live in the database/broker crates. Neither existing `dyn` usage nor the number of implementations alone proves an abstraction necessary: one implementation can protect a real dependency-direction wall, while several similar functions may need no new interface at all.

Wait for the second real consumer of the **same invariant and reason to change** (Rule of Two) before extracting a shared abstraction; leave accidental similarity local. Prefer an existing standard trait when it expresses the variation (such as `std::io::Write` for a synchronous output sink). A concrete type is enough when no variation or dependency wall exists. A callback may carry one varying operation without a new trait family. Choose generics for a statically known consumer and `dyn Trait` for an erased or heterogeneous consumer; neither spelling is a quality ranking. Never add a trait, wrapper, builder, or crate solely to mock internal choreography.

## Comment hygiene

Express invariants, units, ownership, and failure contracts in types, names, assertions, and behavioral tests rather than prose narration. Reserve comments for three high-signal forms:

1. **Public/operator contracts:** rustdoc for public APIs (`# Errors`, `# Panics`, `# Safety`), CLI help, or OpenAPI descriptions.
2. **External constraints:** a one-line pointer to an RFC section, upstream issue, wire quirk, or database engine behavior (name it rather than re-explaining the textbook).
3. **Mechanical contracts:** `// SAFETY:` on every `unsafe` block and `#[expect(lint, reason = "...")]` on every justified suppression.

Delete commented-out code blocks and narrating comments that restate what the next line already says.

Sources: [Niko Matsakis on interprocedural conflicts and factoring costs](https://smallcultfollowing.com/babysteps/blog/2018/11/01/after-nll-interprocedural-conflicts/), [Rust Reference on independent fields](https://doc.rust-lang.org/reference/expressions/field-expr.html#borrowing), and [Effective Rust on generics and trait objects](https://www.lurklurk.org/effective-rust/generics.html).
