# Evidence scope after submission-pack consolidation

The current submission is `submission/`. Prior packs and standalone stage files
are frozen locally under `_frozen/`, excluded from the public repository.

- `gui_run_summary.json`, GUI screenshots, Newman JSON and pytest XML retain
  their genuine original execution dates. Consolidating directories does not
  mean those tests were run again today.
- `clean_restore_validation.json` identifies the pre-consolidation ZIP hashes.
  The exact ZIPs it verified are preserved in the frozen snapshot. It is
  historical restore evidence, not a claim that today's repackaged ZIPs were
  executed again. The current audit separately checks that all runtime/test
  modules, both current collections and native collection JSON remain
  byte-identical to that verified snapshot.
- `submission_audit.json` is the current offline packaging/source-preservation
  audit. No running MongoDB data or Postman workspace is changed by that audit.
- The genuine Postman-generated documentation PDF and its provenance are kept
  unchanged. Supplemental generated PDFs are labelled separately.

Use Current Regression (94 requests, four folders) for tests and recording.
Use Final API Reference (25 operations) for API documentation. They describe
the same API but serve different purposes.
