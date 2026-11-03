"""Prove that the candidate ZIPs restore/run independently, using native mongoimport.

Writes only to a new extraction directory and UUID-owned review database.
Never overwrites a database or changes the original submitted artifacts.
"""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import uuid
import zipfile

import requests
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dev.auth_test_support import main_database_fingerprint


def main():
    identity = uuid.uuid4().hex
    output = ROOT / "dev/cw1_review" / ("clean_restore_" + identity)
    code, data = output / "code", output / "database"
    code.mkdir(parents=True)
    data.mkdir()
    candidate = ROOT / "submission/candidate"
    for archive_path, destination in [(candidate / "CW1_API_Code.zip", code), (candidate / "CW1_MongoDB_JSON.zip", data)]:
        with zipfile.ZipFile(archive_path) as archive:
            if any(not (destination / n).resolve().is_relative_to(destination.resolve()) for n in archive.namelist()):
                raise ValueError("Unsafe archive path")
            archive.extractall(destination)
    importer = ROOT.parent / "全栈开发/.dev/tools/mongodb-database-tools-windows-x86_64-100.14.0/bin/mongoimport.exe"
    if not importer.is_file():
        raise RuntimeError("Existing native mongoimport is required")
    name = "cw1_vinyl_review_clean_" + identity
    env = dict(os.environ, PYTHONIOENCODING="utf-8", MONGO_DATABASE=name, JWT_SECRET=secrets.token_urlsafe(48))
    env.pop("PYTHONPATH", None)
    password = secrets.token_urlsafe(28)
    process = None
    checks = []
    log = (output / "http.local.log").open("w", encoding="utf-8")
    with MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=3000, tz_aware=True) as client:
        before = main_database_fingerprint(client)
        if name in client.list_database_names():
            raise RuntimeError("New review name already exists")
        db = client[name]
        db["_review_ownership"].insert_one({"_id": identity})
        try:
            empty_exports = []
            for path in sorted(data.glob("*.json")):
                # mongoexport correctly writes [] for empty collections, but
                # Database Tools 100.14.0 mongoimport rejects that empty array.
                # Keep it as export evidence; API creates revocations lazily.
                if json.loads(path.read_text(encoding="utf-8-sig")) == []:
                    empty_exports.append(path.stem)
                    continue
                command = [str(importer), "--uri=mongodb://127.0.0.1:27017", "--db="+name,
                           "--collection="+path.stem, "--file="+str(path), "--jsonArray", "--stopOnError"]
                result = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace")
                if result.returncode:
                    raise RuntimeError("Native import failed for " + path.name + ": " + result.stderr[-500:])
            assert db.releases.count_documents({}) == 10000
            checks.append("Native mongoimport restored every nonempty collection export; empty arrays preserved and intentionally skipped")
            # Import bootstrap from the extracted code, not from the source workspace.
            script = "from dev.bootstrap_admin import bootstrap_admin; from pymongo import MongoClient; import sys; c=MongoClient(); bootstrap_admin(c[sys.argv[1]], 'review_admin', sys.stdin.readline().strip())"
            result = subprocess.run([sys.executable, "-c", script, name], cwd=code, env=env, input=password+"\n",
                                    capture_output=True, encoding="utf-8")
            if result.returncode:
                raise RuntimeError("Extracted bootstrap failed: " + result.stderr[-500:])
            checks.append("Extracted bootstrap created a reviewer-selected admin")
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0)); port = sock.getsockname()[1]
            process = subprocess.Popen([sys.executable, "app.py", "--port", str(port)], cwd=code, env=env, stdout=log, stderr=log)
            base = f"http://127.0.0.1:{port}/api/v1"
            for _ in range(60):
                if process.poll() is not None:
                    raise RuntimeError("Extracted API exited during startup")
                try:
                    if requests.get(base+"/health", timeout=1).status_code == 200:
                        break
                except requests.RequestException:
                    pass
                time.sleep(0.2)
            else:
                raise RuntimeError("Extracted API health unavailable")
            catalogue = requests.get(base+"/releases?per_page=2", timeout=10).json()
            assert catalogue["pagination"]["total"] == 10000
            source_id = catalogue["data"][0]["id"]
            similar = requests.get(base+"/releases/"+source_id+"/similar?per_page=2&min_score=1", timeout=10)
            assert similar.status_code == 200
            for row in similar.json()["data"]:
                assert row["id"] != source_id and row["score"] == len(row["reasons"]["genres"]) + 2*len(row["reasons"]["styles"])
            checks.append("Extracted API read 10,000 releases and returned independently reconstructible recommendation reasons without its source")
            auth = requests.post(base+"/auth/login", json={"username": "review_admin", "password": password}, timeout=10)
            assert auth.status_code == 200 and auth.json()["data"]["user"]["role"] == "admin"
            headers = {"Authorization": "Bearer " + auth.json()["data"]["access_token"]}
            created = requests.post(base+"/releases", headers=headers, json={"title": "Clean restore verification", "artists": [{"name": "Review fixture"}], "formats": [{"name": "Vinyl"}]}, timeout=10)
            assert created.status_code == 201
            rid = created.json()["data"]["id"]
            assert requests.patch(base+"/releases/"+rid, headers=headers, json={"title": "Verified restore"}, timeout=10).status_code == 200
            replacement = {"title": "PUT verified restore", "artists": [{"name": "Replacement fixture"}],
                           "formats": [{"name": "Vinyl"}], "year": None, "released": None,
                           "country": None, "genres": [], "styles": [], "labels": []}
            put = requests.put(base+"/releases/"+rid, headers=headers, json=replacement, timeout=10)
            assert put.status_code == 200
            replay = requests.put(base+"/releases/"+rid, headers=headers, json=replacement, timeout=10)
            assert replay.status_code == 200 and replay.json() == put.json()
            assert requests.delete(base+"/releases/"+rid, headers=headers, timeout=10).status_code == 204
            assert requests.post(base+"/auth/logout", headers=headers, timeout=10).status_code == 200
            checks.append("Extracted admin login/create/PATCH/PUT/idempotent replay/delete/logout completed")
            assert db.releases.count_documents({}) == 10000
            after = main_database_fingerprint(client)
            assert before == after
            report = {"verified_at_utc": datetime.now(timezone.utc).isoformat(), "checks": checks,
                      "main_database_unchanged": True, "review_database_removed": True,
                      "code_zip_sha256": hashlib.sha256((candidate / "CW1_API_Code.zip").read_bytes()).hexdigest(),
                      "data_zip_sha256": hashlib.sha256((candidate / "CW1_MongoDB_JSON.zip").read_bytes()).hexdigest(),
                      "extraction_directory": str(output.relative_to(ROOT)),
                      "empty_collection_exports_skipped": empty_exports,
                      "method": "Real extracted-code process + native mongoimport + HTTP, no source-workspace imports in the child"}
        finally:
            if process is not None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill(); process.wait(timeout=5)
            log.close()
            if db["_review_ownership"].find_one({"_id": identity}):
                client.drop_database(name)
            else:
                raise RuntimeError("Ownership marker missing; refusing cleanup")
    (candidate / "evidence/clean_restore_validation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
