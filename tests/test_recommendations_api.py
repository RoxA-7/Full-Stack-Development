"""Independent scoring oracle and guarded real-MongoDB recommendation tests."""
import copy
from bson import ObjectId
from pymongo import MongoClient
from pymongo.errors import ServerSelectionTimeoutError
import pytest

from dev.auth_test_support import isolated_auth_database, main_database_fingerprint
from vinyl_api import create_app
from vinyl_api.recommendations import source_labels

BASE = "/api/v1/releases"


def oid(n):
    return ObjectId(f"{n:024x}")


def release(n, genres, styles, *, title=None, country="UK", year=2000, tracks=2):
    return {"_id": oid(n), "title": title or f"Fixture {n}", "artists": [{"name": "Fixture Artist"}],
            "formats": [{"name": "Vinyl"}], "genres": genres, "styles": styles, "year": year,
            "country": country, "released": None, "labels": [], "discogs_release_id": n,
            "seed_namespace": "must-not-leak", "_api_revision": 1, "password_hash": "must-not-leak",
            "tracks": [{"_id": oid(n*100+t), "title": "Fixture track", "order": t,
                        "position": "A"+str(t), "comments": [{"_id": oid(n*1000+t), "is_demo": True, "text": "[DEMO] Not used for scoring"}]}
                       for t in range(1, tracks+1)]}


class NoDatabase:
    @property
    def releases(self):
        raise AssertionError("Invalid parameters must be rejected before MongoDB access")


@pytest.fixture
def validation_client():
    return create_app({"TESTING": True}, db=NoDatabase()).test_client()


@pytest.mark.parametrize("query", [
    "page=0", "page=1000001", "page=1.1", "page=-1", "per_page=0", "per_page=101",
    "direction=sideways", "sort=password_hash", "min_score=0", "min_score=1001",
    "min_score=1.2", "min_score=true", "unknown=x", "page=1&page=2", "q=", "q="+"x"*121,
    "year=1700", "year=2000&year_min=1990", "year_min=2001&year_max=2000", "genre[$ne]=x",
])
def test_invalid_similarity_query_rejected_before_db(validation_client, query):
    response = validation_client.get(BASE + "/" + str(oid(1)) + "/similar?" + query)
    assert response.status_code == 400 and response.json["error"]["code"] == "INVALID_QUERY"


@pytest.mark.parametrize("identifier", ["bad-id", "z"*24])
def test_similarity_invalid_id(validation_client, identifier):
    response = validation_client.get(BASE + "/" + identifier + "/similar")
    assert response.status_code == 400 and response.json["error"]["code"] == "INVALID_ID"


def test_recommendation_database_errors_are_redacted():
    class Unavailable:
        @property
        def releases(self):
            raise ServerSelectionTimeoutError("private connection detail")
    response = create_app({"TESTING": True}, db=Unavailable()).test_client().get(BASE + "/" + str(oid(1)) + "/similar")
    assert response.status_code == 503 and response.json["error"]["code"] == "DATABASE_UNAVAILABLE"
    assert b"private connection detail" not in response.data


def test_recommendations_read_only_allow_header(validation_client):
    response = validation_client.post(BASE + "/" + str(oid(1)) + "/similar")
    assert response.status_code == 405 and "GET" in response.headers["Allow"]


@pytest.mark.parametrize("value,expected", [(None, []), ("Rock", []),
    (["Rock", "Rock", "rock", "", " ", None, 5], ["Rock", "rock"])])
def test_exact_source_label_cleaning(value, expected):
    assert source_labels(value) == expected


@pytest.fixture(scope="module")
def db():
    try:
        with isolated_auth_database() as database:
            documents = [
                release(1, ["Electronic", "Rock", "Rock"], ["House", "Ambient", "Ambient"]),
                release(2, ["Rock", "Electronic", "Rock", None, 7], ["House", "Ambient", "Ambient"], title="Best", country="US", year=1990),
                release(3, ["Electronic"], ["House"], title="Middle A", year=2001),
                release(4, [], ["House"], title="Style only", year=None),
                release(5, ["Rock"], [], title="Genre only", year=1995),
                release(6, ["Jazz"], ["Bebop"]),
                release(7, ["Electronic"], ["House"], title="Middle B", year=2002),
                release(8, ["rock"], ["house"]),
                release(9, None, None),
            ]
            database.releases.insert_many(documents)
            yield database
    except ServerSelectionTimeoutError:
        pytest.skip("MongoDB unavailable; real recommendation integration was not executed")


