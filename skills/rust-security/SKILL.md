---
name: rust-security
description: >-
  Rust trust-boundary security. Use when handling auth/JWT, dynamic outbound HTTP (SSRF),
  untrusted paths/archives/subprocesses, or secrets.
license: MIT OR Apache-2.0
---

# Rust Security

Trace who can read data or trigger actions across every trust boundary, including retries and failures. Fail closed on missing, ambiguous, expired, or unparseable credentials, tenant scope, paths, or required config. Express eligibility with one exhaustive positive allowlist, and check authorization on the concrete object and action on every request.

Enforce crate-level API bans (`rustls::*::dangerous`, `jsonwebtoken::dangerous::*`, unbounded `zstd`/`tar`/`lz4_flex` helpers, single-member `GzDecoder`) mechanically via `lints/clippy.toml` where configured, and uphold the invariants below in code:

## Trust Boundaries

- **Identity (JWT / TLS):** bind each token class (user session, service-to-service, webhook, OIDC) to its own verification profile pinning allowed algorithms (rejecting `none` and symmetric/asymmetric confusion), `typ`, `iss`, `aud`, clock skew, and JWKS freshness (RFC 8725 §§3.8–3.12). Always verify signatures and TLS certificates on trust paths. Prove with a negative test that a valid token from one profile fails another.
- **Outbound HTTP (SSRF):** separate fixed trusted upstream clients from dynamic/user-supplied URL clients by type. On dynamic URLs:
  - reject embedded userinfo, whitespace, control characters, fragments, and `cannot_be_a_base()` URLs;
  - canonicalize hostnames (accounting for trailing dots) and allow only explicitly permitted schemes and addresses;
  - resolve DNS explicitly, validate every resolved IP (applying IPv4 policy to IPv4-mapped IPv6 `::ffff:` and rejecting deprecated IPv4-compatible, loopback, private, link-local, metadata, CGNAT, and translated ranges);
  - connect directly to the validated IP (preventing DNS rebinding) and re-validate every redirect hop.
- **Filesystem and subprocesses:** on untrusted workspaces, archives, or user paths, reject `..`, absolute paths, symlinks, hardlinks, and device nodes. In mutable trees, enforce containment at open time (`O_NOFOLLOW` / `openat` / `cap-std`) instead of racy [canonical path checks (TOCTOU)](https://doc.rust-lang.org/std/fs/index.html#time-of-check-to-time-of-use-toctou). Launch subprocesses strictly via `Command::new` + `.arg` (never shell strings), separating caller-controlled values from flags (`--` where supported).
- **Amplification and decompression:** bound input bytes, nesting depth, decompressed output size, decompression window logs, worker count, and post-cancel work before spending resources. Stream decompression with explicit byte caps (use `flate2::read::MultiGzDecoder` for gzip so multi-member streams are not silently truncated).
- **Redaction:** implement custom redacted `Debug` on types holding secrets or PII (never `#[derive(Debug)]`). Audit the full `Display` and `Error::source()` chain to logs, HTTP responses, and panic hooks so inner parser errors never leak raw untrusted values or credentials, and verify required allowlisted diagnostic fields are still emitted.

## Done When

- Every touched trust boundary has negative tests (and positive diagnostic-field assertions where redaction applies) with verified non-zero test counts (and `cargo test --doc` for `compile_fail` boundaries); remember that Clippy bans alone do not prove data safety.
