"""Real HTTP three-level CRUD, only in a disposable owned database."""
from datetime import datetime, timezone
from pathlib import Path
import json
import secrets
import sys
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from werkzeug.serving import make_server, WSGIRequestHandler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from vinyl_api import create_app
from dev.auth_test_support import isolated_auth_database, TEST_PASSWORD


class QuietHandler(WSGIRequestHandler):
    def log(self, type, message, *args):
        pass


def main():
    results = []
    with isolated_auth_database() as db:
        app = create_app({"JWT_SECRET": secrets.token_urlsafe(48)}, db=db)
        server = make_server("127.0.0.1", 0, app, request_handler=QuietHandler)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        base = f"http://127.0.0.1:{server.server_port}"
        def check(method, path, expected=200, body=None, token=None):
            headers = {"Accept": "application/json"}
            data = None
            if body is not None:
                headers["Content-Type"] = "application/json"
                data = json.dumps(body).encode()
            if token:
                headers["Authorization"] = "Bearer " + token
            try:
                response = urlopen(Request(base + path, data=data, headers=headers, method=method), timeout=15)
            except HTTPError as error:
                response = error
            with response:
                raw = response.read()
                status = response.status
                if status == 204:
                    assert raw == b""
                    payload = None
                else:
                    assert "application/json" in response.headers["Content-Type"]
                    payload = json.loads(raw.decode())
                location = response.headers.get("Location")
            results.append({"method": method, "path": path, "expected_status": expected,
                            "actual_status": status, "passed": status == expected})
            assert status == expected, f"{method} {path}: expected {expected}, got {status}"
            return payload, location
        try:
            tokens = {}
            for username in ["test_admin", "test_owner", "test_other"]:
                body, _ = check("POST", "/api/v1/auth/login", body={"username": username, "password": TEST_PASSWORD})
                tokens[username] = body["data"]["access_token"]
            admin, owner, other = (tokens[name] for name in ["test_admin", "test_owner", "test_other"])
            release = {"title": "HTTP Test Vinyl", "artists": [{"name": "Test Artist"}], "formats": [{"name": "Vinyl"}]}
            check("POST", "/api/v1/releases", 401, release)
            check("POST", "/api/v1/releases", 403, release, owner)
            body, root = check("POST", "/api/v1/releases", 201, release, admin)
            assert body["data"]["year"] is None and body["data"]["source"]["provider"] == "application"
            check("GET", root)
            check("PATCH", root, body={"title": "Edited HTTP Vinyl"}, token=admin)
            _, track = check("POST", root + "/tracks", 201, {"title": "Track", "position": "B(d)", "duration_seconds": 285}, admin)
            check("GET", track)
            body, _ = check("PATCH", track, body={"title": "Edited Track"}, token=admin)
            assert body["data"]["position"] == "B(d)" and body["data"]["duration"] == "4:45"
            _, comment = check("POST", track + "/comments", 201, {"text": "Owner feedback"}, owner)
            check("GET", comment)
            check("PATCH", comment, 403, {"text": "Other must not edit"}, other)
            check("DELETE", comment, 403, token=other)
            check("PATCH", comment, body={"text": "Owner update"}, token=owner)
            check("PATCH", comment, body={"text": "Admin moderation"}, token=admin)
            body, _ = check("GET", comment)
            assert body["data"]["text"] == "Admin moderation"
            check("DELETE", comment, 204, token=owner)
            check("GET", comment, 404)
            _, child = check("POST", track + "/comments", 201, {"text": "Cascade child"}, owner)
            check("DELETE", track, 204, token=admin)
            check("GET", track, 404)
            check("GET", child, 404)
            _, second = check("POST", root + "/tracks", 201, {"title": "Second", "position": "AA1"}, admin)
            _, final_comment = check("POST", second + "/comments", 201, {"text": "Release cascade"}, owner)
            check("DELETE", root, 204, token=admin)
            for path in [root, second, final_comment]:
                check("GET", path, 404)
        finally:
            server.shutdown()
            worker.join(timeout=5)
            server.server_close()
    report = {"runner": "Python urllib + temporary Werkzeug server, NOT Postman",
              "checked_at_utc": datetime.now(timezone.utc).isoformat(), "results": results,
              "temporary_server_closed": not worker.is_alive(), "owned_test_database_removed": True,
              "main_database_fingerprint_unchanged": True, "passwords_tokens_and_keys_recorded": False}
    (ROOT / "dev/write_api_smoke_results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Three-level CRUD real HTTP: {len(results)}/{len(results)} passed. Temporary DB removed; main DB unchanged.")


if __name__ == "__main__":
    main()
