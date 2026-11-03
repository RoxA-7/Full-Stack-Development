"""Three-level CRUD tests write ONLY in a marker-owned disposable database."""
import copy
import json
import secrets
from bson import ObjectId
from pymongo.errors import ServerSelectionTimeoutError
import pytest
from vinyl_api import create_app
from vinyl_api import mutations, writes
from dev.auth_test_support import isolated_auth_database, TEST_PASSWORD

BASE = "/api/v1/releases"
RELEASE = {"title": "Test Vinyl", "artists": [{"name": "Test Artist"}],
           "formats": [{"name": "Vinyl", "quantity": 1}], "genres": ["Electronic"],
           "styles": [], "year": 2020, "released": "2020-02-29", "country": None}


@pytest.fixture(scope="module")
def db():
    try:
        with isolated_auth_database() as database:
            yield database
    except ServerSelectionTimeoutError:
        pytest.skip("MongoDB unavailable; CRUD integration checks not executed")


@pytest.fixture(scope="module")
def app(db):
    return create_app({"TESTING": True, "JWT_SECRET": secrets.token_urlsafe(48)}, db=db)


@pytest.fixture(scope="module")
def tokens(app):
    client = app.test_client()
    result = {}
    for user in ["test_admin", "test_owner", "test_other"]:
        login = client.post("/api/v1/auth/login", json={"username": user, "password": TEST_PASSWORD})
        assert login.status_code == 200
        result[user] = {"Authorization": "Bearer " + login.json["data"]["access_token"]}
    return result


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def tree(client, tokens):
    admin = tokens["test_admin"]
    root = client.post(BASE, json=RELEASE, headers=admin)
    assert root.status_code == 201
    path = root.headers["Location"]
    track = client.post(path + "/tracks", json={"title": "Original Track", "position": "B(d)", "duration_seconds": 285}, headers=admin)
    assert track.status_code == 201
    comment = client.post(track.headers["Location"] + "/comments", json={"text": "Original opinion"}, headers=tokens["test_owner"])
    assert comment.status_code == 201
    return path, track.headers["Location"], comment.headers["Location"]


@pytest.mark.integration
def test_creation_locations_defaults_provenance_and_get(client, tokens, db):
    response = client.post(BASE, json={"title": "Unknown year", "artists": [{"name": "Artist"}], "formats": [{"name": "Vinyl"}]}, headers=tokens["test_admin"])
    assert response.status_code == 201
    data = response.json["data"]
    assert data["year"] is None and data["country"] is None and data["discogs_release_id"] is None
    assert data["track_count"] == 0 and data["source"]["provider"] == "application"
    assert client.get(response.headers["Location"]).json["data"] == data
    stored = db.releases.find_one({"_id": ObjectId(data["id"])})
    assert "seed_namespace" not in stored and stored["_api_revision"] == 1
    assert not {"_api_revision", "created_by", "updated_by"}.intersection(data)


@pytest.mark.integration
def test_release_patch_keeps_unspecified_fields_and_subtree(client, tokens, tree, db):
    path, track_path, comment_path = tree
    before = db.releases.find_one({"_id": ObjectId(path.split("/")[-1])})
    changed = client.patch(path, json={"title": "Edited Title"}, headers=tokens["test_admin"])
    assert changed.status_code == 200
    assert changed.json["data"]["title"] == "Edited Title"
    assert changed.json["data"]["year"] == 2020 and changed.json["data"]["metadata_modified"] is True
    after = db.releases.find_one({"_id": before["_id"]})
    assert after["tracks"] == before["tracks"] and after["source"] == before["source"]
    assert client.get(track_path).status_code == client.get(comment_path).status_code == 200


@pytest.mark.integration
def test_track_patch_preserves_order_position_comments_and_trace(client, tokens, tree):
    _, path, comment_path = tree
    before = client.get(path).json["data"]
    changed = client.patch(path, json={"title": "Edited Track"}, headers=tokens["test_admin"])
    assert changed.status_code == 200
    data = changed.json["data"]
    for key in ["id", "track_id", "order", "position", "duration", "comment_count", "created_at"]:
        assert data[key] == before[key]
    assert client.get(path).json["data"] == data
    assert client.get(comment_path).status_code == 200
    duration = client.patch(path, json={"duration_seconds": None}, headers=tokens["test_admin"]).json["data"]
    assert duration["duration"] is None and duration["duration_seconds"] is None


