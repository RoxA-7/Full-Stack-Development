# Side A — Reviewer startup

The frontend ZIP contains the Angular application. The CW1 Flask backend and MongoDB export are separate prerequisites. The ZIP includes only the four-file CW2 backend overlay for private favorites, track lists, optional artwork and whole-release track summaries; no passwords or account exports are included.

1. Start MongoDB 5.2 or newer. From the CW1 submission, extract the backend ZIP and copy `releases.json` and `_seed_metadata.json` from the MongoDB ZIP into a new `review_data/` directory inside the extracted backend. Neither `users.json` nor the empty token-revocation export is needed for CW2 browsing and account creation.
2. Before starting Flask, copy all four Python files from the frontend ZIP's `side-a/support/backend-overlay/vinyl_api/` into the extracted backend's `vinyl_api/`, replacing `__init__.py` and `catalogue.py`. This preserves the existing routes and adds library, optional artwork and the read-only track-profile endpoint. No migration is needed; private `libraries` documents are created on first write. Open PowerShell at that backend root. Select an **unused** review database. Do not import over an existing database.

   ```powershell
   python -m pip install -r dev/requirements.txt
   $env:MONGO_DATABASE = 'cw1_vinyl_cw2_review'
   mongoimport --db=$env:MONGO_DATABASE --collection=releases --file=review_data/releases.json --jsonArray --stopOnError
   mongoimport --db=$env:MONGO_DATABASE --collection=_seed_metadata --file=review_data/_seed_metadata.json --jsonArray --stopOnError
   python dev/bootstrap_admin.py --database $env:MONGO_DATABASE --username review_admin
   python app.py --port 5001
   ```

   The administrator creation command prompts for a newly chosen password. A regular user can register in the browser. Check `http://127.0.0.1:5001/api/v1/health` and `http://127.0.0.1:5001/api/v1/releases?per_page=1`.
3. At the extracted Angular root (the directory with `package.json`), use Node.js 24 and run `npm.cmd ci` then `npm.cmd start`. Open `http://localhost:4200`. In non-Windows shells use `npm`.
4. Verify catalogue filters and the release/track pages. For write tests, first create your own temporary release and track as `review_admin`. Register a separate regular account to try track comments, save an edition from a catalogue row, create a playlist in My Library → Manage → Playlists, and add a track from the release table or discussion. Delete only your temporary records.
5. Discogs artwork is optional. By default the app uses text cards. To enable artwork with an authorized Discogs account, privately set the backend terminal's `DISCOGS_TOKEN` environment variable (never include it in the ZIP or frontend) before starting Flask. Use the official developer settings at `https://www.discogs.com/settings/developers` and follow the provider's image-use terms.
6. From the extracted Angular root, `npm.cmd run test:ci` runs Vitest without MongoDB. Open `documentation/index.html` for Compodoc, or rebuild it using `npm.cmd run docs`. `support/cw2_browser_smoke.py` is included as test evidence; it runs only from the full development repository as described in `support/CW2-TESTING.md`, not directly from this ZIP.
