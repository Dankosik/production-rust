---
name: rust-security
description: >-
  Harden Rust security boundaries: fail-closed positive allowlists, JWT profile separation (RFC 8725),
  SSRF-safe outbound HTTP, bounded decompression/archives, and secret/PII redaction.
license: MIT OR Apache-2.0
---

# Rust Security Boundaries

Encode trust boundaries in types and mechanical lints (`clippy.toml`) so unsafe shortcuts fail at compile time, and back every defensive boundary with a negative test.

## Fail-Closed Identity, Allowlists & JWT Hygiene

- **Positive allowlists and fail-closed defaults:** on missing, ambiguous, expired, or unparseable credentials, tenant claims, or config secrets, reject immediately with zero silent fallback. Express eligibility with a single exhaustive positive allowlist rather than a denylist that drifts when new states or schemes appear.
- **Separate JWT verification profiles (RFC 8725 §§3.8–3.12):** bind each token class (user session, service-to-service, webhook, OIDC bridge) to an explicit verification profile pinning allowed algorithms (never `none` or symmetric/asymmetric confusion), `typ`, `iss`, `aud`, clock skew, and JWKS freshness. Never call `jsonwebtoken::dangerous::insecure_decode*` on trust paths, and prove with a negative test that a valid token from profile A fails profile B.
- **TLS verification:** never bypass certificate verification (`rustls::*::dangerous`) outside explicitly audited test fixtures.

## Outbound Egress (SSRF) & Amplification Bounds

- **Canonicalize before policy checks & split trusted vs untrusted clients by type:** use separate client types for fixed trusted upstreams and dynamic/user-supplied URLs. Before evaluating host/IP policy, canonicalize and unwrap inputs: require `https` and `!cannot_be_a_base()`, reject embedded userinfo, fragments, ASCII whitespace/control characters, and trailing-dot local/internal domains (`localhost`, `.local`, `.internal`), and check embedded IPv4 addresses via `Ipv6Addr::to_ipv4()` (covering both IPv4-mapped `::ffff:` and IPv4-compatible `::`) alongside translated/NAT64/6to4/Teredo prefixes. Resolve DNS explicitly, validate every resolved IP against loopback/private/link-local/metadata/CGNAT/multicast/broadcast/unspecified ranges, connect directly to the validated IP (preventing DNS rebinding), re-validate every redirect hop, and cap response bytes and timeouts.
- **Bound decompression, archives, and decoding before allocating:** never call unbounded helpers (`zstd::decode_all`, `zstd::bulk::decompress`, `tar::Archive::unpack`, `lz4_flex::block::decompress_size_prepended`). Enforce explicit compressed/decompressed byte caps, zstd window-log limits, and entry counts; extract tar/zip entries manually while rejecting path traversal (`..`, absolute paths), symlinks/hardlinks/device nodes, and oversized entries. Prefer `flate2::read::MultiGzDecoder` over single-member `GzDecoder`.
- **Bound queues and post-cancel work:** cap request body sizes, queue depths, nesting depth, and concurrent work before allocating.

## Secret & PII Redaction Across Every Output

- **Never `#[derive(Debug)]` on types holding secrets or PII:** wrap credentials, tokens, API keys, and sensitive fields in redacted newtypes (or discard raw secrets at decode time when only a hash/fingerprint is needed, and zeroize long-lived key material on drop where appropriate).
- **Scrub `Error::source()`, parser errors, and panic hooks:** ensure `Display`, structured logs, HTTP `Problem` responses, and production panic hooks never emit raw payloads, SQL parameters, auth headers, tokens, or PII — and do not log raw parser `Display` (`serde_json::Error`, etc.) when it can reflect untrusted input.
- **Prove every defense negatively:** every auth check, JWT profile boundary, SSRF blocklist (IPv4, IPv6, embedded IPv4, redirect), decompression cap, and redaction rule requires a negative test asserting rejection or `<redacted>` output.

## Done When

- Every trust boundary fails closed via positive allowlists, separates trusted vs untrusted egress with canonicalized SSRF validation, bounds decoded/decompressed bytes before allocation, and redacts secrets/PII across `Debug`, `Display`, `Error::source()`, logs, and responses.
- Every defensive invariant has a passing negative test that fails if the guard is weakened or removed.
