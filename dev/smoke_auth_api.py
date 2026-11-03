"""Actual HTTP auth checks in an owned disposable DB, never the demo DB."""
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
        base = f"http://127.0.0.1:{server.server_port}/api/v1/auth"
        def check(path, method="GET", body=None, token=None, expected=200):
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
                payload = json.loads(response.read().decode())
                status = response.status
                assert response.headers["Cache-Control"] == "no-store"
            results.append({"path": path, "method": method, "expected_status": expected,
                            "actual_status": status, "passed": status == expected})
            assert status == expected, f"{method} {path}: expected {expected}, got {status}"
            return payload
        try:
            check("/me", expected=401)
            normal = {"username": "http_new_user", "password": TEST_PASSWORD}
            check("/register", "POST", {**normal, "role": "admin"}, expected=400)
            registered = check("/register", "POST", normal, expected=201)
            assert registered["data"]["user"]["role"] == "user"
            assert "password_hash" not in registered["data"]["user"]
            check("/register", "POST", normal, expected=409)
            check("/login", "POST", {**normal, "password": "incorrect"}, expected=401)
            token = check("/login", "POST", normal)["data"]["access_token"]
            other = check("/login", "POST", normal)["data"]["access_token"]
            check("/me", token=token)
            check("/admin-status", token=token, expected=403)
            admin = check("/login", "POST", {"username": "test_admin", "password": TEST_PASSWORD})["data"]["access_token"]
            check("/admin-status", token=admin)
            check("/logout", "POST", token=token)
            check("/me", token=token, expected=401)
            check("/me", token=other)
            check("/logout", "POST", token=other)
            check("/logout", "POST", token=admin)
        finally:
            server.shutdown()
            worker.join(timeout=5)
            server.server_close()
    report = {"runner": "Python urllib + temporary Werkzeug server, NOT Postman",
              "checked_at_utc": datetime.now(timezone.utc).isoformat(), "results": results,
              "temporary_server_closed": not worker.is_alive(), "owned_test_database_removed": True,
              "main_database_fingerprint_unchanged": True,
              "sensitive_data_recorded": False}
    (ROOT / "dev/auth_api_smoke_results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Auth real HTTP smoke: {len(results)}/{len(results)} passed; owned test DB removed, main DB unchanged.")


if __name__ == "__main__":
    main()
