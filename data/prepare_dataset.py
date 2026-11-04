"""Prepare labelled three-level demo data, then optionally import without resetting MongoDB.

Default: prepare/reuse local artifacts only. --import-db writes only cw1_vinyl.
There are no drop/delete/replace operations. Existing release/user documents are kept.
"""
from pathlib import Path
from datetime import datetime, timedelta, timezone
from collections import Counter
import argparse
import copy
import hashlib
import json
import random
import secrets

import bcrypt
from bson import BSON, ObjectId, json_util
from bson.json_util import RELAXED_JSON_OPTIONS
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parents[1]
NAMESPACE = "com661-vinyl-demo-v1"
DATABASE = "cw1_vinyl"
MARKER_ID = "com661-vinyl-seed"
SEED = 661
ANCHOR = datetime(2026, 10, 2, 12, tzinfo=timezone.utc)
JSON_OPTIONS = RELAXED_JSON_OPTIONS.with_options(tz_aware=True, tzinfo=timezone.utc)
CREDENTIALS_FILE = "demo_credentials.local.json"
TEMPLATES = [
    "[DEMO] I would revisit '{title}' when comparing this side with the other tracks.",
    "[DEMO] The imagined rhythm of '{title}' makes this a useful positive test comment.",
    "[DEMO] A neutral sample note for '{title}'; I would compare it with the preceding track.",
    "[DEMO] I would like to hear '{title}' again before deciding whether it is a favourite.",
    "[DEMO] This sample feedback on '{title}' represents a different listener preference.",
    "[DEMO] Position {position} helps locate '{title}' in the original running order.",
    "[DEMO] This discussion entry for '{title}' is generated, not a real listening review.",
    "[DEMO] A contrasting opinion on '{title}' for testing editing and moderation.",
]


def stable_id(kind, value):
    return ObjectId(hashlib.sha256(f"{NAMESPACE}:{kind}:{value}".encode()).hexdigest()[:24])


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, value, *, bson=False):
    text = (json_util.dumps(value, json_options=JSON_OPTIONS, indent=2, ensure_ascii=False)
            if bson else json.dumps(value, indent=2, ensure_ascii=False))
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text + "\n", encoding="utf-8")
    temporary.replace(path)


def read_bson_json(path):
    return json_util.loads(path.read_text(encoding="utf-8"), json_options=JSON_OPTIONS)


def make_users():
    users, credentials = [], []
    for number in range(11):
        username = "demo_admin" if number == 0 else f"demo_user{number:02d}"
        role = "admin" if number == 0 else "user"
        password = secrets.token_urlsafe(18)  # Fresh local-demo passwords, never printed.
        users.append({
            "_id": stable_id("user", username), "username": username,
            "password_hash": bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12)).decode(),
            "role": role, "is_demo": True, "created_at": ANCHOR - timedelta(days=1),
            "seed_namespace": NAMESPACE,
        })
        credentials.append({"username": username, "password": password, "role": role})
    return users, credentials


def build_releases(source, users, *, timestamp_window_seconds=None):
    if timestamp_window_seconds is not None and (type(timestamp_window_seconds) is not int or timestamp_window_seconds < 1):
        raise ValueError("Demo timestamp window must be a positive integer")
    rng = random.Random(SEED)
    authors = [u for u in users if u["role"] == "user"]
    if not authors:
        raise ValueError("At least one normal demo user is required")
    releases, source_ids, source_track_ids = [], set(), set()
    serial = 0
    for raw in source:
        rid = raw.get("discogs_release_id")
        if type(rid) is not int or rid in source_ids:
            raise ValueError("Invalid or repeated source release identifier")
        source_ids.add(rid)
        if not raw.get("tracks") or any(f.get("name") != "Vinyl" for f in raw.get("formats", [])) or not raw.get("formats"):
            raise ValueError("Every source record must be pure Vinyl with tracks")
        release = copy.deepcopy(raw)
        release["_id"] = stable_id("release", rid)
        release["seed_namespace"] = NAMESPACE
        for track in release["tracks"]:
            tid = track.get("track_id")
            if not isinstance(tid, str) or not tid or tid in source_track_ids:
                raise ValueError("Invalid or repeated source track identifier")
            source_track_ids.add(tid)
            if track.get("comments"):
                raise ValueError("Source contains comments; refusing to overwrite them")
            if not track.get("title") or not track.get("position"):
                raise ValueError("Source track needs a title and original position")
            track["_id"] = stable_id("track", tid)
            track["comments"] = []
            for index in range(rng.randint(1, 3)):
                author = rng.choice(authors)
                comment = {
                    "_id": stable_id("comment", f"{tid}:{index}"),
                    "user_id": author["_id"], "username": author["username"],
                    "text": rng.choice(TEMPLATES).format(title=track["title"][:120], position=track["position"][:32]),
                    "created_at": ANCHOR + timedelta(seconds=(serial * 17 if timestamp_window_seconds is None else serial * 17 % timestamp_window_seconds)),
                    "is_demo": True,
                }
                serial += 1
                track["comments"].append(comment)
        releases.append(release)
    return releases


