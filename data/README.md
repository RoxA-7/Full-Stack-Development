# Dataset source and preparation

`expanded_10000/` retains the current 10,000-edition Discogs metadata subset,
its source XML and acquisition validation. `preparation_manifest.json` records
the completed preparation counts and source fingerprints.

The submission database snapshot contains 10,000 release editions, 49,594 tracks
and 99,164 generated demonstration comments. The source is a capped subset, not
a representative music-market sample; comments are not actual listener reviews.

These utilities are retained as dataset provenance, not document generators:

- `validate_discogs_vinyl.py`: bounded official-source acquisition/validation.
- `prepare_dataset.py`: deterministic resource IDs and labelled demo preparation.
  Its default output is private local data under `.secrets/prepared_local/`.
- `export_runtime_snapshot.py`: native, read-only mongoexport of the owned
  database to a new directory, with document fingerprints checked.

Normal API startup does not run acquisition or preparation. For a fresh-machine
restore, use the separately supplied `submission/CW1_MongoDB_JSON.zip` and follow
`docs/REVIEW_SETUP.md`. That ZIP contains account password hashes and is kept
local rather than published to the public repository. Do not reset a running
database or regenerate its accounts merely to record the video.
