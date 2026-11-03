"""Read-only, source-aware statistics, computed by MongoDB aggregation."""
from flask import Blueprint, jsonify
from .common import APIError, database, integer, json_value, paging, query_arguments, resource
from .filters import RELEASE_FILTER_PARAMETERS, release_filter

statistics = Blueprint("statistics", __name__, url_prefix="/api/v1/stats")
PAGE_PARAMETERS = {"page", "per_page", "sort", "direction"}
INTERPRETATION = "Counts describe the local sample/application database, not market popularity or verified audience listening."


def stats_facet(options, projection, row_stages, scope_stages):
    page, per_page, ordering = options
    # MongoDB forbids nesting $facet. Count and page branches repeat the row transform.
    return {"$facet": {"scope": scope_stages,
                       "metadata": [*row_stages, {"$count": "total"}],
                       "data": [*row_stages, {"$sort": ordering}, {"$skip": (page - 1) * per_page},
                                {"$limit": per_page}, {"$project": projection}]}}


def response(result, options, default_scope, meta, *, ids=False):
    page, per_page, _ = options
    total = result["metadata"][0]["total"] if result["metadata"] else 0
    scope = {key: result["scope"][0].get(key, value) for key, value in default_scope.items()} if result["scope"] else default_scope
    return jsonify({"data": [(resource(item) if ids else json_value(item)) for item in result["data"]],
                    "pagination": {"page": page, "per_page": per_page, "total": total,
                                   "total_pages": (total + per_page - 1) // per_page,
                                   "has_next": page * per_page < total, "has_previous": page > 1 and total > 0},
                    "meta": {"scope": scope, "interpretation": INTERPRETATION, **meta}})


@statistics.get("/genres")
def genres():
    args = query_arguments(PAGE_PARAMETERS | RELEASE_FILTER_PARAMETERS)
    # The grouped _id is the exact source genre label, also used to break ties.
    options = paging(args, {"release_count": "release_count", "genre": "_id"}, "release_count", "desc")
    labels = {"$setUnion": [{"$filter": {
        "input": {"$ifNull": ["$genres", []]}, "as": "genre",
        "cond": {"$and": [{"$eq": [{"$type": "$$genre"}, "string"]}, {"$ne": ["$$genre", ""]}]}
    }}, []]}
    scope = [{"$group": {"_id": None, "matched_releases": {"$sum": 1},
                         "releases_without_genres": {"$sum": {"$cond": [{"$eq": [{"$size": "$labels"}, 0]}, 1, 0]}},
                         "genre_memberships": {"$sum": {"$size": "$labels"}}}}]
    rows = [{"$unwind": "$labels"}, {"$group": {"_id": "$labels", "release_count": {"$sum": 1}}}]
    pipeline = [{"$match": release_filter(args)}, {"$project": {"labels": labels}},
                stats_facet(options, {"_id": 0, "genre": "$_id", "release_count": 1}, rows, scope)]
    result = next(database().releases.aggregate(pipeline))
    return response(result, options, {"matched_releases": 0, "releases_without_genres": 0, "genre_memberships": 0},
                    {"counting_rule": "Each release counts once per distinct exact genre label. Multiple genres overlap; counts are not unique albums.",
                     "label_rule": "Original spelling/case retained; no invented Unknown category.",
                     "filter_rule": "Filters select releases; all genre labels of the matched releases are counted."})


def comment_count(condition):
    return {"$size": {"$filter": {"input": "$_comments", "as": "comment", "cond": condition}}}


def activity_stages(include_demo):
    # Select provenance first. Never copy comment text/author fields into statistics.
    selected_comments = {"$filter": {
        "input": {"$ifNull": ["$$track.comments", []]}, "as": "comment",
        "cond": True if include_demo else {"$eq": ["$$comment.is_demo", False]}}}
    comment_metadata = {"$map": {
        "input": selected_comments, "as": "comment",
        "in": {"is_demo": "$$comment.is_demo", "created_at": "$$comment.created_at"}}}
    selected_tracks = {"$map": {
        "input": {"$ifNull": ["$tracks", []]}, "as": "track",
        "in": {"comments": comment_metadata}}}
    flatten = {"$reduce": {"input": "$_selected_tracks", "initialValue": [],
                           "in": {"$concatArrays": ["$$value", "$$this.comments"]}}}
    commented_tracks = {"$size": {"$filter": {
        "input": "$_selected_tracks", "as": "track",
        "cond": {"$gt": [{"$size": "$$track.comments"}, 0]}}}}
    latest_date = {"$max": {"$map": {
        "input": "$_comments", "as": "comment",
        "in": {"$cond": [{"$eq": [{"$type": "$$comment.created_at"}, "date"]},
                         "$$comment.created_at", None]}}}}
    fields = {key: 1 for key in ["_id", "title", "artists", "year", "country"]}
    # Flatten each release's selected track comments, without multiplying by genres.
    return [
        {"$project": {**fields, "track_count": {"$size": {"$ifNull": ["$tracks", []]}},
                      "_selected_tracks": selected_tracks}},
        {"$set": {"_comments": flatten, "commented_track_count": commented_tracks}},
        {"$project": {**fields, "track_count": 1, "commented_track_count": 1,
                      "comment_count": {"$size": "$_comments"},
                      "demo_comment_count": comment_count({"$eq": ["$$comment.is_demo", True]}),
                      "api_comment_count": comment_count({"$eq": ["$$comment.is_demo", False]}),
                      "unlabelled_comment_count": comment_count({"$not": [{"$in": [{"$ifNull": ["$$comment.is_demo", None]}, [True, False]]}]}),
                      "latest_comment_at": latest_date}}
    ]


@statistics.get("/comment-activity")
def comment_activity():
    args = query_arguments(PAGE_PARAMETERS | RELEASE_FILTER_PARAMETERS | {"include_demo", "min_comments"})
    options = paging(args, {"comment_count": "comment_count", "commented_track_count": "commented_track_count",
                            "latest_comment_at": "latest_comment_at", "title": "title", "id": "_id"}, "comment_count", "desc")
    raw = args.get("include_demo", "true")
    if raw not in {"true", "false"}:
        raise APIError(400, "INVALID_QUERY", "include_demo must be true or false.")
    include_demo = raw == "true"
    minimum = integer(args, "min_comments", 1, 0, 1_000_000)
    metrics = ["comment_count", "demo_comment_count", "api_comment_count", "unlabelled_comment_count"]
    scope_group = {"_id": None, "matched_releases": {"$sum": 1}}
    scope_group.update({key: {"$sum": "$" + key} for key in metrics})
    public = {key: 1 for key in ["_id", "title", "artists", "year", "country", "track_count", "commented_track_count", "latest_comment_at", *metrics]}
    pipeline = [{"$match": release_filter(args)}, *activity_stages(include_demo),
                stats_facet(options, public, [{"$match": {"comment_count": {"$gte": minimum}}}], [{"$group": scope_group}])]
    result = next(database().releases.aggregate(pipeline))
    return response(result, options, {"matched_releases": 0, **{key: 0 for key in metrics}},
                    {"include_demo": include_demo, "min_comments": minimum,
                     "scope_rule": "Scope totals cover all matched releases BEFORE min_comments and pagination; row counts cover selected comments only.",
                     "provenance_rule": "include_demo=false selects only explicit is_demo=false; missing/invalid flags are not silently treated as real. False means API/non-seed origin, not verified audience opinion.",
                     "date_rule": "Latest selected comment creation date; edits do not change creation time; missing/invalid dates are ignored."}, ids=True)
