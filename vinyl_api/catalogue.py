"""Public release -> track -> comment GET routes; writes live in writes.py.

Projections explicitly allow public fields; password hashes, revision counters
and seed ownership metadata are never returned.
"""
from collections import Counter
import re

from flask import Blueprint, jsonify
from .common import (APIError, database, literal_regex, object_id,
                     paginated, paging, query_arguments, resource, text)
from .filters import RELEASE_FILTER_PARAMETERS, release_filter

catalogue = Blueprint("catalogue", __name__, url_prefix="/api/v1")
PAGE_PARAMETERS = {"page", "per_page", "sort", "direction"}
RELEASE_FIELDS = ["discogs_release_id", "title", "artists", "released", "year", "country", "formats", "genres", "styles", "labels", "created_at", "updated_at", "metadata_modified"]
RELEASE_PROJECTION = {field: 1 for field in RELEASE_FIELDS}
RELEASE_PROJECTION.update({"_id": 1, "track_count": {"$size": {"$ifNull": ["$tracks", []]}}})
TRACK_PROJECTION = {field: 1 for field in ["_id", "track_id", "position", "order", "title", "duration", "duration_seconds", "created_at", "updated_at"]}
TRACK_PROJECTION["comment_count"] = {"$size": {"$ifNull": ["$comments", []]}}
COMMENT_PROJECTION = {field: 1 for field in ["_id", "user_id", "username", "text", "created_at", "updated_at", "is_demo"]}


def require_release(rid):
    if database().releases.find_one({"_id": rid}, {"_id": 1}) is None:
        raise APIError(404, "RELEASE_NOT_FOUND", "Release not found.")


def require_track(rid, tid):
    require_release(rid)
    if database().releases.find_one({"_id": rid, "tracks._id": tid}, {"_id": 1}) is None:
        raise APIError(404, "TRACK_NOT_FOUND", "Track not found in this release.")


def track_stages(rid):
    return [{"$match": {"_id": rid}}, {"$unwind": "$tracks"},
            {"$replaceRoot": {"newRoot": "$tracks"}}]


def comment_stages(rid, tid):
    return [{"$match": {"_id": rid}}, {"$unwind": "$tracks"},
            {"$match": {"tracks._id": tid}}, {"$unwind": "$tracks.comments"},
            {"$replaceRoot": {"newRoot": "$tracks.comments"}}]


@catalogue.get("/releases")
def releases():
    args = query_arguments(PAGE_PARAMETERS | RELEASE_FILTER_PARAMETERS)
    options = paging(args, {"title": "title", "year": "year", "country": "country", "id": "_id"}, "title")
    return jsonify(paginated([{"$match": release_filter(args)}], RELEASE_PROJECTION, options))


@catalogue.get("/releases/<release_id>")
def release(release_id):
    query_arguments(set())
    rid = object_id(release_id, "release_id")
    records = list(database().releases.aggregate([{"$match": {"_id": rid}},
                                                 {"$project": {**RELEASE_PROJECTION, "source": 1}}]))
    if not records:
        raise APIError(404, "RELEASE_NOT_FOUND", "Release not found.")
    return jsonify({"data": resource(records[0])})


def track_profile(tracks):
    """Aggregate only explicit A1/B1-style side codes and known positive durations."""
    sides = Counter()
    timed = 0
    seconds = 0
    for track in tracks:
        position = track.get("position")
        side = re.fullmatch(r"([A-Z]+)[1-9][0-9]*", position.strip()) if isinstance(position, str) else None
        if side:
            sides[side[1]] += 1
        duration = track.get("duration_seconds")
        if isinstance(duration, int) and not isinstance(duration, bool) and duration > 0:
            seconds += duration
            timed += 1
    return {"track_count": len(tracks), "timed_tracks": timed,
            "total_seconds": seconds if timed and timed == len(tracks) else None,
            "sides": [{"side": side, "track_count": sides[side]} for side in sorted(sides, key=lambda side: (len(side), side))],
            "unassigned_tracks": len(tracks) - sum(sides.values())}


@catalogue.get("/releases/<release_id>/track-profile")
def release_track_profile(release_id):
    query_arguments(set())
    rid = object_id(release_id, "release_id")
    release = database().releases.find_one({"_id": rid}, {"_id": 0, "tracks.position": 1, "tracks.duration_seconds": 1})
    if release is None:
        raise APIError(404, "RELEASE_NOT_FOUND", "Release not found.")
    return jsonify({"data": track_profile(release.get("tracks") or [])})


@catalogue.get("/releases/<release_id>/tracks")
def tracks(release_id):
    args = query_arguments(PAGE_PARAMETERS | {"q", "position"})
    options = paging(args, {"order": "order", "title": "title", "position": "position", "duration_seconds": "duration_seconds", "id": "_id"}, "order")
    rid = object_id(release_id, "release_id")
    match = {}
    q, position = text(args, "q"), text(args, "position", 32)
    if q is not None:
        match["title"] = literal_regex(q)
    if position is not None:
        match["position"] = literal_regex(position, exact=True)
    require_release(rid)
    return jsonify(paginated(track_stages(rid) + [{"$match": match}], TRACK_PROJECTION, options))


@catalogue.get("/releases/<release_id>/tracks/<track_id>")
def track(release_id, track_id):
    query_arguments(set())
    rid, tid = object_id(release_id, "release_id"), object_id(track_id, "track_id")
    require_release(rid)
    records = list(database().releases.aggregate(track_stages(rid) + [{"$match": {"_id": tid}}, {"$project": TRACK_PROJECTION}]))
    if not records:
        raise APIError(404, "TRACK_NOT_FOUND", "Track not found in this release.")
    return jsonify({"data": resource(records[0])})


@catalogue.get("/releases/<release_id>/tracks/<track_id>/comments")
def comments(release_id, track_id):
    args = query_arguments(PAGE_PARAMETERS | {"q", "username", "user_id", "is_demo"})
    options = paging(args, {"created_at": "created_at", "username": "username", "id": "_id"}, "created_at", "desc")
    rid, tid = object_id(release_id, "release_id"), object_id(track_id, "track_id")
    match = {}
    for parameter, field in [("q", "text"), ("username", "username")]:
        value = text(args, parameter)
        if value is not None:
            match[field] = literal_regex(value, exact=parameter == "username")
    if "user_id" in args:
        match["user_id"] = object_id(args["user_id"], "user_id")
    if "is_demo" in args:
        if args["is_demo"] not in {"true", "false"}:
            raise APIError(400, "INVALID_QUERY", "is_demo must be true or false.")
        match["is_demo"] = args["is_demo"] == "true"
    require_track(rid, tid)
    return jsonify(paginated(comment_stages(rid, tid) + [{"$match": match}], COMMENT_PROJECTION, options))


@catalogue.get("/releases/<release_id>/tracks/<track_id>/comments/<comment_id>")
def comment(release_id, track_id, comment_id):
    query_arguments(set())
    rid, tid, cid = object_id(release_id, "release_id"), object_id(track_id, "track_id"), object_id(comment_id, "comment_id")
    require_track(rid, tid)
    records = list(database().releases.aggregate(comment_stages(rid, tid) + [{"$match": {"_id": cid}}, {"$project": COMMENT_PROJECTION}]))
    if not records:
        raise APIError(404, "COMMENT_NOT_FOUND", "Comment not found in this track.")
    return jsonify({"data": resource(records[0])})
