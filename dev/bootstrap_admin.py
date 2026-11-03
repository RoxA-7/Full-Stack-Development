"""Create a NEW administrator in an explicitly selected local review database.

The original cw1_vinyl database is deliberately refused. Import the submitted
collections into cw1_vinyl_review first. No existing account is promoted/reset.
Passwords are prompted without echo and are never accepted as CLI arguments.
"""
from datetime import datetime, timezone
import argparse
from getpass import getpass
import re

import bcrypt
from bson import ObjectId
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError, PyMongoError

MARKER = {"_id": "com661-vinyl-seed", "namespace": "com661-vinyl-demo-v1"}


def validate_credentials(username, password):
    if not isinstance(username, str) or not re.fullmatch(r"[a-z][a-z0-9_]{2,31}", username):
        raise ValueError("Username must be 3-32 lowercase ASCII letters/digits/underscores, starting with a letter.")
    if not isinstance(password, str) or len(password) < 8 or not password.strip() or "\x00" in password:
        raise ValueError("Password must contain at least 8 characters and no NUL.")
    try:
        encoded = password.encode("utf-8")
    except UnicodeError:
        raise ValueError("Password must be valid UTF-8.") from None
    if len(encoded) > 72:
        raise ValueError("Password must not exceed 72 UTF-8 bytes.")
    return encoded


def bootstrap_admin(db, username, password):
    """Insert only; callers must supply a review DB and freshly chosen credentials."""
    encoded = validate_credentials(username, password)
    if not re.fullmatch(r"cw1_vinyl_[a-z0-9_]+", db.name):
        raise ValueError("Use a separate cw1_vinyl_* review database, never the original cw1_vinyl.")
    if db["_seed_metadata"].find_one(MARKER) is None:
        raise ValueError("Submitted dataset marker is missing; import the collection JSON files first.")
    if db.users.find_one({"username": username}, {"_id": 1}):
        raise ValueError("Account already exists; choose a new username. No account was changed.")
    db.users.create_index("username", unique=True)
    created = datetime.now(timezone.utc)
    created = created.replace(microsecond=created.microsecond // 1000 * 1000)
    document = {"_id": ObjectId(), "username": username, "role": "admin", "is_demo": False,
                "created_at": created,
                "password_hash": bcrypt.hashpw(encoded, bcrypt.gensalt(rounds=12)).decode("ascii")}
    try:
        db.users.insert_one(document)
    except DuplicateKeyError:
        raise ValueError("Account already exists; no account was changed.") from None
    return str(document["_id"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, help="Explicit review DB, for example cw1_vinyl_review")
    parser.add_argument("--username", default="review_admin")
    args = parser.parse_args()
    if not re.fullmatch(r"cw1_vinyl_[a-z0-9_]+", args.database):
        parser.error("Select a separate cw1_vinyl_* database, not cw1_vinyl.")
    password = getpass("New local review administrator password: ")
    if password != getpass("Confirm password: "):
        parser.error("Passwords do not match; no changes made.")
    try:
        with MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=3000, tz_aware=True) as client:
            bootstrap_admin(client[args.database], args.username, password)
    except (ValueError, PyMongoError) as error:
        # Never expose a database URI, password or hash in CLI error output.
        parser.exit(1, f"Administrator creation refused ({type(error).__name__}); check the review DB, marker and username.\n")
    print(f"Created administrator '{args.username}' in '{args.database}'. No existing account was modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
