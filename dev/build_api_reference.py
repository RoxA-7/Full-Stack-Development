"""Attach real, redacted responses and document every live API operation."""
import copy
import json
from pathlib import Path
import sys
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dev.document_postman import enrich_file, route_key, walk
from vinyl_api import create_app

SUITE = ROOT / "postman/COM661_Vinyl_Record_Discussion_API.postman_collection.json"
RUN = ROOT / "dev/cw1_review/newman_review_run.json"
DOCS = ROOT / "postman/COM661_Vinyl_API_Documentation.postman_collection.json"


def response_example(execution, original):
    response = execution["response"]
    stream = response.get("stream", {}).get("data", [])
    body = bytes(stream).decode("utf-8") if stream else ""
    try:
        body = json.dumps(json.loads(body), ensure_ascii=False, indent=2)
    except ValueError:
        pass
    return {"name": f"HTTP {response['code']} - {execution['item']['name']}",
            "originalRequest": copy.deepcopy(original), "status": response["status"], "code": response["code"],
            "_postman_previewlanguage": "json", "header": response.get("header", []), "cookie": [], "body": body}


def main(attach_suite=True):
    enrich_file(SUITE)
    suite = json.loads(SUITE.read_text(encoding="utf-8"))
    run = json.loads(RUN.read_text(encoding="utf-8"))
    executions = {e["item"]["name"]: e for e in run["run"]["executions"]}
    operations = {}
    for item in walk(suite["item"]):
        execution = executions[item["name"]]
        example = response_example(execution, item["request"])
        if attach_suite:
            item["response"] = [example]
        key = route_key(item["request"])
        operations.setdefault(key, []).append((item, example))
    routes = {(next(iter(r.methods - {"OPTIONS", "HEAD"})),
               str(r).replace("<release_id>", "{release_id}").replace("<track_id>", "{track_id}").replace("<comment_id>", "{comment_id}"))
              for r in create_app().url_map.iter_rules()}
    docs_items = []
    for method, path in sorted(routes):
        candidates = operations[(method, path)]
        item, _ = next((i, e) for i, e in candidates if 200 <= e["code"] < 300)
        documented = {"name": method + " " + path, "request": copy.deepcopy(item["request"]),
                      "response": []}
        # One real example per distinct status, rather than dozens of duplicate read tests.
        statuses = set()
        # Prefer a successful example as the published default; keep real errors too.
        for original, example in sorted(candidates, key=lambda pair: not 200 <= pair[1]["code"] < 300):
            if example["code"] not in statuses:
                documented["response"].append(example)
                statuses.add(example["code"])
        documented["request"]["description"] = documented["request"]["description"].replace(
            f"Purpose: {item['name']}.", f"Resource operation: {method} {path}.").replace("This test expects", "Normal success status is")
        docs_items.append(documented)
    docs = {"info": {"name": "COM661 Vinyl API - Final API Reference",
                     "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
                     "description": f"Reference for all {len(docs_items)} implemented operations, including explainable similar-release recommendations. Request descriptions list all accepted parameters, constraints, permissions and response rules. Saved examples come from actual Newman HTTP executions on an isolated imported database; local credentials and tokens are redacted. Use the Test Suite for automated runs. For manual CRUD, create your own release/track before setting created_* variables; never substitute source IDs into destructive requests. See docs/REVIEW_SETUP.md for safe local setup. PUT on a release replaces all nine writable metadata fields while preserving IDs, source and the separate track/comment subtree; PATCH remains a partial update."},
            "variable": copy.deepcopy(suite.get("variable", [])), "item": docs_items}
    # Postman renders empty collection variables as empty URL path components.
    # Populate public read IDs from actual responses, never guessed identifiers.
    samples = {}
    for name, execution in executions.items():
        if name.startswith(("Read 02 ", "Read 04 ", "Read 06 ")):
            payload = json.loads(bytes(execution["response"]["stream"]["data"]))["data"]
            if not payload:
                continue
            if name.startswith("Read 02 "):
                samples.update(release_id=payload[0]["id"], other_release_id=payload[1]["id"],
                               genre_query=quote(payload[0]["genres"][0], safe=""), title_query=quote(payload[0]["title"][:40], safe=""))
            elif name.startswith("Read 04 "):
                samples["track_id"] = payload[0]["id"]
            else:
                samples["comment_id"] = payload[0]["id"]
    for variable in docs["variable"]:
        if variable["key"] in samples:
            variable["value"] = samples[variable["key"]]
    # Retain the documentation collection identity when refreshing a published reference.
    if DOCS.exists():
        existing_info = json.loads(DOCS.read_text(encoding="utf-8")).get("info", {})
        existing_id = existing_info.get("_postman_id")
        if existing_id and existing_info.get("name") == docs["info"]["name"]:
            docs["info"]["_postman_id"] = existing_id
    DOCS.write_text(json.dumps(docs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if attach_suite:
        SUITE.write_text(json.dumps(suite, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Documentation collection: {len(docs_items)} operations, {sum(len(i['response']) for i in docs_items)} saved real examples")
    print(f"Test suite: {len(executions)} documented requests; samples attached={attach_suite}")


if __name__ == "__main__":
    main(attach_suite="--docs-only" not in sys.argv)
