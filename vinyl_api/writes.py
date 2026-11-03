"""Administrator metadata CRUD and authenticated owner/admin comment CRUD."""
import copy
from bson import ObjectId
from flask import Blueprint, g, jsonify
from .common import APIError, database, object_id, resource
from .security import require_auth, require_role, require_comment_owner
from .validation import (RELEASE_WRITABLE, TRACK_WRITABLE, consistent_year, json_body,
                         no_body, release_fields, string, track_fields)
from .mutations import (MAX_COMMENTS, MAX_TRACKS, bounded, conflict, load_release,
                        load_track, load_comment, now, revision, save, unique_track,
                        release_public, track_public, comment_public)

writes = Blueprint("writes", __name__, url_prefix="/api/v1")


def created(document, location):
    return jsonify({"data": resource(document)}), 201, {"Location": location}


@writes.post("/releases")
@require_role("admin")
def create_release():
    fields = release_fields(json_body(RELEASE_WRITABLE, {"title", "artists", "formats"}))
    document = {"_id": ObjectId(), "discogs_release_id": None, "year": None, "released": None,
                "country": None, "genres": [], "styles": [], "labels": [], "tracks": [],
                "source": {"provider": "application", "note": "Administrator-entered metadata; not a Discogs snapshot record."},
                "created_at": now(), "created_by": g.auth_user["_id"],
                "metadata_modified": False, "_api_revision": 1, **fields}
    consistent_year(document)
    bounded(document)
    database().releases.insert_one(document)
    return created(release_public(document), f"/api/v1/releases/{document['_id']}")


@writes.patch("/releases/<release_id>")
@require_role("admin")
def update_release(release_id):
    rid = object_id(release_id, "release_id")
    fields = release_fields(json_body(RELEASE_WRITABLE))
    original = load_release(rid)
    candidate = copy.deepcopy(original)
    candidate.update(fields)
    if {"year", "released"}.intersection(fields):
        consistent_year(candidate)
    save(original, candidate, metadata=True)
    return jsonify({"data": resource(release_public(candidate))})


@writes.put("/releases/<release_id>")
@require_role("admin")
def replace_release_metadata(release_id):
    """Replace the complete writable metadata, never the separately managed tree.

    Every writable field is required, including explicit nulls/empty arrays.
    An identical normalized PUT is a no-op, preserving timestamps/revision.
    This is update-only: unknown release IDs return 404, not implicit creation.
    """
    rid = object_id(release_id, "release_id")
    fields = release_fields(json_body(RELEASE_WRITABLE, RELEASE_WRITABLE))
    consistent_year(fields)
    original = load_release(rid)
    revision(original)  # Reject corrupt revisions even for a no-op request.
    if all(key in original and original[key] == value for key, value in fields.items()):
        return jsonify({"data": resource(release_public(original))})
    candidate = copy.deepcopy(original)
    candidate.update(fields)
    save(original, candidate, metadata=True)
    return jsonify({"data": resource(release_public(candidate))})


@writes.delete("/releases/<release_id>")
@require_role("admin")
def delete_release(release_id):
    no_body()
    rid = object_id(release_id, "release_id")
    original = load_release(rid)
    result = database().releases.delete_one({"_id": rid, "_api_revision": revision(original)})
    if not result.deleted_count:
        conflict(rid)
    # Embedded tracks and comments are deleted atomically with their parent.
    return "", 204


@writes.post("/releases/<release_id>/tracks")
@require_role("admin")
def create_track(release_id):
    rid = object_id(release_id, "release_id")
    fields = track_fields(json_body(TRACK_WRITABLE, {"title", "position"}))
    original = load_release(rid)
    if len(original.get("tracks", [])) >= MAX_TRACKS:
        raise APIError(409, "TRACK_LIMIT", "Release has reached the track limit.")
    candidate = copy.deepcopy(original)
    tid = ObjectId()
    order = max((t["order"] for t in candidate.get("tracks", [])), default=0) + 1
    document = {"_id": tid, "track_id": f"app:{tid}", "order": order, "duration": None,
                "duration_seconds": None, "comments": [], "created_at": now(), **fields}
    if document["order"] > 1_000_000:
        raise APIError(409, "TRACK_LIMIT", "No automatic order is available; provide a free order.")
    unique_track(candidate, document)
    candidate.setdefault("tracks", []).append(document)
    save(original, candidate, metadata=True)
    return created(track_public(document), f"/api/v1/releases/{rid}/tracks/{tid}")


