# Release PUT: complete writable metadata replacement

## Operation

`PUT /api/v1/releases/{release_id}` — administrator Bearer JWT required.

PUT is supported on a **single existing release**, not a release collection,
track or comment. Existing PATCH endpoints remain partial updates and behave as
before. Unknown releases return 404; PUT never performs an upsert.

## Complete field set

All nine keys are required. Omitting a key returns 400, not an implicit partial
update. Use explicit null for unknown year/released/country and empty arrays for
cleared genres/styles/labels. Nested artists/formats/labels arrays are replaced,
not merged. The existing metadata validators and limits apply.

```http
PUT /api/v1/releases/<response-id>
Authorization: Bearer <admin-token>
Content-Type: application/json
```

```json
{
  "title": "Replacement Vinyl",
  "artists": [{"name": "Replacement Artist"}],
  "formats": [{"name": "Vinyl", "quantity": 1}],
  "year": 2024,
  "released": "2024-03-01",
  "country": "UK",
  "genres": ["Rock"],
  "styles": [],
  "labels": []
}
```

Do not copy this into a source release unless you intend to change its metadata.
For demonstration, POST your own temporary release and use that response ID.

## Replacement boundary

This operation replaces the entire **writable metadata representation**. It does
not mean the client can overwrite the database document: `_id`, source,
discogs_release_id, created_at/created_by, seed markers and internal revision
are server-managed, while tracks/comments are separately managed resources.
Supplying any of these as body fields is rejected with 400.

A real change updates the internal revision, updated_at, updated_by and
metadata_modified. The existing compare-and-swap commit rejects concurrent
conflicts with 409 without overwriting the winner's changes.

## Idempotence

The server validates/normalizes the full payload. If all nine fields already
match, it returns 200 without a database write: no revision increment, no new
updated_at, and no duplicated children. The same response data is returned for
an immediate identical replay. If another client has changed the resource in
between, a later PUT can intentionally restore the submitted metadata.

## Responses

- 200: `{ "data": <updated release summary> }`; Cache-Control: no-store.
- 400: invalid ID/body, missing/extra fields, invalid types/ranges/dates/query.
- 401: missing/invalid/expired/revoked Bearer token.
- 403: authenticated ordinary user.
- 404: release does not exist; no implicit create.
- 409: internal revision conflict or corrupt revision.
- 413: request over 65536 bytes, or document size limit exceeded.
- 415: request is not JSON.
- 503: database unavailable.

Use PATCH if only one or a few metadata fields should change. Child resources
continue to use their existing POST/PATCH/DELETE operations; this addition does
not change their semantics.

## Verification

`tests/test_put_api.py` contains 50 integration cases, writing only to an owned
UUID-named disposable database. Coverage includes full replacement, every
missing key, immutable-field injection, type/range/date/JSON/size checks,
permissions, revoked tokens, no upsert, exact no-op replays, original-source and
child preservation, concurrent conflict and unchanged PATCH behaviour.

The Postman CRUD folder also contains eight new PUT/persistence checks. Current
full execution counts and real results are in the candidate evidence directory;
do not substitute an older historical Runner screenshot for the current run.
