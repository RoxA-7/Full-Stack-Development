"""Known-result aggregates and independent Python checks on the real dataset."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import secrets
from bson import json_util
from pymongo import MongoClient
from pymongo.errors import ServerSelectionTimeoutError
import pytest
from vinyl_api import create_app
from dev.auth_test_support import isolated_auth_database, TEST_PASSWORD
from dev.stats_test_support import known_releases

BASE = "/api/v1/stats"


class NoDatabase:
    def __getattr__(self, key):
        raise AssertionError("Invalid queries must fail before touching MongoDB")


@pytest.fixture
def validation_client():
    return create_app({"TESTING": True}, db=NoDatabase()).test_client()


@pytest.mark.parametrize("path,query", [
    ("genres", "page=0"), ("genres", "page=1000001"), ("genres", "per_page=101"),
    ("genres", "sort=password_hash"), ("genres", "direction=invalid"), ("genres", "include_demo=false"),
    ("genres", "year=2000&year_min=1990"), ("genres", "year_min=2000&year_max=1990"),
    ("genres", "genre="), ("genres", "q[$ne]=x"), ("genres", "page=1&page=2"),
    ("comment-activity", "include_demo=0"), ("comment-activity", "include_demo=False"),
    ("comment-activity", "include_demo=true&include_demo=false"), ("comment-activity", "min_comments=-1"),
    ("comment-activity", "min_comments=1.5"), ("comment-activity", "min_comments=1000001"),
    ("comment-activity", "sort=role"), ("comment-activity", "year=1700"),
    ("comment-activity", "unknown=value"), ("comment-activity", "artist=" + "x" * 121),
])
def test_invalid_stats_parameters(validation_client, path, query):
    response = validation_client.get(BASE + "/" + path + "?" + query)
    assert response.status_code == 400 and response.json["error"]["code"] == "INVALID_QUERY"


@pytest.mark.parametrize("method", ["POST", "PATCH", "PUT", "DELETE"])
def test_statistics_do_not_accept_writes(validation_client, method):
    assert validation_client.open(BASE + "/genres", method=method).status_code == 405
    assert validation_client.open(BASE + "/comment-activity", method=method).status_code == 405


@pytest.fixture(scope="module")
def fixture_db():
    try:
        with isolated_auth_database() as db:
            db.releases.insert_many(known_releases())
            yield db
    except ServerSelectionTimeoutError:
        pytest.skip("MongoDB unavailable; stats integration checks were not executed")


@pytest.fixture
def client(fixture_db):
    return create_app({"TESTING": True, "JWT_SECRET": secrets.token_urlsafe(48)}, db=fixture_db).test_client()


def rows_by_name(body):
    return {row["title"]: row for row in body["data"]}


@pytest.mark.integration
def test_genres_unique_memberships_missing_labels_and_overlap(client):
    response = client.get(BASE + "/genres")
    assert response.status_code == 200
    assert response.json["data"] == [{"genre": "Rock", "release_count": 3}, {"genre": "Jazz", "release_count": 2}, {"genre": "Blues", "release_count": 1}]
    assert response.json["pagination"]["total"] == 3
    assert response.json["meta"]["scope"] == {"matched_releases": 5, "releases_without_genres": 1, "genre_memberships": 6}
    assert "not market popularity" in response.json["meta"]["interpretation"]


@pytest.mark.integration
def test_genre_filtered_release_scope_counts_all_labels(client):
    response = client.get(BASE + "/genres?genre=rock")
    counts = {row["genre"]: row["release_count"] for row in response.json["data"]}
    assert counts == {"Rock": 3, "Jazz": 1, "Blues": 1}
    assert response.json["meta"]["scope"]["matched_releases"] == 3
    uk = client.get(BASE + "/genres?country=uk&year_min=2000&year_max=2001").json
    assert {row["genre"]: row["release_count"] for row in uk["data"]} == {"Jazz": 2, "Rock": 1}
    assert uk["meta"]["scope"]["matched_releases"] == 3
    assert uk["meta"]["scope"]["releases_without_genres"] == 1


@pytest.mark.integration
def test_genre_pagination_sort_and_empty_results(client):
    first = client.get(BASE + "/genres?per_page=1&page=1").json
    second = client.get(BASE + "/genres?per_page=1&page=2").json
    assert first["data"][0]["genre"] != second["data"][0]["genre"]
    assert first["pagination"]["total_pages"] == 3
    assert client.get(BASE + "/genres?sort=genre&direction=asc").json["data"][0]["genre"] == "Blues"
    assert client.get(BASE + "/genres?page=100").json["data"] == []
    missing = client.get(BASE + "/genres?country=__missing__").json
    assert missing["data"] == [] and missing["pagination"]["total"] == 0
    assert all(value == 0 for value in missing["meta"]["scope"].values())


@pytest.mark.integration
def test_activity_exact_counts_no_genre_multiplication_or_empty_loss(client):
    response = client.get(BASE + "/comment-activity")
    assert response.status_code == 200
    assert [row["title"] for row in response.json["data"]] == ["Alpha", "Beta", "Delta", "Epsilon"]
    scope = response.json["meta"]["scope"]
    assert scope == {"matched_releases": 5, "comment_count": 9, "demo_comment_count": 4, "api_comment_count": 3, "unlabelled_comment_count": 2}
    rows = rows_by_name(response.json)
    assert rows["Alpha"]["comment_count"] == 3 and rows["Alpha"]["commented_track_count"] == 2
    assert rows["Alpha"]["latest_comment_at"] == "2026-01-03T00:00:00Z"
    assert rows["Delta"]["unlabelled_comment_count"] == 2 and rows["Delta"]["latest_comment_at"] == "2026-01-06T00:00:00Z"
    assert rows["Beta"]["year"] is None
    for row in rows.values():
        assert row["comment_count"] == row["demo_comment_count"] + row["api_comment_count"] + row["unlabelled_comment_count"]
        assert not {"text", "username", "password_hash", "_api_revision", "tracks"}.intersection(row)


@pytest.mark.integration
def test_explicit_non_demo_excludes_missing_and_numeric_zero_flags(client):
    body = client.get(BASE + "/comment-activity?include_demo=false").json
    assert [row["title"] for row in body["data"]] == ["Alpha", "Epsilon"]
    assert body["meta"]["scope"] == {"matched_releases": 5, "comment_count": 3, "demo_comment_count": 0, "api_comment_count": 3, "unlabelled_comment_count": 0}
    assert body["data"][0]["latest_comment_at"] == "2026-01-03T00:00:00Z"
    quiet = client.get(BASE + "/comment-activity?include_demo=false&min_comments=0").json
    assert quiet["pagination"]["total"] == 5
    rows = rows_by_name(quiet)
    assert rows["Gamma"]["track_count"] == 0 and rows["Gamma"]["latest_comment_at"] is None
    assert rows["Beta"]["comment_count"] == 0 and rows["Beta"]["commented_track_count"] == 0


@pytest.mark.integration
def test_activity_scope_before_threshold_and_pagination(client):
    response = client.get(BASE + "/comment-activity?min_comments=3&per_page=1").json
    assert response["pagination"]["total"] == 1 and response["data"][0]["title"] == "Alpha"
    assert response["meta"]["scope"]["comment_count"] == 9
    one = client.get(BASE + "/comment-activity?per_page=1&page=2").json
    two = client.get(BASE + "/comment-activity?per_page=1&page=3").json
    assert one["data"][0]["title"] == "Beta" and two["data"][0]["title"] == "Delta"
    assert one == client.get(BASE + "/comment-activity?per_page=1&page=2").json
    assert client.get(BASE + "/comment-activity?min_comments=100").json["data"] == []
    assert client.get(BASE + "/comment-activity?page=100").json["data"] == []


@pytest.mark.integration
def test_activity_filtering_and_nullable_latest_date(client):
    result = client.get(BASE + "/comment-activity?country=uk&genre=jazz&year=2000").json
    assert {row["title"] for row in result["data"]} == {"Alpha", "Delta"}
    assert result["meta"]["scope"]["comment_count"] == 5
    assert client.get(BASE + "/comment-activity?sort=latest_comment_at&direction=desc").json["data"][0]["title"] == "Epsilon"
    assert client.get(BASE + "/comment-activity?sort=title&direction=asc").json["data"][0]["title"] == "Alpha"
    assert client.get(BASE + "/comment-activity?q=.*").json["data"] == []  # Literal, not regex.


@pytest.mark.integration
def test_statistics_follow_crud_and_cascade_without_cached_counts(client):
    token = client.post("/api/v1/auth/login", json={"username": "test_admin", "password": TEST_PASSWORD}).json["data"]["access_token"]
    headers = {"Authorization": "Bearer " + token}
    root = client.post("/api/v1/releases", json={"title": "Live stats test", "artists": [{"name": "Test"}], "formats": [{"name": "Vinyl"}], "genres": ["NewGenre"]}, headers=headers).headers["Location"]
    try:
        track = client.post(root + "/tracks", json={"title": "Track", "position": "A1"}, headers=headers).headers["Location"]
        comment = client.post(track + "/comments", json={"text": "[TEST] Actual API-created comment"}, headers=headers).headers["Location"]
        assert client.get(BASE + "/genres?genre=NewGenre").json["data"] == [{"genre": "NewGenre", "release_count": 1}]
        activity = client.get(BASE + "/comment-activity?include_demo=false&title=Live%20stats%20test").json
        assert activity["data"][0]["comment_count"] == 1
        assert client.delete(comment, headers=headers).status_code == 204
        assert client.get(BASE + "/comment-activity?title=Live%20stats%20test").json["data"] == []
    finally:
        assert client.delete(root, headers=headers).status_code == 204
    assert client.get(BASE + "/genres?genre=NewGenre").json["data"] == []


@pytest.fixture(scope="module")
def real_data():
    client = MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=3000, tz_aware=True)
    try:
        client.admin.command("ping")
        db = client.cw1_vinyl
        if not db["_seed_metadata"].find_one({"_id": "com661-vinyl-seed"}):
            pytest.skip("Main seed dataset is unavailable")
        def digest():
            payload = {name: list(db[name].find().sort("_id", 1)) for name in sorted(db.list_collection_names())}
            return hashlib.sha256(json_util.dumps(payload, sort_keys=True).encode()).hexdigest()
        before = digest()
        yield db, list(db.releases.find())
        assert digest() == before, "Main data changed during read-only statistical checks"
    except ServerSelectionTimeoutError:
        pytest.skip("MongoDB unavailable; live statistics were not checked")
    finally:
        client.close()


@pytest.mark.integration
def test_live_genres_match_independent_python_counter(real_data):
    db, documents = real_data
    client = create_app({"TESTING": True}, db=db).test_client()
    expected = Counter(g for document in documents for g in set(document.get("genres", [])) if isinstance(g, str) and g)
    body = client.get(BASE + "/genres?per_page=100").json
    assert {row["genre"]: row["release_count"] for row in body["data"]} == expected
    assert body["meta"]["scope"]["genre_memberships"] == sum(expected.values())
    assert body["meta"]["scope"]["matched_releases"] == len(documents)


@pytest.mark.integration
def test_live_activity_all_pages_match_independent_python_oracle(real_data):
    db, documents = real_data
    client = create_app({"TESTING": True}, db=db).test_client()
    expected = {}
    for document in documents:
        tracks = document.get("tracks", [])
        comments = [comment for track in tracks for comment in track.get("comments", [])]
        if not comments:
            continue
        dates = [c["created_at"] for c in comments if isinstance(c.get("created_at"), datetime)]
        latest = max(dates).astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if dates else None
        demo = sum(c.get("is_demo") is True for c in comments)
        api = sum(c.get("is_demo") is False for c in comments)
        expected[str(document["_id"])] = {"comment_count": len(comments), "demo_comment_count": demo, "api_comment_count": api,
                                         "unlabelled_comment_count": len(comments) - demo - api,
                                         "commented_track_count": sum(bool(t.get("comments")) for t in tracks), "latest_comment_at": latest}
    first = client.get(BASE + "/comment-activity?per_page=100").json
    rows = first["data"]
    for page in range(2, first["pagination"]["total_pages"] + 1):
        rows.extend(client.get(BASE + "/comment-activity", query_string={"per_page": 100, "page": page}).json["data"])
    assert len(rows) == len(expected) and len({row["id"] for row in rows}) == len(rows)
    for row in rows:
        assert {key: row[key] for key in expected[row["id"]]} == expected[row["id"]]
    assert [row["id"] for row in rows] == sorted(expected, key=lambda oid: (-expected[oid]["comment_count"], oid))
    assert first["meta"]["scope"]["comment_count"] == sum(value["comment_count"] for value in expected.values())


@pytest.mark.integration
def test_live_exclude_demo_matches_explicit_false_oracle(real_data):
    db, documents = real_data
    client = create_app({"TESTING": True}, db=db).test_client()
    expected = {str(d["_id"]): sum(c.get("is_demo") is False for t in d.get("tracks", []) for c in t.get("comments", [])) for d in documents}
    expected = {oid: count for oid, count in expected.items() if count}
    body = client.get(BASE + "/comment-activity?include_demo=false&per_page=100").json
    assert body["pagination"]["total"] == len(expected)
    assert body["meta"]["scope"]["comment_count"] == sum(expected.values())
    assert all(row["demo_comment_count"] == row["unlabelled_comment_count"] == 0 for row in body["data"])
