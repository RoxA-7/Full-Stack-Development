"""Maintain endpoint/parameter documentation on existing Postman requests.

Responses are added separately from actual Newman executions, never invented.
This module does not send requests or modify their test scripts/order.
"""
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
PAGE = {
    "page": "integer 1..1,000,000; default 1",
    "per_page": "integer 1..100; default 10",
    "sort": "enum; see the resource-specific sortable fields below",
    "direction": "asc|desc; default asc except comments/statistics/recommendations default desc",
}
RELEASE = {
    "q": "1..120 chars; case-insensitive literal substring in title OR artist name",
    "title": "1..120 chars; case-insensitive literal title substring",
    "artist": "1..120 chars; case-insensitive literal artist-name substring",
    "genre": "1..120 chars; case-insensitive whole-label match",
    "style": "1..120 chars; case-insensitive whole-label match",
    "country": "1..120 chars; whole-value match; source value is a release market, not coordinates",
    "year": "integer 1800..2100; cannot combine with year_min/year_max",
    "year_min": "inclusive integer lower bound 1800..2100; <= year_max",
    "year_max": "inclusive integer upper bound 1800..2100; >= year_min",
}
RELEASE_BODY = """Allowed fields: title (nonblank string <=500); artists (1..20 objects with required name <=200 and optional positive discogs_artist_id <=2147483647 or null); formats (1..10 objects, required name='Vinyl', optional quantity 1..100 or null, descriptions <=20 unique strings <=120, text <=200 or null); year (integer 1800..2100 or null); released (YYYY, YYYY-MM or YYYY-MM-DD, or null, including source zero month/day conventions; year must agree with year when both present); country (nonblank string <=120 or null); genres/styles (<=50 unique case-insensitive labels <=120); labels (<=50 objects with name <=200 and optional catalogue_number <=200 or null). No IDs, source, authors, revision fields, tracks or comments may be supplied. POST requires title, artists and formats; PATCH requires at least one allowed field and preserves omitted fields, source metadata and nested resources."""
PUT_BODY = RELEASE_BODY + " PUT requires ALL nine fields: title, artists, formats, year, released, country, genres, styles, labels. Use explicit null or empty arrays to clear nullable/list metadata; omission is 400. PUT replaces the complete writable metadata only: server-managed ID/source/audit fields and the separately managed tracks/comments are preserved. Existing resource only (missing ID is 404, never upsert). Repeating the same normalized metadata is a no-op: revision and updated_at remain unchanged. Returns 200 and Cache-Control: no-store."
TRACK_BODY = """Allowed fields: title (nonblank string <=500), position (nonblank source-position string <=32, e.g. AA1 or B(d)), order (integer 1..1000000), duration_seconds (integer 0..86400 or null). POST requires title and position; omitted order appends after the current maximum. PATCH requires at least one allowed field and preserves omitted fields and comments. Position (case-insensitive) and order must each be unique within the parent release. Duration text is derived by the server. No IDs or nested arrays may be supplied."""
COMMENT_BODY = """Body contains only text: nonblank UTF-8 string of 1..1000 characters after trimming. Author, ID, created_at and is_demo are assigned by the server. PATCH preserves creation time; edited demo comments retain the [DEMO] marker and demo provenance."""
AUTH_BODY = """Body contains exactly username and password. Username is trimmed/lowercased, 3..32 ASCII letters/digits/underscores, starting with a letter. Password is 1..72 UTF-8 bytes at login; registration additionally requires at least 8 characters. No NUL or whitespace-only password. Role/extra fields are rejected; registration always creates an ordinary user. Authentication body limit is 4096 bytes."""


def walk(items):
    for item in items:
        if "item" in item:
            yield from walk(item["item"])
        else:
            yield item


def raw_url(request):
    url = request["url"]
    return url if isinstance(url, str) else url["raw"]


def route_key(request):
    url = raw_url(request).split("?", 1)[0]
    path = url[url.index("/api/v1"):] if "/api/v1" in url else url
    path = re.sub(r"/releases/[^/]+", "/releases/{release_id}", path)
    path = re.sub(r"/tracks/[^/]+", "/tracks/{track_id}", path)
    path = re.sub(r"/comments/[^/]+", "/comments/{comment_id}", path)
    return request["method"].upper(), path


