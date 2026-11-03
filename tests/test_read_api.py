"""Read API tests. Integration checks never insert/update/delete any records."""
import hashlib
from datetime import datetime
from bson import ObjectId, json_util
from pymongo import MongoClient
from pymongo.errors import ServerSelectionTimeoutError
import pytest
from vinyl_api import create_app

BASE = "/api/v1/releases"


class NoDatabase:
    @property
    def releases(self):
        raise AssertionError("Invalid requests must not reach MongoDB")
    def command(self, command):
        raise ServerSelectionTimeoutError("Private database details must not leak")


@pytest.fixture
def validation_client():
    return create_app({"TESTING": True}, db=NoDatabase()).test_client()


@pytest.mark.parametrize("query", [
    "page=0", "page=-1", "page=1.5", "page=1000001", "page=9999999999999999999",
    "per_page=0", "per_page=101", "per_page=abc", "sort=password_hash", "direction=sideways",
    "unknown=1", "page=1&page=2", "q=", "q=" + "x" * 121,
    "year=1700", "year=2200", "year=1990&year_min=1980", "year_min=2000&year_max=1990",
    "year_max=nope", "q[$ne]=x",
])
def test_invalid_release_queries_fail_before_database(validation_client, query):
    response = validation_client.get(BASE + "?" + query)
    assert response.status_code == 400
    assert response.json["error"]["code"] == "INVALID_QUERY"


@pytest.mark.parametrize("path", [
    BASE + "/bad-id", BASE + "/" + "z" * 24,
    BASE + "/" + "0" * 24 + "/tracks/invalid",
    BASE + "/" + "0" * 24 + "/tracks/" + "0" * 24 + "/comments/invalid",
])
def test_malformed_path_ids(validation_client, path):
    response = validation_client.get(path)
    assert response.status_code == 400
    assert response.json["error"]["code"] == "INVALID_ID"


@pytest.mark.parametrize("suffix", ["/tracks?position=", "/tracks?q=", "/tracks?sort=created_at",
    "/tracks/" + "0" * 24 + "/comments?is_demo=maybe",
    "/tracks/" + "0" * 24 + "/comments?user_id=invalid",
    "/tracks/" + "0" * 24 + "/comments?username="])
def test_invalid_child_queries(validation_client, suffix):
    assert validation_client.get(BASE + "/" + "0" * 24 + suffix).status_code == 400


def test_database_errors_are_json_and_redacted(validation_client):
    response = validation_client.get("/api/v1/health")
    assert response.status_code == 503
    assert response.json["error"]["code"] == "DATABASE_UNAVAILABLE"
    assert b"Private" not in response.data


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_collection_methods_require_auth_or_item_url(validation_client, method):
    response = validation_client.open(BASE, method=method, json={"title": "Must not be written"})
    if method == "POST":
        assert response.status_code == 401
        assert response.json["error"]["code"] == "AUTH_REQUIRED"
        assert response.headers["WWW-Authenticate"] == "Bearer"
    else:
        assert response.status_code == 405
        assert response.json["error"]["code"] == "METHOD_NOT_ALLOWED"
        assert "GET" in response.headers["Allow"]


def test_unknown_routes_and_user_records_are_not_exposed(validation_client):
    for path in ["/api/v1/users", "/api/v1/no-such-resource"]:
        response = validation_client.get(path)
        assert response.status_code == 404
        assert response.is_json


@pytest.fixture(scope="module")
def db():
    client = MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=3000, tz_aware=True)
    try:
        client.admin.command("ping")
    except ServerSelectionTimeoutError:
        client.close()
        pytest.skip("Local MongoDB is unavailable; real integration checks were not run")
    database = client.cw1_vinyl
    marker = database["_seed_metadata"].find_one({"_id": "com661-vinyl-seed"})
    if not marker or marker.get("namespace") != "com661-vinyl-demo-v1":
        client.close()
        pytest.skip("cw1_vinyl seed dataset is not available")
    def fingerprint():
        payload = {name: list(database[name].find().sort("_id", 1)) for name in ["releases", "users", "_seed_metadata"]}
        return hashlib.sha256(json_util.dumps(payload, sort_keys=True).encode()).hexdigest()
    before = fingerprint()
    try:
        yield database
        assert fingerprint() == before, "Read API tests changed database contents"
    finally:
        client.close()