@pytest.mark.integration
def test_comment_author_from_jwt_and_immutable_provenance(client, tokens, tree, db):
    _, track_path, path = tree
    original = client.get(path).json["data"]
    owner = db.users.find_one({"username": "test_owner"})
    assert original["user_id"] == str(owner["_id"]) and original["username"] == owner["username"]
    assert original["is_demo"] is False
    changed = client.patch(path, json={"text": "A revised opinion"}, headers=tokens["test_owner"])
    assert changed.status_code == 200
    data = changed.json["data"]
    for key in ["id", "user_id", "username", "created_at", "is_demo"]:
        assert data[key] == original[key]
    assert data["text"] == "A revised opinion" and "updated_at" in data
    assert client.get(path).json["data"] == data
    assert client.get(track_path).json["data"]["comment_count"] == 1


@pytest.mark.integration
def test_owner_other_and_admin_permissions(client, tokens, tree):
    root, track, comment = tree
    for path in [root, track]:
        assert client.patch(path, json={"title": "Forbidden"}, headers=tokens["test_owner"]).status_code == 403
        assert client.delete(path, headers=tokens["test_owner"]).status_code == 403
    assert client.patch(comment, json={"text": "Forbidden"}, headers=tokens["test_other"]).status_code == 403
    assert client.delete(comment, headers=tokens["test_other"]).status_code == 403
    assert client.get(comment).json["data"]["text"] == "Original opinion"
    assert client.patch(comment, json={"text": "Moderated"}, headers=tokens["test_admin"]).status_code == 200
    assert client.delete(comment, headers=tokens["test_admin"]).status_code == 204
    assert client.get(comment).status_code == 404


@pytest.mark.integration
def test_owner_delete_and_204_no_body(client, tokens, tree):
    _, track, comment = tree
    response = client.delete(comment, headers=tokens["test_owner"])
    assert response.status_code == 204 and response.data == b""
    assert client.get(comment).status_code == 404
    assert client.get(track).json["data"]["comment_count"] == 0


@pytest.mark.integration
def test_track_deletion_cascades_but_keeps_other_tracks(client, tokens, tree):
    root, track, comment = tree
    other = client.post(root + "/tracks", json={"title": "Other", "position": "AA1"}, headers=tokens["test_admin"])
    assert other.status_code == 201
    assert client.delete(track, headers=tokens["test_admin"]).status_code == 204
    assert client.get(track).status_code == client.get(comment).status_code == 404
    assert client.get(other.headers["Location"]).json["data"]["order"] == 2  # No renumbering.
    assert client.get(root).json["data"]["track_count"] == 1


@pytest.mark.integration
def test_release_deletion_cascades_and_users_remain(client, tokens, tree, db):
    root, track, comment = tree
    users = db.users.count_documents({})
    assert client.delete(root, headers=tokens["test_admin"]).status_code == 204
    for path in [root, track, comment]:
        assert client.get(path).status_code == 404
    assert db.users.count_documents({}) == users


@pytest.mark.integration
def test_all_nine_routes_require_login(client, tree):
    root, track, comment = tree
    requests = [("POST", BASE), ("PATCH", root), ("DELETE", root), ("POST", root + "/tracks"),
                ("PATCH", track), ("DELETE", track), ("POST", track + "/comments"), ("PATCH", comment), ("DELETE", comment)]
    for method, path in requests:
        response = client.open(path, method=method)
        assert response.status_code == 401 and response.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.integration
def test_wrong_parent_and_missing_ids(client, tokens, tree):
    root, track, comment = tree
    other = client.post(BASE, json=RELEASE, headers=tokens["test_admin"]).headers["Location"]
    wrong_track = other + "/tracks/" + track.split("/")[-1]
    wrong_comment = wrong_track + "/comments/" + comment.split("/")[-1]
    for method, path, payload in [("PATCH", wrong_track, {"title": "Wrong"}), ("DELETE", wrong_track, None),
                                   ("POST", wrong_track + "/comments", {"text": "Wrong"}),
                                   ("PATCH", wrong_comment, {"text": "Wrong"}), ("DELETE", wrong_comment, None),
                                   ("PATCH", root + "/tracks/" + str(ObjectId()), {"title": "Missing"}),
                                   ("PATCH", track + "/comments/" + str(ObjectId()), {"text": "Missing"})]:
        response = client.open(path, method=method, json=payload, headers=tokens["test_admin"])
        assert response.status_code == 404
    assert client.get(comment).json["data"]["text"] == "Original opinion"
    assert client.patch(BASE + "/bad-id", json={"title": "X"}, headers=tokens["test_admin"]).status_code == 400


