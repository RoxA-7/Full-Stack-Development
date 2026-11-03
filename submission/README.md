# CW1 current submission pack

Student: Weiqi Luo | B01089309

This is the single current submission directory. Old submission versions are
frozen under ../_frozen/ and are not part of this pack or the public repository.
There is no candidate subdirectory. Recording uses the existing Current
Regression collection (94 requests); the separate Final API Reference covers
25 API operations. This build does not upload to Blackboard or verify a video.

## Artifacts

| File | Bytes |
|---|---:|
| `CW1_API_Code.zip` | 296,233 |
| `CW1_API_Documentation.pdf` | 314,859 |
| `CW1_API_Endpoints.pdf` | 129,532 |
| `CW1_API_Reference_Supplement.pdf` | 192,779 |
| `CW1_Assessment_Grid_Completed.xlsx` | 8,691 |
| `CW1_Code_Listing.pdf` | 311,642 |
| `CW1_MongoDB_JSON.zip` | 6,086,491 |
| `CW1_Postman_Test_Report.pdf` | 423,741 |
| `CW1_Self_Evaluation.pdf` | 76,661 |
| `CW1_Source_Dataset.zip` | 8,497,190 |

- Code ZIP: backend, tests, safe environment template and review setup docs.
- MongoDB ZIP: 4 actual collections exported natively,
  including the empty revocation collection.
- Source Dataset ZIP: optional preparation/source evidence, not required for API restore.
- Completed assessment XLSX/PDF: **proposed** /10 scores requiring student confirmation.
- Test report: actual current GUI Runner screenshots and correlated log evidence, plus separate Newman results; not a fabricated native GUI JSON export.
- API Reference Supplement: generated helper, not a substitute for Postman's own PDF.

## Verified facts

10,000 releases / 49,594 tracks / 99,164 demo comments;
23 exported users. Missing year 137, country 10,
track duration 19,059. 25 API operations; PATCH retained,
administrator PUT replaces the complete writable release metadata. Explainable
similar-edition recommendations add score/reasons without using demo comments.

361 pytest passed (zero failures/errors/skips).
Current Newman: 94 requests / 358 assertions / zero failures, isolated imported DB.
Current GUI Runner: 94 requests / 358 passed assertions / zero failures.
Historical GUI run: 77 requests / 127 assertions / zero failures, 13 October 2026.
Main database fingerprints matched across validation.

## Review before any upload

1. Confirm the proposed self-evaluation scores.
2. PUT and explainable recommendations are now implemented; PATCH remains unchanged. These are additional to the previously recorded video.
3. Confirm final Postman-generated documentation is present and readable.
4. The current video remains the student's responsibility; this build did not inspect it.
5. Decide personally whether and how to update an existing Blackboard submission.

Read docs/REVIEW_SETUP.md inside the code ZIP for a fresh-machine import and
administrator setup. Never upload .secrets, local credential files or the full backup.
