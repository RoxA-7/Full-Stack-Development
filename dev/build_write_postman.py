"""Generate three-level CRUD Postman tests, not execution evidence."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "{{base_url}}/api/v1"
items = []


def add(name, method, path, status=200, body=None, token=None, tests=()):
    headers = [{"key": "Accept", "value": "application/json"}]
    if token:
        headers.append({"key": "Authorization", "value": "Bearer {{" + token + "}}"})
    req = {"method": method, "url": BASE + path, "header": headers}
    if body is not None:
        headers.append({"key": "Content-Type", "value": "application/json"})
        req["body"] = {"mode": "raw", "raw": json.dumps(body), "options": {"raw": {"language": "json"}}}
    script = [f'pm.test("HTTP {status}", () => pm.response.to.have.status({status}));']
    if status == 204:
        script.append('pm.test("204 has no body", () => pm.expect(pm.response.text()).to.eql(""));')
    else:
        script.extend(['const body = pm.response.json();', *tests])
    items.append({"name": name, "request": req, "event": [{"listen": "test", "script": {"type": "text/javascript", "exec": script}}]})


release = {"title": "POSTMAN_CRUD_{{run_id}}", "artists": [{"name": "Postman Test Artist"}],
           "formats": [{"name": "Vinyl"}], "year": 2020, "genres": ["Electronic"]}
root = "/releases/{{created_release_id}}"
track = root + "/tracks/{{created_track_id}}"
comment = track + "/comments/{{created_comment_id}}"

add("01 Login administrator (private environment required)", "POST", "/auth/login", body={"username": "{{admin_username}}", "password": "{{admin_password}}"}, tests=[
    'pm.test("Admin identity", () => pm.expect(body.data.user.role).to.eql("admin"));',
    'pm.collectionVariables.set("admin_token", body.data.access_token);'])
items[0]["event"].insert(0, {"listen": "prerequest", "script": {"type": "text/javascript", "exec": [
    'const id = pm.variables.replaceIn("{{$guid}}").replace(/-/g, "").slice(0, 12);',
    'pm.collectionVariables.set("run_id", id);',
    'pm.collectionVariables.set("owner_username", "pm_owner_" + id);',
    'pm.collectionVariables.set("other_username", "pm_other_" + id);',
    'pm.collectionVariables.set("run_password", "PM!" + pm.variables.replaceIn("{{$guid}}"));',
    'for (const name of ["created_release_id", "created_track_id", "created_comment_id", "cascade_comment_id", "admin_token", "owner_token", "other_token"]) pm.collectionVariables.set(name, "");'
]}})
for number, role in [("02", "owner"), ("04", "other")]:
    credentials = {"username": "{{" + role + "_username}}", "password": "{{run_password}}"}
    add(number + " Register " + role, "POST", "/auth/register", 201, body=credentials)
    add(str(int(number) + 1).zfill(2) + " Login " + role, "POST", "/auth/login", body=credentials, tests=[
        'pm.collectionVariables.set("' + role + '_token", body.data.access_token);'])
add("06 Anonymous create denied", "POST", "/releases", 401, body=release)
add("07 Ordinary metadata create denied", "POST", "/releases", 403, body=release, token="owner_token")
add("08 Create independent test release", "POST", "/releases", 201, body=release, token="admin_token", tests=[
    'pm.test("Not a Discogs source record", () => { pm.expect(body.data.source.provider).to.eql("application"); pm.expect(body.data.discogs_release_id).to.eql(null); });',
    'pm.collectionVariables.set("created_release_id", body.data.id);'])
add("09 Read created release", "GET", root, tests=['pm.test("Created title", () => pm.expect(body.data.title).to.eql("POSTMAN_CRUD_" + pm.collectionVariables.get("run_id")));'])
add("10 Partial release update", "PATCH", root, body={"title": "POSTMAN_EDITED_{{run_id}}"}, token="admin_token")
add("11 Verify release update persistence", "GET", root, tests=['pm.test("Title changed, year retained", () => { pm.expect(body.data.title).to.eql("POSTMAN_EDITED_" + pm.collectionVariables.get("run_id")); pm.expect(body.data.year).to.eql(2020); });'])
add("12 Create track", "POST", root + "/tracks", 201, body={"title": "Test Track", "position": "B(d)", "duration_seconds": 285}, token="admin_token", tests=['pm.collectionVariables.set("created_track_id", body.data.id);'])
add("13 Partial track update", "PATCH", track, body={"title": "Edited Test Track"}, token="admin_token")
add("14 Verify track update persistence", "GET", track, tests=['pm.test("Title changed, side/duration retained", () => { pm.expect(body.data.title).to.eql("Edited Test Track"); pm.expect(body.data.position).to.eql("B(d)"); pm.expect(body.data.duration).to.eql("4:45"); });'])
add("15 Owner creates comment", "POST", track + "/comments", 201, body={"text": "[API TEST] Owner feedback"}, token="owner_token", tests=['pm.collectionVariables.set("created_comment_id", body.data.id);', 'pm.test("Actor assigned by server", () => pm.expect(body.data.username).to.eql(pm.collectionVariables.get("owner_username")));'])
# PUT replaces the full writable metadata while preserving the separately managed tree.
replacement = {"title": "POSTMAN_REPLACED_{{run_id}}", "artists": [{"name": "Replacement Artist"}],
               "formats": [{"name": "Vinyl"}], "year": None, "released": None,
               "country": None, "genres": ["Rock"], "styles": [], "labels": []}
add("15a Anonymous PUT denied", "PUT", root, 401, body=replacement)
add("15b Ordinary user PUT denied", "PUT", root, 403, body=replacement, token="owner_token")
add("15c Incomplete PUT rejected", "PUT", root, 400, body={"title": "Not complete"}, token="admin_token")
add("15d Replace complete release metadata", "PUT", root, body=replacement, token="admin_token", tests=[
    'pm.test("Complete metadata replaced; source and children kept", () => { pm.expect(body.data.title).to.eql("POSTMAN_REPLACED_" + pm.collectionVariables.get("run_id")); pm.expect(body.data.year).to.eql(null); pm.expect(body.data.genres).to.eql(["Rock"]); pm.expect(body.data.track_count).to.eql(1); pm.expect(body.data.source.provider).to.eql("application"); });',
    'pm.test("PUT response is not cached", () => pm.expect(pm.response.headers.get("Cache-Control")).to.eql("no-store"));',
    'pm.collectionVariables.set("put_response", JSON.stringify(body.data));'])
add("15e Repeat identical PUT is a no-op", "PUT", root, body=replacement, token="admin_token", tests=[
    'pm.test("Idempotent replay including timestamps", () => pm.expect(body.data).to.deep.eql(JSON.parse(pm.collectionVariables.get("put_response"))));'])
add("15f Read PUT persistence", "GET", root, tests=[
    'pm.test("Full replacement persisted", () => pm.expect(body.data).to.deep.eql(JSON.parse(pm.collectionVariables.get("put_response"))));'])
add("15g PUT preserves track and comment", "GET", track, tests=[
    'pm.test("Existing subtree preserved", () => { pm.expect(body.data.title).to.eql("Edited Test Track"); pm.expect(body.data.comment_count).to.eql(1); });'])
add("15h PUT source overposting rejected", "PUT", root, 400, body={**replacement, "source": {"provider": "spoof"}}, token="admin_token")
add("16 Other user cannot edit comment", "PATCH", comment, 403, body={"text": "Must not edit"}, token="other_token")
add("17 Other user cannot delete comment", "DELETE", comment, 403, token="other_token")
add("18 Owner edits comment", "PATCH", comment, body={"text": "[API TEST] Updated owner feedback"}, token="owner_token")
add("19 Verify comment persistence", "GET", comment, tests=['pm.test("Text persisted", () => pm.expect(body.data.text).to.eql("[API TEST] Updated owner feedback"));'])
add("20 Admin moderates comment", "PATCH", comment, body={"text": "[API TEST] Admin moderation"}, token="admin_token")
add("21 Owner deletes comment", "DELETE", comment, 204, token="owner_token")
add("22 Comment is absent", "GET", comment, 404)
add("23 Create child for track cascade", "POST", track + "/comments", 201, body={"text": "[API TEST] Cascade"}, token="owner_token", tests=['pm.collectionVariables.set("cascade_comment_id", body.data.id);'])
add("24 Delete track with comments", "DELETE", track, 204, token="admin_token")
add("25 Cascade child is absent", "GET", track + "/comments/{{cascade_comment_id}}", 404)
add("26 Create track for release cascade", "POST", root + "/tracks", 201, body={"title": "Cascade Track", "position": "AA1"}, token="admin_token", tests=['pm.collectionVariables.set("created_track_id", body.data.id);'])
add("27 Create release cascade child", "POST", track + "/comments", 201, body={"text": "[API TEST] Release cascade"}, token="owner_token", tests=['pm.collectionVariables.set("created_comment_id", body.data.id);'])
add("28 Delete ONLY this created release", "DELETE", root, 204, token="admin_token")
add("29 Release is absent", "GET", root, 404)
add("30 Track is absent", "GET", track, 404)
add("31 Nested comment is absent", "GET", comment, 404)
for number, role in [("32", "owner"), ("33", "other"), ("34", "admin")]:
    add(number + " Logout " + role, "POST", "/auth/logout", token=role + "_token")

collection = {
    "info": {"name": "COM661 Vinyl API - Stage 3 Protected CRUD",
             "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
             "description": "Prepared, NOT executed. Supply private admin_password environment. Creates two ordinary accounts (remain) and one fresh test release (cascade-deleted). Never substitute original dataset IDs into created_* variables. Interrupted runs may leave test records; no blanket database reset."},
    "variable": [{"key": "base_url", "value": "http://127.0.0.1:5001"}, {"key": "admin_username", "value": "demo_admin"}] + [
        {"key": name, "value": ""} for name in ["admin_password", "run_id", "run_password", "owner_username", "other_username", "admin_token", "owner_token", "other_token", "created_release_id", "created_track_id", "created_comment_id", "cascade_comment_id", "put_response"]],
    "event": [{"listen": "test", "script": {"type": "text/javascript", "exec": [
        'if (pm.response.code !== 204) { pm.test("JSON response", () => pm.expect(pm.response.headers.get("Content-Type")).to.include("application/json")); pm.test("No private fields", () => inspect(pm.response.json())); }',
        'function inspect(value) { if (!value || typeof value !== "object") return; Object.keys(value).forEach(key => { pm.expect(["password", "password_hash", "seed_namespace", "_api_revision", "created_by", "updated_by"]).not.to.include(key); inspect(value[key]); }); }'
    ]}}],
    "item": items,
}
if __name__ == "__main__":
    path = ROOT / "postman/write_stage.postman_collection.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(collection, indent=2) + "\n", encoding="utf-8")
    print(f"Created protected CRUD Postman collection: {len(items)} requests. NOT executed.")
