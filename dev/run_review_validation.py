"""Run the submitted Postman suite against an owned, disposable database.

Imports the submitted JSON rather than copying/changing the main database.
Raw HTTP evidence may contain temporary passwords/tokens and stays in .secrets;
only recursively redacted evidence is copied to the public review directory.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import threading
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from bson import json_util
from pymongo import MongoClient
from werkzeug.serving import make_server
from dev.auth_test_support import main_database_fingerprint
from dev.bootstrap_admin import bootstrap_admin
from vinyl_api import create_app

OUT = ROOT / "dev/cw1_review"
PRIVATE = ROOT / ".secrets/review_validation"


def redact_run(raw, initial_secrets):
    """Remove actual credentials/token strings wherever the runner repeated them."""
    hidden = set(initial_secrets)
    for execution in raw.get("run", {}).get("executions", []):
        stream = execution.get("response", {}).get("stream", {}).get("data", [])
        try:
            body = json.loads(bytes(stream))
            payload = body.get("data", {}) if isinstance(body, dict) else {}
            token = payload.get("access_token") if isinstance(payload, dict) else None
            if token:
                hidden.add(token)
        except (ValueError, TypeError):
            pass
    def discover(value):
        if isinstance(value, dict):
            if isinstance(value.get("key"), str) and any(s in value["key"].lower() for s in ["password", "token"]):
                v = value.get("value")
                if isinstance(v, str) and len(v) >= 8:
                    hidden.add(v)
            for key, child in value.items():
                if key == "raw" and isinstance(child, str):
                    try:
                        parsed = json.loads(child)
                        if isinstance(parsed, dict) and isinstance(parsed.get("password"), str):
                            hidden.add(parsed["password"])
                    except ValueError:
                        pass
                discover(child)
        elif isinstance(value, list):
            for child in value:
                discover(child)
    discover(raw)
    def clean(value):
        if isinstance(value, dict):
            result = {k: clean(v) for k, v in value.items()}
            # Newman represents response bodies as byte arrays; sanitize those too.
            if result.get("type") == "Buffer" and isinstance(result.get("data"), list):
                try:
                    result["data"] = list(clean(bytes(result["data"]).decode("utf-8")).encode("utf-8"))
                except (UnicodeError, ValueError, TypeError):
                    pass
            return result
        if isinstance(value, list):
            return [clean(v) for v in value]
        if isinstance(value, str):
            for secret in sorted(hidden, key=len, reverse=True):
                value = value.replace(secret, "REDACTED_LOCAL_SECRET")
            return value
        return value
    return clean(raw)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    PRIVATE.mkdir(parents=True, exist_ok=True)
    newman = ROOT.parent / "全栈开发/.dev/npm/node_modules/newman/bin/newman.js"
    if not newman.is_file() or not shutil.which("node"):
        raise RuntimeError("Existing Newman installation unavailable; no installation was attempted")
    identity = uuid.uuid4().hex
    name = "cw1_vinyl_review_" + identity
    raw_path = PRIVATE / "raw_newman.local.json"
    env_path = PRIVATE / "run_environment.local.json"
    password = secrets.token_urlsafe(30)
    server = thread = None
    with MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=3000, tz_aware=True) as client:
        before = main_database_fingerprint(client)
        if name in client.list_database_names():
            raise RuntimeError("Review DB already exists; refusing reuse")
        db = client[name]
        db["_review_ownership"].insert_one({"_id": identity})
        try:
            with zipfile.ZipFile(ROOT / "submission/CW1_MongoDB_JSON.zip") as archive:
                for collection in ["releases", "users", "_seed_metadata"]:
                    documents = json_util.loads(archive.read(collection + ".json").decode("utf-8-sig"))
                    if documents:
                        db[collection].insert_many(documents)
            bootstrap_admin(db, "review_admin", password)
            app = create_app({"MONGO_DATABASE": name, "JWT_SECRET": secrets.token_urlsafe(48)}, db=db)
            server = make_server("127.0.0.1", 0, app, threaded=True)
            port = server.server_port
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            environment = {"name": "Disposable local review", "values": [
                {"key": "base_url", "value": f"http://127.0.0.1:{port}", "enabled": True},
                {"key": "admin_username", "value": "review_admin", "enabled": True},
                {"key": "admin_password", "value": password, "type": "secret", "enabled": True}]}
            env_path.write_text(json.dumps(environment), encoding="utf-8")
            command = [shutil.which("node"), str(newman), "run", str(ROOT / "postman/COM661_Vinyl_Record_Discussion_API.postman_collection.json"),
                       "-e", str(env_path), "--reporters", "cli,json", "--reporter-json-export", str(raw_path)]
            completed = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
            raw = json.loads(raw_path.read_text(encoding="utf-8"))
            clean = redact_run(raw, [password])
            (OUT / "newman_review_run.json").write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")
            log = completed.stdout.replace(password, "REDACTED_LOCAL_SECRET")
            (OUT / "newman_review_cli.txt").write_text(log, encoding="utf-8")
            after = main_database_fingerprint(client)
            failures = raw["run"].get("failures", [])
            summary = {"executed_at_utc": datetime.now(timezone.utc).isoformat(), "tool": "Newman",
                       "database": name, "imported_releases": 10000,
                       "stats": raw["run"]["stats"], "failure_count": len(failures),
                       "exit_code": completed.returncode, "main_database_unchanged": before == after,
                       "main_database_sha256_before": before, "main_database_sha256_after": after,
                       "collection_sha256": hashlib.sha256((ROOT / "postman/COM661_Vinyl_Record_Discussion_API.postman_collection.json").read_bytes()).hexdigest(),
                       "scope": "Disposable imported database; temporary credentials redacted; not a Postman GUI screenshot."}
            (OUT / "validation_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
            print(json.dumps(summary, indent=2))
            if completed.returncode or failures or before != after:
                raise RuntimeError("Review validation failed; inspect the redacted evidence")
        finally:
            if server is not None:
                server.shutdown(); server.server_close()
            if thread is not None:
                thread.join(timeout=10)
            if db["_review_ownership"].find_one({"_id": identity}) is not None:
                client.drop_database(name)
            else:
                raise RuntimeError("Review ownership marker missing; refusing cleanup")
            # Private raw output is not a deliverable and is removed after redaction.
            for p in [raw_path, env_path]:
                p.unlink(missing_ok=True)
    print("Owned review database/server removed; original database unchanged.")


if __name__ == "__main__":
    main()
