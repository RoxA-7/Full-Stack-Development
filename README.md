# COM661 Vinyl Record Discussion API

**Weiqi Luo — B01089309** | CW1 backend | Flask + PyMongo + MongoDB

## Public repository scope

This public repository contains project code, tests, Postman collections,
project documentation and selected coursework deliverables. Local secrets,
user exports containing password hashes, the MongoDB/source-dataset ZIPs that
contain those exports, installer binaries, temporary restore copies and
instructor-provided course materials are intentionally excluded. The original
submission files remain available in the local project; do not treat GitHub as
a complete backup of private files. Restore instructions referring to the two
data ZIPs require the separately held local submission pack.

Recording checklist, detailed walkthrough and English narration (Chinese guide):
[`CW1_最新版录视频指导.md`](CW1_最新版录视频指导.md).

## Start here

- Fresh-machine restore and administrator setup: `docs/REVIEW_SETUP.md`.
- Current deliverables: **`submission/`** (the only active submission pack).
- Old version packs have been deleted at your request; only this current pack remains.
- The frontend is not required for CW1 and is not included. This is a local
  coursework server, not a public production deployment.

## Implemented

**25 operations in five Blueprints**: catalogue, auth, writes, statistics and
recommendations. The extra value is domain functionality, not route count.

- Release → tracks[] → comments[]: public reads and protected POST/PATCH/DELETE.
- Administrator PUT replaces all nine writable release metadata fields; exact
  normalized replay is a no-op. IDs/source/child resources are preserved.
- Explainable similar-release recommendations: genre/style set overlap,
  weighted score, exact reasons, candidate filters, stable ranking and paging.
  No comments or invented audience/popularity signals enter the score.
- Registration/login/profile/admin check and persistent JWT logout; bcrypt,
  administrator metadata permissions and comment author/admin permissions.
- Literal text search, combined field/year-range filters, projections, pagination
  and genre/discussion-activity aggregation.
- Strict type/range/body/JSON validation, public-field whitelists, atomic cascades
  and internal revision compare-and-swap conflicts rather than silent overwrites.

PATCH remains partial. PUT is complete writable metadata replacement on a single
existing release, never an upsert. The optional MONGO_DATABASE setting preserves
the original cw1_vinyl default when unset. Existing operations remain unchanged.

## Restore and run

Requires Python 3.12 and independently running MongoDB. The recommendation
pipeline uses $sortArray and requires **MongoDB 5.2+** (tested on 8.0.32).

```powershell
python -m pip install -r dev/requirements.txt
# After importing the collection exports into a NEW cw1_vinyl_review database:
python dev/bootstrap_admin.py --database cw1_vinyl_review --username review_admin
$env:MONGO_DATABASE = 'cw1_vinyl_review'
python app.py --port 5002
```

The bootstrap prompts privately for your own password and refuses existing
accounts and the original database. See `docs/REVIEW_SETUP.md` for native import
commands and the empty-revocation-export note. Startup never seeds/resets data.

Without the environment variable/port option, `python app.py` retains the
original cw1_vinyl / http://127.0.0.1:5001 configuration. The root URL is a JSON
404 because the application is an API, not a website.

## Routes

All paths start `/api/v1`:

| Method(s) | Path | Access |
|---|---|---|
| GET | /health | Public |
| GET, POST | /releases | Read public; create admin |
| GET, PUT, PATCH, DELETE | /releases/{release_id} | Read public; modify admin |
| GET | /releases/{release_id}/similar | Public, read-only |
| GET, POST | /releases/{release_id}/tracks | Read public; create admin |
| GET, PATCH, DELETE | /releases/{release_id}/tracks/{track_id} | Read public; modify admin |
| GET, POST | /releases/{release_id}/tracks/{track_id}/comments | Read public; create logged-in user |
| GET, PATCH, DELETE | /releases/{release_id}/tracks/{track_id}/comments/{comment_id} | Read public; modify author/admin |
| POST | /auth/register, /auth/login | Public |
| GET | /auth/me | Logged-in user |
| GET | /auth/admin-status | Admin |
| POST | /auth/logout | Logged-in user |
| GET | /stats/genres, /stats/comment-activity | Public |

Use response id values (24 hex ObjectIds), not Discogs IDs; children must belong
to the specified parent. Authorization is Bearer JWT. JSON writes require the
JSON content type; DELETE takes no body. Creation is 201, PUT/PATCH 200, DELETE
204. Errors use `{error:{code,message}}`; lists use data/pagination, while
statistics/recommendations add meta. Password hashes/internal flags are private.

## Similarity example and limits

```text
/api/v1/releases/<response-id>/similar?country=UK&year_min=1990&year_max=2000&min_score=2&per_page=5
```

Score is shared distinct genres + twice shared distinct styles. Matching is
exact/case-sensitive stored labels, and rows include the actual shared reasons.
The source is excluded, comments never affect ranking, and no match means an
empty 200 result. Filters select candidates, not the source. This is a release-
edition metadata heuristic, not a personalized prediction or a probability.

Algorithm, implementation choices, official operator references, alternatives,
worst-case scaling limits and independent tests: `docs/SIMILAR.md`.
PUT details: `docs/PUT.md`. Proposed rubric mapping: `docs/HIGH_BAND_EVIDENCE.md`.

## Verified data and execution evidence

10,000 vinyl release editions / 49,594 tracks / 99,164 explicitly labelled demo
comments. Two populated embedded collection levels have ObjectIds. Source is a
capped official Discogs subset, not a representative market sample. Unknown
values stay null; synthetic comments are not real listener opinions.

Recorded complete regression (before packaging/name-only edits):

- **361 pytest passed**, no skipped/failed tests. Includes hand-calculated and
  independently computed real-10,000-dataset recommendation oracles.
- **94 requests / 358 assertions / zero failures**, actually executed in Newman.
- **94 requests / 358 assertions / zero failures**, actually executed in desktop
  Postman Runner against an owned imported database; real setup/results captures.
- The current Postman plan requires payment for native run JSON export. No
  purchase/bypass was attempted: the GUI screenshots and separately identified
  owned HTTP log are supplied alongside full Newman JSON, not a fabricated export.
- Original 77-request/127-assertion GUI evidence remains labelled historical.
- Owned temporary DBs/servers were removed; main DB fingerprints were unchanged.

`dev/cw1_review/` contains the source evidence; submission/evidence carries the
selected public, redacted files. Legacy read tests explicitly require cw1_vinyl;
on another machine some cases can skip unless the original seed DB is imported.
See setup scope notes; a unit-only pass is not proof of database integration.

## Postman

- `postman/COM661_Vinyl_Record_Discussion_API.postman_collection.json` imports as
  **COM661 Vinyl Record Discussion API**, the single current collection.
- Four folders in order: read/recommendations 23, auth 16, CRUD 42, statistics 13.
- `postman/COM661_Vinyl_API_Documentation.postman_collection.json` is the separate
  **Final API Reference**, covering all 25 operations with real redacted responses.
- Safe template: `postman/environments/cw1_vinyl.local_environment.TEMPLATE.json`.
- Never publish a populated private environment, password/token or signing key.

## Submission build

```powershell
python submission/build_all.py
```

This rebuilds only the current `submission/` pack, never Blackboard. It requires genuine pytest, Newman and desktop GUI evidence
plus the verified native export and current Postman print provenance. Optional
build dependencies are in `dev/requirements-build.txt`. Self-assessment scores
remain proposed values requiring student confirmation, not guaranteed grades.
