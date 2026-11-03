"""Run real HTTP smoke checks on a temporary, OS-assigned localhost port.

Closes only the server it creates. No writes to MongoDB. Not a Postman run.
"""
from datetime import datetime, timezone
from pathlib import Path
import json
import sys
import threading
from urllib.error import HTTPError
from urllib.request import urlopen
from werkzeug.serving import make_server, WSGIRequestHandler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from vinyl_api import create_app


class QuietHandler(WSGIRequestHandler):
    def log(self, type, message, *args):
        pass


def main():
    app = create_app({"MONGO_URI": "mongodb://127.0.0.1:27017", "MONGO_DATABASE": "cw1_vinyl"})
    server = make_server("127.0.0.1", 0, app, request_handler=QuietHandler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    base = f"http://127.0.0.1:{server.server_port}"
    results = []

    def check(path, expected=200):
        try:
            response = urlopen(base + path, timeout=15)
        except HTTPError as error:
            response = error
        with response:
            body = json.loads(response.read().decode("utf-8"))
            actual = response.status
            assert "application/json" in response.headers["Content-Type"]
        results.append({"method": "GET", "path": path, "expected_status": expected,
                        "actual_status": actual, "passed": expected == actual})
        assert actual == expected, f"{path}: expected {expected}, got {actual}"
        return body

    try:
        check("/api/v1/health")
        listing = check("/api/v1/releases?per_page=2")
        # Assert the shape, not a hard-coded corpus size: the dataset has been
        # expanded (1,500 -> 10,000 releases) and must be able to grow again.
        assert listing["pagination"]["total"] > 0
        assert listing["pagination"]["per_page"] == 2
        assert len(listing["data"]) == 2
        first, other = listing["data"]
        release_path = "/api/v1/releases/" + first["id"]
        check(release_path)
        tracks = check(release_path + "/tracks?per_page=2")
        track_path = release_path + "/tracks/" + tracks["data"][0]["id"]
        check(track_path)
        comments = check(track_path + "/comments?per_page=1")
        check(track_path + "/comments/" + comments["data"][0]["id"])
        check("/api/v1/releases?page=2&per_page=2")
        check("/api/v1/releases?year_min=1990&year_max=2000&sort=year&direction=desc")
        check("/api/v1/releases/bad-id", 400)
        check("/api/v1/releases?per_page=101", 400)
        check("/api/v1/releases/000000000000000000000000", 404)
        check("/api/v1/releases/" + other["id"] + "/tracks/" + tracks["data"][0]["id"], 404)
        print(f"Real HTTP smoke: {len(results)}/{len(results)} passed on an OS-assigned port.")
    finally:
        server.shutdown()
        worker.join(timeout=5)
        server.server_close()
        app.extensions["mongo_client"].close()
        report = {"runner": "Python urllib + temporary Werkzeug HTTP server, NOT Postman",
                  "base_url": base, "checked_at_utc": datetime.now(timezone.utc).isoformat(),
                  "server_closed_after_test": not worker.is_alive(), "results": results}
        (ROOT / "dev/read_api_smoke_results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
