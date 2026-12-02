# COM661 Vinyl Record Discussion API

A Flask and MongoDB REST API for browsing vinyl release editions, exploring tracks, discussing music and discovering similar releases.

**Student:** Weiqi Luo | **Student ID:** B01089309

## Side A — CW2 frontend

The Angular and Bootstrap application is in [`frontend/`](frontend/). Follow the [frontend setup guide](frontend/README.md) to run it with this Flask API and an isolated MongoDB database. See the [API summary](docs/CW2-API-SUMMARY.md) and [testing notes](docs/CW2-TESTING.md) for the CW2 extensions. The separate coursework submission files are not tracked here.

## Dataset

Release metadata comes from the official Discogs release dump. The prepared dataset contains:

- 10,000 vinyl release editions
- 49,594 embedded tracks
- 99,164 generated demonstration comments

Each record represents a release edition, not necessarily a unique album. Demonstration comments are labelled with `is_demo` and are not real listener reviews. Missing source values are retained rather than invented.

## Data Model

```text
Release
  -> Tracks
       -> Comments
```

Tracks and comments are embedded within their parent release. Each resource has its own ObjectId.

## Features

- Catalogue browsing with search, combined filters, sorting and pagination.
- Create, read, update and delete operations for releases, tracks and comments.
- Administrator-only catalogue changes and author/admin comment permissions.
- bcrypt password checks, JWT authentication and persistent token revocation.
- Complete metadata replacement with PUT and partial updates with PATCH.
- Explainable recommendations based on shared genres and styles.
- Genre and discussion-activity aggregation.
- Input validation, consistent HTTP errors and revision-checked updates.

The API provides **25 operations across five Flask Blueprints**.

## Run Locally

Requires Python 3.12 and MongoDB 5.2 or newer.

```powershell
python -m pip install -r dev/requirements.txt
python app.py
```

Default database: `cw1_vinyl`

Health endpoint: `http://127.0.0.1:5001/api/v1/health`

MongoDB must be running and the dataset must already be imported. Restore instructions are provided in `docs/REVIEW_SETUP.md`.

## Testing and Documentation

The recorded Postman run completed **94 requests with 358 passed assertions and no failures**.

- Automated checks: `tests/`
- Postman collection: `postman/COM661_Vinyl_Record_Discussion_API.postman_collection.json`
- PUT behaviour: `docs/PUT.md`
- Recommendation design: `docs/SIMILAR.md`
- Local submission attachments (not published): `submission/`

Submission attachments, local credentials and recordings are not published in the public repository. The formal attachments remain available in the local `submission/` directory.
