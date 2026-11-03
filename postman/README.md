# Postman collections and actual execution evidence

## Current Runner suite

Import `COM661_Vinyl_API_Test_Suite.postman_collection.json` as
**COM661 Vinyl API - Current Regression**. This is the single current Runner collection; the separate old GUI collections
and their history are not needed for recording. If this collection already has
94 requests in Postman, no re-import is needed. Run four folders in order:

- Read/recommendations: 23 requests.
- Authentication: 16.
- Protected CRUD (including PUT): 42.
- Statistics: 13.

Total **94 requests**. Shared stage assertions remain folder events. Current
Newman and desktop Postman Runner each executed **358 assertions, zero failures**.
There are nine recommendation cases and eight PUT/persistence cases beyond the
original suite. More assertions do not by themselves imply a higher grade.

Restore a new review database, create your own admin and use the safe template
as described in `../docs/REVIEW_SETUP.md`. Select that review environment before
running. Never publish actual passwords or tokens. The desktop verification here
used an owned cloned database behind a temporary local server, verified the
existing private environment against the imported account hashes, and did not
change that environment or the main database. Temporary resources were removed.

The suite creates three ordinary accounts and token revocations in the selected
review DB. It creates and cascade-deletes only its own test release. Interrupted
runs can leave records; never substitute source IDs for created_* variables or
blanket-reset a database to clean up.

## Reference documentation

`COM661_Vinyl_API_Documentation.postman_collection.json` imports separately as
**COM661 Vinyl API - Final API Reference**. It covers all 25 operations, including
similar releases and PUT, with real redacted examples and parameter rules. It is
for documentation/manual reference, not sequential automated execution.

Use No Environment when publishing. The published Postman page and direct print
are described in `../docs/POSTMAN_DOCUMENTATION.md`. The optional supplemental
PDF is not misrepresented as Postman's own generated document.

## Evidence types — keep them distinct

- Current desktop GUI: real setup (94/94 selected) and results (358 passed, zero
  failed/errors) screenshots; owned-server HTTP request/expected-status sequence
  independently matched to the source collection.
- Native GUI JSON export is paywalled in the installed plan. No subscription
  purchase or bypass was attempted. The screenshot/log metadata is NOT named
  or presented as a fabricated native Postman export.
- Full current CLI detail: redacted Newman JSON and assertion-by-assertion report.
- Original historical GUI export: `COM661 Vinyl API - Test Suite.postman_test_run.json`,
  77 requests/127 assertions, frozen unchanged under `../_frozen/postman_legacy_*/`.
- Standalone stage collection files are frozen there too. The active directory
  contains only Current Regression (94 test requests) and Final API Reference
  (25 documented operations); the code ZIP includes only these two collections.

Source evidence is in `../dev/cw1_review/`; selected public artifacts are copied
to `../submission/evidence/`. Never upload .secrets or local raw logs.

## Regeneration

```powershell
python dev/build_read_postman.py
python dev/build_auth_postman.py
python dev/build_write_postman.py
python dev/build_statistics_postman.py
python dev/build_combined_postman.py
python dev/run_review_validation.py
python dev/build_api_reference.py
```

These are development-only commands: individual stage generators recreate
intermediate stage JSON files; they are not needed for recording or submission.
Generators are not test evidence. Combining regenerates requests and removes
saved examples; attach real samples only after successful HTTP execution, then
rerun the exact final suite so source and evidence fingerprints agree. Desktop
captures must come from an actual current run, not a CLI report made to look
like the application.
