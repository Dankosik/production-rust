---
name: rust-http-api
description: >-
  Build or audit Rust HTTP/Axum APIs: outer Router::layer auth precedence (401 before 404/405/400/422),
  typed FromRequestParts extractors, body limits, SSE permit custody, Idempotency-Key, and RFC 9457.
license: MIT OR Apache-2.0
---

# Rust HTTP & API Contracts

Design HTTP and Axum boundaries so authentication, body/admission limits, error shapes, idempotency, and OpenAPI schemas hold structurally rather than by handler convention.

## Authentication, Outer Layer & Extractor Precedence

- **Single auth owner and `401` precedence:** protected handlers take a typed proven principal (`VerifiedPrincipal` or a private `FromRequestParts` extractor with narrow trusted construction) **first (leftmost)** ahead of `Path`, `Query`, `Header`, and body (`Json`/`Form`) extractors — never raw `Extension<T>` (which silently returns `500` or panics on middleware drift and lets arbitrary layers forge a domain type).
- **Respect Axum `Router::layer` vs `Router::route_layer` semantics:** `Router::route_layer` runs *only* on matched routes; when unauthenticated requests to unknown paths and disallowed methods must also fail with `401 Unauthorized` + `WWW-Authenticate: Bearer` before `404`/`405`/`400`/`422`, mount auth as an outer `Router::layer` wrapping fallbacks (preserving RFC 6750 `400 invalid_request` on syntactically malformed `Authorization` headers and explicit protocol exceptions such as OAuth2 token endpoints under RFC 6749 §5.2). Prove rejection precedence and fallbacks with mounted router tests.
- **Distinguish `403` vs concealing `404`:** return `403 Forbidden` when identity is valid and resource existence is non-secret, and `404 Not Found` when concealing cross-tenant or unauthorized resource existence.

## Body Limits, Admission Custody & Streaming/SSE

- **Align transport body limits with domain budgets:** coordinate `DefaultBodyLimit` / bounded body readers with configured payload limits (leaving headroom for JSON framing and escaping) so valid large payloads (e.g., `> 2 MiB`) are not rejected with false `413` while oversized wire bodies still fail `413` before allocation.
- **Separate permit lifetimes:** acquire request concurrency permits before buffering or downstream I/O, and tie each permit to the exact lifetime it bounds. On SSE/streaming responses, give the response body a `CancellationToken` `DropGuard` so client disconnect cancels promptly while the deadline-bounded producer task owns the backend bulkhead permit; attach poll-independent wall-clock reclamation to streaming downloads holding downstream connections or cursors. Once response headers flush, report errors via stream termination or a protocol error event — never overwrite the status code.

## Idempotency, Conditional Requests & RFC 9457

- **`Idempotency-Key` contract:** scope keys to `(tenant, caller, key)` and fingerprint `(method, route, canonical body, preconditions)`. Annotate write DTOs with `#[serde(deny_unknown_fields)]` so unknown fields cannot bypass replay fingerprints; return **`422`** on payload/operation mismatch (without mutating DB or evicting warm cache) and **`409`** on in-flight duplicates. Persist only terminal outcomes (`2xx` and deterministic terminal failures); reconcile post-start uncertain failures through recovery.
- **Conditional requests and patch semantics:** evaluate `If-Match` strictly per the endpoint contract and RFC 9110 §13.2.1 (accounting for when a missing resource yields `412 Precondition Failed` vs unconditional `404`), support full lists, `*`, and weak tags (`W/"..."`) in `If-None-Match`, and distinguish `omitted` vs explicit `null` on partial updates (`Option<Option<T>>` or a dedicated patch enum).
- **Machine-readable RFC 9457 `Problem` errors:** normalize all `4xx`/`5xx` responses — including framework `Path`/`Query`/`Json`/fallback rejections (which default to `text/plain` in raw Axum) — into `application/problem+json` with stable error codes and zero raw internal errors, SQL, stack traces, or secrets (preserving `Allow` on `405`). Keep OpenAPI specs generated from or verified against live routes in CI.

## Done When

- Unauthenticated requests to unknown paths, disallowed methods, or malformed payloads return `401` per route contract, all framework rejections render sanitized RFC 9457 `Problem` JSON, and `Idempotency-Key` (`422`/`409`) and body-limit scaling have mounted-`Router` tests.
- Streaming/SSE handlers hold zero upstream bulkhead permits hostage to slow or stalled clients, and OpenAPI definitions match live routes and status codes.
