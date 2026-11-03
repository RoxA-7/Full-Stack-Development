"""Data-preparation tests only. These do not substitute for Postman API tests."""
import copy
import json
import bcrypt
import pytest
from bson import ObjectId
from data import prepare_dataset as prep


@pytest.fixture(scope="module")
def accounts():
    return prep.make_users()


@pytest.fixture
def source():
    return [{
        "discogs_release_id": 123, "title": "Example Vinyl", "year": 1999,
        "released": "1999-00-00", "country": "UK", "artists": [{"name": "Sample Artist"}],
        "formats": [{"name": "Vinyl", "quantity": 1}], "genres": ["Electronic"],
        "styles": [], "labels": [], "source": {"provider": "Discogs"},
        "tracks": [
            {"track_id": "discogs:123:track:1", "title": "Track One", "position": "AA1", "order": 1, "duration": None, "duration_seconds": None, "comments": []},
            {"track_id": "discogs:123:track:2", "title": "Track Two", "position": "B(d)", "order": 2, "duration": "3:30", "duration_seconds": 210, "comments": []},
        ],
    }]


def test_comments_are_reproducible_and_source_is_unchanged(source, accounts):
    original = copy.deepcopy(source)
    users, _ = accounts
    first = prep.build_releases(source, users)
    second = prep.build_releases(source, users)
    assert first == second
    assert source == original
    assert first[0]["tracks"][0]["position"] == "AA1"
    assert first[0]["tracks"][1]["position"] == "B(d)"


def test_account_roles_and_passwords(accounts):
    users, credentials = accounts
    assert len(users) == 11
    assert sum(u["role"] == "admin" for u in users) == 1
    assert sum(u["role"] == "user" for u in users) == 10
    assert len({c["password"] for c in credentials}) == 11
    for user, credential in zip(users, credentials):
        assert "password" not in user
        assert user["is_demo"] is True
        assert bcrypt.checkpw(credential["password"].encode(), user["password_hash"].encode())


def test_every_track_has_valid_labelled_comments(source, accounts):
    users, _ = accounts
    releases = prep.build_releases(source, users)
    counts = prep.validate_dataset(releases, users, require_demo=True)
    assert counts["releases"] == 1
    assert counts["tracks"] == 2
    assert 2 <= counts["comments"] <= 6
    assert counts["comments"] == counts["demo_comments"]
    assert counts["maximum_release_bson_bytes"] < 16 * 1024 * 1024


def test_missing_author_is_rejected(source, accounts):
    users, _ = accounts
    releases = prep.build_releases(source, users)
    releases[0]["tracks"][0]["comments"][0]["user_id"] = ObjectId()
    with pytest.raises(ValueError, match="missing user"):
        prep.validate_dataset(releases, users, require_demo=True)


def test_duplicate_comment_id_is_rejected(source, accounts):
    users, _ = accounts
    releases = prep.build_releases(source, users)
    releases[0]["tracks"][1]["comments"][0]["_id"] = releases[0]["tracks"][0]["comments"][0]["_id"]
    with pytest.raises(ValueError, match="duplicate comment"):
        prep.validate_dataset(releases, users, require_demo=True)


@pytest.mark.parametrize("change", ["false_flag", "missing_label", "string_timestamp"])
def test_demo_provenance_and_date_types_are_enforced(source, accounts, change):
    users, _ = accounts
    releases = prep.build_releases(source, users)
    comment = releases[0]["tracks"][0]["comments"][0]
    if change == "false_flag":
        comment["is_demo"] = False
    elif change == "missing_label":
        comment["text"] = "Pretending to be a real audience review"
    else:
        comment["created_at"] = "2026-10-02"
    with pytest.raises(ValueError):
        prep.validate_dataset(releases, users, require_demo=True)


