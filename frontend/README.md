# Side A — COM661 CW2

An Angular standalone frontend for the CW1 Vinyl Record Discussion API. Search and compare vinyl release editions, explore related editions, and participate in track discussions. Signed-in listeners can collect editions and manage private track lists. Catalogue administrators can manage releases and tracks.

## Run locally

Validated with Node.js 24.19 and npm 11.17. The locked dependencies install with `npm ci`.

1. Start MongoDB 5.2+ and restore the CW1 dataset export into a new coursework database. See `support/CW2-REVIEW-START.md` in the submitted ZIP or `../docs/REVIEW_SETUP.md` in the CW1 repository. Use an isolated database for development or review; do not import over an existing database. The data and backend are not inside this Angular app.
2. If using a separately extracted CW1 backend, apply the four-file backend overlay from `support/backend-overlay/vinyl_api/` as described in `support/CW2-REVIEW-START.md`. The project repository already includes this extension. In a terminal at the backend root:

   ```powershell
   python -m pip install -r dev/requirements.txt
   $env:MONGO_DATABASE = 'cw1_vinyl_review' # Replace with the database actually restored
   python app.py --port 5001
   ```

   Check `http://127.0.0.1:5001/api/v1/health` and `http://127.0.0.1:5001/api/v1/releases?per_page=1`. A healthy connection can still point to an empty database. Follow the review setup's `dev/bootstrap_admin.py` steps to create a local administrator. Use the frontend **Sign in → Create an account** flow for ordinary users.
3. In a separate terminal at the `frontend` root:

   ```powershell
   npm.cmd ci
   npm.cmd start
   ```

   Open <http://localhost:4200>. Angular forwards relative `/api` URLs to Flask using `proxy.conf.json`. Change that file if you use a different local backend port. For any future deployment, configure the hosting server to serve the Angular app and forward `/api` to Flask; the dev proxy does not ship in the static build.

## Tests and build

```powershell
npm.cmd run test:ci
npm.cmd run build
```

Vitest covers URL/filter validation, HTTP contracts via Angular's test transport, error state, session restore and isolation, role/ownership rules, and the nested metadata editor. Unit tests do not require MongoDB. Separate browser checks and results are in `support/CW2-TESTING.md` in the submitted ZIP (`../docs/CW2-TESTING.md` in the repository).

## Roles and demo path

| Role | What to try |
| --- | --- |
| Visitor | Browse and filter the catalogue, open a release, and read track discussions. Demo comments are hidden by default and labelled when shown. |
| Registered listener | Open Sign in to log in or create an account in the same dialog. Use Favorites and Playlists in the homepage's My Library. The track table's Add to list button opens the playlist picker without leaving the page. Post in a track discussion and edit/delete only your own comments. |
| Administrator | Use **Add release**, then **Add track**, and **Edit release** to replace the metadata with PUT. Open a discussion to moderate any comment. Delete only fixtures you created. |

The browser uses a tab-scoped session. Refresh verifies a saved token with `/auth/me`, and protected requests attach the Bearer header using an interceptor. The UI guard and ownership checks aid navigation; the CW1 API still authorizes all mutations. Log out explicitly to revoke a token on the server.

## Documentation

Open `documentation/index.html` in the submission ZIP. To rebuild it after `npm.cmd ci`, run `npm.cmd run docs`. The **Application guide → Design and development** page explains the main algorithms, data structures and trade-offs.

See `support/CW2-API-SUMMARY.md` in the ZIP or `../docs/CW2-API-SUMMARY.md` in the repository for the endpoints called by Angular. Do not submit `node_modules/`, `.angular/` or `dist/`.
