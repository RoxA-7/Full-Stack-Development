"""Private CW2 collections. Every read and write is scoped to the authenticated account."""
from bson import ObjectId
from flask import Blueprint, jsonify
from pymongo.errors import DuplicateKeyError

from .catalogue import require_release, require_track
from .common import APIError, database, json_value, object_id, query_arguments
from .security import authenticated_user, require_auth
from .validation import json_body, no_body, string

library = Blueprint("library", __name__, url_prefix="/api/v1/library")
MAX_FAVORITES = 250
MAX_LISTS = 25
MAX_TRACKS = 100


def owned_library():
    return database().libraries, {"_id": authenticated_user()["_id"]}


def initialize(collection, owner):
    try:
        collection.update_one(owner, {"$setOnInsert": {"favorites": [], "track_lists": []}}, upsert=True)
    except DuplicateKeyError:
        # Another request initialized the same account's document first.
        pass


def list_selector(owner, list_id):
    return {**owner, "track_lists.id": object_id(list_id, "list_id")}


def missing_list():
    raise APIError(404, "TRACK_LIST_NOT_FOUND", "Track list not found.")


def limit_error(message):
    raise APIError(409, "LIBRARY_LIMIT", message)


@library.get("")
@require_auth
def get_library():
    query_arguments(set())
    collection, owner = owned_library()
    saved = collection.find_one(owner, {"_id": 0}) or {}
    favorites = saved.get("favorites", [])
    lists = saved.get("track_lists", [])
    refs = { (item["release_id"], item["track_id"]) for row in lists for item in row["tracks"] }
    ids = set(favorites) | {rid for rid, _ in refs}
    releases = {}
    if ids:
        documents = database().releases.aggregate([
            {"$match": {"_id": {"$in": list(ids)}}},
            {"$project": {"title": 1, "artists.name": 1, "year": 1, "country": 1,
                          "tracks": {"$filter": {"input": {"$ifNull": ["$tracks", []]}, "as": "track",
                                                  "cond": {"$in": ["$$track._id", list({tid for _, tid in refs})]}}}}},
            {"$project": {"title": 1, "artists.name": 1, "year": 1, "country": 1,
                          "tracks._id": 1, "tracks.title": 1}},
        ])
        releases = {doc["_id"]: doc for doc in documents}
    tracks = {(rid, track["_id"]): track for rid, release in releases.items() for track in release.get("tracks", [])}
    editions = []
    for rid in reversed(favorites):
        release = releases.get(rid, {})
        editions.append({"release_id": rid, "title": release.get("title"), "artists": release.get("artists") or [],
                         "year": release.get("year"), "country": release.get("country"), "available": bool(release)})
    for row in lists:
        row["tracks"] = [{**item, "title": tracks.get((item["release_id"], item["track_id"]), {}).get("title"),
                          "release_title": releases.get(item["release_id"], {}).get("title"),
                          "available": (item["release_id"], item["track_id"]) in tracks} for item in row["tracks"]]
    return jsonify({"data": json_value({"favorites": editions, "track_lists": lists})})


@library.put("/favorites/<release_id>")
@require_auth
def save_favorite(release_id):
    query_arguments(set())
    rid = object_id(release_id, "release_id")
    require_release(rid)
    collection, owner = owned_library()
    initialize(collection, owner)
    result = collection.update_one({**owner, "$or": [{f"favorites.{MAX_FAVORITES - 1}": {"$exists": False}},
                                                     {"favorites": rid}]}, {"$addToSet": {"favorites": rid}})
    if not result.matched_count:
        limit_error(f"A library can hold up to {MAX_FAVORITES} favorites.")
    return "", 204


@library.delete("/favorites/<release_id>")
@require_auth
def remove_favorite(release_id):
    no_body()
    collection, owner = owned_library()
    collection.update_one(owner, {"$pull": {"favorites": object_id(release_id, "release_id")}})
    return "", 204


def list_name():
    return string(json_body({"name"}, {"name"})["name"], "name", 80)


@library.post("/track-lists")
@require_auth
def create_list():
    name = list_name()
    collection, owner = owned_library()
    initialize(collection, owner)
    row = {"id": ObjectId(), "name": name, "tracks": []}
    result = collection.update_one({**owner, f"track_lists.{MAX_LISTS - 1}": {"$exists": False}},
                                   {"$push": {"track_lists": row}})
    if not result.matched_count:
        limit_error(f"A library can hold up to {MAX_LISTS} track lists.")
    return jsonify({"data": json_value(row)}), 201


@library.patch("/track-lists/<list_id>")
@require_auth
def rename_list(list_id):
    name = list_name()
    collection, owner = owned_library()
    if not collection.update_one(list_selector(owner, list_id), {"$set": {"track_lists.$.name": name}}).matched_count:
        missing_list()
    return "", 204


@library.delete("/track-lists/<list_id>")
@require_auth
def delete_list(list_id):
    no_body()
    collection, owner = owned_library()
    selector = list_selector(owner, list_id)
    if not collection.update_one(selector, {"$pull": {"track_lists": {"id": selector["track_lists.id"]}}}).matched_count:
        missing_list()
    return "", 204


@library.put("/track-lists/<list_id>/tracks/<release_id>/<track_id>")
@require_auth
def add_track(list_id, release_id, track_id):
    query_arguments(set())
    collection, owner = owned_library()
    selector = list_selector(owner, list_id)
    lid = selector["track_lists.id"]
    rid, tid = object_id(release_id, "release_id"), object_id(track_id, "track_id")
    if not collection.find_one(selector, {"_id": 1}):
        missing_list()
    require_track(rid, tid)
    item = {"release_id": rid, "track_id": tid}
    result = collection.update_one({**owner, "track_lists": {"$elemMatch": {"id": lid, "$or": [
        {f"tracks.{MAX_TRACKS - 1}": {"$exists": False}}, {"tracks": item},
    ]}}}, {"$addToSet": {"track_lists.$.tracks": item}})
    if not result.matched_count:
        if not collection.find_one(selector, {"_id": 1}):
            missing_list()
        limit_error(f"A track list can hold up to {MAX_TRACKS} tracks.")
    return "", 204


@library.delete("/track-lists/<list_id>/tracks/<release_id>/<track_id>")
@require_auth
def remove_track(list_id, release_id, track_id):
    no_body()
    collection, owner = owned_library()
    item = {"release_id": object_id(release_id, "release_id"), "track_id": object_id(track_id, "track_id")}
    if not collection.update_one(list_selector(owner, list_id), {"$pull": {"track_lists.$.tracks": item}}).matched_count:
        missing_list()
    return "", 204
