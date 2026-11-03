# -*- coding: utf-8 -*-
"""Give every runtime collection variable a meaningful sample value.

Why: Postman's published docs render a *declared* variable with an empty
default as blank, which makes printed URLs look like
`/api/v1/releases/` and request bodies look like {"username": "", ...}.
A probe confirmed that a declared variable *with* a value renders as that
value. Filling the defaults therefore fixes the printed documentation.

Identifier samples are read from the live cw1_vinyl database so the printed
docs show real ObjectIds, not invented ones. No credentials are introduced:
passwords get descriptive placeholders.

Usage:  python dev/populate_doc_samples.py [--write]
Without --write it only reports what it would change.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POSTMAN = ROOT / "postman"

# Descriptive placeholders for secrets (never real passwords).
SECRET_KEYS = {"admin_password", "run_password"}

# Taken from the live database if it is reachable, otherwise these fallbacks.
FALLBACK_IDS = {
    "release_id": "7758d616031fc3d4d03be499",
    "other_release_id": "7384f30d5afab04727b16c66",
    "track_id": "921df8e2e332ba66d1120dfc",
    "comment_id": "4560b6375fdf4fe064cbdc69",
}


def live_ids() -> dict:
    """Real ObjectIds from cw1_vinyl, so printed docs show genuine values."""
    try:
        from pymongo import MongoClient
    except ImportError:
        print("pymongo unavailable - using fallback ids")
        return dict(FALLBACK_IDS)
    try:
        db = MongoClient("mongodb://127.0.0.1:27017",
                         serverSelectionTimeoutMS=3000)["cw1_vinyl"]
        docs = list(db.releases.find({}, {"tracks": 1}).limit(2))
        if len(docs) < 2:
            raise RuntimeError("fewer than 2 releases")
        first_track = docs[0].get("tracks", [{}])[0]
        first_comment = (first_track.get("comments") or [{}])[0]
        total = db.releases.estimated_document_count()
        return {
            "release_id": str(docs[0]["_id"]),
            "other_release_id": str(docs[1]["_id"]),
            "track_id": str(first_track.get("_id", FALLBACK_IDS["track_id"])),
            "comment_id": str(first_comment.get("_id", FALLBACK_IDS["comment_id"])),
            "release_total": str(total),
        }
    except Exception as exc:  # noqa: BLE001
        print(f"live database not reachable ({type(exc).__name__}) - using fallback ids")
        return dict(FALLBACK_IDS)


IDS = live_ids()

# Sample values for the remaining runtime variables.
SAMPLES = {
    **IDS,
    "created_release_id": "PASTE_AFTER_CREATE",
    "created_track_id": "PASTE_AFTER_CREATE",
    "created_comment_id": "PASTE_AFTER_CREATE",
    "cascade_comment_id": "PASTE_AFTER_CREATE",
    # auth flow
    "run_username": "postman_run_user",
    "owner_username": "postman_owner_user",
    "other_username": "postman_other_user",
    "run_id": "run-0001",
    # tokens stay obviously unset in printouts
    "admin_token": "PASTE_AFTER_LOGIN",
    "user_token": "PASTE_AFTER_LOGIN",
    "second_token": "PASTE_AFTER_LOGIN",
    "owner_token": "PASTE_AFTER_LOGIN",
    "other_token": "PASTE_AFTER_LOGIN",
    # query samples
    "genre_query": "Electronic",
    "title_query": "Stockholm",
    "stats_genre_query": "Hip Hop",
    # numeric scopes captured at runtime
    "stats_release_total": IDS.get("release_total", "captured-at-runtime"),
    "stats_first_genre": "Electronic",
    "stats_filtered_total": "500",
    # opaque runtime payload
    "first_page_ids": "captured-at-runtime",
}


def main() -> int:
    write = "--write" in sys.argv
    changed_total = 0

    for path in sorted(POSTMAN.glob("*.postman_collection.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        vars_ = data.get("variable", [])
        changes = []

        for var in vars_:
            key = var.get("key")
            current = var.get("value", "")
            if current not in ("", None):
                continue  # already has a value, leave alone

            if key in SECRET_KEYS:
                new = "PASTE_PASSWORD_HERE"
            elif key in SAMPLES:
                new = SAMPLES[key]
            else:
                new = "sample-" + str(key).replace("_", "-")

            var["value"] = new
            changes.append((key, new))

        if changes:
            print(f"{path.name}  ({len(changes)} variable(s))")
            for key, new in changes:
                print(f"    {key:<22} -> {new}")
            changed_total += len(changes)
            if write:
                path.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                                encoding="utf-8")
        else:
            print(f"{path.name}  (no empty variables)")

    print()
    if write:
        print(f"WROTE {changed_total} variable value(s).")
    else:
        print(f"DRY RUN: would set {changed_total} variable value(s). "
              f"Re-run with --write to apply.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