def contract(method, path):
    params, body, sorts = {}, None, None
    permission = "Public; no Authorization header required."
    if (path.startswith("/api/v1/stats/") or path.endswith("/similar")) and method != "GET":
        return {"parameters": {}, "body": "Unsupported verb: this read-only resource returns 405 with an Allow header.",
                "sorts": None, "permission": permission}
    if "/auth/" in path:
        permission = ("Valid administrator Bearer JWT." if path.endswith("admin-status") else
                      "Valid Bearer JWT." if path.endswith(("/me", "/logout")) else permission)
        if path.endswith(("/register", "/login")):
            body = AUTH_BODY
        elif path.endswith("/logout"):
            body = "No body. Revokes this token persistently; other login tokens remain active."
    elif method in {"POST", "PUT", "PATCH", "DELETE"}:
        permission = ("Valid Bearer JWT; any logged-in user may create a comment." if "/comments" in path and method == "POST" else
                      "Valid Bearer JWT; only the comment author or an administrator." if "/comments" in path else
                      "Valid administrator Bearer JWT; ordinary users receive 403.")
        body = ("No request body. Deletes cascade atomically through embedded descendants; remaining tracks are not renumbered."
                if method == "DELETE" else COMMENT_BODY if "/comments" in path else
                TRACK_BODY if "/tracks" in path else PUT_BODY if method == "PUT" else RELEASE_BODY)
    if method == "GET":
        if path.endswith("/similar"):
            params = {**PAGE, **RELEASE, "min_score": "integer 1..1000; default 1; exclude candidates below this overlap score"}
            sorts = "score (default desc), title, year, id; direction defaults desc for every sort unless specified"
        elif path in {"/api/v1/releases", "/api/v1/stats/genres", "/api/v1/stats/comment-activity"}:
            params = {**PAGE, **RELEASE}
            sorts = {"/api/v1/releases": "title (default asc), year, country, id",
                     "/api/v1/stats/genres": "release_count (default desc), genre",
                     "/api/v1/stats/comment-activity": "comment_count (default desc), commented_track_count, latest_comment_at, title, id"}[path]
            if path.endswith("comment-activity"):
                params.update(include_demo="true|false; default true; false selects only explicit is_demo=false, not unlabelled comments",
                              min_comments="integer 0..1000000; default 1; 0 retains quiet releases")
        elif path.endswith("/tracks"):
            params = {**PAGE, "q": "1..120 chars, literal title substring", "position": "1..32 chars, case-insensitive whole-value match"}
            sorts = "order (default asc), title, position, duration_seconds, id"
        elif path.endswith("/comments"):
            params = {**PAGE, "q": "1..120 chars, literal text substring", "username": "1..120 chars, whole-value match",
                      "user_id": "24 hexadecimal characters", "is_demo": "true|false; omitted means either"}
            sorts = "created_at (default desc), username, id"
    return {"parameters": params, "body": body, "sorts": sorts, "permission": permission}


def description(item):
    method, path = route_key(item["request"])
    c = contract(method, path)
    code = 200
    for event in item.get("event", []):
        match = re.search(r'HTTP (\d{3})', "\n".join(event.get("script", {}).get("exec", [])))
        if match:
            code = int(match.group(1)); break
    lines = [f"## {method} `{path}`", f"Purpose: {item['name']}.",
             f"**Access:** {c['permission']}", f"**This test expects HTTP {code}.**",
             "IDs in the URL are response `id` values (24 hexadecimal ObjectIds), not Discogs IDs. A child must belong to the specified parent."]
    if c["parameters"]:
        lines += ["### Query parameters", "All parameters are optional. Unknown or repeated parameters are rejected with 400."]
        lines += ["\n".join(["| Parameter | Type / range / default / meaning |", "|---|---|"] +
                            [f"| `{k}` | {v.replace('|', '/')} |" for k, v in c["parameters"].items()])]
        lines += [f"Sortable fields: {c['sorts']}. ID is a stable secondary key. Empty/out-of-range pages return 200 with an empty data array."]
    else:
        lines += ["No query parameters are accepted."]
    if c["body"]:
        lines += ["### Request body", c["body"], "For JSON requests use Content-Type: application/json. Repeated JSON keys, NaN/Infinity and unknown fields are rejected. General request limit is 65536 bytes."]
    lines += ["### Responses",
              "Successful reads/updates return 200 with `{data: ...}`; lists also have pagination (page, per_page, total, total_pages, has_next, has_previous). Creation returns 201; resource creation includes Location (registration does not). DELETE returns 204 with no body.",
              "Errors return `{error: {code, message}}`: 400 invalid query/ID/body, 401 missing/invalid/expired/revoked token or failed login, 403 forbidden, 404 missing resource/wrong parent, 405 unsupported verb, 409 duplicate or concurrent conflict, 413 oversized body/document, 415 wrong media type, 503 database unavailable. These codes apply where relevant, not every code to every operation.",
              "Public fields exclude password hashes and internal revision/ownership markers. Auth/write responses set Cache-Control: no-store; 401 includes WWW-Authenticate: Bearer."]
    if "/stats/" in path:
        lines += ["Statistics also return meta.scope. Genre counts are overlapping release-edition memberships. Activity counts describe local demo/API comments, not market popularity; scope precedes min_comments and pagination. Unknown dates remain null; edits do not alter creation dates."]
    if path.endswith("/similar"):
        lines += ["### Recommendation algorithm and explanation",
                  "score = 1 * count(shared genres) + 2 * count(shared styles). Exact case-sensitive stored labels, with duplicates counted once; explanation arrays are sorted. Filters apply to candidates, not the source release, and the source ID is excluded. Positive overlap only: no labels/no matches means an honest empty 200 response, not an arbitrary popularity fallback.",
                  "Each release summary adds integer score and reasons={genres: [...], styles: [...]}. meta exposes the exact source labels, weights, min_score, algorithm version and interpretation. This is an explainable metadata heuristic over release editions, not a probability, personalized prediction, unique-album ranking or market popularity. Demo and ordinary comments never affect the score. Queries are computed live with MongoDB set operations and paged after scoring; no write or cache collection."]
    if path.endswith("/login"):
        lines += ["Login returns data.access_token, token_type=Bearer, expires_in=3600 and a public user profile. Copy the token to Authorization: Bearer <token>. Passwords and valid tokens must never be published."]
    return "\n\n".join(lines)


def enrich_file(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    for item in walk(data.get("item", [])):
        item["request"]["description"] = description(item)
        url = item["request"]["url"]
        if isinstance(url, dict):
            params = contract(*route_key(item["request"]))["parameters"]
            for q in url.get("query", []):
                q["description"] = params.get(q["key"], "Invalid query intentionally used by this negative test.")
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    for path in (ROOT / "postman").glob("*.postman_collection.json"):
        enrich_file(path)
        print("Documented:", path.name)