@pytest.fixture
def client(db):
    return create_app({"TESTING": True}, db=db).test_client()


def endpoint(number=1):
    return BASE + "/" + str(oid(number)) + "/similar"


def test_scoring_matches_independent_python_oracle(client, db):
    before = list(db.releases.find().sort("_id", 1))
    source = db.releases.find_one({"_id": oid(1)})
    # Intentionally do not call production source_labels or pipeline helpers.
    genres = {x for x in source["genres"] if isinstance(x, str) and x.strip()}
    styles = {x for x in source["styles"] if isinstance(x, str) and x.strip()}
    expected = []
    for document in before:
        if document["_id"] == source["_id"]:
            continue
        candidate_genres = {x for x in (document.get("genres") or []) if isinstance(x, str)}
        candidate_styles = {x for x in (document.get("styles") or []) if isinstance(x, str)}
        shared_genres, shared_styles = sorted(genres & candidate_genres), sorted(styles & candidate_styles)
        score = len(shared_genres) + 2*len(shared_styles)
        if score:
            expected.append((str(document["_id"]), score, shared_genres, shared_styles))
    expected.sort(key=lambda row: (-row[1], row[0]))
    response = client.get(endpoint())
    assert response.status_code == 200
    result = response.json
    actual = [(r["id"], r["score"], r["reasons"]["genres"], r["reasons"]["styles"]) for r in result["data"]]
    assert actual == expected
    assert [r["score"] for r in result["data"]] == [6, 3, 3, 2, 1]
    assert result["pagination"]["total"] == 5
    assert result["meta"]["weights"] == {"genre": 1, "style": 2}
    assert result["meta"]["source_genres"] == ["Electronic", "Rock"]
    assert list(db.releases.find().sort("_id", 1)) == before


def test_summary_counts_and_private_fields(client):
    data = client.get(endpoint()).json["data"]
    assert all(row["track_count"] == 2 for row in data)
    for row in data:
        assert not {"tracks", "source", "password_hash", "seed_namespace", "_api_revision"}.intersection(row)
        assert row["score"] == len(row["reasons"]["genres"]) + 2*len(row["reasons"]["styles"])


def test_pagination_is_stable_without_duplicates(client):
    expected = client.get(endpoint()).json["data"]
    rows = []
    for page in [1,2,3]:
        response = client.get(endpoint()+f"?per_page=2&page={page}").json
        assert response["pagination"]["total"] == 5
        rows.extend(response["data"])
    assert rows == expected and len({r["id"] for r in rows}) == 5
    out = client.get(endpoint()+"?per_page=2&page=10").json
    assert out["data"] == [] and out["pagination"]["total"] == 5


@pytest.mark.parametrize("query,ids", [
    ("country=UK&year_min=2000&year_max=2005", [3,7]),
    ("q=Middle&genre=Electronic", [3,7]),
    ("country=US", [2]), ("min_score=4", [2]), ("min_score=1000", []),
    ("q=.%2A", []), ("genre=Jazz", []),
])
def test_filters_combine_without_overwriting_or_and_do_not_filter_anchor(client, query, ids):
    response = client.get(endpoint()+"?"+query)
    assert response.status_code == 200
    assert [r["id"] for r in response.json["data"]] == [str(oid(n)) for n in ids]


@pytest.mark.parametrize("query", ["sort=score&direction=asc", "sort=title&direction=asc", "sort=year&direction=desc", "sort=id&direction=desc"])
def test_sorting_all_allowed_modes(client, query):
    body = client.get(endpoint()+"?"+query).json
    assert len(body["data"]) == 5
    if query.startswith("sort=score"):
        assert [r["score"] for r in body["data"]] == [1,2,3,3,6]
    if query.startswith("sort=title"):
        assert [r["title"] for r in body["data"]] == sorted(r["title"] for r in body["data"])
    if query.startswith("sort=id"):
        assert [r["id"] for r in body["data"]] == sorted((r["id"] for r in body["data"]), reverse=True)


