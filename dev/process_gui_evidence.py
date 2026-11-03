"""Record actual desktop screenshots and correlate the owned HTTP server log.

This is NOT a fabricated Postman Runner JSON export. The installed Postman plan
requires an upgrade to export runs; screenshots plus the separately identified
HTTP log and Newman JSON are used instead. No subscription action is performed.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dev.document_postman import raw_url, route_key, walk


def main():
    source = ROOT / "postman/COM661_Vinyl_Record_Discussion_API.postman_collection.json"
    collection = json.loads(source.read_text(encoding="utf-8"))
    items = list(walk(collection["item"]))
    session = json.loads((ROOT / ".secrets/gui_review/session.local.json").read_text())
    fingerprint = hashlib.sha256(source.read_bytes()).hexdigest()
    if session["collection_sha256"] != fingerprint:
        raise RuntimeError("Collection changed during GUI session")
    log = (ROOT / "dev/logs/gui_review.stderr.local.log").read_text(encoding="utf-8", errors="replace")
    records = []
    for match in re.finditer(r'\[([^\]]+)\] "(GET|POST|PUT|PATCH|DELETE) ([^ ]+) HTTP/1\.[01]" (\d{3})', log):
        timestamp, method, path, code = match.groups()
        records.append({"server_local_time": timestamp, "method": method, "path": path, "status": int(code)})
    def agrees(item, record):
        request = item["request"]
        if route_key(request) != route_key({"method": record["method"], "url": record["path"]}):
            return False
        expected = parse_qs(raw_url(request).split("?", 1)[1] if "?" in raw_url(request) else "")
        actual = parse_qs(urlsplit(record["path"]).query)
        if set(expected) != set(actual):
            return False
        for key, values in expected.items():
            if all("{{" not in value for value in values) and values != actual[key]:
                return False
        scripts = "\n".join(line for event in item.get("event", []) for line in event.get("script", {}).get("exec", []))
        status = re.search(r"HTTP (\d{3})", scripts)
        return bool(status) and int(status.group(1)) == record["status"]
    matched = None
    for start in range(len(records)-len(items)+1):
        window = records[start:start+len(items)]
        if all(agrees(item, record) for item, record in zip(items, window)):
            matched = window
    if matched is None:
        raise RuntimeError("The owned server log does not contain the full current request sequence")
    screenshot = ROOT / "docs/evidence/postman_runner_current.png"
    setup = ROOT / "docs/evidence/postman_runner_current_setup.png"
    if not screenshot.exists() or not setup.exists():
        raise RuntimeError("Actual GUI result/setup screenshots are required")
    # Counts below are transcribed from the actual inspected desktop result,
    # not calculated by pretending that the HTTP log contains assertions.
    summary = {"executed_at_utc": datetime.now(timezone.utc).isoformat(),
               "collection": collection["info"]["name"], "requests": len(matched),
               "passed": 358, "failed": 0, "assertion_count_source": "Inspected actual Postman GUI: All 358, Passed 358, Failed 0, Errors 0",
               "source_requests_match": True, "collection_sha256": fingerprint,
               "screenshot_sha256": hashlib.sha256(screenshot.read_bytes()).hexdigest(),
               "setup_screenshot_sha256": hashlib.sha256(setup.read_bytes()).hexdigest(),
               "evidence_kind": "Real desktop screenshots plus independently correlated owned HTTP server log",
               "native_gui_json_export": False,
               "export_limitation": "Installed Postman plan requires paid upgrade for run JSON export; no purchase/bypass attempted",
               "http_scope": "Complete current request sequence, HTTP statuses, query keys and non-variable query values match; request bodies/passwords never logged",
               "database": session["database"]}
    output = ROOT / "dev/cw1_review"
    (output / "gui_run_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (output / "gui_http_validation.json").write_text(json.dumps({"kind": "Owned server access-log correlation, NOT a native Postman export", "matched_requests": matched}, indent=2), encoding="utf-8")
    print("Actual GUI screenshots recorded; complete", len(matched), "request HTTP sequence matched. No native GUI export was fabricated.")


if __name__ == "__main__":
    main()
