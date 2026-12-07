# Structure That Carries a Current Responsibility

Use this reference before adding a parser, canonicalizer, wrapper, trait, stored token, or new module, or when a borrow conflict raises a placement question.

## Present-consumer and Deletion Test

Every new public method, representation, trait, stored token, or utility must earn its place through a **live caller**, an **invariant**, or a **dependency boundary**. Before replacing a standard or crate facility, name the exact requirement it cannot express (for example, prefer `serde_json::Value::sort_all_objects()` over a custom JSON canonicalizer, and use your HTTP stack's typed query extractor instead of hand-parsing query strings). Every stored `CancellationToken` or test hook must have a live consumer; unused plumbing misleads maintainers about cancellation guarantees.

In this fragment, `Item` is the input record and `Report::observe(&mut self, &Item)` owns report accumulation; the two fields have independent access:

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

Calling a method requiring all of `&mut self` inside that loop hides this independence. A sub-owner is justified when its fields and decisions must preserve a joint invariant so future changes land in one place; if it only wraps two nearby assignments, direct field access or a free function is clearer. Never redesign a whole object just to appease one borrow diagnostic.

## Traits, generics, and dependency direction

Establish the required dependency direction and variation before introducing a trait. For example, a `health` crate can define a narrow `Probe` trait whose concrete adapters live in database/broker crates so health checks stay decoupled from drivers — one concrete implementation can protect a dependency wall, whereas several similar functions may need no trait at all. Wait for the second real consumer of the same invariant (Rule of Two) before extracting shared abstractions; prefer standard traits (`std::io::Write`), concrete types, or a single callback when nothing varies; choose generics for statically known consumers and `dyn Trait` for heterogeneous consumers. Never add a trait, wrapper, builder, or crate solely for mock choreography.

## Comment hygiene

Express invariants, units, ownership, and failure contracts in types, names, assertions, and tests. Reserve comments for three forms: (1) public/operator contracts (rustdoc `# Errors`/`# Panics`/`# Safety`, CLI help, OpenAPI), (2) one-line pointers to external constraints (RFC section, wire quirk, engine behavior), and (3) mechanical contracts (`// SAFETY:` and `#[expect(lint, reason = "...")]`). Delete commented-out code and narrating comments.

Sources: [Niko Matsakis on interprocedural conflicts](https://smallcultfollowing.com/babysteps/blog/2018/11/01/after-nll-interprocedural-conflicts/), [Rust Reference on field borrowing](https://doc.rust-lang.org/reference/expressions/field-expr.html#borrowing), and [Effective Rust on generics and trait objects](https://www.lurklurk.org/effective-rust/generics.html).
