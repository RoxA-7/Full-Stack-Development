"""Generate authentication collection; generation is not Postman execution."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
BASE = "{{base_url}}/api/v1/auth"


def item(name, method, path, status, *, body=None, token=None, tests=()):
    headers = [{"key": "Accept", "value": "application/json"}]
    if token:
        headers.append({"key": "Authorization", "value": "Bearer {{" + token + "}}"})
    request = {"method": method, "url": BASE + path, "header": headers}
    if body is not None:
        headers.append({"key": "Content-Type", "value": "application/json"})
        request["body"] = {"mode": "raw", "raw": json.dumps(body), "options": {"raw": {"language": "json"}}}
    return {"name": name, "request": request, "event": [{"listen": "test", "script": {"type": "text/javascript", "exec": [
        f'pm.test("HTTP {status}", () => pm.response.to.have.status({status}));',
        'const body = pm.response.json();', *tests]}}]}


user = {"username": "{{run_username}}", "password": "{{run_password}}"}
ordinary = [
    item("01 Missing authentication", "GET", "/me", 401),
    item("02 Reject administrator registration", "POST", "/register", 400, body={**user, "role": "admin"}),
    item("03 Register ordinary account", "POST", "/register", 201, body=user, tests=[
        'pm.test("Server assigns user role", () => pm.expect(body.data.user.role).to.eql("user"));']),
    item("04 Duplicate username", "POST", "/register", 409, body=user),
    item("05 Wrong password", "POST", "/login", 401, body={**user, "password": "wrong-password"}),
    item("06 Login", "POST", "/login", 200, body=user, tests=[
        'pm.collectionVariables.set("user_token", body.data.access_token);',
        'pm.test("JWT lifetime", () => pm.expect(body.data.expires_in).to.eql(3600));']),
    item("07 Second independent login", "POST", "/login", 200, body=user, tests=[
        'pm.collectionVariables.set("second_token", body.data.access_token);',
        'pm.test("Unique login token", () => pm.expect(body.data.access_token).not.to.eql(pm.collectionVariables.get("user_token")));']),
    item("08 Current user", "GET", "/me", 200, token="user_token", tests=[
        'pm.test("Expected identity", () => pm.expect(body.data.user.username).to.eql(pm.collectionVariables.get("run_username")));']),
    item("09 Normal user cannot access admin resource", "GET", "/admin-status", 403, token="user_token"),
    item("10 Logout first token", "POST", "/logout", 200, token="user_token"),
    item("11 Replay of logged-out token rejected", "GET", "/me", 401, token="user_token", tests=[
        'pm.test("Persistent revocation", () => pm.expect(body.error.code).to.eql("TOKEN_REVOKED"));']),
    item("12 Other token remains active", "GET", "/me", 200, token="second_token"),
    item("13 Logout second token", "POST", "/logout", 200, token="second_token"),
]
ordinary[0]["event"].insert(0, {"listen": "prerequest", "script": {"type": "text/javascript", "exec": [
    'const id = pm.variables.replaceIn("{{$guid}}").replace(/-/g, "");',
    'pm.collectionVariables.set("run_username", "postman_" + id.slice(0, 12));',
    'pm.collectionVariables.set("run_password", "PM!" + pm.variables.replaceIn("{{$guid}}"));',
    'pm.collectionVariables.unset("user_token"); pm.collectionVariables.unset("second_token");'
]}})
admin = [
    item("A1 Login existing demo administrator", "POST", "/login", 200,
         body={"username": "{{admin_username}}", "password": "{{admin_password}}"}, tests=[
             'pm.collectionVariables.set("admin_token", body.data.access_token);']),
    item("A2 Administrator resource allowed", "GET", "/admin-status", 200, token="admin_token", tests=[
        'pm.test("Administrator role", () => pm.expect(body.data.user.role).to.eql("admin"));']),
    item("A3 Logout administrator token", "POST", "/logout", 200, token="admin_token"),
]
collection = {
    "info": {"name": "COM661 Vinyl API - Stage 2 Authentication",
             "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
             "description": "Generated, not executed. Ordinary folder creates ONE new user; no delete-user endpoint exists yet. Optional administrator folder requires locally supplied admin_password. Never publish credentials, tokens or signing keys."},
    "variable": [{"key": "base_url", "value": "http://127.0.0.1:5001"}, {"key": "admin_username", "value": "demo_admin"}] + [
        {"key": key, "value": ""} for key in ["admin_password", "admin_token", "run_username", "run_password", "user_token", "second_token"]],
    "event": [{"listen": "test", "script": {"type": "text/javascript", "exec": [
        'pm.test("JSON response", () => pm.expect(pm.response.headers.get("Content-Type")).to.include("application/json"));',
        'pm.test("Auth responses not cached", () => pm.expect(pm.response.headers.get("Cache-Control")).to.eql("no-store"));',
        'function inspect(value) { if (!value || typeof value !== "object") return; Object.keys(value).forEach(key => { pm.expect(["password", "password_hash", "seed_namespace"]).not.to.include(key); inspect(value[key]); }); }',
        'pm.test("No password fields", () => inspect(pm.response.json()));'
    ]}}],
    "item": [{"name": "Ordinary authentication flow (13 requests)", "item": ordinary},
             {"name": "OPTIONAL administrator flow (supply private environment first)", "item": admin}],
}
if __name__ == "__main__":
    path = ROOT / "postman/auth_stage.postman_collection.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(collection, indent=2) + "\n", encoding="utf-8")
    print("Created auth Postman collection: 13 ordinary + 3 optional administrator requests. NOT executed.")
