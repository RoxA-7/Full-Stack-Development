"""Create a Postman v2.1 read-stage collection. Generating it is NOT running it."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "{{base_url}}/api/v1"
items = []


def add(name, path, status=200, tests=(), method="GET"):
    items.append({"name": name, "request": {"method": method, "header": [{"key": "Accept", "value": "application/json"}],
                 "url": BASE + path}, "event": [{"listen": "test", "script": {"type": "text/javascript", "exec": [
                 f'pm.test("HTTP {status}", () => pm.response.to.have.status({status}));',
                 "const body = pm.response.json();", *tests]}}]})


add("01 Health", "/health", tests=[
    'pm.test("Database connected", () => pm.expect(body.data.database).to.eql("connected"));'])
add("02 Releases and discover IDs", "/releases?per_page=2", tests=[
    'pm.test("Pagination shape and page size", () => { pm.expect(body.pagination.total).to.be.above(0); pm.expect(body.data.length).to.eql(2); });',
    'const first = body.data[0];',
    'pm.collectionVariables.set("seed_release_total", body.pagination.total);',
    'pm.collectionVariables.set("release_id", first.id);',
    'pm.collectionVariables.set("other_release_id", body.data[1].id);',
    'pm.collectionVariables.set("first_page_ids", JSON.stringify(body.data.map(x => x.id)));',
    'pm.collectionVariables.set("genre_query", encodeURIComponent(first.genres[0]));',
    'pm.collectionVariables.set("title_query", encodeURIComponent(first.title.slice(0, 40)));',
    'pm.test("Release summary excludes nested tracks", () => pm.expect(first).not.to.have.property("tracks"));'])
add("03 Release detail", "/releases/{{release_id}}", tests=[
    'pm.test("Correct release", () => pm.expect(body.data.id).to.eql(pm.collectionVariables.get("release_id")));',
    'pm.test("Original source retained", () => pm.expect(body.data).to.have.property("source"));'])
add("04 Tracks and discover ID", "/releases/{{release_id}}/tracks?per_page=2", tests=[
    'pm.test("Tracks exist with pagination", () => pm.expect(body.pagination.total).to.be.above(0));',
    'pm.collectionVariables.set("track_id", body.data[0].id);',
    'pm.test("Track summary excludes comments", () => pm.expect(body.data[0]).not.to.have.property("comments"));'])
add("05 Track detail", "/releases/{{release_id}}/tracks/{{track_id}}", tests=[
    'pm.test("Correct track", () => pm.expect(body.data.id).to.eql(pm.collectionVariables.get("track_id")));',
    'pm.test("Track has comment count", () => pm.expect(body.data.comment_count).to.be.above(0));'])
add("06 Comments and discover ID", "/releases/{{release_id}}/tracks/{{track_id}}/comments?per_page=1", tests=[
    'pm.test("Comment pagination", () => { pm.expect(body.data.length).to.eql(1); pm.expect(body.pagination.total).to.be.above(0); });',
    'pm.collectionVariables.set("comment_id", body.data[0].id);'])
add("07 Comment detail", "/releases/{{release_id}}/tracks/{{track_id}}/comments/{{comment_id}}", tests=[
    'pm.test("Correct comment", () => pm.expect(body.data.id).to.eql(pm.collectionVariables.get("comment_id")));',
    'pm.test("Explicit demo provenance", () => { pm.expect(body.data.is_demo).to.eql(true); pm.expect(body.data.text).to.match(/^\\[DEMO\\]/); });',
    'pm.test("UTC ISO date", () => { pm.expect(body.data.created_at).to.match(/Z$/); pm.expect(Number.isNaN(Date.parse(body.data.created_at))).to.eql(false); });'])
add("08 Releases page two", "/releases?per_page=2&page=2", tests=[
    'const previous = JSON.parse(pm.collectionVariables.get("first_page_ids"));',
    'pm.test("No overlapping page IDs", () => body.data.forEach(item => pm.expect(previous).not.to.include(item.id)));'])
add("09 Combined genre and text filter", "/releases?genre={{genre_query}}&q={{title_query}}", tests=[
    'pm.test("Combined filter finds a match", () => pm.expect(body.pagination.total).to.be.above(0));'])
add("10 Invalid page size", "/releases?per_page=101", 400, [
    'pm.test("Query error code", () => pm.expect(body.error.code).to.eql("INVALID_QUERY"));'])
add("11 Invalid resource ID", "/releases/not-an-id", 400, [
    'pm.test("ID error code", () => pm.expect(body.error.code).to.eql("INVALID_ID"));'])
add("12 Missing release", "/releases/000000000000000000000000", 404, [
    'pm.test("Missing resource code", () => pm.expect(body.error.code).to.eql("RELEASE_NOT_FOUND"));'])
add("13 Wrong release-track parent", "/releases/{{other_release_id}}/tracks/{{track_id}}", 404, [
    'pm.test("Parent-child relationship checked", () => pm.expect(body.error.code).to.eql("TRACK_NOT_FOUND"));'])
add("14 Regex characters are literal", "/releases?q=.%2A", tests=[
    'pm.test("Not interpreted as a wildcard", () => pm.expect(body.pagination.total).to.eql(0));'])

similar = "/releases/{{release_id}}/similar"
add("15 Explainable similar release editions", similar + "?per_page=2", tests=[
    'pm.test("Source excluded and bounded page", () => { pm.expect(body.data.length).to.be.at.most(2); body.data.forEach(r => pm.expect(r.id).not.to.eql(pm.collectionVariables.get("release_id"))); });',
    'pm.test("Score reconstructed from transparent reasons", () => body.data.forEach(r => { pm.expect(r.score).to.eql(r.reasons.genres.length + 2*r.reasons.styles.length); pm.expect(r.score).to.be.above(0); r.reasons.genres.forEach(g => pm.expect(body.meta.source_genres).to.include(g)); r.reasons.styles.forEach(s => pm.expect(body.meta.source_styles).to.include(s)); }));',
    'pm.test("Score descending, ID breaks ties", () => { for(let i=1;i<body.data.length;i++){ const a=body.data[i-1], b=body.data[i]; pm.expect(a.score).to.be.at.least(b.score); if(a.score===b.score) pm.expect(a.id < b.id).to.eql(true); } });',
    'pm.test("Heuristic not claimed as listening prediction", () => { pm.expect(body.meta.algorithm).to.eql("weighted_label_overlap_v1"); pm.expect(body.meta.interpretation).to.include("not a probability"); });',
    'pm.collectionVariables.set("similar_first_ids", JSON.stringify(body.data.map(r => r.id)));'])
add("16 Similarity stable page two", similar + "?per_page=2&page=2", tests=[
    'const first=JSON.parse(pm.collectionVariables.get("similar_first_ids")); pm.test("No duplicate editions across pages", () => body.data.forEach(r => pm.expect(first).not.to.include(r.id)));'])
add("17 Similarity compound filter and threshold", similar + "?country=UK&year_min=1990&year_max=2000&min_score=2", tests=[
    'pm.test("Every recommendation meets filters", () => body.data.forEach(r => { pm.expect(r.country.toLowerCase()).to.eql("uk"); pm.expect(r.year).to.be.within(1990,2000); pm.expect(r.score).to.be.at.least(2); }));'])
add("18 No arbitrary fallback for high threshold", similar + "?min_score=1000", tests=[
    'pm.test("Empty honest result", () => { pm.expect(body.data).to.eql([]); pm.expect(body.pagination.total).to.eql(0); });'])
add("19 Similarity invalid threshold", similar + "?min_score=0", 400, [
    'pm.test("Query validation", () => pm.expect(body.error.code).to.eql("INVALID_QUERY"));'])
add("20 Similarity missing source", "/releases/000000000000000000000000/similar", 404, [
    'pm.test("Source must exist", () => pm.expect(body.error.code).to.eql("RELEASE_NOT_FOUND"));'])
add("21 Similarity malformed source ID", "/releases/bad-id/similar", 400, [
    'pm.test("ID validation", () => pm.expect(body.error.code).to.eql("INVALID_ID"));'])
add("22 Similarity unknown parameter rejected", similar + "?unknown=x", 400)
add("23 Similarity is read-only", similar, 405, [
    'pm.test("Allow includes GET", () => pm.expect(pm.response.headers.get("Allow")).to.include("GET"));'], method="POST")

collection = {
    "info": {"name": "COM661 Vinyl API - Stage 1 Read Queries",
             "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
             "description": "23 ordered catalogue/recommendation requests, including one unsupported-method probe that must return 405. Run sequentially to discover IDs. This stage never changes the database. Generation is not execution evidence."},
    "variable": [{"key": "base_url", "value": "http://127.0.0.1:5001"}] + [
        {"key": key, "value": ""} for key in ["release_id", "other_release_id", "track_id", "comment_id", "first_page_ids", "genre_query", "title_query", "similar_first_ids"]],
    "event": [{"listen": "test", "script": {"type": "text/javascript", "exec": [
        'pm.test("Response is JSON", () => pm.expect(pm.response.headers.get("Content-Type")).to.include("application/json"));',
        'function inspect(value) { if (!value || typeof value !== "object") return; Object.keys(value).forEach(key => { pm.expect(["password", "password_hash", "seed_namespace"]).not.to.include(key); inspect(value[key]); }); }',
        'pm.test("No private fields in response", () => inspect(pm.response.json()));'
    ]}}],
    "item": items,
}
if __name__ == "__main__":
    destination = ROOT / "postman/read_stage.postman_collection.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(collection, indent=2) + "\n", encoding="utf-8")
    print(f"Created Postman collection with {len(items)} requests. Not executed by Postman.")
