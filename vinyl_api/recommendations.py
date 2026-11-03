"""Explainable release-edition recommendations using MongoDB set operations.

Scores are a transparent label-overlap heuristic, not personalized predictions
or market popularity. The endpoint is read-only; demo comments have no effect.
"""
from flask import Blueprint, jsonify
from .catalogue import RELEASE_PROJECTION
from .common import APIError, database, integer, object_id, paginated, paging, query_arguments
from .filters import RELEASE_FILTER_PARAMETERS, release_filter

recommendations = Blueprint("recommendations", __name__, url_prefix="/api/v1")
WEIGHTS = {"genre": 1, "style": 2}
PARAMETERS = RELEASE_FILTER_PARAMETERS | {"page", "per_page", "sort", "direction", "min_score"}


def source_labels(value):
    """Preserve exact source spelling; remove duplicates/invalid/blank entries."""
    if not isinstance(value, list):
        return []
    return sorted({label for label in value if isinstance(label, str) and label.strip()})


def shared_labels(field, source):
    # $literal is essential: a user-created label beginning with '$' is data,
    # never an aggregation field reference. $sortArray makes explanations stable.
    labels = {"$filter": {"input": {"$cond": [{"$isArray": "$" + field}, "$" + field, []]},
                          "as": "label", "cond": {"$eq": [{"$type": "$$label"}, "string"]}}}
    return {"$sortArray": {"input": {"$setIntersection": [labels, {"$literal": source}]}, "sortBy": 1}}


def similarity_pipeline(rid, genres, styles, filters, minimum):
    candidates = []
    if genres:
        candidates.append({"genres": {"$in": genres}})
    if styles:
        candidates.append({"styles": {"$in": styles}})
    # No usable anchor labels means no positive similarity, never an arbitrary
    # popularity fallback. MongoDB forbids an empty $or, so use an empty ID set.
    overlap = {"$or": candidates} if candidates else {"_id": {"$in": []}}
    return [
        {"$match": {"$and": [{"_id": {"$ne": rid}}, filters, overlap]}},
        {"$project": {**RELEASE_PROJECTION,
                       "_shared_genres": shared_labels("genres", genres),
                       "_shared_styles": shared_labels("styles", styles)}},
        {"$set": {"score": {"$add": [
            {"$multiply": [WEIGHTS["genre"], {"$size": "$_shared_genres"}]},
            {"$multiply": [WEIGHTS["style"], {"$size": "$_shared_styles"}]}]}}},
        {"$match": {"score": {"$gte": minimum}}},
    ]


@recommendations.get("/releases/<release_id>/similar")
def similar_releases(release_id):
    args = query_arguments(PARAMETERS)
    options = paging(args, {"score": "score", "title": "title", "year": "year", "id": "_id"}, "score", "desc")
    minimum = integer(args, "min_score", 1, 1, 1000)
    filters = release_filter(args)
    rid = object_id(release_id, "release_id")
    source = database().releases.find_one({"_id": rid}, {"genres": 1, "styles": 1})
    if source is None:
        raise APIError(404, "RELEASE_NOT_FOUND", "Release not found.")
    genres, styles = source_labels(source.get("genres")), source_labels(source.get("styles"))
    # Preserve the early computed track_count rather than re-counting an array
    # that was deliberately projected away before scoring.
    projection = {key: 1 for key in RELEASE_PROJECTION}
    projection.update({"score": 1, "reasons": {"genres": "$_shared_genres", "styles": "$_shared_styles"}})
    result = paginated(similarity_pipeline(rid, genres, styles, filters, minimum), projection, options)
    result["meta"] = {
        "source_release_id": str(rid), "source_genres": genres, "source_styles": styles,
        "algorithm": "weighted_label_overlap_v1", "weights": WEIGHTS, "min_score": minimum,
        "label_match": "Exact case-sensitive stored labels; duplicates count once; reasons sorted by label.",
        "filter_scope": "Filters apply to candidate releases, not the source release. The source ID is excluded.",
        "interpretation": "Release-edition metadata overlap only, not a probability, personalized listening prediction or market popularity. Comments (including demonstration data) never affect the score.",
    }
    return jsonify(result)