def test_existing_source_comments_are_not_overwritten(source, accounts):
    users, _ = accounts
    source[0]["tracks"][0]["comments"] = [{"text": "Existing comment"}]
    with pytest.raises(ValueError, match="refusing to overwrite"):
        prep.build_releases(source, users)


def test_non_vinyl_and_duplicate_source_are_rejected(source, accounts):
    users, _ = accounts
    mixed = copy.deepcopy(source)
    mixed[0]["formats"].append({"name": "CD"})
    with pytest.raises(ValueError, match="pure Vinyl"):
        prep.build_releases(mixed, users)
    with pytest.raises(ValueError, match="repeated source release"):
        prep.build_releases(source + copy.deepcopy(source), users)


def test_null_source_fields_stay_null(source, accounts):
    users, _ = accounts
    source[0]["year"] = None
    source[0]["country"] = None
    result = prep.build_releases(source, users)
    assert result[0]["year"] is None
    assert result[0]["country"] is None
    assert result[0]["tracks"][0]["duration_seconds"] is None
    prep.validate_dataset(result, users, require_demo=True)


def test_database_ownership_guard():
    prep.assert_owned_database([], None, "source-hash")
    with pytest.raises(ValueError, match="refusing any database writes"):
        prep.assert_owned_database(["users"], None, "source-hash")
    with pytest.raises(ValueError):
        prep.assert_owned_database(["_seed_metadata"], {"namespace": prep.NAMESPACE, "source_sha256": "other"}, "source-hash")
    prep.assert_owned_database(["_seed_metadata"], {"namespace": prep.NAMESPACE, "source_sha256": "source-hash"}, "source-hash")


def test_changed_accounts_are_not_silently_reset(accounts):
    users, _ = accounts
    prep.assert_existing_users_unchanged([], users)
    prep.assert_existing_users_unchanged(copy.deepcopy(users), users)
    for field in ["username", "role", "password_hash"]:
        existing = copy.deepcopy(users)
        existing[0][field] = "changed"
        with pytest.raises(ValueError, match="not resetting passwords/roles"):
            prep.assert_existing_users_unchanged(existing, users)


def test_insert_missing_preserves_existing_edits():
    class Collection:
        def __init__(self, docs):
            self.docs = {d["_id"]: copy.deepcopy(d) for d in docs}
        def find(self, query, projection):
            return [{"_id": oid} for oid in query["_id"]["$in"] if oid in self.docs]
        def insert_many(self, docs, ordered):
            assert ordered is True
            for d in docs:
                assert d["_id"] not in self.docs
                self.docs[d["_id"]] = copy.deepcopy(d)
    oid = ObjectId()
    new = ObjectId()
    collection = Collection([{"_id": oid, "text": "User's edited text"}])
    incoming = [{"_id": oid, "text": "Old seed text"}, {"_id": new, "text": "New item"}]
    result = prep.insert_missing(collection, incoming)
    assert result == {"inserted": 1, "kept_existing": 1}
    assert collection.docs[oid]["text"] == "User's edited text"
    assert prep.insert_missing(collection, incoming) == {"inserted": 0, "kept_existing": 2}


def test_bundle_reuse_and_tampering_guard(tmp_path, monkeypatch, source, accounts):
    monkeypatch.setattr(prep, "ROOT", tmp_path)
    monkeypatch.setattr(prep, "make_users", lambda: copy.deepcopy(accounts))
    source_file = tmp_path / "source.json"
    source_file.write_text(json.dumps(source), encoding="utf-8")
    out = tmp_path / "prepared"
    releases, users, manifest, reused = prep.prepare(source_file, out)
    assert reused is False
    again = prep.prepare(source_file, out)
    assert again[3] is True
    assert again[:3] == (releases, users, manifest)
    # Even valid JSON with accidental edits must not silently reset accounts.
    with (out / "users.json").open("a", encoding="utf-8") as file:
        file.write("\n")
    with pytest.raises(ValueError, match="changed or missing"):
        prep.prepare(source_file, out)
