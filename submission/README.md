# CW1 submission versions

Student: **Weiqi Luo / B01089309**

## Revised candidate

Use **`submission/candidate/`**, not the older top-level artifacts. Its README
lists the actual files, verified counts, evidence and student confirmations.
Rebuild with `python submission/build_all.py` only after the current genuine
validation evidence and Postman print provenance exist.

Original top-level CW1 PDFs/ZIPs are preserved. The builder does not upload to
Blackboard or replace those original artifacts. Verified backups are beside the
project; they include private configuration and must never be uploaded.

## Current revision

- 25 operations in five Blueprints: existing CRUD/auth/stats plus full release
  metadata PUT and explainable similar-edition recommendations.
- 361 pytest passed, zero skipped/failed.
- Current Newman: 94 requests / 358 assertions / zero failures.
- Actual desktop Postman Runner: 94 requests / 358 assertions / zero failures,
  with real setup/result screenshots and an independently matched owned HTTP log.
- The installed Postman plan paywalls native run JSON export. No purchase or
  bypass was attempted; screenshot/log metadata is not a fabricated native export.
- Original GUI export (77 requests / 127 assertions) remains labelled historical.
- Main database fingerprints unchanged; temporary databases/servers removed.

The proposed official self-assessment is 8.0 / 8.0 / 8.0 / 8.2 / 8.0 out of 10,
weighted 80.50/100. These are student-confirmation suggestions supported by
`docs/HIGH_BAND_EVIDENCE.md`, not awarded marks or a guaranteed result. Video
quality/content/duration is conditional on the student's off-device confirmation.

Restore/setup: `docs/REVIEW_SETUP.md` inside the code ZIP. API explanations:
`docs/SIMILAR.md` and `docs/PUT.md`. Never distribute .secrets, actual passwords,
valid tokens or the complete backup. Decide personally whether an existing
Blackboard submission should be updated; this build performs no platform action.
