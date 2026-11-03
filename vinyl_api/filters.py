"""Shared, literal-text release filters for catalogue and statistics."""
from .common import APIError, integer, literal_regex, text

RELEASE_FILTER_PARAMETERS = {"q", "title", "artist", "genre", "style", "country", "year", "year_min", "year_max"}


def release_filter(args):
    match = {}
    q = text(args, "q")
    if q is not None:
        match["$or"] = [{"title": literal_regex(q)}, {"artists.name": literal_regex(q)}]
    for parameter, field in [("title", "title"), ("artist", "artists.name"), ("genre", "genres"), ("style", "styles"), ("country", "country")]:
        value = text(args, parameter)
        if value is not None:
            match[field] = literal_regex(value, exact=parameter in {"genre", "style", "country"})
    if "year" in args and ({"year_min", "year_max"} & args.keys()):
        raise APIError(400, "INVALID_QUERY", "Use year or year_min/year_max, not both.")
    if "year" in args:
        match["year"] = integer(args, "year", None, 1800, 2100)
    else:
        lower = integer(args, "year_min", None, 1800, 2100)
        upper = integer(args, "year_max", None, 1800, 2100)
        if lower is not None and upper is not None and lower > upper:
            raise APIError(400, "INVALID_QUERY", "year_min must not exceed year_max.")
        if lower is not None or upper is not None:
            match["year"] = {}
            if lower is not None:
                match["year"]["$gte"] = lower
            if upper is not None:
                match["year"]["$lte"] = upper
    return match
