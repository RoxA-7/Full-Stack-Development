"""Generate a read-only statistics collection; generation is NOT Runner evidence."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "{{base_url}}/api/v1"
items = []


def add(name, path, tests=(), status=200, method="GET"):
    items.append({"name": name, "request": {"method": method, "url": BASE + path,
                  "header": [{"key": "Accept", "value": "application/json"}]},
                  "event": [{"listen": "test", "script": {"type": "text/javascript", "exec": [
                      f'pm.test("HTTP {status}", () => pm.response.to.have.status({status}));',
                      'const body = pm.response.json();', *tests]}}]})


add("01 Discover current release count", "/releases?per_page=1", [
    'pm.collectionVariables.set("stats_release_total", body.pagination.total);'])
add("02 Genre counts and overlapping membership totals", "/stats/genres?per_page=100", [
    'pm.test("Scope matches catalogue", () => pm.expect(body.meta.scope.matched_releases).to.eql(Number(pm.collectionVariables.get("stats_release_total"))));',
    'pm.test("Positive per-genre edition counts", () => body.data.forEach(x => { pm.expect(x.genre).to.be.a("string"); pm.expect(x.release_count).to.be.above(0); }));',
    'const sum = body.data.reduce((total, x) => total + x.release_count, 0);',
    'pm.test("Membership totals account for paging", () => { if (!body.pagination.has_next) pm.expect(sum).to.eql(body.meta.scope.genre_memberships); else pm.expect(sum).to.be.at.most(body.meta.scope.genre_memberships); });',
    'pm.collectionVariables.set("stats_genre_query", encodeURIComponent(body.data.length ? body.data[0].genre : "__missing__"));'])
add("03 Genre first page", "/stats/genres?sort=genre&direction=asc&per_page=1&page=1", [
    'pm.collectionVariables.set("stats_first_genre", body.data.length ? body.data[0].genre : "");'])
add("04 Genre second page", "/stats/genres?sort=genre&direction=asc&per_page=1&page=2", [
    'pm.test("No overlap across pages", () => body.data.forEach(x => pm.expect(x.genre).not.to.eql(pm.collectionVariables.get("stats_first_genre"))));'])
add("05 Genre-filtered release scope", "/stats/genres?genre={{stats_genre_query}}&per_page=100", [
    'pm.test("Filtered scope bounded by full catalogue", () => pm.expect(body.meta.scope.matched_releases).to.be.at.most(Number(pm.collectionVariables.get("stats_release_total"))));',
    'pm.test("Every category count is bounded by matched releases", () => body.data.forEach(x => pm.expect(x.release_count).to.be.at.most(body.meta.scope.matched_releases)));'])
add("06 Discussion activity and provenance", "/stats/comment-activity?per_page=100", [
    'pm.test("Comment provenance sums exactly", () => { const s = body.meta.scope; pm.expect(s.comment_count).to.eql(s.demo_comment_count + s.api_comment_count + s.unlabelled_comment_count); body.data.forEach(x => pm.expect(x.comment_count).to.eql(x.demo_comment_count + x.api_comment_count + x.unlabelled_comment_count)); });',
    'pm.test("Stable count-descending ranking", () => { for (let i=1; i<body.data.length; i++) { const a=body.data[i-1], b=body.data[i]; pm.expect(a.comment_count).to.be.at.least(b.comment_count); if (a.comment_count === b.comment_count) pm.expect(a.id < b.id).to.eql(true); } });',
    'pm.test("No implied real-market popularity", () => pm.expect(body.meta.interpretation).to.include("not market popularity"));'])
add("07 Exclude demos, include quiet releases", "/stats/comment-activity?include_demo=false&min_comments=0&per_page=100", [
    'pm.test("Quiet releases retained", () => pm.expect(body.pagination.total).to.eql(Number(pm.collectionVariables.get("stats_release_total"))));',
    'pm.test("Only explicit non-demo flags counted", () => { pm.expect(body.meta.include_demo).to.eql(false); pm.expect(body.meta.scope.demo_comment_count).to.eql(0); pm.expect(body.meta.scope.unlabelled_comment_count).to.eql(0); body.data.forEach(x => { pm.expect(x.demo_comment_count).to.eql(0); pm.expect(x.unlabelled_comment_count).to.eql(0); pm.expect(x.comment_count).to.eql(x.api_comment_count); }); });'])
add("08 Discover UK/year filtered count", "/releases?country=UK&year_min=1990&year_max=2000&per_page=1", [
    'pm.collectionVariables.set("stats_filtered_total", body.pagination.total);'])
add("09 Compound-filtered activity", "/stats/comment-activity?country=UK&year_min=1990&year_max=2000", [
    'pm.test("Catalogue and statistics filters agree", () => pm.expect(body.meta.scope.matched_releases).to.eql(Number(pm.collectionVariables.get("stats_filtered_total"))));',
    'pm.test("Rows meet compound filter", () => body.data.forEach(x => { pm.expect(x.country.toLowerCase()).to.eql("uk"); pm.expect(x.year).to.be.within(1990,2000); }));'])
add("10 Invalid demo switch", "/stats/comment-activity?include_demo=0", [
    'pm.test("Query validation", () => pm.expect(body.error.code).to.eql("INVALID_QUERY"));'], 400)
add("11 Invalid threshold", "/stats/comment-activity?min_comments=-1", status=400)
add("12 Unknown genre parameter rejected", "/stats/genres?include_demo=false", status=400)
add("13 Statistics do not accept writes", "/stats/genres", status=405, method="POST")

collection = {
    "info": {"name": "COM661 Vinyl API - Stage 4 Read-only Statistics",
             "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
             "description": "13 ordered requests. No credentials or writes; the POST probe must return 405. Counts describe editions and local discussion only. Do not change the dataset concurrently during the run. Generated, not executed in Postman."},
    "variable": [{"key": "base_url", "value": "http://127.0.0.1:5001"}] + [{"key": key, "value": ""} for key in ["stats_release_total", "stats_first_genre", "stats_genre_query", "stats_filtered_total"]],
    "event": [{"listen": "test", "script": {"type": "text/javascript", "exec": [
        'pm.test("JSON response", () => pm.expect(pm.response.headers.get("Content-Type")).to.include("application/json"));',
        'function inspect(value) { if (!value || typeof value !== "object") return; Object.keys(value).forEach(key => { pm.expect(["password", "password_hash", "seed_namespace", "_api_revision", "created_by", "updated_by"]).not.to.include(key); inspect(value[key]); }); }',
        'pm.test("No private fields", () => inspect(pm.response.json()));'
    ]}}], "item": items,
}

if __name__ == "__main__":
    destination = ROOT / "postman/statistics_stage.postman_collection.json"
    destination.write_text(json.dumps(collection, indent=2) + "\n", encoding="utf-8")
    print(f"Created statistics collection: {len(items)} requests. NOT executed by Postman.")
