# COM661 Vinyl Record Discussion API

## Import this file

**`COM661_Vinyl_Record_Discussion_API.postman_collection.json`**

Postman display name: **COM661 Vinyl Record Discussion API**.
This is the single current runnable collection, with 94 requests in four folders:

1. Read Queries (public): 23.
2. Authentication: 16.
3. Protected CRUD: 42.
4. Statistics (public): 13.

Run the folders in order, one iteration. On this computer keep the existing
`CW1 Vinyl - PRIVATE LOCAL` environment and `http://127.0.0.1:5001` base URL.
Do not re-import an environment or publish passwords/tokens. New-machine setup
is documented separately in `../docs/REVIEW_SETUP.md`.

## Naming and genuine execution evidence

The display name and import filename were made formal at the student's request.
All 94 requests, ordering, scripts, variables, descriptions and saved examples
remain unchanged. The recorded runs had 358 passed assertions and zero failures.
Their original dates, names and SHA-256 values remain intact; renaming is not
misrepresented as a new execution. The build/audit verifies the original hash
by reversing only the display-name change, including Windows line-ending
normalization. Any request/script/content change fails that check.

The latest test report and selected real evidence are in `../submission/` and
`../submission/evidence/`. Native desktop run JSON export was paywalled; GUI
screenshots and independently correlated server logs are not a fabricated native
export. Full Newman details are separately identified.

Old submission backups, standalone stage files and old collection versions have
been deleted at the student's explicit request. Retained historical screenshots
and execution records are evidence, not another active importable version.

## Interface documentation — optional import

`COM661_Vinyl_API_Documentation.postman_collection.json` is the separate
25-operation **Final API Reference**, used to generate the formal documentation
PDF. It is not an older version and is not the 94-request sequential collection.
For recording, import only the main file named above.

## Data safety

The collection creates ordinary accounts and token revocations. Its write
scenarios create and cascade-delete only their own test release. Interrupted
runs may leave test records. Never put source release IDs into `created_*`
variables or blanket-reset a database. See the current recording guide at the
project root for PUT preparation and cleanup.

Development-only stage generators may recreate intermediate stage files; they
are not required for importing, recording or using the current submission pack.
