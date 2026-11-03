"""Owned, disposable databases for authentication tests only.

Never reset cw1_vinyl or an existing database. Cleanup requires our exact marker.
All secrets/passwords here are temporary TEST values, not actual demo credentials.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import uuid
import bcrypt
from bson import ObjectId, json_util
from pymongo import MongoClient

TEST_PASSWORD = "Test-only-password-661!"


def main_database_fingerprint(client):
    db = client.cw1_vinyl
    payload = {name: list(db[name].find().sort("_id", 1)) for name in sorted(db.list_collection_names())}
    return hashlib.sha256(json_util.dumps(payload, sort_keys=True).encode()).hexdigest()


@contextmanager
def isolated_auth_database():
    client = MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=3000, tz_aware=True)
    identity = uuid.uuid4().hex
    name = "cw1_vinyl_auth_test_" + identity
    started = False
    try:
        client.admin.command("ping")
        if name in client.list_database_names():
            raise RuntimeError("Test database name already exists; refusing to use it")
        before = main_database_fingerprint(client)
        db = client[name]
        db["_auth_test_metadata"].insert_one({"_id": identity, "purpose": "owned-disposable-auth-test"})
        started = True
        for username, role in [("test_admin", "admin"), ("test_owner", "user"), ("test_other", "user")]:
            db.users.insert_one({"_id": ObjectId(), "username": username, "role": role,
                                 "password_hash": bcrypt.hashpw(TEST_PASSWORD.encode(), bcrypt.gensalt(rounds=12)).decode(),
                                 "is_demo": False, "created_at": datetime.now(timezone.utc)})
        try:
            yield db
        finally:
            if main_database_fingerprint(client) != before:
                raise AssertionError("Main cw1_vinyl contents changed during isolated auth tests")
    finally:
        try:
            if started:
                marker = client[name]["_auth_test_metadata"].find_one({"_id": identity})
                if not marker or marker.get("purpose") != "owned-disposable-auth-test":
                    raise RuntimeError("Test ownership marker missing; refusing cleanup")
                client.drop_database(name)  # Only the newly created, marker-owned UUID test DB.
        finally:
            client.close()