def test_missing_source_is_404_and_no_label_source_is_empty(client, db):
    missing = client.get(endpoint(999))
    assert missing.status_code == 404 and missing.json["error"]["code"] == "RELEASE_NOT_FOUND"
    empty = client.get(endpoint(9)).json
    assert empty["data"] == [] and empty["pagination"]["total"] == 0
    assert empty["meta"]["source_genres"] == empty["meta"]["source_styles"] == []


def test_case_sensitive_not_personalized_and_demo_comments_irrelevant(client, db):
    before = client.get(endpoint()).json
    assert str(oid(8)) not in [r["id"] for r in before["data"]]
    try:
        db.releases.update_one({"_id": oid(3)}, {"$set": {"tracks.0.comments": [{"text": "[DEMO] "*100, "is_demo": True}]*30}})
        after = client.get(endpoint()).json
        assert after == before
    finally:
        db.releases.update_one({"_id": oid(3)}, {"$set": {"tracks.0.comments": [{"_id": oid(3001), "is_demo": True, "text": "[DEMO] Not used for scoring"}]}})


def test_dollar_prefixed_labels_are_literal_and_no_array_type_crashes(client, db):
    try:
        db.releases.insert_many([release(40,["$genre"],["$style"]), release(41,["$genre"],["$style"]),
                                 release(42,"$genre",{"bad": "shape"})])
        result = client.get(endpoint(40)).json
        assert len(result["data"]) == 1
        assert result["data"][0]["id"] == str(oid(41)) and result["data"][0]["score"] == 3
        assert result["data"][0]["reasons"] == {"genres": ["$genre"], "styles": ["$style"]}
    finally:
        db.releases.delete_many({"_id": {"$in": [oid(40),oid(41),oid(42)]}})


@pytest.mark.integration
def test_full_real_dataset_all_pages_match_independent_oracle_without_writes():
    with MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=3000, tz_aware=True) as connection:
        try:
            connection.admin.command("ping")
        except ServerSelectionTimeoutError:
            pytest.skip("MongoDB unavailable; real dataset oracle not executed")
        database = connection.cw1_vinyl
        if not database["_seed_metadata"].find_one({"_id": "com661-vinyl-seed"}):
            pytest.skip("Original seed dataset is unavailable")
        before = main_database_fingerprint(connection)
        documents = list(database.releases.find({}, {"title": 1, "genres": 1, "styles": 1, "country": 1, "year": 1}).sort("_id", 1))
        anchor = next(d for d in documents if d.get("genres") and d.get("styles"))
        genres, styles = set(anchor["genres"]), set(anchor["styles"])
        expected = []
        for d in documents:
            if d["_id"] == anchor["_id"] or d.get("country") != "UK":
                continue
            if type(d.get("year")) is not int or not 1990 <= d["year"] <= 2000:
                continue
            g = sorted(genres.intersection(d.get("genres") or []))
            s = sorted(styles.intersection(d.get("styles") or []))
            score = len(g) + 2*len(s)
            if score >= 2:
                expected.append((str(d["_id"]), score, g, s))
        expected.sort(key=lambda r: (-r[1], r[0]))
        client = create_app({"TESTING": True}, db=database).test_client()
        actual, page = [], 1
        while True:
            response = client.get(BASE + "/" + str(anchor["_id"]) + f"/similar?country=UK&year_min=1990&year_max=2000&min_score=2&per_page=100&page={page}")
            assert response.status_code == 200
            body = response.json
            assert body["pagination"]["total"] == len(expected)
            actual.extend((r["id"], r["score"], r["reasons"]["genres"], r["reasons"]["styles"]) for r in body["data"])
            if not body["pagination"]["has_next"]:
                break
            page += 1
        assert actual == expected
        assert main_database_fingerprint(connection) == before


def test_next_query_reflects_candidate_change_without_cache(client, db):
    before = copy.deepcopy(db.releases.find_one({"_id": oid(5)}))
    try:
        db.releases.update_one({"_id": oid(5)}, {"$set": {"genres": [], "styles": []}})
        result = client.get(endpoint()).json
        assert result["pagination"]["total"] == 4
        assert str(oid(5)) not in [r["id"] for r in result["data"]]
    finally:
        db.releases.replace_one({"_id": oid(5)}, before)
