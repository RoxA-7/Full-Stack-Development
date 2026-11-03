"""Complete release-metadata PUT; writes only to owned disposable test DBs."""
import copy
import json
import secrets

from bson import ObjectId
from pymongo.errors import ServerSelectionTimeoutError
import pytest

from dev.auth_test_support import isolated_auth_database, TEST_PASSWORD
from vinyl_api import create_app, mutations, writes
from vinyl_api.validation import RELEASE_WRITABLE

pytestmark = pytest.mark.integration
BASE = "/api/v1/releases"
FULL = {"title": "Replacement Vinyl", "artists": [{"name": "Replacement Artist"}],
        "formats": [{"name": "Vinyl", "quantity": 1}], "year": 2024, "released": "2024-03-01",
        "country": "UK", "genres": ["Rock"], "styles": ["Alternative Rock"],
        "labels": [{"name": "Replacement label", "catalogue_number": "PUT-1"}]}


@pytest.fixture(scope="module")
def db():
    try:
        with isolated_auth_database() as database:
            yield database
    except ServerSelectionTimeoutError:
        pytest.skip("MongoDB unavailable; PUT integration checks were not executed")


@pytest.fixture(scope="module")
def client(db):
    return create_app({"TESTING": True, "JWT_SECRET": secrets.token_urlsafe(48)}, db=db).test_client()


@pytest.fixture(scope="module")
def tokens(client):
    return {name: {"Authorization": "Bearer " + client.post("/api/v1/auth/login", json={
        "username": name, "password": TEST_PASSWORD}).json["data"]["access_token"]}
        for name in ["test_admin", "test_owner"]}


@pytest.fixture
def tree(client, tokens, db):
    root = client.post(BASE, headers=tokens["test_admin"], json={**FULL, "title": "Original",
        "genres": ["Electronic"], "styles": ["House"], "labels": [{"name": "Old label"}]}).headers["Location"]
    track = client.post(root + "/tracks", headers=tokens["test_admin"], json={"title": "Track", "position": "A1"}).headers["Location"]
    comment = client.post(track + "/comments", headers=tokens["test_owner"], json={"text": "Keep this comment"}).headers["Location"]
    oid = ObjectId(root.rsplit("/", 1)[1])
    # Test source/seed provenance on the owned fixture, never the real dataset.
    db.releases.update_one({"_id": oid}, {"$set": {"discogs_release_id": 123,
        "source": {"provider": "Discogs", "snapshot": "fixture-only"}, "seed_namespace": "test-fixture"}})
    return root, track, comment, oid


def test_put_replaces_all_writable_metadata_but_preserves_tree_and_source(client, tokens, tree, db):
    root, track, comment, oid = tree
    before = db.releases.find_one({"_id": oid})
    result = client.put(root, json=FULL, headers=tokens["test_admin"])
    assert result.status_code == 200 and result.headers["Cache-Control"] == "no-store"
    stored = db.releases.find_one({"_id": oid})
    assert {k: stored[k] for k in RELEASE_WRITABLE} == FULL
    for key in ["_id", "tracks", "source", "discogs_release_id", "seed_namespace", "created_at", "created_by"]:
        assert stored[key] == before[key]
    assert stored["_api_revision"] == before["_api_revision"] + 1
    assert stored["metadata_modified"] is True
    assert client.get(root).json == result.json
    assert client.get(track).status_code == 200
    assert client.get(comment).json["data"]["text"] == "Keep this comment"
    assert not {"seed_namespace", "_api_revision", "updated_by", "created_by"}.intersection(result.json["data"])


def test_put_replay_and_normalized_equivalent_are_exact_noops(client, tokens, tree, db, monkeypatch):
    root, _, _, oid = tree
    first = client.put(root, json=FULL, headers=tokens["test_admin"])
    before = db.releases.find_one({"_id": oid})
    def forbidden_save(*args, **kwargs):
        raise AssertionError("Identical PUT must not write/increment timestamps or revision")
    monkeypatch.setattr(writes, "save", forbidden_save)
    assert client.put(root, json=FULL, headers=tokens["test_admin"]).json == first.json
    assert client.put(root, json={**FULL, "title": "  " + FULL["title"] + "  "}, headers=tokens["test_admin"]).json == first.json
    assert db.releases.find_one({"_id": oid}) == before


def test_put_explicit_nulls_and_empty_arrays_clear_old_values(client, tokens, tree, db):
    root, _, _, oid = tree
    payload = {**FULL, "year": None, "released": None, "country": None, "genres": [], "styles": [], "labels": []}
    result = client.put(root, json=payload, headers=tokens["test_admin"])
    assert result.status_code == 200
    assert {k: db.releases.find_one({"_id": oid})[k] for k in RELEASE_WRITABLE} == payload


@pytest.mark.parametrize("missing", sorted(RELEASE_WRITABLE))
def test_put_requires_each_of_the_nine_fields_without_writes(client, tokens, tree, db, missing):
    root, _, _, oid = tree
    before = db.releases.find_one({"_id": oid})
    payload = {k: v for k,v in FULL.items() if k != missing}
    assert client.put(root, json=payload, headers=tokens["test_admin"]).status_code == 400
    assert db.releases.find_one({"_id": oid}) == before


@pytest.mark.parametrize("extra", ["id", "_id", "source", "discogs_release_id", "tracks", "comments", "created_at", "created_by", "updated_by", "_api_revision", "seed_namespace"])
def test_put_rejects_overposting_without_writes(client, tokens, tree, db, extra):
    root, _, _, oid = tree
    before = db.releases.find_one({"_id": oid})
    assert client.put(root, json={**FULL, extra: "spoof"}, headers=tokens["test_admin"]).status_code == 400
    assert db.releases.find_one({"_id": oid}) == before