@pytest.fixture
def live_client(db):
    return create_app({"TESTING": True}, db=db).test_client()


@pytest.fixture
def samples(db):
    first, second = list(db.releases.find().limit(2))
    track = first["tracks"][0]
    rid, tid = str(first["_id"]), str(track["_id"])
    return first, second, track, BASE + "/" + rid, BASE + "/" + rid + "/tracks/" + tid


def no_private_fields(value):
    if isinstance(value, dict):
        assert not {"password", "password_hash", "seed_namespace"}.intersection(value)
        for child in value.values():
            no_private_fields(child)
    elif isinstance(value, list):
        for child in value:
            no_private_fields(child)


@pytest.mark.integration
def test_health_and_release_pagination(live_client, db):
    assert live_client.get("/api/v1/health").status_code == 200
    one = live_client.get(BASE + "?per_page=2&page=1").json
    two = live_client.get(BASE + "?per_page=2&page=2").json
    assert len(one["data"]) == len(two["data"]) == 2
    assert one["pagination"]["total"] == db.releases.count_documents({})
    assert one["pagination"]["has_next"] is True
    assert not {d["id"] for d in one["data"]} & {d["id"] for d in two["data"]}
    assert one == live_client.get(BASE + "?per_page=2&page=1").json
    assert "tracks" not in one["data"][0]
    no_private_fields(one)


@pytest.mark.integration
def test_release_detail(live_client, samples):
    first, _, _, path, _ = samples
    response = live_client.get(path)
    assert response.status_code == 200
    assert response.json["data"]["title"] == first["title"]
    assert response.json["data"]["track_count"] == len(first["tracks"])
    assert "source" in response.json["data"]
    no_private_fields(response.json)


@pytest.mark.integration
def test_combined_filters_and_nulls(live_client, db):
    sample = db.releases.find_one({"year": {"$ne": None}, "country": {"$ne": None}})
    query = {"title": sample["title"], "artist": sample["artists"][0]["name"],
             "genre": sample["genres"][0].lower(), "country": sample["country"].lower(), "year": sample["year"], "per_page": 100}
    response = live_client.get(BASE, query_string=query)
    assert response.status_code == 200
    assert str(sample["_id"]) in {d["id"] for d in response.json["data"]}
    assert all(d["year"] == sample["year"] for d in response.json["data"])
    nullable = db.releases.find_one({"year": None})
    if nullable:
        assert live_client.get(BASE + "/" + str(nullable["_id"])).json["data"]["year"] is None


@pytest.mark.integration
def test_release_year_range_and_sort(live_client):
    response = live_client.get(BASE + "?year_min=1990&year_max=2000&sort=year&direction=desc&per_page=100")
    assert response.status_code == 200
    years = [d["year"] for d in response.json["data"]]
    assert years
    assert all(1990 <= year <= 2000 for year in years)
    assert years == sorted(years, reverse=True)


@pytest.mark.integration
def test_empty_filter_and_out_of_range_page(live_client):
    empty = live_client.get(BASE + "?title=__no_such_vinyl_661__").json
    assert empty["data"] == []
    assert empty["pagination"]["total_pages"] == 0
    assert live_client.get(BASE + "?page=1000000").json["data"] == []
    # Regex metacharacters are literal input, not a wildcard matching all releases.
    assert live_client.get(BASE + "?q=.*").json["pagination"]["total"] == 0


