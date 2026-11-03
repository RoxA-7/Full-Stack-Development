# Native MongoDB collection export

Source: local cw1_vinyl. Generated and field-verified by MongoDB Database Tools
mongoexport 100.14.0 using --jsonArray --jsonFormat=canonical; files are native
stdout bytes, not Python-generated replacement JSON. Export validation and
SHA-256 manifest are supplied in evidence/.

| Collection file | Documents |
|---|---:|
| `_auth_revocations.json` | 0 |
| `_seed_metadata.json` | 2 |
| `releases.json` | 10,000 |
| `users.json` | 23 |

releases contains 49,594 embedded tracks and 99,164 comments;
all comments are explicitly labelled demonstration data. Users contain bcrypt
hashes, never seed plaintext passwords. _auth_revocations is currently empty
because tokens expire; the collection is nevertheless exported.

Restore nonempty files into a NEW database using mongoimport --jsonArray;
see docs/REVIEW_SETUP.md in the code ZIP. Keep but do not import the empty []
revocation file: Database Tools 100.14.0 rejects empty arrays; the API creates
that collection lazily on logout. Do not use --drop. Indexes are not included
by mongoexport. Create a new administrator with the local bootstrap
tool and your own password; no original credential file is needed.
