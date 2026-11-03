"""Prepare a PRIVATE local Postman environment; never print real credentials.

Reads existing local credentials and cw1_vinyl to verify username/role/hash.
Does not register users, issue tokens, reset accounts or modify MongoDB.
"""
import json
from pathlib import Path
import uuid
import bcrypt
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parents[1]
DESTINATION = ROOT / ".secrets/postman/cw1_vinyl.private.postman_environment.json"


def main():
    credentials = json.loads((ROOT / "data/prepared/demo_credentials.local.json").read_text(encoding="utf-8-sig"))
    accounts = [account for account in credentials["accounts"] if account.get("username") == "demo_admin"]
    if len(accounts) != 1:
        raise RuntimeError("Expected exactly one local demo administrator credential")
    password = accounts[0]["password"]
    with MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=3000) as client:
        db = client.cw1_vinyl
        if not db["_seed_metadata"].find_one({"_id": "com661-vinyl-seed"}):
            raise RuntimeError("Expected project ownership marker is missing")
        account = db.users.find_one({"username": "demo_admin"}, {"username": 1, "role": 1, "password_hash": 1})
        if not account or account.get("role") != "admin":
            raise RuntimeError("Expected existing administrator account is unavailable")
        if not bcrypt.checkpw(password.encode("utf-8"), account["password_hash"].encode("utf-8")):
            raise RuntimeError("Local credential does not match database; refusing to reset it")
    values = [
        {"key": "base_url", "value": "http://127.0.0.1:5001", "type": "default", "enabled": True},
        {"key": "admin_username", "value": "demo_admin", "type": "default", "enabled": True},
        {"key": "admin_password", "value": password, "type": "secret", "enabled": True},
    ]
    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    if DESTINATION.exists():
        existing = json.loads(DESTINATION.read_text(encoding="utf-8"))
        if existing.get("values") != values:
            raise RuntimeError("Existing private environment differs; refusing to overwrite it")
    else:
        document = {"id": str(uuid.uuid4()), "name": "CW1 Vinyl - PRIVATE LOCAL",
                    "values": values, "_postman_variable_scope": "environment"}
        # Exclusive create avoids overwriting a different environment concurrently.
        with DESTINATION.open("x", encoding="utf-8") as output:
            json.dump(document, output, indent=2)
            output.write("\n")
    print("Administrator username/role/password verified against the existing database.")
    print("Private environment ready: .secrets/postman/cw1_vinyl.private.postman_environment.json")
    print("Use local values only. Do NOT Share/Export/publish this environment or package .secrets.")
    print("No MongoDB writes or API logins performed; no real credentials printed.")


if __name__ == "__main__":
    main()
