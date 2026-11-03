# Local review setup

COM661 Vinyl Record Discussion API — Weiqi Luo / B01089309

The original operations remain unchanged. Administrator PUT and an explainable
similar-edition endpoint bring the total to 25 across five Blueprints. PUT replaces
complete writable metadata while preserving IDs, source and children; PATCH
remains partial. See `docs/PUT.md` and `docs/SIMILAR.md`. An optional `MONGO_DATABASE` environment setting selects a separate database;
without it the original default remains `cw1_vinyl`.

## 1. Requirements

- Python 3.12; dependencies in `dev/requirements.txt`.
- MongoDB **5.2+** listening on **127.0.0.1:27017** (tested on 8.0.32; similarity uses $sortArray).
- MongoDB Database Tools (`mongoimport` for restore, `mongoexport` for exports).
- Postman desktop for collection execution/documentation.
- The code ZIP and MongoDB JSON ZIP. The extra source-dataset ZIP is optional
  for API execution; it documents the source/preparation pipeline.

The MongoDB server and Database Tools are external prerequisites, not installed
or started by the API. Do not use machine-specific legacy `dev/start_mongodb.ps1`
on a new machine; start your own installed MongoDB service. This is a local
coursework server, not a public production deployment.

## 2. Unpack and install

Unzip `CW1_API_Code.zip` into a new directory, open PowerShell there, then:

```powershell
python -m pip install -r dev/requirements.txt
```

Unzip `CW1_MongoDB_JSON.zip` into a **new** subdirectory named `review_data`.
Its README gives the exact exported collection names. Do not use `--drop`, and
never overwrite an existing database to reproduce the submission.

## 3. Import into a new database

Use an unused database such as `cw1_vinyl_review`. If this database already
contains data, choose a different name with the `cw1_vinyl_` prefix and update
all commands below. The exports retain ObjectIds and dates in Extended JSON.

```powershell
$reviewDb = 'cw1_vinyl_review'
mongoimport --uri='mongodb://127.0.0.1:27017' --db=$reviewDb --collection=releases --file=review_data/releases.json --jsonArray --stopOnError
mongoimport --uri='mongodb://127.0.0.1:27017' --db=$reviewDb --collection=users --file=review_data/users.json --jsonArray --stopOnError
mongoimport --uri='mongodb://127.0.0.1:27017' --db=$reviewDb --collection=_seed_metadata --file=review_data/_seed_metadata.json --jsonArray --stopOnError
```

The submitted `_auth_revocations.json` is an empty array because revoked tokens
have expired. **Do not run mongoimport on this empty array**: the installed
Database Tools 100.14.0 rejects `[]` with a parsing error. Keep the empty export
as evidence of the actual collection; no initial revocation records are needed.
The application creates the collection lazily on logout. If a later export
contains records, import that nonempty file with:

```powershell
# Only for a NONEMPTY revocation export, not the current [] file:
mongoimport --uri='mongodb://127.0.0.1:27017' --db=$reviewDb --collection=_auth_revocations --file=review_data/_auth_revocations.json --jsonArray --stopOnError
```

Indexes are not part of mongoexport JSON. Registration/bootstrap create the
unique username index; logout creates the token-expiration TTL index. The API
works without source-query indexes at this data size.

## 4. Create your own review administrator

```powershell
python dev/bootstrap_admin.py --database cw1_vinyl_review --username review_admin
```

Enter a new password twice when prompted. It is not echoed, logged or stored in
plaintext. Use 8+ characters and at most 72 UTF-8 bytes. This command:

- refuses the original `cw1_vinyl` and unrelated database names;
- requires the submitted dataset ownership marker;
- inserts a **new** admin with a bcrypt hash;
- refuses existing usernames: it never promotes users or resets passwords;
- exposes no HTTP privilege-escalation route.

Existing seed passwords are deliberately not distributed. Public registration
still creates ordinary users only. The reviewer chooses their own credentials.

## 5. Start a separate API

```powershell
$env:MONGO_DATABASE = 'cw1_vinyl_review'
python app.py --port 5002
```

Keep this terminal open. Visit `http://127.0.0.1:5002/api/v1/health` and
`http://127.0.0.1:5002/api/v1/releases?per_page=2`.
If the port is occupied, choose another port; do not terminate another process.
Flask startup never seeds, resets or downloads data. It generates a persistent,
local signing key under ignored `.secrets/` only when authentication needs it.
Never share this directory.

## 6. Run Postman

1. Import `postman/COM661_Vinyl_Record_Discussion_API.postman_collection.json`.
2. Import `postman/environments/cw1_vinyl.local_environment.TEMPLATE.json`.
3. Set environment `base_url=http://127.0.0.1:5002`,
   `admin_username=review_admin`, and the locally chosen `admin_password`.
4. Select that environment. Do not publish/share the populated environment.
5. The imported collection is named **COM661 Vinyl Record Discussion API**;
   it does not replace the original GUI collection/history. Run all four folders
   **in order**, one iteration, using Collection Runner.
6. Save a real Runner screenshot (summary, meaningful test names and pass/fail).
   Export native result JSON only if your plan permits it; the current installed
   plan requires payment, so this submission supplies actual GUI captures,
   separately identified owned HTTP-log correlation and complete Newman JSON.
   These are not falsely labelled as a native GUI export. Do not publish tokens/passwords.

The current combined suite preserves the original stage-level shared assertions
as folder events. It now has 94 requests; current desktop Runner and Newman
both executed 358 assertions with zero failures. The older 77-request Postman GUI run had 127 assertions
because the original combiner omitted those shared events and predates PUT; the records are
kept distinct, not mixed or relabelled.

The suite creates three ordinary users and token revocations in the selected
review database. It creates and then cascade-deletes only its own test release.
Repeated runs leave test users because there is no user-deletion endpoint.
Never point destructive test requests at original source IDs. Interrupted runs
may leave test releases; do not blanket-delete a database to clean them up.

## 7. Read/publish documentation

Import `postman/COM661_Vinyl_API_Documentation.postman_collection.json` for a
separate 25-operation reference with parameter descriptions and saved real,
redacted HTTP examples. It contains no automated test events and should not be
used as the Runner suite. For manual writes, first create your own resources and
fill `created_*` variables from those responses.

Use Postman's own documentation view/publishing/printing to produce the formal
Postman-generated PDF. Choose **No Environment** if publishing. Inspect the
collection before publishing: keep password/token placeholders, never actual
credentials. Supplemental generated reference files are not a substitute for
Postman's own output and are labelled separately.

## 8. Test scope

```powershell
python -m pytest -q
```

The legacy integration fixtures explicitly read `cw1_vinyl`, not the environment
selected review database. Read fixtures require the original seed marker; write
fixtures create/drop their own UUID-owned databases. On a clean machine with
only `cw1_vinyl_review`, some read/statistics integration cases intentionally
skip. A successful unit-only run is not proof of full database integration.

For a clean-machine full legacy regression, explicitly import the same exports
into a previously unused `cw1_vinyl` as well; never overwrite a pre-existing
one. Alternatively use Postman against the separate review database to verify
all API resource operations. `dev/run_review_validation.py` is an operator tool
for this development workspace and expects its original submitted ZIP plus an
existing Newman installation; it is not required to run the API.
