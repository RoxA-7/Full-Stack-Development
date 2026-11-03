"""Shared request validation, JSON conversion and pagination."""
from datetime import datetime, timezone
import re
from bson import ObjectId
from flask import current_app, request


class APIError(Exception):
    def __init__(self, status, code, message):
        self.status, self.code, self.message = status, code, message
        super().__init__(message)


def database():
    return current_app.extensions["database"]


def object_id(value, field):
    if not re.fullmatch(r"[0-9a-fA-F]{24}", value):
        raise APIError(400, "INVALID_ID", f"{field} must be a 24-character hexadecimal ObjectId.")
    return ObjectId(value)


def query_arguments(allowed):
    for key in request.args:
        if key not in allowed:
            raise APIError(400, "INVALID_QUERY", f"Unsupported query parameter: {key}.")
        if len(request.args.getlist(key)) != 1:
            raise APIError(400, "INVALID_QUERY", f"Query parameter {key} must not be repeated.")
    return request.args.to_dict()


def integer(arguments, key, default, minimum, maximum):
    value = arguments.get(key)
    if value is None:
        return default
    # Bound the string before int conversion and before sending a skip to MongoDB.
    if not re.fullmatch(r"[0-9]{1,7}", value) or not minimum <= int(value) <= maximum:
        raise APIError(400, "INVALID_QUERY", f"{key} must be an integer between {minimum} and {maximum}.")
    return int(value)


def text(arguments, key, maximum=120):
    if key not in arguments:
        return None
    value = arguments[key].strip()
    if not value or len(value) > maximum:
        raise APIError(400, "INVALID_QUERY", f"{key} must contain 1-{maximum} nonblank characters.")
    return value


def literal_regex(value, *, exact=False):
    pattern = re.escape(value)
    return {"$regex": f"^{pattern}$" if exact else pattern, "$options": "i"}


def paging(arguments, fields, default_sort, default_direction="asc"):
    page = integer(arguments, "page", 1, 1, 1_000_000)
    per_page = integer(arguments, "per_page", 10, 1, 100)
    sort = arguments.get("sort", default_sort)
    direction = arguments.get("direction", default_direction)
    if sort not in fields or direction not in {"asc", "desc"}:
        raise APIError(400, "INVALID_QUERY", "Unsupported sort field or direction.")
    ordering = {fields[sort]: 1 if direction == "asc" else -1}
    # Deterministic tie-breaking prevents duplicate titles/dates drifting between pages.
    if "_id" not in ordering:
        ordering["_id"] = 1
    return page, per_page, ordering


def json_value(value):
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    if isinstance(value, dict):
        return {key: json_value(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_value(item) for item in value]
    return value


def resource(document):
    return {("id" if key == "_id" else key): json_value(value) for key, value in document.items()}


def paginated(stages, projection, options):
    page, per_page, ordering = options
    result = next(database().releases.aggregate(stages + [{"$facet": {
        "metadata": [{"$count": "total"}],
        "data": [{"$sort": ordering}, {"$skip": (page - 1) * per_page},
                 {"$limit": per_page}, {"$project": projection}],
    }}]))
    total = result["metadata"][0]["total"] if result["metadata"] else 0
    return {
        "data": [resource(item) for item in result["data"]],
        "pagination": {"page": page, "per_page": per_page, "total": total,
                       "total_pages": (total + per_page - 1) // per_page,
                       "has_next": page * per_page < total,
                       "has_previous": page > 1 and total > 0},
    }
