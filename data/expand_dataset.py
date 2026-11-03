"""Append real Discogs editions without replacing existing releases or accounts.

Preparation retains the complete original prefix, identifiers, demo comments,
password hashes and local credentials. Import inserts NEW records only. Never
uses drop, delete, replace, password reset or a new database signing key.
"""
from datetime import datetime, timezone
from pathlib import Path
import argparse
import json
import sys
from bson import ObjectId
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from data import prepare_dataset as prep
from data.export_runtime_snapshot import database_digests, document_digest
WINDOW_SECONDS = 7 * 24 * 3600


def prepare_expansion(source, output, base_source, base_bundle):
    if not (base_bundle / "manifest.json").exists():
        raise ValueError("Verified original bundle is required; no new accounts will be generated")
    base_releases, users, base_manifest, reused = prep.prepare(base_source, base_bundle)
    if not reused:
        raise ValueError("Expansion must reuse the original completed bundle")
    original = json.loads(base_source.read_text(encoding="utf-8"))
    raw = json.loads(source.read_text(encoding="utf-8"))
    if len(raw) <= len(original) or raw[:len(original)] != original:
        raise ValueError("Expansion must retain the exact original source prefix, not resample or replace it")
    config = {"namespace": prep.NAMESPACE, "seed": prep.SEED, "source_sha256": prep.sha256(source),
              "base_source_sha256": base_manifest["source_sha256"],
              "base_manifest_sha256": prep.sha256(base_bundle / "manifest.json"),
              "base_release_count": len(base_releases), "timestamp_window_seconds": WINDOW_SECONDS}
    manifest_file = output / "manifest.json"
    if manifest_file.exists():
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        if any(manifest.get(key) != value for key, value in config.items()):
            raise ValueError("Existing expansion configuration differs; no overwrite allowed")
        for name in ["releases.json", "users.json"]:
            if not (output / name).exists() or prep.sha256(output / name) != manifest["file_sha256"][name]:
                raise ValueError("Expansion artifact changed/missing; refusing silent regeneration")
        releases = prep.read_bson_json(output / "releases.json")
        stored_users = prep.read_bson_json(output / "users.json")
        if stored_users != users or releases[:len(base_releases)] != base_releases:
            raise ValueError("Expansion changed existing users or the original prepared prefix")
        if prep.validate_dataset(releases, users, require_demo=True) != manifest["counts"]:
            raise ValueError("Expansion counts/types no longer match its manifest")
        return releases, users, manifest, True
    if output.exists() and any(output.iterdir()):
        raise ValueError("Incomplete expansion directory exists; no overwrite allowed")
    # The original 14,496 comment offsets fit this window and remain unchanged.
    # Later generated dates wrap within seven synthetic days, avoiding future dates.
    releases = prep.build_releases(raw, users, timestamp_window_seconds=WINDOW_SECONDS)
    if releases[:len(base_releases)] != base_releases:
        raise ValueError("Original prepared documents would change; refusing expansion")
    counts = prep.validate_dataset(releases, users, require_demo=True)
    output.mkdir(parents=True, exist_ok=True)
    prep.write_json(output / "releases.json", releases, bson=True)
    prep.write_json(output / "users.json", users, bson=True)
    manifest = {**config, "source": str(source.relative_to(ROOT)), "counts": counts,
                "append_release_count": len(releases) - len(base_releases),
                "prepared_at_utc": datetime.now(timezone.utc).isoformat(),
                "original_prepared_prefix_unchanged": True, "existing_demo_accounts_reused": True,
                "credentials_policy": "No new passwords or accounts; original local credential file retained, not copied into this bundle.",
                "provenance": "Discogs release/track metadata preserved. All generated comments/accounts are labelled synthetic demonstration data, not verified listening events.",
                "date_policy": "Generated comment offsets modulo seven days from 2026-10-02T12:00:00Z. Original prepared prefix unchanged. Never infer dates from stable ObjectIds.",
                "file_sha256": {name: prep.sha256(output / name) for name in ["releases.json", "users.json"]}}
    if prep.validate_dataset(prep.read_bson_json(output / "releases.json"), prep.read_bson_json(output / "users.json"), require_demo=True) != counts:
        raise ValueError("Expansion Extended JSON round trip failed")
    prep.write_json(manifest_file, manifest)
    return releases, users, manifest, False


