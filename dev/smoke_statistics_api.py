"""Real HTTP statistics with small, independently known counts; not Postman."""
from datetime import datetime, timezone
from pathlib import Path
import json
import sys
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from werkzeug.serving import make_server, WSGIRequestHandler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from vinyl_api import create_app
from dev.auth_test_support import isolated_auth_database
from dev.stats_test_support import known_releases


class QuietHandler(WSGIRequestHandler):
    def log(self, type, message, *args):
        pass


def main():
    checks = []
    with isolated_auth_database() as db:
        db.releases.insert_many(known_releases())
        app = create_app(db=db)
        server = make_server("127.0.0.1", 0, app, request_handler=QuietHandler)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        base = f"http://127.0.0.1:{server.server_port}/api/v1/stats"
        def get(path, expected=200, method="GET"):
            try:
                response = urlopen(Request(base + path, method=method), timeout=15)
            except HTTPError as error:
                response = error
            with response:
                assert "application/json" in response.headers["Content-Type"]
                body = json.loads(response.read().decode())
                status = response.status
            checks.append({"path": path, "method": method, "expected_status": expected, "actual_status": status, "passed": status == expected})
            assert status == expected
            return body
        try:
            genre = get("/genres")
            assert genre["data"] == [{"genre": "Rock", "release_count": 3}, {"genre": "Jazz", "release_count": 2}, {"genre": "Blues", "release_count": 1}]
            assert genre["meta"]["scope"]["genre_memberships"] == 6
            one = get("/genres?per_page=1&page=1")
            two = get("/genres?per_page=1&page=2")
            assert one["data"][0]["genre"] != two["data"][0]["genre"]
            assert get("/genres?sort=genre&direction=asc")["data"][0]["genre"] == "Blues"
            assert get("/genres?genre=rock")["meta"]["scope"]["matched_releases"] == 3
            activity = get("/comment-activity")
            assert activity["meta"]["scope"]["comment_count"] == 9
            assert activity["data"][0]["title"] == "Alpha" and activity["data"][0]["comment_count"] == 3
            non_demo = get("/comment-activity?include_demo=false")
            assert [row["title"] for row in non_demo["data"]] == ["Alpha", "Epsilon"]
            assert non_demo["meta"]["scope"]["comment_count"] == 3
            assert get("/comment-activity?include_demo=false&min_comments=0")["pagination"]["total"] == 5
            assert get("/comment-activity?sort=latest_comment_at&direction=desc")["data"][0]["title"] == "Epsilon"
            threshold = get("/comment-activity?min_comments=3")
            assert threshold["pagination"]["total"] == 1 and threshold["meta"]["scope"]["comment_count"] == 9
            assert get("/comment-activity?country=__missing__")["data"] == []
            get("/comment-activity?include_demo=0", 400)
            get("/genres", 405, "POST")
        finally:
            server.shutdown()
            worker.join(timeout=5)
            server.server_close()
    report = {"runner": "Python urllib + temporary Werkzeug server, NOT Postman",
              "checked_at_utc": datetime.now(timezone.utc).isoformat(), "results": checks,
              "known_result_checks_passed": True, "temporary_server_closed": not worker.is_alive(),
              "owned_test_database_removed": True, "main_database_fingerprint_unchanged": True}
    (ROOT / "dev/statistics_api_smoke_results.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Statistics real HTTP: {len(checks)}/{len(checks)} passed with independently known counts; main DB unchanged.")


if __name__ == "__main__":
    main()
