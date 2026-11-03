# Evidence-led self-assessment rationale

This is a proposed self-assessment, not a prediction or an awarded grade. Scores
must be approved by the student. The recorded off-device video has not been
reviewed on this machine, so the submission-package judgement is conditional on
its quality, duration and coverage.

| Criterion | Weight | Proposed /10 | Defensible evidence and remaining limitation |
|---|---:|---:|---|
| Choice of Dataset | 15% | 8.0 | Official Discogs source; 10,000 release editions; two populated, ID-bearing embedded collection levels; dates, booleans, numbers, arrays and ObjectIds; reproducible transformation and explicit demo provenance. The top-band rubric names multiple subdocuments as an example of additional merit. Capped selection is not representative; comments are synthetic and cannot support audience claims. |
| Database Functionality | 25% | 8.0 | Three-level CRUD, compound/range search, genre/activity aggregation, explainable weighted set-intersection recommendation ranking, ordered reasons and stable count/page facets. PUT idempotence, revision conflicts and independent fixture/full-dataset ranking oracles are tested. Operator references and alternatives are documented. No geo, invented benchmark or unverified index speedup is claimed. |
| API Structure | 25% | 8.0 | Five modular Blueprints; complete existing CRUD plus full metadata PUT; a music-domain recommendation endpoint usable by a detail-page client; consistent status/error/pagination contracts and real examples. The extra value is functionality and justified design, not the count of endpoints. No OpenAPI contract or production deployment is claimed. |
| Usability | 25% | 8.2 | Type/range/body-size/duplicate-key validation, explanatory errors, clear permission boundaries, JWT revocation, comment ownership, safe independent reviewer admin setup, transparent similarity explanations and honest empty results. These directly address the rubric's top-band polishing examples. No throttling/password-reset/account-deletion capability is claimed. |
| Submission Package | 10% | 8.0 | Current source/data artifacts, complete listing and route summary, Postman-generated reference with real responses, latest full-collection GUI Runner evidence and separate CLI/unit evidence, completed official grid, clean restore and secret/version audits. Conditional on student-confirmed off-device video; screenshot evidence is never relabelled as another execution. |

Weighted proposed total: **80.50/100**. This is a suggested bottom-of-high-band
position with explicit limitations, not an assertion that the marker must award it.
The completed spreadsheet/PDF must use the same proposed scores and reasons.

## What changed, rather than merely increasing the number

1. The missing PUT was implemented with complete replacement semantics, no-op
   idempotence and dedicated tests while preserving old PATCH behaviour.
2. A real detail-page feature now ranks similar editions and returns exact reasons.
   Its pipeline, source-literal safety, tie-breaking, alternatives and limitations
   are explained in docs/SIMILAR.md, and independent calculations test the result.
3. The current full Postman suite is executed in the GUI against a disposable
   imported database, not substituted with the older 77-request screenshot.
4. Existing validation and data-model strengths are mapped to the actual rubric.
   They are not discounted simply for lacking optional frontend, geo or Swagger.

## Avoid unsupported claims

- Passing many tests is not proof that no bug can exist.
- No fixed endpoint count, test count or assertion ratio guarantees 80+.
- Synthetic comments are allowed demonstration data, not real user activity.
- Dataset size alone does not show original functionality.
- A technology/operator name is not enough: show its purpose and alternatives.
- Video understanding and the final marking judgement belong to the student and marker.

## Short walkthrough outline for the student

Explain why styles get weight 2 and genres weight 1; why comments are excluded;
where `$literal` prevents expression interpretation; why `$setIntersection` needs
explicit reason sorting; how the `_id` tie-breaker prevents drifting pages; why
filters affect candidates rather than the source; and how the independent Python
oracle differs from the production MongoDB algorithm. This is an explanation
guide, not a claim that the existing recording already includes the new feature.
