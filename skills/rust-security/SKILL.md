---
name: rust-security
description: >-
  Harden Rust security boundaries: fail-closed auth, JWT profile separation (RFC 8725),
  SSRF-safe outbound HTTP, bounded decompression/archives, and secret/PII redaction.
license: MIT OR Apache-2.0
---

# Rust Security Boundaries

Encode trust boundaries in types and mechanical lints (`clippy.toml`) so unsafe shortcuts fail at compile time, and back every defensive boundary with a negative test.

## Fail-Closed Identity & JWT Hygiene

- **Fail closed everywhere:** on missing, ambiguous, expired, or unparseable credentials, tenant claims, or configuration secrets, reject immediately with zero silent fallback to defaults, anonymous roles, or permissive modes.
- **Separate JWT verification profiles (RFC 8725 §§3.8–3.12):** bind each token class (user session, service-to-service, webhook, OIDC bridge) to an explicit verification profile pinning allowed signature algorithms (never `none` or symmetric/asymmetric confusion), `typ`, `iss`, `aud`, clock skew, and JWKS freshness. Never call `jsonwebtoken::dangerous::insecure_decode*` on trust paths, and write a negative test proving a valid token from profile A is rejected by profile B.
- **TLS verification:** never bypass certificate verification (`rustls::*::dangerous`) outside explicitly audited test fixtures.

## Outbound Egress (SSRF) & Amplification Bounds

- **Split trusted vs untrusted outbound HTTP clients by type:** use separate client types for fixed trusted upstreams and dynamic/user-supplied URLs. Untrusted egress must resolve DNS explicitly, validate every resolved IP against private/loopback/link-local/metadata/CGNAT ranges (both IPv4 and IPv6, including IPv4-mapped IPv6), connect directly to the validated IP (preventing DNS rebinding), re-validate every HTTP redirect hop, and cap response body bytes and timeouts.
- **Bound decompression, archives, and decoding before allocating:** never call unbounded helpers (`zstd::decode_all`, `zstd::bulk::decompress`, `tar::Archive::unpack`, `lz4_flex::block::decompress_size_prepended`). Enforce explicit compressed and decompressed byte caps, zstd window-log limits, and entry counts; extract tar/zip entries manually while rejecting path traversal (`..`, absolute paths), symlinks/hardlinks/device nodes, and oversized entries. Prefer `flate2::read::MultiGzDecoder` over single-member `GzDecoder` to avoid silent truncation on concatenated gzip streams.
- **Bound queues and post-cancel work:** cap request body sizes, queue depths, nesting depth, and concurrent work before allocating so untrusted callers cannot trigger OOM or CPU amplification.

## Secret & PII Redaction Across Every Output

- **Never `#[derive(Debug)]` on types holding secrets or PII:** wrap credentials, tokens, API keys, and sensitive user fields in redacted newtypes (or `secrecy::SecretBox` / manual `fmt::Debug` emitting `<redacted>`). Zeroize long-lived key material in memory on drop where appropriate.
- **Scrub the entire `Error::source()` chain and panic hooks:** ensure error `Display`, structured log fields, HTTP `Problem` responses, and production panic hooks never emit raw request payloads, SQL parameter values, auth headers, tokens, or PII — even when `RUST_BACKTRACE=1` is set on a hardened service panic hook.
- **Prove every defense negatively:** every auth check, JWT profile boundary, SSRF blocklist (IPv4, IPv6, IPv4-mapped, redirect), decompression cap, and `Debug`/`Display` redaction rule requires a negative test asserting rejection or `<redacted>` output.

## Done When

- Every trust boundary fails closed, separates trusted vs untrusted outbound egress, bounds decoded/decompressed bytes before allocation, and redacts secrets/PII across `Debug`, `Display`, `Error::source()`, logs, and responses.
- Every defensive invariant has a passing negative test that fails if the guard is weakened or removed.