def validate_dataset(releases, users, *, require_demo=False):
    user_ids, usernames = set(), set()
    for user in users:
        if not isinstance(user.get("_id"), ObjectId) or user["_id"] in user_ids:
            raise ValueError("Invalid or duplicate user ID")
        if not user.get("username") or user["username"] in usernames:
            raise ValueError("Missing or duplicate username")
        if user.get("role") not in {"admin", "user"} or not isinstance(user.get("created_at"), datetime):
            raise ValueError("Invalid account role or timestamp")
        if not isinstance(user.get("password_hash"), str) or not user["password_hash"].startswith("$2b$12$"):
            raise ValueError("Demo password hashes must use bcrypt cost 12")
        if "password" in user:
            raise ValueError("Plaintext passwords must never appear in user documents")
        user_ids.add(user["_id"])
        usernames.add(user["username"])
    ids, release_ids = set(user_ids), set()
    counts = Counter(releases=len(releases), users=len(users), tracks=0, comments=0, demo_comments=0)
    maximum_size = 0
    for release in releases:
        if not isinstance(release.get("_id"), ObjectId) or release["_id"] in ids:
            raise ValueError("Invalid or duplicate release ID")
        ids.add(release["_id"])
        rid = release.get("discogs_release_id")
        if type(rid) is not int or rid in release_ids:
            raise ValueError("Invalid or duplicate source release ID")
        release_ids.add(rid)
        if not isinstance(release.get("title"), str) or not release["title"].strip() or not release.get("tracks"):
            raise ValueError("Release requires a text title and nonempty track collection")
        if not release.get("formats") or any(f.get("name") != "Vinyl" for f in release["formats"]):
            raise ValueError("Release must be pure Vinyl")
        if release.get("year") is not None and (type(release["year"]) is not int or not 1800 <= release["year"] <= 2100):
            raise ValueError("Year must be a sensible integer or null")
        for field in ["genres", "styles"]:
            if not isinstance(release.get(field), list) or any(not isinstance(v, str) or not v.strip() for v in release[field]):
                raise ValueError(f"{field} must contain nonblank strings")
        for track in release["tracks"]:
            if not isinstance(track.get("_id"), ObjectId) or track["_id"] in ids:
                raise ValueError("Invalid or duplicate track ID")
            ids.add(track["_id"])
            counts["tracks"] += 1
            if any(not isinstance(track.get(k), str) or not track[k].strip() for k in ["title", "position"]):
                raise ValueError("Track title/position must be nonblank text")
            if track.get("duration_seconds") is not None and (type(track["duration_seconds"]) is not int or track["duration_seconds"] < 0):
                raise ValueError("Track duration must be a nonnegative integer or null")
            if require_demo and not 1 <= len(track.get("comments", [])) <= 3:
                raise ValueError("Each prepared track must have 1-3 demo comments")
            for comment in track.get("comments", []):
                if not isinstance(comment.get("_id"), ObjectId) or comment["_id"] in ids:
                    raise ValueError("Invalid or duplicate comment ID")
                ids.add(comment["_id"])
                if comment.get("user_id") not in user_ids:
                    raise ValueError("Comment refers to a missing user")
                if not isinstance(comment.get("text"), str) or not comment["text"].strip() or len(comment["text"]) > 1000 or not isinstance(comment.get("created_at"), datetime):
                    raise ValueError("Comment text/timestamp missing or invalid")
                if type(comment.get("is_demo")) is not bool:
                    raise ValueError("Comment provenance must be an explicit Boolean")
                if require_demo and (not comment["is_demo"] or not comment["text"].startswith("[DEMO]")):
                    raise ValueError("Generated comments must be clearly labelled")
                counts["comments"] += 1
                counts["demo_comments"] += int(comment["is_demo"])
        size = len(BSON.encode(release))
        maximum_size = max(maximum_size, size)
        if size >= 16 * 1024 * 1024:
            raise ValueError("Release exceeds MongoDB's document-size limit")
    counts["admins"] = sum(u["role"] == "admin" for u in users)
    counts["normal_users"] = sum(u["role"] == "user" for u in users)
    counts["maximum_release_bson_bytes"] = maximum_size
    if not counts["admins"] or not counts["normal_users"]:
        raise ValueError("Both administrator and normal accounts are required")
    return dict(counts)