def preflight(db, releases, users, manifest):
    prep.assert_owned_database(db.list_collection_names(), db["_seed_metadata"].find_one({"_id": prep.MARKER_ID}), manifest["base_source_sha256"])
    existing_users = list(db.users.find({"_id": {"$in": [u["_id"] for u in users]}}))
    if len(existing_users) != len(users):
        raise ValueError("Existing demo accounts are missing; expansion will not reset/recreate them")
    prep.assert_existing_users_unchanged(existing_users, users)
    candidate = releases[manifest["base_release_count"]:]
    ids = [r["_id"] for r in candidate]
    source_ids = [r["discogs_release_id"] for r in candidate]
    proposed = {r["_id"]: r for r in candidate}
    existing = list(db.releases.find({"$or": [{"_id": {"$in": ids}}, {"discogs_release_id": {"$in": source_ids}}]},
                                     {"_id": 1, "discogs_release_id": 1, "seed_namespace": 1}))
    for document in existing:
        expected = proposed.get(document["_id"])
        if not expected or document.get("discogs_release_id") != expected["discogs_release_id"] or document.get("seed_namespace") != prep.NAMESPACE:
            raise ValueError("Release/ObjectId/source-ID collision; refusing to replace another record")
    marker_id = "com661-vinyl-expansion-" + manifest["source_sha256"][:20]
    marker = db["_seed_metadata"].find_one({"_id": marker_id})
    if marker and (marker.get("source_sha256") != manifest["source_sha256"] or marker.get("base_source_sha256") != manifest["base_source_sha256"]):
        raise ValueError("Expansion marker differs; refusing writes")
    return candidate, marker_id, marker


def counts(db):
    summary = next(db.releases.aggregate([{"$project": {
        "tracks": {"$size": {"$ifNull": ["$tracks", []]}},
        "comments": {"$sum": {"$map": {"input": {"$ifNull": ["$tracks", []]}, "as": "track", "in": {"$size": {"$ifNull": ["$$track.comments", []]}}}}}
    }}, {"$group": {"_id": None, "releases": {"$sum": 1}, "tracks": {"$sum": "$tracks"}, "comments": {"$sum": "$comments"}}}]), {})
    return {key: summary.get(key, 0) for key in ["releases", "tracks", "comments"]} | {"users": db.users.count_documents({})}


def import_expansion(db, releases, users, manifest):
    candidate, marker_id, marker = preflight(db, releases, users, manifest)
    before = database_digests(db)
    before_counts = counts(db)
    present = {ObjectId(key) for key in before.get("releases", {})}
    pending = [record for record in candidate if record["_id"] not in present]
    inserted = 0
    # Small batches make interrupted imports resumable; never roll back by deleting data.
    for offset in range(0, len(pending), 250):
        batch = pending[offset:offset + 250]
        db.releases.insert_many(batch, ordered=True)
        inserted += len(batch)
    after = database_digests(db)
    for collection, documents in before.items():
        if any(after.get(collection, {}).get(oid) != digest for oid, digest in documents.items()):
            raise ValueError("Existing records changed concurrently; additions retained, no rollback/reset performed")
    # Verify full values for records inserted by THIS run, not just counts.
    inserted_ids = [record["_id"] for record in pending]
    stored = {record["_id"]: document_digest(record) for record in db.releases.find({"_id": {"$in": inserted_ids}})} if inserted_ids else {}
    if stored != {record["_id"]: document_digest(record) for record in pending}:
        raise ValueError("Inserted expansion values differ; no existing documents will be reset")
    if not marker:
        db["_seed_metadata"].insert_one({"_id": marker_id, "namespace": prep.NAMESPACE,
                                       "source_sha256": manifest["source_sha256"], "base_source_sha256": manifest["base_source_sha256"],
                                       "prepared_release_count": manifest["counts"]["releases"],
                                       "append_release_count": len(candidate), "created_at": datetime.now(timezone.utc),
                                       "strategy": "insert-only; existing business records/accounts preserved"})
    return {"database": db.name, "verified_at_utc": datetime.now(timezone.utc).isoformat(),
            "before_counts": before_counts, "after_counts": counts(db),
            "inserted_releases": inserted, "kept_existing_expansion_releases": len(candidate) - inserted,
            "all_preexisting_collection_documents_unchanged": True, "existing_users_and_password_hashes_unchanged": True,
            "original_seed_ownership_marker_unchanged": True, "new_inserted_values_match_prepared": True,
            "expansion_marker": marker_id, "prepared_baseline_counts": manifest["counts"],
            "note": "Running counts may differ from prepared seed counts after business edits. Never restore old seed values to force a count match."}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", type=Path, default=ROOT / "data/expanded_10000/discogs_vinyl_10000.json")
    cli.add_argument("--output", type=Path, default=ROOT / "data/prepared_10000")
    cli.add_argument("--base-source", type=Path, default=ROOT / "data/expanded/discogs_vinyl_1500.json")
    cli.add_argument("--base-bundle", type=Path, default=ROOT / "data/prepared")
    cli.add_argument("--import-db", action="store_true")
    args = cli.parse_args()
    paths = [path.resolve() for path in [args.source, args.output, args.base_source, args.base_bundle]]
    if any(not path.is_relative_to(ROOT) for path in paths):
        cli.error("All artifact paths must remain inside this project")
    releases, users, manifest, reused = prepare_expansion(*paths)
    print(json.dumps({"bundle_reused": reused, "counts": manifest["counts"], "append_release_count": manifest["append_release_count"]}, indent=2))
    if args.import_db:
        with MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=5000, tz_aware=True) as client:
            result = import_expansion(client[prep.DATABASE], releases, users, manifest)
        prep.write_json(paths[1] / "import_validation.json", result)
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
