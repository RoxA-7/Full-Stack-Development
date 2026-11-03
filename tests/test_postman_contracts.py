"""Offline checks for documented collections and redacted real examples."""
import json
from pathlib import Path
import re

from dev.document_postman import RELEASE, contract, route_key, walk
from dev.run_review_validation import redact_run
from vinyl_api import create_app
from vinyl_api.filters import RELEASE_FILTER_PARAMETERS

ROOT = Path(__file__).resolve().parents[1]


def collection(name):
    return json.loads((ROOT / "postman" / name).read_text(encoding="utf-8"))


def test_combined_preserves_shared_stage_assertions():
    suite = collection("COM661_Vinyl_Record_Discussion_API.postman_collection.json")
    assert len(suite["item"]) == 4
    assert all(folder.get("event") for folder in suite["item"])
    assert len(list(walk(suite["item"]))) == 94


def test_every_suite_request_has_documentation_and_real_response():
    suite = collection("COM661_Vinyl_Record_Discussion_API.postman_collection.json")
    for item in walk(suite["item"]):
        assert "Access:" in item["request"]["description"]
        assert item.get("response")
        response = item["response"][0]
        assert response["code"] in {200, 201, 204, 400, 401, 403, 404, 405, 409}
        if response["code"] == 204:
            assert response["body"] == ""
        else:
            json.loads(response["body"])


def test_documentation_operations_equal_live_routes():
    docs = collection("COM661_Vinyl_API_Documentation.postman_collection.json")
    app = create_app()
    expected = set()
    for rule in app.url_map.iter_rules():
        path = str(rule).replace("<release_id>", "{release_id}").replace("<track_id>", "{track_id}").replace("<comment_id>", "{comment_id}")
        for method in rule.methods - {"OPTIONS", "HEAD"}:
            expected.add((method, path))
    assert {route_key(i["request"]) for i in docs["item"]} == expected
    assert len(docs["item"]) == 25
    assert all(not i.get("event") for i in docs["item"])


def test_release_parameter_documentation_matches_implementation():
    assert set(RELEASE) == RELEASE_FILTER_PARAMETERS
    assert contract("GET", "/api/v1/stats/genres")["parameters"].keys() == set(RELEASE) | {"page", "per_page", "sort", "direction"}
    assert "include_demo" not in contract("GET", "/api/v1/stats/genres")["parameters"]
    assert "include_demo" in contract("GET", "/api/v1/stats/comment-activity")["parameters"]


def test_recommendation_contract_covers_live_parameters_and_no_write_permission():
    from vinyl_api.recommendations import PARAMETERS
    result = contract("GET", "/api/v1/releases/{release_id}/similar")
    assert set(result["parameters"]) == PARAMETERS
    assert "Public" in result["permission"] and "score" in result["sorts"]
    assert "405" in contract("POST", "/api/v1/releases/{release_id}/similar")["body"]


def test_put_contract_documents_full_replacement_and_admin_access():
    result = contract("PUT", "/api/v1/releases/{release_id}")
    assert "administrator" in result["permission"]
    assert "ALL nine fields" in result["body"] and "no-op" in result["body"]
    assert "404" in result["body"] and "tracks/comments" in result["body"]


def test_unsupported_statistics_write_is_not_documented_as_admin_create():
    result = contract("POST", "/api/v1/stats/genres")
    assert "405" in result["body"]
    assert "Public" in result["permission"]


def test_redaction_handles_list_and_login_response_bodies():
    secret = "temporary-token-for-test-only"
    token_body = json.dumps({"data": {"access_token": secret}})
    raw = {"run": {"executions": [
        {"response": {"stream": {"type": "Buffer", "data": list(b'{"data": []}')}}},
        {"response": {"stream": {"type": "Buffer", "data": list(token_body.encode())}}},
    ]}, "environment": {"values": [{"key": "admin_password", "value": "private-test-password"}]},
        "request": {"body": {"raw": '{"password": "random-test-run-password"}'}}}
    clean = redact_run(raw, [])
    assert secret not in json.dumps(clean)
    assert "private-test-password" not in json.dumps(clean)
    assert "random-test-run-password" not in json.dumps(clean)
    stream = clean["run"]["executions"][1]["response"]["stream"]["data"]
    assert secret not in bytes(stream).decode()
    assert "REDACTED_LOCAL_SECRET" in bytes(stream).decode()


def test_safe_template_contains_no_populated_password():
    template = json.loads((ROOT / "postman/environments/cw1_vinyl.local_environment.TEMPLATE.json").read_text())
    values = {v["key"]: v["value"] for v in template["values"]}
    assert values["admin_username"] == "review_admin"
    assert values["admin_password"] == "<PASTE_PASSWORD_HERE>"
    assert values["base_url"] == "http://127.0.0.1:5002"


def test_published_examples_have_no_jwt_or_plaintext_password():
    docs = collection("COM661_Vinyl_API_Documentation.postman_collection.json")
    for item in docs["item"]:
        for response in item["response"]:
            assert not re.search(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", response["body"])
            if response["body"]:
                parsed = json.loads(response["body"])
                assert "password" not in parsed
