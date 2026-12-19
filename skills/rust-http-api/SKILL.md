---
name: rust-http-api
description: >-
  Rust HTTP and Axum boundaries. Use when changing routes, auth extractors, RFC 9457 errors,
  Idempotency-Key/ETag writes, SSE, or OpenAPI.
license: MIT OR Apache-2.0
---

# Rust HTTP API

## Response and Auth Precedence

- **Auth-before-decode extractor order:** on protected routes, put a typed proven principal (`VerifiedPrincipal` or a private `FromRequestParts` extractor with narrow trusted construction) as the **first (leftmost)** handler argument ahead of `Path`, `Query`, other header extractors, and body (`Json`/`Form`) extractors. `Extension<T>` alone neither proves authentication nor prevents middleware drift from becoming `500`.
- **Mounted `Router` failure precedence:** verify on the mounted `Router` that an unauthenticated request with a malformed body returns `401` with `WWW-Authenticate: Bearer` ahead of `400`/`422` (preserving RFC 6750 `400 invalid_request` for syntactically malformed `Authorization` headers and documented protocol exceptions such as RFC 6749 §5.2 token endpoints).
- **Unmatched routes and methods:** `Router::route_layer` skips unmatched routes; wrap fallbacks with an outer `Router::layer` when auth protects unknown paths and disallowed methods (`401` ahead of `404`/`405`). Distinguish `403 Forbidden` from concealing `404 Not Found`.
- **Sanitized RFC 9457 errors:** normalize all `4xx`/`5xx` application and framework rejections (`Path`, `Query`, `Json`, fallbacks) into `application/problem+json` with stable error codes, preserving `Allow` on `405` and keeping raw internal errors, SQL, stack traces, and secrets out of responses.

## Retries, Idempotency, and Preconditions

- **Idempotent writes (`Idempotency-Key`):** re-check current permissions on replays too; use `#[serde(deny_unknown_fields)]` on closed request shapes [without flattening](https://serde.rs/container-attrs.html#deny_unknown_fields); bind the key to `(tenant, caller, method, route, canonical body, preconditions)`; return `422` on mismatch without mutating state or evicting warm caches, return `409` on an in-flight duplicate, and cache only terminal outcomes (`2xx` and deterministic failures).
- **Partial updates (`PATCH`):** distinguish omitted fields from explicit `null` with `Option<Option<T>>` or a tri-state enum.
- **Conditional requests and body budgets:** verify `If-Match` `404` vs `412` precedence per [RFC 9110 §13.2.1](https://www.rfc-editor.org/rfc/rfc9110.html#section-13.2.1); support tag lists, `*`, and weak tags (`W/"..."`) for `If-None-Match`. Align `DefaultBodyLimit` with domain payload budgets (including JSON framing/escaping) so oversized bodies fail before unbounded allocation.

## Streaming and Post-Header Ownership

- **Separate admission from stream lifetimes:** request-admission layers (such as Tower `ConcurrencyLimitLayer`) typically release their permit once response headers flush. On SSE responses, attach a `CancellationToken` drop guard to the response body while holding the backend bulkhead permit on a deadline-bounded producer task.
- **Poll-independent reclamation:** on streaming downloads holding downstream connections or cursors, enforce wall-clock reclamation even if the client stops reading.
- **Post-header errors:** once headers flush, signal failure through the stream's error event and close cleanly — the HTTP status code can no longer change.

## Compatibility and Done When

- Generate or verify OpenAPI specs against live routes in CI, run breaking-change diffs against the base spec, and preserve rolling upgrade/rollback (`N` / `N-1`) compatibility.
- **Done when:** mounted-`Router` tests (`tower::ServiceExt::oneshot`) verify auth precedence, sanitized RFC 9457 errors, idempotency/precondition edge cases, and OpenAPI parity.