@pytest.mark.integration
def test_tracks_keep_original_order_and_positions(live_client, samples):
    first, _, track, path, track_path = samples
    response = live_client.get(path + "/tracks?per_page=100")
    assert response.status_code == 200
    assert response.json["pagination"]["total"] == len(first["tracks"])
    assert [d["position"] for d in response.json["data"]] == [d["position"] for d in first["tracks"]]
    detail = live_client.get(track_path).json["data"]
    assert detail["id"] == str(track["_id"])
    assert detail["duration_seconds"] == track["duration_seconds"]
    assert detail["comment_count"] == len(track["comments"])
    assert "comments" not in detail
    filtered = live_client.get(path + "/tracks", query_string={"position": track["position"]}).json
    assert str(track["_id"]) in {d["id"] for d in filtered["data"]}
    no_private_fields(response.json)


@pytest.mark.integration
def test_nonstandard_positions_are_literal_and_preserved(live_client, db):
    for position in ["AA1", "B(d)"]:
        parent = db.releases.find_one({"tracks.position": position})
        assert parent is not None
        path = BASE + "/" + str(parent["_id"]) + "/tracks"
        response = live_client.get(path, query_string={"position": position})
        assert response.status_code == 200
        assert any(t["position"] == position for t in response.json["data"])


@pytest.mark.integration
def test_track_pagination_and_sort(live_client, samples):
    first, _, _, path, _ = samples
    one = live_client.get(path + "/tracks?per_page=1&page=1").json
    two = live_client.get(path + "/tracks?per_page=1&page=2").json
    assert one["data"][0]["id"] != two["data"][0]["id"]
    result = live_client.get(path + "/tracks?sort=order&direction=desc&per_page=100").json
    assert [d["order"] for d in result["data"]] == sorted([t["order"] for t in first["tracks"]], reverse=True)


@pytest.mark.integration
def test_comment_detail_dates_and_filters(live_client, samples):
    _, _, track, _, path = samples
    response = live_client.get(path + "/comments")
    assert response.status_code == 200
    assert response.json["pagination"]["total"] == len(track["comments"])
    dates = [d["created_at"] for d in response.json["data"]]
    assert dates == sorted(dates, reverse=True)
    comment = response.json["data"][0]
    assert datetime.fromisoformat(comment["created_at"].replace("Z", "+00:00")).tzinfo is not None
    assert comment["is_demo"] is True and comment["text"].startswith("[DEMO]")
    assert isinstance(comment["user_id"], str)
    detail = live_client.get(path + "/comments/" + comment["id"])
    assert detail.status_code == 200 and detail.json["data"] == comment
    filtered = live_client.get(path + "/comments", query_string={"user_id": comment["user_id"], "username": comment["username"], "is_demo": "true", "q": "[DEMO]"})
    assert comment["id"] in {d["id"] for d in filtered.json["data"]}
    assert live_client.get(path + "/comments?is_demo=false").json["pagination"]["total"] == 0
    no_private_fields(response.json)


@pytest.mark.integration
def test_comment_pagination(live_client, db):
    parent = db.releases.find_one({"tracks": {"$elemMatch": {"comments.2": {"$exists": True}}}})
    track = next(t for t in parent["tracks"] if len(t["comments"]) >= 3)
    path = BASE + "/" + str(parent["_id"]) + "/tracks/" + str(track["_id"]) + "/comments"
    pages = [live_client.get(path, query_string={"per_page": 1, "page": p}).json for p in [1, 2, 3]]
    assert len({p["data"][0]["id"] for p in pages}) == 3
    assert all(p["pagination"]["total"] == len(track["comments"]) for p in pages)


@pytest.mark.integration
def test_missing_resources_and_wrong_parent_are_404(live_client, samples):
    first, second, track, path, track_path = samples
    missing = str(ObjectId())
    for url in [BASE + "/" + missing, path + "/tracks/" + missing,
                track_path + "/comments/" + missing,
                BASE + "/" + str(second["_id"]) + "/tracks/" + str(track["_id"]),
                path + "/tracks/" + str(second["tracks"][0]["_id"]) + "/comments",
                track_path + "/comments/" + str(second["tracks"][0]["comments"][0]["_id"]),
                track_path + "/comments/" + str(first["tracks"][1]["comments"][0]["_id"]) ]:
        response = live_client.get(url)
        assert response.status_code == 404
        assert response.is_json