@pytest.mark.integration
@pytest.mark.parametrize("patch", [{}, {"_id": "fake"}, {"discogs_release_id": 123}, {"source": {}}, {"tracks": []},
    {"seed_namespace": "fake"}, {"_api_revision": 99}, {"title": " "}, {"title": 5}, {"year": True}, {"year": 1799},
    {"year": 2021}, {"released": "2021-02-29"}, {"released": "2020-00-05"}, {"country": 5},
    {"artists": []}, {"artists": [{"name": "Name", "$set": {}}]}, {"formats": [{"name": "CD"}]},
    {"formats": [{"name": "Vinyl"}, {"name": "CD"}]}, {"formats": [{"name": "Vinyl", "quantity": True}]},
    {"genres": "Rock"}, {"genres": ["Rock", "rock"]}, {"styles": [""]}, {"labels": [{"name": "X", "role": "admin"}]}])
def test_invalid_release_patch_never_writes(client, tokens, tree, db, patch):
    root, _, _ = tree
    oid = ObjectId(root.split("/")[-1])
    before = db.releases.find_one({"_id": oid})
    assert client.patch(root, json=patch, headers=tokens["test_admin"]).status_code == 400
    assert db.releases.find_one({"_id": oid}) == before


@pytest.mark.integration
@pytest.mark.parametrize("patch", [{}, {"comments": []}, {"track_id": "spoof"}, {"position": " "}, {"position": "x" * 33},
    {"order": 0}, {"order": True}, {"order": 1.5}, {"duration_seconds": -1}, {"duration_seconds": 86401},
    {"duration_seconds": "285"}, {"duration": "4:45"}, {"title": "x" * 501}])
def test_invalid_track_patch_never_writes(client, tokens, tree, db, patch):
    root, track, _ = tree
    oid = ObjectId(root.split("/")[-1])
    before = db.releases.find_one({"_id": oid})
    assert client.patch(track, json=patch, headers=tokens["test_admin"]).status_code == 400
    assert db.releases.find_one({"_id": oid}) == before


@pytest.mark.integration
@pytest.mark.parametrize("body", [{}, {"text": " "}, {"text": 1}, {"text": "x" * 1001},
    {"text": "okay", "user_id": "spoof"}, {"text": "okay", "username": "test_admin"},
    {"text": "okay", "is_demo": True}, {"text": "okay", "created_at": "2020-01-01"},
    {"text": "bad\x00text"}, {"text": "bad\ud800text"}])
def test_invalid_comment_body_never_writes(client, tokens, tree, db, body):
    root, track, comment = tree
    oid = ObjectId(root.split("/")[-1])
    before = db.releases.find_one({"_id": oid})
    for method, path in [("POST", track + "/comments"), ("PATCH", comment)]:
        assert client.open(path, method=method, data=json.dumps(body), content_type="application/json", headers=tokens["test_owner"]).status_code == 400
    assert db.releases.find_one({"_id": oid}) == before


@pytest.mark.integration
def test_format_json_and_empty_delete_validation(client, tokens, tree):
    root, track, comment = tree
    admin = tokens["test_admin"]
    assert client.patch(root, data="title=X", headers=admin).status_code == 415
    for raw in ['{"title":', '{"title":"one","title":"two"}', '{"year":NaN}', '[]', 'null']:
        assert client.patch(root, data=raw, content_type="application/json", headers=admin).status_code == 400
    assert client.patch(root + "?unknown=1", json={"title": "X"}, headers=admin).status_code == 400
    assert client.patch(root, data="x" * 65537, content_type="application/json", headers=admin).status_code == 413
    for path in [root, track, comment]:
        assert client.delete(path, json={}, headers=admin).status_code == 400
        assert client.get(path).status_code == 200


@pytest.mark.integration
def test_unique_track_positions_orders_and_auto_append(client, tokens, tree):
    root, track, _ = tree
    admin = tokens["test_admin"]
    for body in [{"title": "Dup", "position": "b(D)"}, {"title": "Dup", "position": "AA1", "order": 1}]:
        assert client.post(root + "/tracks", json=body, headers=admin).status_code == 409
    other = client.post(root + "/tracks", json={"title": "Other", "position": "AA1"}, headers=admin)
    assert other.json["data"]["order"] == 2 and other.json["data"]["duration"] is None
    assert client.patch(other.headers["Location"], json={"position": "B(d)"}, headers=admin).status_code == 409
    assert client.patch(other.headers["Location"], json={"order": 1}, headers=admin).status_code == 409
    assert client.get(root).json["data"]["track_count"] == 2


@pytest.mark.integration
def test_seed_origin_demo_marker_is_preserved(client, tokens, tree, db):
    root, _, comment = tree
    oid = ObjectId(root.split("/")[-1])
    db.releases.update_one({"_id": oid}, {"$set": {"tracks.0.comments.0.is_demo": True, "tracks.0.comments.0.text": "[DEMO] Original"}})
    response = client.patch(comment, json={"text": "Edited"}, headers=tokens["test_owner"])
    assert response.status_code == 200
    assert response.json["data"]["is_demo"] is True and response.json["data"]["text"] == "[DEMO] Edited"


