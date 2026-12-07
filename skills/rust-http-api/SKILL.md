---
name: rust-http-api
description: >-
  Build or audit Rust HTTP/Axum APIs: auth-before-decode precedence (401 before 400/422),
  FromRequestParts extractors, SSE permit custody, Idempotency-Key semantics, and RFC 9457 Problem.
license: MIT OR Apache-2.0
---

# Rust HTTP & API Contracts

Design HTTP and Axum boundaries so authentication, admission limits, error shapes, idempotency, and OpenAPI schemas hold structurally rather than by handler convention.

## Authentication & Extractor Precedence

- **Enforce auth structurally at the outer router layer:** mount authentication middleware (`route_layer` or an outer auth service) so unauthenticated requests to unknown paths or disallowed methods fail with `401 Unauthorized` before `404`/`405`, and run a typed `FromRequestParts` auth extractor **first (leftmost)** in handler signatures ahead of `Path`, `Query`, `Header`, and body (`Json`/`Form`) extractors.
- **Avoid runtime `Extension<T>` drift:** prefer typed `FromRequestParts` extractors backed by router state over raw `Extension<T>` (which silently panics or returns `500` at runtime when middleware ordering drifts).
- **`401` before `400`/`422` (with RFC 6750 §3.1):** reject missing or invalid credentials with `401` before decoding or validating business payloads, while preserving RFC 6750 `400 invalid_request` for syntactically malformed `Authorization` headers and explicit protocol exceptions (such as OAuth2 token endpoints under RFC 6749 §5.2).
- **Distinguish `403` vs concealing `404`:** return `403 Forbidden` when identity is valid and resource existence is non-secret, and `404 Not Found` when concealing cross-tenant or unauthorized resource existence.

## Admission Custody, Streaming & SSE

- **Admit before allocating or doing I/O:** acquire request concurrency permits before buffering bodies or calling downstream services, and attach every permit to the actual resource lifetime it bounds.
- **Decouple SSE slow clients from producer bulkheads:** give streaming/SSE response bodies a `CancellationToken` `DropGuard` so client disconnect signals cancellation promptly, while the deadline-bounded producer task owns the backend bulkhead permit (a slow reader must not pin an upstream worker slot indefinitely).
- **Poll-independent reclamation on streaming downloads:** when a streaming response body holds a downstream connection or cursor, tie permit and resource cleanup to a wall-clock deadline or cancellation guard that fires even if the client stops polling.
- **Post-header errors:** once response headers are flushed on a stream or SSE connection, report failure via stream termination or an explicit protocol error event — never attempt to overwrite the HTTP status code.

## Idempotency, Conditional Requests & RFC 9457

- **`Idempotency-Key` contract:** scope keys to `(tenant, caller, key)` and fingerprint `(method, route, request body)`. Return **`422`** when the same key is replayed with a mismatched payload and **`409`** when an identical request is still in flight. Annotate idempotent request DTOs with `#[serde(deny_unknown_fields)]` so unknown fields cannot slip through replay without triggering a `422` fingerprint mismatch. Persist only terminal outcomes (`2xx` and deterministic terminal failures); never cache pre-execution `4xx`/`5xx` rejections, and route post-start uncertain failures through recovery.
- **Conditional requests and patch semantics:** evaluate `If-Match` preconditions (RFC 9110) before method-specific `404` where applicable, match full tag lists and `*` in `If-None-Match`, and distinguish `omitted` vs explicit `null` on partial updates (`Option<Option<T>>` or dedicated patch enum).
- **Machine-readable RFC 9457 `Problem` errors:** route all HTTP error responses (including custom `Json`/`Query`/`Path` extractor rejections, which default to `text/plain` in raw Axum) through a single typed RFC 9457 `Problem` renderer with stable machine-readable error codes and zero raw internal errors, stack traces, or secrets. Keep OpenAPI specs generated from or verified against live router definitions in CI.

## Done When

- Unauthenticated requests with malformed JSON bodies return `401` (not `400`/`422`), extractor rejections render structured RFC 9457 `Problem` payloads, and `Idempotency-Key` mismatch (`422`) and in-flight conflict (`409`) paths have negative tests against a mounted `Router`.
- Streaming/SSE handlers hold zero upstream bulkhead permits hostage to slow or stalled clients, and OpenAPI definitions match live routes and status codes.