@writes.patch("/releases/<release_id>/tracks/<track_id>")
@require_role("admin")
def update_track(release_id, track_id):
    rid, tid = object_id(release_id, "release_id"), object_id(track_id, "track_id")
    fields = track_fields(json_body(TRACK_WRITABLE))
    original = load_release(rid)
    candidate = copy.deepcopy(original)
    document = load_track(candidate, tid)
    document.update(fields)
    if {"position", "order"}.intersection(fields):
        unique_track(candidate, document, exclude=tid)
    document["updated_at"] = now()
    save(original, candidate, metadata=True)
    return jsonify({"data": resource(track_public(document))})


@writes.delete("/releases/<release_id>/tracks/<track_id>")
@require_role("admin")
def delete_track(release_id, track_id):
    no_body()
    rid, tid = object_id(release_id, "release_id"), object_id(track_id, "track_id")
    original = load_release(rid)
    candidate = copy.deepcopy(original)
    load_track(candidate, tid)
    candidate["tracks"] = [t for t in candidate["tracks"] if t["_id"] != tid]
    # Its comments disappear with this track. Do not renumber remaining source tracks.
    save(original, candidate, metadata=True)
    return "", 204


@writes.post("/releases/<release_id>/tracks/<track_id>/comments")
@require_auth
def create_comment(release_id, track_id):
    rid, tid = object_id(release_id, "release_id"), object_id(track_id, "track_id")
    text = string(json_body({"text"}, {"text"})["text"], "text", 1000)
    original = load_release(rid)
    candidate = copy.deepcopy(original)
    track = load_track(candidate, tid)
    if len(track.get("comments", [])) >= MAX_COMMENTS:
        raise APIError(409, "COMMENT_LIMIT", "Track has reached the comment limit.")
    document = {"_id": ObjectId(), "user_id": g.auth_user["_id"], "username": g.auth_user["username"],
                "text": text, "created_at": now(), "is_demo": False}
    track.setdefault("comments", []).append(document)
    save(original, candidate)
    return created(comment_public(document), f"/api/v1/releases/{rid}/tracks/{tid}/comments/{document['_id']}")


@writes.patch("/releases/<release_id>/tracks/<track_id>/comments/<comment_id>")
@require_auth
def update_comment(release_id, track_id, comment_id):
    rid, tid, cid = object_id(release_id, "release_id"), object_id(track_id, "track_id"), object_id(comment_id, "comment_id")
    text = string(json_body({"text"}, {"text"})["text"], "text", 1000)
    original = load_release(rid)
    candidate = copy.deepcopy(original)
    document = load_comment(load_track(candidate, tid), cid)
    require_comment_owner(document)
    # Keep seeded-demo origin visible even if a demo comment is later edited.
    if document.get("is_demo") and not text.startswith("[DEMO]"):
        text = string("[DEMO] " + text, "demo text", 1000)
    document["text"], document["updated_at"] = text, now()
    save(original, candidate)
    return jsonify({"data": resource(comment_public(document))})


@writes.delete("/releases/<release_id>/tracks/<track_id>/comments/<comment_id>")
@require_auth
def delete_comment(release_id, track_id, comment_id):
    no_body()
    rid, tid, cid = object_id(release_id, "release_id"), object_id(track_id, "track_id"), object_id(comment_id, "comment_id")
    original = load_release(rid)
    candidate = copy.deepcopy(original)
    track = load_track(candidate, tid)
    require_comment_owner(load_comment(track, cid))
    track["comments"] = [c for c in track["comments"] if c["_id"] != cid]
    save(original, candidate)
    return "", 204