@pytest.mark.integration
def test_document_size_and_item_limits_no_writes(client, tokens, tree, db, monkeypatch):
    root, track, _ = tree
    admin = tokens["test_admin"]
    oid = ObjectId(root.split("/")[-1])
    before = db.releases.find_one({"_id": oid})
    monkeypatch.setattr(writes, "MAX_TRACKS", 1)
    assert client.post(root + "/tracks", json={"title": "Too many", "position": "AA1"}, headers=admin).status_code == 409
    monkeypatch.setattr(writes, "MAX_COMMENTS", 1)
    assert client.post(track + "/comments", json={"text": "Too many"}, headers=tokens["test_owner"]).status_code == 409
    monkeypatch.setattr(mutations, "MAX_BSON_BYTES", 1)
    assert client.patch(root, json={"title": "Too large"}, headers=admin).status_code == 413
    assert db.releases.find_one({"_id": oid}) == before


@pytest.mark.integration
def test_concurrent_revision_conflict_does_not_overwrite(client, tokens, tree, db, monkeypatch):
    root, _, comment = tree
    oid = ObjectId(root.split("/")[-1])
    original_save = writes.save
    def racing_save(original, candidate, **kwargs):
        db.releases.update_one({"_id": oid}, {"$inc": {"_api_revision": 1}, "$set": {"country": "Concurrent edit"}})
        return original_save(original, candidate, **kwargs)
    monkeypatch.setattr(writes, "save", racing_save)
    response = client.patch(comment, json={"text": "Must not overwrite"}, headers=tokens["test_owner"])
    assert response.status_code == 409 and response.json["error"]["code"] == "WRITE_CONFLICT"
    assert db.releases.find_one({"_id": oid})["country"] == "Concurrent edit"
    assert client.get(comment).json["data"]["text"] == "Original opinion"


@pytest.mark.integration
def test_delete_revision_conflict_preserves_subtree(client, tokens, tree, db, monkeypatch):
    root, track, comment = tree
    oid = ObjectId(root.split("/")[-1])
    original_revision = writes.revision
    def racing_revision(document):
        expected = original_revision(document)
        db.releases.update_one({"_id": oid}, {"$inc": {"_api_revision": 1}})
        return expected
    monkeypatch.setattr(writes, "revision", racing_revision)
    assert client.delete(root, headers=tokens["test_admin"]).status_code == 409
    assert all(client.get(path).status_code == 200 for path in [root, track, comment])


@pytest.mark.integration
def test_creation_validation_and_nullable_metadata(client, tokens, db):
    admin = tokens["test_admin"]
    before = db.releases.count_documents({})
    for body in [{"title": "No artist"}, {"artists": [{"name": "X"}], "formats": [{"name": "Vinyl"}]},
                 {**RELEASE, "formats": [{"name": "CD"}]}, {**RELEASE, "year": 2021}]:
        assert client.post(BASE, json=body, headers=admin).status_code == 400
    assert db.releases.count_documents({}) == before
    response = client.post(BASE, json={**RELEASE, "year": None, "released": "2020-00-00", "formats": [{"name": "Vinyl", "quantity": None, "text": None}]}, headers=admin)
    assert response.status_code == 201 and response.json["data"]["year"] is None
    assert response.json["data"]["formats"][0]["quantity"] is None


@pytest.mark.integration
def test_revoked_token_cannot_write(client, app, tree):
    token = client.post("/api/v1/auth/login", json={"username": "test_owner", "password": TEST_PASSWORD}).json["data"]["access_token"]
    headers = {"Authorization": "Bearer " + token}
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200
    assert client.post(tree[1] + "/comments", json={"text": "Revoked"}, headers=headers).status_code == 401


@pytest.mark.integration
def test_legacy_root_without_revision_keeps_source_trace(client, tokens, db):
    oid, tid = ObjectId(), ObjectId()
    document = {**copy.deepcopy(RELEASE), "_id": oid, "discogs_release_id": 123,
                "source": {"provider": "Discogs", "snapshot": "original"}, "seed_namespace": "test-only",
                "tracks": [{"_id": tid, "track_id": "discogs:123:track:1", "title": "Legacy", "position": "aa1", "order": 1,
                            "duration": None, "duration_seconds": None, "comments": []}]}
    db.releases.insert_one(document)
    response = client.patch(BASE + "/" + str(oid), json={"title": "Edited legacy"}, headers=tokens["test_admin"])
    assert response.status_code == 200 and response.json["data"]["discogs_release_id"] == 123
    stored = db.releases.find_one({"_id": oid})
    assert stored["source"] == document["source"] and stored["tracks"] == document["tracks"] and stored["_api_revision"] == 1