def prepare(source_path, out):
    fingerprint = sha256(source_path)
    out.mkdir(parents=True, exist_ok=True)
    manifest_path = out / "manifest.json"
    files = ["releases.json", "users.json", CREDENTIALS_FILE]
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("namespace") != NAMESPACE or manifest.get("source_sha256") != fingerprint or manifest.get("seed") != SEED:
            raise ValueError("Prepared artifacts belong to a different source/seed; no overwrite allowed")
        for name in files:
            if not (out / name).exists() or sha256(out / name) != manifest["file_sha256"][name]:
                raise ValueError(f"Prepared artifact changed or missing: {name}; refusing to silently regenerate")
        releases, users = read_bson_json(out / "releases.json"), read_bson_json(out / "users.json")
        assert validate_dataset(releases, users, require_demo=True) == manifest["counts"]
        return releases, users, manifest, True
    if any((out / name).exists() for name in files):
        raise ValueError("Incomplete prepared bundle exists; refusing to overwrite it")
    source = json.loads(source_path.read_text(encoding="utf-8"))
    users, credentials = make_users()
    releases = build_releases(source, users)
    counts = validate_dataset(releases, users, require_demo=True)
    write_json(out / "releases.json", releases, bson=True)
    write_json(out / "users.json", users, bson=True)
    write_json(out / CREDENTIALS_FILE, {
        "warning": "LOCAL DEMO ACCOUNTS ONLY. Do not publish, commit or include this file in submission archives.",
        "accounts": credentials,
    })
    manifest = {
        "namespace": NAMESPACE, "source": str(source_path.relative_to(ROOT)),
        "source_sha256": fingerprint, "seed": SEED, "counts": counts,
        "prepared_at_utc": datetime.now(timezone.utc).isoformat(),
        "demo_timestamp_origin": ANCHOR.isoformat(),
        "provenance": "Releases/tracks: Discogs source. All comments/accounts: synthetic demonstration data. Timestamps are generated test dates, not observed listening events.",
        "file_sha256": {name: sha256(out / name) for name in files},
    }
    # Validate Extended JSON round trip before writing the completion marker.
    assert validate_dataset(read_bson_json(out / "releases.json"), read_bson_json(out / "users.json"), require_demo=True) == counts
    write_json(manifest_path, manifest)
    return releases, users, manifest, False


def assert_owned_database(collections, marker, source_hash):
    if not collections:
        return
    if not marker or marker.get("namespace") != NAMESPACE or marker.get("source_sha256") != source_hash:
        raise ValueError("cw1_vinyl is not owned by this exact seed dataset; refusing any database writes")


def assert_existing_users_unchanged(existing, proposed):
    wanted = {u["_id"]: u for u in proposed}
    for user in existing:
        expected = wanted[user["_id"]]
        if any(user.get(field) != expected[field] for field in ["username", "role", "password_hash"]):
            raise ValueError("Existing demo accounts differ from prepared artifacts; preserving them, not resetting passwords/roles")


def insert_missing(collection, documents):
    wanted = [d["_id"] for d in documents]
    present = {d["_id"] for d in collection.find({"_id": {"$in": wanted}}, {"_id": 1})}
    pending = [d for d in documents if d["_id"] not in present]
    if pending:
        collection.insert_many(pending, ordered=True)
    return {"inserted": len(pending), "kept_existing": len(present)}


def import_and_verify(releases, users, manifest):
    with MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=5000, tz_aware=True) as client:
        client.admin.command("ping")
        db = client[DATABASE]
        collections = db.list_collection_names()
        marker = db["_seed_metadata"].find_one({"_id": MARKER_ID}) if collections else None
        assert_owned_database(collections, marker, manifest["source_sha256"])
        existing_users = list(db.users.find({"_id": {"$in": [u["_id"] for u in users]}}))
        assert_existing_users_unchanged(existing_users, users)
        if not collections:
            db["_seed_metadata"].insert_one({
                "_id": MARKER_ID, "namespace": NAMESPACE,
                "source_sha256": manifest["source_sha256"], "seed": SEED,
                "created_at": datetime.now(timezone.utc),
            })
        db.users.create_index("username", unique=True)
        db.releases.create_index("discogs_release_id", unique=True, partialFilterExpression={"discogs_release_id": {"$type": "number"}})
        db.releases.create_index("genres")
        db.releases.create_index("year")
        result = {"database": DATABASE, "users": insert_missing(db.users, users), "releases": insert_missing(db.releases, releases)}
        stored_users = list(db.users.find({"seed_namespace": NAMESPACE}))
        stored_releases = list(db.releases.find({"_id": {"$in": [r["_id"] for r in releases]}}))
        actual = validate_dataset(stored_releases, stored_users)
        result["expected_counts"] = manifest["counts"]
        result["actual_counts"] = actual
        result["baseline_counts_match"] = actual == manifest["counts"]
        result["verified_at_utc"] = datetime.now(timezone.utc).isoformat()
        # Never undo user/API edits to make counts match.
        if not result["baseline_counts_match"]:
            raise ValueError("Seed documents differ from baseline; existing records were preserved, not reset")
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT / "data/expanded_10000/discogs_vinyl_10000.json")
    parser.add_argument("--output", type=Path, default=ROOT / ".secrets/prepared_local")
    parser.add_argument("--import-db", action="store_true", help="Insert missing seed documents into cw1_vinyl only; never reset existing data")
    args = parser.parse_args()
    source, out = args.source.resolve(), args.output.resolve()
    if not source.is_relative_to(ROOT) or not out.is_relative_to(ROOT):
        parser.error("Source and output must remain inside this project")
    releases, users, manifest, reused = prepare(source, out)
    summary = {"prepared_bundle_reused": reused, "counts": manifest["counts"], "local_credentials_file": str((out / CREDENTIALS_FILE).relative_to(ROOT))}
    if args.import_db:
        result = import_and_verify(releases, users, manifest)
        write_json(out / "import_validation.json", result)
        summary["import_validation"] = result
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