@pytest.mark.parametrize("patch", [{"title": " "}, {"artists": []}, {"formats": [{"name": "CD"}]},
    {"year": True}, {"year": 1700}, {"year": "2024"}, {"released": "2023-03-01"},
    {"released": "2024-02-30"}, {"country": 10}, {"genres": ["Rock", "rock"]},
    {"styles": "House"}, {"labels": [{"name": "X", "extra": True}]}])
def test_put_reuses_type_range_date_and_nested_validation(client, tokens, tree, db, patch):
    root, _, _, oid = tree
    before = db.releases.find_one({"_id": oid})
    assert client.put(root, json={**FULL, **patch}, headers=tokens["test_admin"]).status_code == 400
    assert db.releases.find_one({"_id": oid}) == before


def test_put_permissions_and_no_upsert(client, tokens, tree, db):
    root, _, _, oid = tree
    before = db.releases.find_one({"_id": oid})
    response = client.put(root, json=FULL)
    assert response.status_code == 401 and response.headers["WWW-Authenticate"] == "Bearer"
    assert client.put(root, json=FULL, headers=tokens["test_owner"]).status_code == 403
    assert db.releases.find_one({"_id": oid}) == before
    count = db.releases.count_documents({})
    assert client.put(BASE + "/" + str(ObjectId()), json=FULL, headers=tokens["test_admin"]).status_code == 404
    assert db.releases.count_documents({}) == count
    assert client.put(BASE + "/bad-id", json=FULL, headers=tokens["test_admin"]).status_code == 400


@pytest.mark.parametrize("raw,content_type,status", [
    ('{"title":', "application/json", 400), ('{"title":"x","title":"y"}', "application/json", 400),
    ('{"year":NaN}', "application/json", 400), ('[]', "application/json", 400),
    ('null', "application/json", 400), ('{}', "application/json", 400),
    ('x'*65537, "application/json", 413), ('title=X', "text/plain", 415)],
    ids=["malformed", "duplicate-key", "nan", "array", "null", "empty-object", "oversized", "wrong-content-type"])
def test_put_json_and_size_validation_without_writes(client, tokens, tree, db, raw, content_type, status):
    root, _, _, oid = tree
    before = db.releases.find_one({"_id": oid})
    assert client.put(root, data=raw, content_type=content_type, headers=tokens["test_admin"]).status_code == status
    assert db.releases.find_one({"_id": oid}) == before


def test_put_query_validation_without_writes(client, tokens, tree, db):
    before = db.releases.find_one({"_id": tree[3]})
    for query in ["?unknown=1", "?page=1&page=2"]:
        assert client.put(tree[0] + query, json=FULL, headers=tokens["test_admin"]).status_code == 400
    assert db.releases.find_one({"_id": tree[3]}) == before


def test_put_conflict_does_not_overwrite_concurrent_state(client, tokens, tree, db, monkeypatch):
    original_save = writes.save
    def racing_save(original, candidate, **kwargs):
        db.releases.update_one({"_id": tree[3]}, {"$inc": {"_api_revision": 1}, "$set": {"country": "Concurrent"}})
        return original_save(original, candidate, **kwargs)
    monkeypatch.setattr(writes, "save", racing_save)
    response = client.put(tree[0], json=FULL, headers=tokens["test_admin"])
    assert response.status_code == 409 and response.json["error"]["code"] == "WRITE_CONFLICT"
    stored = db.releases.find_one({"_id": tree[3]})
    assert stored["country"] == "Concurrent" and stored["title"] == "Original"
    assert client.get(tree[2]).status_code == 200


def test_put_size_bound_no_write(client, tokens, tree, db, monkeypatch):
    before = db.releases.find_one({"_id": tree[3]})
    monkeypatch.setattr(mutations, "MAX_BSON_BYTES", 1)
    assert client.put(tree[0], json=FULL, headers=tokens["test_admin"]).status_code == 413
    assert db.releases.find_one({"_id": tree[3]}) == before


def test_put_legacy_revision_and_corrupt_revision(client, tokens, tree, db):
    db.releases.update_one({"_id": tree[3]}, {"$unset": {"_api_revision": ""}})
    assert client.put(tree[0], json=FULL, headers=tokens["test_admin"]).status_code == 200
    assert db.releases.find_one({"_id": tree[3]})["_api_revision"] == 1
    db.releases.update_one({"_id": tree[3]}, {"$set": {"_api_revision": "corrupt"}})
    before = db.releases.find_one({"_id": tree[3]})
    assert client.put(tree[0], json=FULL, headers=tokens["test_admin"]).status_code == 409
    assert db.releases.find_one({"_id": tree[3]}) == before


def test_put_revoked_admin_token_rejected(client, tree, db):
    token = client.post("/api/v1/auth/login", json={"username": "test_admin", "password": TEST_PASSWORD}).json["data"]["access_token"]
    headers = {"Authorization": "Bearer " + token}
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200
    before = db.releases.find_one({"_id": tree[3]})
    assert client.put(tree[0], json=FULL, headers=headers).status_code == 401
    assert db.releases.find_one({"_id": tree[3]}) == before


def test_patch_still_accepts_partial_fields(client, tokens, tree):
    assert client.patch(tree[0], json={"title": "Still partial"}, headers=tokens["test_admin"]).status_code == 200
    assert client.put(tree[0], json={"title": "Not complete"}, headers=tokens["test_admin"]).status_code == 400
    assert client.get(tree[0]).json["data"]["title"] == "Still partial"
