# Hot-Path Idioms Without Premature Complexity

Use this reference when reviewing or optimizing allocation-heavy paths, generic entry points, large error variants, or buffered I/O.

## Outlining generic entry points and zero-alloc lookups

Delegate large generic entry points (`impl AsRef<Path>`, `impl Into<T>`) immediately to a non-generic inner function when instantiated across many distinct types to curb monomorphization bloat, and update hit-heavy borrowed keys via `get_mut` before cloning for `insert` (on owned keys or miss-heavy workloads, `entry(key)` performs a single lookup):

```rust
use std::collections::BTreeMap;
use std::path::Path;

fn count_extension(counts: &mut BTreeMap<String, usize>, path: impl AsRef<Path>) {
    count_extension_inner(counts, path.as_ref());
}

fn count_extension_inner(counts: &mut BTreeMap<String, usize>, path: &Path) {
    let ext = path
        .extension()
        .and_then(|raw| raw.to_str())
        .unwrap_or("");
    if let Some(slot) = counts.get_mut(ext) {
        *slot += 1;
        return;
    }
    counts.insert(ext.to_owned(), 1);
}
```

## Boxing cold variants, streaming formatters, and explicit flushes

Box rare large `enum`/`Result::Err` variants or sub-futures (`Box::pin`) when variant skew inflates hot `Result` frames, and prefer `fmt::from_fn` or slice iterators (`chunks_exact`, `windows`, `chunk_by`) over temporary `Vec<String>` buffers:

```rust
use std::fmt;

struct Diagnostics {
    header: [u8; 256],
}

enum DecodeError {
    Empty,
    Corrupt(Box<Diagnostics>),
}

fn join_comma(items: &[&str]) -> impl fmt::Display {
    fmt::from_fn(move |f| {
        for (index, item) in items.iter().enumerate() {
            if index > 0 {
                f.write_str(",")?;
            }
            f.write_str(item)?;
        }
        Ok(())
    })
}
```

Reuse caller buffers with `dst.clone_from(&src)`, drop spare capacity on long-lived uniquely owned collections with `Box<[T]>` / `Box<str>`, and use `Arc<str>` only when ownership is shared. Flush buffered writers explicitly: `.flush()` on `std::io::BufWriter` (drop ignores flush errors), `.flush().await` on `tokio::io::BufWriter` (drop silently discards buffered bytes), and `.shutdown().await` only when owning stream EOF (never on a temporary wrapper around a borrowed/reused `TcpStream`, where it performs a TCP half-close).

**When to stay plain:** keep direct unboxed representations and non-outlined helpers on cold paths when neither measurements nor clear variant skew justify indirection.

Sources: [Nicholas Nethercote, *The Rust Performance Book*](https://nnethercote.github.io/perf-book/), [Clippy `large_enum_variant`](https://rust-lang.github.io/rust-clippy/master/index.html#large_enum_variant), and [`std::fmt::from_fn`](https://doc.rust-lang.org/std/fmt/fn.from_fn.html).
