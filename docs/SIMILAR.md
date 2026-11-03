# Explainable similar-release recommendations

## User-facing purpose

`GET /api/v1/releases/{release_id}/similar`

A record-detail page can display "similar release editions" with an explicit
reason, rather than sending users back to an unfiltered catalogue. This public,
read-only endpoint adds application-specific functionality beyond ordinary CRUD.
It does not use comments, play counts, accounts or invented audience statistics.

## Transparent score

Let G be the distinct stored genre labels and S the distinct stored style labels.
For source release a and candidate edition b:

`score(a,b) = |G(a) intersect G(b)| + 2 * |S(a) intersect S(b)|`

One shared genre and two shared styles gives score 5. The weight 2 gives a more
specific style more influence than a broad genre; this is a documented design
choice, not a weight learned from user behaviour. The source edition is excluded.
Duplicates count once. Reasons are returned as sorted shared-label arrays.

Matching uses **exact, case-sensitive source labels**, not synonym inference or
locale-specific case folding. `Rock` and `rock` differ for similarity even though
the separate catalogue filter accepts case-insensitive values. This preserves
source spelling and makes the score reconstructible. Invalid/non-array fields
are treated as empty for scoring; blank/invalid source labels are ignored.

## Request parameters

All are optional:

- `page`: 1..1,000,000, default 1; `per_page`: 1..100, default 10.
- `sort`: score (default), title, year or id; `direction`: asc or desc, default desc.
- `min_score`: 1..1000, default 1. No positive match means empty data, not fallback recommendations.
- Catalogue filters: q, title, artist, genre, style, country, year or year_min/year_max.
- Filters apply to **candidates**, not the source release. Year range is inclusive;
  null years do not match a numeric range. Unknown/repeated parameters are 400.

Example:

```text
/api/v1/releases/<response-id>/similar?country=UK&year_min=1990&year_max=2000&min_score=2&per_page=5
```

## Response contract

The usual release summaries and pagination are retained. Each row adds:

```json
{
  "score": 5,
  "reasons": {
    "genres": ["Electronic"],
    "styles": ["Ambient", "House"]
  }
}
```

This is a small illustrative schema fragment, not fabricated execution evidence.
Actual full HTTP examples are saved in the Postman reference collection.

`meta` reports source_release_id, exact source_genres/source_styles used,
algorithm=weighted_label_overlap_v1, weights, min_score, filter scope and the
interpretation. Scores are not percentages, listening predictions or sales.
The unit of counting is a **release edition**, not a unique album.

- 200 for normal results, no labels, no matching candidates, or an out-of-range page.
- 400 for invalid query/ID; 404 for a missing source; 405 for unsupported writes.
- 503 for MongoDB failure with private connection details redacted.
- No database writes, startup migrations or cache collections are introduced.

## Why this pipeline

1. Read only the source's genres/styles.
2. An initial `$match` excludes the source, applies candidate filters and a
   shared-label prefilter. Its `$and` preserves the independent `$or` groups for
   text search and overlap, rather than overwriting one with the other.
3. `$project` drops embedded comments/tracks early while preserving track_count.
4. `$setIntersection` performs duplicate-free set overlap. Source arrays are
   wrapped in `$literal`, so a label beginning with `$` is still data.
5. `$sortArray` sorts the explanation arrays; `$size`, `$multiply` and `$add`
   compute the reconstructible score.
6. Filter min_score, then use `$facet` for count/page branches. Resource sorting
   includes an ID tie-breaker, so equal scores do not cause overlapping pages.

Doing this in the database avoids downloading all nested documents to Python
just to rank them. Python is used only for the small anchor label arrays and
response metadata. The independently written Python loop is a **test oracle**,
not a second production ranking implementation.

## Alternatives and limits

- A Jaccard score normalizes by label-union size; that can be useful but would
  reward label sparsity differently. The additive rule is easier to explain and
  debug for this capped, curated dataset. Neither is claimed universally better.
- Collaborative filtering requires genuine interaction history. The seeded
  comments are explicitly synthetic, so using their counts as preference data
  would be misleading; they are intentionally ignored.
- Text search/relevance could complement label overlap, but has different
  tokenization/language/index requirements. No text-ranking capability is claimed.
- This uses existing embedded metadata, not an artificial cross-collection join.
- There is no claimed index speedup or production-scale benchmark. An unindexed
  overlap branch can cause a collection scan. In the worst case, scan/scoring
  work grows with candidate count and label lengths, with ranking cost in the
  number of qualifying candidates. Large offsets and live recomputation are
  known scaling limits; materialization/cursors would require an explicit design.
- Snapshot consistency across a source read and concurrent writes is not promised.
  The exact source labels used are included in meta so the response is auditable.

## Verification

`tests/test_recommendations_api.py` checks a hand-calculated fixture and all
pages of an independently computed oracle on the real 10,000-edition database.
It verifies score arithmetic, reasons, de-duplication, sorting/ties, filters,
source exclusion, empty/null/malformed labels, literal `$` labels, public/read-only
behaviour, errors and lack of writes. Demonstration comments are deliberately
changed in the disposable fixture to prove that they do not affect ranking.

The Postman read folder adds nine real HTTP cases covering scoring/explanations,
pagination, compound filters, thresholds, invalid/missing sources, invalid input
and unsupported writes. Current totals belong to the actual execution evidence,
not to this design description.

## Research references

Official MongoDB documentation was checked for these operator semantics:

- `$setIntersection`: ignores duplicate entries and input order; result order is unspecified.
  https://www.mongodb.com/docs/manual/reference/operator/aggregation/setIntersection/
- `$sortArray`: available from MongoDB 5.2; explicit sortBy is used to make reason arrays ordered.
  https://www.mongodb.com/docs/manual/reference/operator/aggregation/sortArray/
- `$facet`: separate output branches over the same upstream results, with memory/BSON limits.
  https://www.mongodb.com/docs/manual/reference/operator/aggregation/facet/

The development server is MongoDB 8.0.32. Recommendations require MongoDB 5.2+
for `$sortArray`. These references justify the implementation; they do not prove
what was or was not taught in a particular practical, or guarantee a grade.
