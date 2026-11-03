"""Expansion guards and insert-only behaviour, never destructive seed resets."""
import copy
import json
from pathlib import Path
from datetime import datetime, timezone
import bcrypt
import pytest
from bson import ObjectId
from pymongo.errors import ServerSelectionTimeoutError
from data import prepare_dataset as prep
from data import expand_dataset as expand
from data import validate_discogs_vinyl as acquisition
from dev.auth_test_support import isolated_auth_database


@pytest.fixture(scope="module")
def users():
    return prep.make_users()


def raw_release(number):
    return {"discogs_release_id": number, "title": f"Fixture {number}", "artists": [{"name": "Fixture"}],
            "formats": [{"name": "Vinyl", "quantity": 1}], "year": 2000, "released": "2000", "country": None,
            "genres": ["Rock"], "styles": [], "labels": [], "source": {"provider": "Discogs", "snapshot": "2026-10-01"},
            "tracks": [{"track_id": f"discogs:{number}:track:1", "title": "Fixture Track", "position": "AA1", "order": 1,
                        "duration": None, "duration_seconds": None, "comments": []}]}


@pytest.fixture
def bundle(tmp_path, monkeypatch, users):
    monkeypatch.setattr(prep, "ROOT", tmp_path)
    monkeypatch.setattr(expand, "ROOT", tmp_path)
    monkeypatch.setattr(prep, "make_users", lambda: copy.deepcopy(users))
    original = [raw_release(1), raw_release(2)]
    base = tmp_path / "base.json"
    base.write_text(json.dumps(original), encoding="utf-8")
    prep.prepare(base, tmp_path / "base_bundle")
    source = tmp_path / "source.json"
    source.write_text(json.dumps(original + [raw_release(3)]), encoding="utf-8")
    return source, tmp_path / "expanded", base, tmp_path / "base_bundle"


def test_expansion_preserves_original_ids_comments_users_and_credentials(bundle):
    source, output, base, original_bundle = bundle
    fingerprints = {p.name: prep.sha256(p) for p in original_bundle.iterdir() if p.is_file()}
    releases, users, manifest, reused = expand.prepare_expansion(*bundle)
    assert reused is False and manifest["counts"]["releases"] == 3
    assert releases[:2] == prep.read_bson_json(original_bundle / "releases.json")
    assert users == prep.read_bson_json(original_bundle / "users.json")
    assert fingerprints == {p.name: prep.sha256(p) for p in original_bundle.iterdir() if p.is_file()}
    assert not (output / prep.CREDENTIALS_FILE).exists()
    assert expand.prepare_expansion(*bundle)[3] is True


@pytest.mark.parametrize("change", ["reorder", "metadata", "missing_prefix"])
def test_changed_original_source_prefix_rejected(bundle, change):
    raw = json.loads(bundle[0].read_text(encoding="utf-8"))
    if change == "reorder":
        raw[0], raw[1] = raw[1], raw[0]
    elif change == "metadata":
        raw[0]["title"] = "Edited original metadata"
    else:
        raw = raw[1:]
    bundle[0].write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="exact original source prefix"):
        expand.prepare_expansion(*bundle)


def test_changed_expansion_artifact_rejected(bundle):
    expand.prepare_expansion(*bundle)
    file = bundle[1] / "users.json"
    file.write_text(file.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="changed/missing"):
        expand.prepare_expansion(*bundle)


def test_incomplete_expansion_not_overwritten(bundle):
    bundle[1].mkdir()
    (bundle[1] / "unrelated.txt").write_text("Preserve", encoding="utf-8")
    with pytest.raises(ValueError, match="no overwrite"):
        expand.prepare_expansion(*bundle)


