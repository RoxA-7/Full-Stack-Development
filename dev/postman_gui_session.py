"""Serve an owned disposable review DB for an actual desktop Postman Runner run.

Start as a detached local process; import only the generated private environment.
Stop by creating .secrets/gui_review/stop.local. Never writes to cw1_vinyl.
"""
from datetime import datetime, timezone
import argparse
import bcrypt
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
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

PRIVATE = ROOT / ".secrets/gui_review"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--use-existing-environment", action="store_true", help="Verify the existing private local Postman environment against the cloned accounts; bind its free loopback port")
    args = parser.parse_args()
    existing_environment = None
    if args.use_existing_environment:
        existing_environment = json.loads((ROOT / ".secrets/postman/cw1_vinyl.private.postman_environment.json").read_text(encoding="utf-8"))
    PRIVATE.mkdir(parents=True, exist_ok=True)
    if (PRIVATE / "ready.local").exists():
        raise RuntimeError("A GUI review session is already registered; do not reuse its database")
    identity = uuid.uuid4().hex
    name = "cw1_vinyl_review_gui_" + identity
    password = secrets.token_urlsafe(28)
    stop = PRIVATE / "stop.local"
    stop.unlink(missing_ok=True)
    server = None
    metadata = {"purpose": "owned-desktop-postman-review", "identity": identity, "database": name, "pid": os.getpid()}
    with MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=3000, tz_aware=True) as client:
        before = main_database_fingerprint(client)
        if name in client.list_database_names():
            raise RuntimeError("Review database already exists")
        db = client[name]
        db["_review_ownership"].insert_one({"_id": identity})
        try:
            with zipfile.ZipFile(ROOT / "submission/CW1_MongoDB_JSON.zip") as archive:
                for collection in ["releases", "users", "_seed_metadata"]:
                    documents = json_util.loads(archive.read(collection + ".json").decode("utf-8-sig"))
                    if documents:
                        db[collection].insert_many(documents)
            bind_port, username = 0, "gui_review_admin"
            if existing_environment is not None:
                values = {v["key"]: v["value"] for v in existing_environment["values"] if v.get("enabled", True)}
                if values.get("base_url") != "http://127.0.0.1:5001":
                    raise RuntimeError("Existing private environment is not the expected loopback URL; refusing to change it")
                username, password = values["admin_username"], values["admin_password"]
                account = db.users.find_one({"username": username, "role": "admin"})
                if not account or not bcrypt.checkpw(password.encode(), account["password_hash"].encode()):
                    raise RuntimeError("Existing private credential does not match the imported clone; no password was changed")
                bind_port = 5001  # Binding fails safely if another API already owns this port.
            else:
                bootstrap_admin(db, username, password)
            app = create_app({"MONGO_DATABASE": name, "JWT_SECRET": secrets.token_urlsafe(48)}, db=db)
            server = make_server("127.0.0.1", bind_port, app, threaded=True)
            server.timeout = 0.5
            port = server.server_port
            environment = {"id": str(uuid.uuid4()), "name": "CW1 Current Review - DISPOSABLE",
                           "values": [{"key": "base_url", "value": f"http://127.0.0.1:{port}", "enabled": True},
                                      {"key": "admin_username", "value": username, "enabled": True},
                                      {"key": "admin_password", "value": password, "type": "secret", "enabled": True}],
                           "_postman_variable_scope": "environment"}
            if existing_environment is None:
                (PRIVATE / "environment.local.json").write_text(json.dumps(environment, indent=2), encoding="utf-8")
            metadata = {"purpose": "owned-desktop-postman-review", "identity": identity, "database": name,
                        "pid": os.getpid(), "port": port, "existing_environment_unchanged": existing_environment is not None, "started_at_utc": datetime.now(timezone.utc).isoformat(),
                        "collection_sha256": hashlib.sha256((ROOT / "postman/COM661_Vinyl_Record_Discussion_API.postman_collection.json").read_bytes()).hexdigest()}
            (PRIVATE / "session.local.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
            (PRIVATE / "ready.local").write_text("ready\n", encoding="utf-8")
            print("Disposable Postman GUI server ready; credentials are private and were not printed.", flush=True)
            while not stop.exists():
                server.handle_request()
        finally:
            if server is not None:
                server.server_close()
            after = main_database_fingerprint(client)
            if db["_review_ownership"].find_one({"_id": identity}) is None:
                raise RuntimeError("Review marker missing; refusing cleanup")
            client.drop_database(name)
            report = {**metadata, "ended_at_utc": datetime.now(timezone.utc).isoformat(),
                      "main_database_unchanged": before == after, "review_database_removed": True,
                      "scope": "Actual desktop Postman requests against an owned imported database; not a Newman screenshot"}
            (ROOT / "dev/cw1_review/gui_session_summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            for p in [PRIVATE / "ready.local", PRIVATE / "environment.local.json", stop]:
                p.unlink(missing_ok=True)
            if before != after:
                raise AssertionError("Main database changed during desktop review")
    print("Disposable GUI database/server removed; original database unchanged.")


if __name__ == "__main__":
    main()
