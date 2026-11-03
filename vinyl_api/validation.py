"""Strict, bounded JSON and metadata validation for public write requests."""
import calendar
import json
import re
from flask import request
from .common import APIError, query_arguments


def invalid(message):
    raise APIError(400, "INVALID_BODY", message)


def json_body(allowed, required=()):
    query_arguments(set())
    if not request.is_json:
        raise APIError(415, "UNSUPPORTED_MEDIA_TYPE", "Use Content-Type: application/json.")
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                invalid("JSON keys must not be repeated.")
            result[key] = value
        return result
    def constant(value):
        invalid("Nonstandard JSON constants are not supported.")
    try:
        body = json.loads(request.get_data(), object_pairs_hook=pairs, parse_constant=constant)
    except (ValueError, UnicodeError):
        invalid("Body must be valid JSON.")
    if not isinstance(body, dict) or not body or set(body) - set(allowed) or set(required) - set(body):
        invalid("Provide a nonempty object containing only the allowed fields and all required fields.")
    return body


def no_body():
    query_arguments(set())
    if request.get_data():
        invalid("DELETE takes no request body.")


def string(value, field, maximum=500, nullable=False):
    if nullable and value is None:
        return None
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum or "\x00" in value:
        invalid(f"{field} must be nonblank text of at most {maximum} characters.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        invalid(f"{field} must be valid UTF-8 text.")
    return value.strip()


def number(value, field, minimum, maximum, nullable=False):
    if nullable and value is None:
        return None
    if type(value) is not int or not minimum <= value <= maximum:
        invalid(f"{field} must be an integer between {minimum} and {maximum}.")
    return value


def strings(value, field, maximum_items=50):
    if not isinstance(value, list) or len(value) > maximum_items:
        invalid(f"{field} must be an array with at most {maximum_items} items.")
    result = [string(item, field, 120) for item in value]
    if len({item.casefold() for item in result}) != len(result):
        invalid(f"{field} must not contain duplicate values.")
    return result


def objects(value, field, allowed, required, maximum, minimum=0):
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        invalid(f"{field} must contain {minimum}-{maximum} objects.")
    for item in value:
        if not isinstance(item, dict) or set(item) - set(allowed) or set(required) - set(item):
            invalid(f"Invalid fields in {field}.")
    return value


def released_date(value):
    if value is None:
        return None
    value = string(value, "released", 10)
    if not re.fullmatch(r"[0-9]{4}(?:-[0-9]{2}(?:-[0-9]{2})?)?", value):
        invalid("released must be YYYY, YYYY-MM or YYYY-MM-DD, or null.")
    parts = [int(part) for part in value.split("-")]
    number(parts[0], "release year", 1800, 2100)
    if len(parts) > 1:
        number(parts[1], "release month", 0, 12)
    if len(parts) > 2:
        maximum = calendar.monthrange(parts[0], parts[1])[1] if parts[1] else 0
        number(parts[2], "release day", 0, maximum)
    # Zero components explicitly mean an unknown month/day, preserving Discogs conventions.
    return value


RELEASE_WRITABLE = {"title", "artists", "year", "released", "country", "formats", "genres", "styles", "labels"}
TRACK_WRITABLE = {"title", "position", "order", "duration_seconds"}


def release_fields(body):
    result = {}
    for key, value in body.items():
        if key == "title":
            result[key] = string(value, key)
        elif key == "year":
            result[key] = number(value, key, 1800, 2100, nullable=True)
        elif key == "released":
            result[key] = released_date(value)
        elif key == "country":
            result[key] = string(value, key, 120, nullable=True)
        elif key in {"genres", "styles"}:
            result[key] = strings(value, key)
        elif key == "artists":
            result[key] = []
            for item in objects(value, key, {"name", "discogs_artist_id"}, {"name"}, 20, 1):
                clean = {"name": string(item["name"], "artist name", 200)}
                if "discogs_artist_id" in item:
                    clean["discogs_artist_id"] = number(item["discogs_artist_id"], "discogs_artist_id", 1, 2_147_483_647, nullable=True)
                result[key].append(clean)
        elif key == "formats":
            result[key] = []
            for item in objects(value, key, {"name", "quantity", "descriptions", "text"}, {"name"}, 10, 1):
                if item["name"] != "Vinyl":
                    invalid("Only pure Vinyl formats are supported.")
                clean = {"name": "Vinyl"}
                if "quantity" in item:
                    clean["quantity"] = number(item["quantity"], "format quantity", 1, 100, nullable=True)
                if "descriptions" in item:
                    clean["descriptions"] = strings(item["descriptions"], "format descriptions", 20)
                if "text" in item:
                    clean["text"] = string(item["text"], "format text", 200, nullable=True)
                result[key].append(clean)
        elif key == "labels":
            result[key] = []
            for item in objects(value, key, {"name", "catalogue_number"}, {"name"}, 50):
                clean = {"name": string(item["name"], "label name", 200)}
                if "catalogue_number" in item:
                    clean["catalogue_number"] = string(item["catalogue_number"], "catalogue_number", 200, nullable=True)
                result[key].append(clean)
    return result


def consistent_year(document):
    year, released = document.get("year"), document.get("released")
    if year is not None and isinstance(released, str) and re.match(r"^[0-9]{4}", released) and int(released[:4]) != year:
        invalid("year must match the year component of released when both are supplied.")


def track_fields(body):
    result = {}
    for key, value in body.items():
        if key == "title":
            result[key] = string(value, key)
        elif key == "position":
            result[key] = string(value, key, 32)
        elif key == "order":
            result[key] = number(value, key, 1, 1_000_000)
        elif key == "duration_seconds":
            seconds = number(value, key, 0, 86400, nullable=True)
            result[key] = seconds
            result["duration"] = None if seconds is None else f"{seconds // 60}:{seconds % 60:02d}"
    return result