def test_timestamp_window_reproducible_bounded_and_explicit(users):
    source = [raw_release(i) for i in range(1, 15)]
    a = prep.build_releases(source, users[0], timestamp_window_seconds=60)
    b = prep.build_releases(source, users[0], timestamp_window_seconds=60)
    assert a == b
    for release in a:
        for track in release["tracks"]:
            for comment in track["comments"]:
                assert 0 <= (comment["created_at"] - prep.ANCHOR).total_seconds() < 60
                assert comment["is_demo"] is True and comment["text"].startswith("[DEMO]")
    for bad in [True, 0, -1, "60"]:
        with pytest.raises(ValueError):
            prep.build_releases(source, users[0], timestamp_window_seconds=bad)


@pytest.mark.parametrize("argv", [["--max-compressed-mib", "513"], ["--retain-json", "x.json"],
                                 ["--output-subdir", "../../outside"], ["--target", "0"]])
def test_acquisition_limits(argv):
    with pytest.raises(SystemExit):
        acquisition.parse_arguments(argv)


@pytest.mark.integration
def test_append_only_import_idempotency_conflicts_and_existing_edits(bundle):
    releases, users, manifest, _ = expand.prepare_expansion(*bundle)
    try:
        with isolated_auth_database() as db:
            db.users.insert_many(users)
            db.releases.insert_many(copy.deepcopy(releases[:2]))
            db["_seed_metadata"].insert_one({"_id": prep.MARKER_ID, "namespace": prep.NAMESPACE, "source_sha256": manifest["base_source_sha256"]})
            # Deliberate ordinary application edits must survive an expansion.
            db.releases.update_one({"_id": releases[0]["_id"]}, {"$set": {"title": "Existing API edit"}})
            result = expand.import_expansion(db, releases, users, manifest)
            assert result["inserted_releases"] == 1 and result["all_preexisting_collection_documents_unchanged"]
            assert db.releases.find_one({"_id": releases[0]["_id"]})["title"] == "Existing API edit"
            assert db.users.count_documents({}) == len(users) + 3  # Existing auth fixture accounts kept.
            assert expand.import_expansion(db, releases, users, manifest)["inserted_releases"] == 0
            db.releases.update_one({"_id": releases[2]["_id"]}, {"$set": {"title": "Later API edit"}})
            assert expand.import_expansion(db, releases, users, manifest)["inserted_releases"] == 0
            assert db.releases.find_one({"_id": releases[2]["_id"]})["title"] == "Later API edit"
            # No missing account is re-created, and no changed password/role is reset.
            db.users.update_one({"_id": users[0]["_id"]}, {"$set": {"role": "user"}})
            with pytest.raises(ValueError, match="not resetting"):
                expand.import_expansion(db, releases, users, manifest)
            assert db.users.find_one({"_id": users[0]["_id"]})["role"] == "user"
    except ServerSelectionTimeoutError:
        pytest.skip("MongoDB unavailable; expansion integration did not run")


@pytest.mark.integration
def test_wrong_ownership_and_source_collision_rejected_before_insert(bundle):
    releases, users, manifest, _ = expand.prepare_expansion(*bundle)
    try:
        with isolated_auth_database() as db:
            db.users.insert_many(users)
            db["_seed_metadata"].insert_one({"_id": prep.MARKER_ID, "namespace": prep.NAMESPACE, "source_sha256": "wrong"})
            with pytest.raises(ValueError, match="refusing any database writes"):
                expand.import_expansion(db, releases, users, manifest)
            assert db.releases.count_documents({}) == 0
            db["_seed_metadata"].update_one({"_id": prep.MARKER_ID}, {"$set": {"source_sha256": manifest["base_source_sha256"]}})
            db.releases.insert_one({"_id": ObjectId(), "discogs_release_id": releases[2]["discogs_release_id"], "title": "Other record"})
            with pytest.raises(ValueError, match="collision"):
                expand.import_expansion(db, releases, users, manifest)
            assert db.releases.count_documents({}) == 1
    except ServerSelectionTimeoutError:
        pytest.skip("MongoDB unavailable; collision integration did not run")
