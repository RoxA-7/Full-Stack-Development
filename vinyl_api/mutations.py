"""Atomic, revision-checked mutations of embedded release documents."""
from datetime import datetime, timezone
import copy
from bson import BSON
from flask import g
from .common import APIError, database
from .catalogue import RELEASE_FIELDS, TRACK_PROJECTION, COMMENT_PROJECTION

MAX_BSON_BYTES = 16 * 1024 * 1024
MAX_TRACKS = 1000
MAX_COMMENTS = 1000


def now():
    value = datetime.now(timezone.utc)
    return value.replace(microsecond=(value.microsecond // 1000) * 1000)


def load_release(rid):
    result = database().releases.find_one({"_id": rid})
    if result is None:
        raise APIError(404, "RELEASE_NOT_FOUND", "Release not found.")
    return result


def load_track(document, tid):
    for track in document.get("tracks", []):
        if track["_id"] == tid:
            return track
    raise APIError(404, "TRACK_NOT_FOUND", "Track not found in this release.")


def load_comment(track, cid):
    for comment in track.get("comments", []):
        if comment["_id"] == cid:
            return comment
    raise APIError(404, "COMMENT_NOT_FOUND", "Comment not found in this track.")


def bounded(document):
    if len(BSON.encode(document)) >= MAX_BSON_BYTES:
        raise APIError(413, "DOCUMENT_TOO_LARGE", "Embedded release would exceed MongoDB's 16 MiB document limit.")


def revision(document):
    value = document.get("_api_revision")
    if value is not None and (type(value) is not int or value < 1):
        raise APIError(409, "WRITE_CONFLICT", "Document has an invalid revision; no data was overwritten.")
    return value


def save(original, candidate, *, metadata=False):
    expected = revision(original)
    candidate["_api_revision"] = (expected or 0) + 1
    candidate["updated_at"] = now()
    if metadata:
        candidate["metadata_modified"] = True
        candidate["updated_by"] = g.auth_user["_id"]
    bounded(candidate)
    result = database().releases.replace_one({"_id": original["_id"], "_api_revision": expected}, candidate)
    if not result.matched_count:
        conflict(original["_id"])


def conflict(rid):
    if database().releases.find_one({"_id": rid}, {"_id": 1}) is None:
        raise APIError(404, "RELEASE_NOT_FOUND", "Release was removed.")
    raise APIError(409, "WRITE_CONFLICT", "Release changed concurrently; read it again before retrying.")


def unique_track(document, candidate, exclude=None):
    for track in document.get("tracks", []):
        if track["_id"] != exclude and (track["position"].casefold() == candidate["position"].casefold() or track["order"] == candidate["order"]):
            raise APIError(409, "TRACK_CONFLICT", "Track position and order must be unique within the release.")


def release_public(document):
    keys = RELEASE_FIELDS + ["_id", "source"]
    result = {key: copy.deepcopy(document[key]) for key in keys if key in document}
    result["track_count"] = len(document.get("tracks", []))
    return result


def track_public(track):
    result = {key: track[key] for key in TRACK_PROJECTION if key in track and key != "comment_count"}
    result["comment_count"] = len(track.get("comments", []))
    return result


def comment_public(comment):
    return {key: comment[key] for key in COMMENT_PROJECTION if key in comment}
