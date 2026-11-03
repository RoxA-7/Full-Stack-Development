"""Registration, login, token revocation and authenticated account reads."""
from datetime import datetime, timezone
import json
import re
import bcrypt
from bson import ObjectId
from flask import Blueprint, g, jsonify, request
from pymongo.errors import DuplicateKeyError
from .common import APIError, database, query_arguments, resource
from .security import (USER_PROJECTION, issue_token, require_auth, require_role)

auth = Blueprint("auth", __name__, url_prefix="/api/v1/auth")
# A dummy cost-12 hash avoids skipping the expensive check for unknown usernames.
DUMMY_HASH = bcrypt.hashpw(b"not-an-application-account", bcrypt.gensalt(rounds=12))


def credentials(*, registering=False):
    query_arguments(set())
    if not request.is_json:
        raise APIError(415, "UNSUPPORTED_MEDIA_TYPE", "Use Content-Type: application/json.")
    raw = request.get_data()
    if len(raw) > 4096:
        raise APIError(413, "PAYLOAD_TOO_LARGE", "Authentication JSON must not exceed 4096 bytes.")
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise APIError(400, "INVALID_JSON", "JSON keys must not be repeated.")
            result[key] = value
        return result
    def bad_constant(value):
        raise APIError(400, "INVALID_JSON", "Nonstandard JSON constants are not supported.")
    try:
        body = json.loads(raw, object_pairs_hook=pairs, parse_constant=bad_constant)
    except (ValueError, UnicodeError):
        raise APIError(400, "INVALID_JSON", "Body must be valid JSON.") from None
    if not isinstance(body, dict) or set(body) != {"username", "password"}:
        raise APIError(400, "INVALID_BODY", "Provide only username and password; role and other fields are not accepted.")
    username, password = body["username"], body["password"]
    if not isinstance(username, str) or not isinstance(password, str):
        raise APIError(400, "INVALID_BODY", "Username and password must be strings.")
    username = username.strip().lower()
    if not re.fullmatch(r"[a-z][a-z0-9_]{2,31}", username):
        raise APIError(400, "INVALID_BODY", "Username must be 3-32 ASCII letters/digits/underscores, starting with a letter.")
    try:
        encoded = password.encode("utf-8")
    except UnicodeEncodeError:
        raise APIError(400, "INVALID_BODY", "Password must be valid UTF-8 text.") from None
    if not 1 <= len(encoded) <= 72 or (registering and len(password) < 8) or "\x00" in password or not password.strip():
        raise APIError(400, "INVALID_BODY", "Password must be at most 72 UTF-8 bytes; new passwords require at least 8 characters and no NUL.")
    return username, encoded


def public_user(user):
    return resource({field: user[field] for field in USER_PROJECTION if field in user})


@auth.post("/register")
def register():
    username, password = credentials(registering=True)
    database().users.create_index("username", unique=True)
    created = datetime.now(timezone.utc)
    created = created.replace(microsecond=(created.microsecond // 1000) * 1000)  # BSON millisecond precision.
    user = {"_id": ObjectId(), "username": username,
            "password_hash": bcrypt.hashpw(password, bcrypt.gensalt(rounds=12)).decode(),
            "role": "user", "is_demo": False, "created_at": created}
    try:
        database().users.insert_one(user)
    except DuplicateKeyError:
        raise APIError(409, "USERNAME_TAKEN", "Username is already registered.") from None
    return jsonify({"data": {"user": public_user(user)}}), 201


@auth.post("/login")
def login():
    username, password = credentials()
    user = database().users.find_one({"username": username})
    hashed = user.get("password_hash", "") if user else None
    has_real_hash = isinstance(hashed, str) and bool(hashed)
    try:
        check_hash = hashed.encode("utf-8") if has_real_hash else DUMMY_HASH
        valid = bcrypt.checkpw(password, check_hash) and has_real_hash
    except (ValueError, UnicodeError):
        # A corrupt account hash is not an excuse to leak it or a stack trace.
        bcrypt.checkpw(password, DUMMY_HASH)
        valid = False
    if not user or not valid or user.get("role") not in ("admin", "user"):
        raise APIError(401, "INVALID_CREDENTIALS", "Username or password is incorrect.")
    token, ttl = issue_token(user)
    return jsonify({"data": {"access_token": token, "token_type": "Bearer", "expires_in": ttl,
                             "user": public_user(user)}})


@auth.get("/me")
@require_auth
def me():
    query_arguments(set())
    return jsonify({"data": {"user": public_user(g.auth_user)}})


@auth.get("/admin-status")
@require_role("admin")
def admin_status():
    query_arguments(set())
    return jsonify({"data": {"access": "admin", "user": public_user(g.auth_user)}})


@auth.post("/logout")
@require_auth
def logout():
    query_arguments(set())
    if request.get_data():
        raise APIError(400, "INVALID_BODY", "Logout takes no request body.")
    database()["_auth_revocations"].create_index("expires_at", expireAfterSeconds=0)
    database()["_auth_revocations"].update_one({"_id": g.token_claims["jti"]}, {"$setOnInsert": {
        "user_id": g.auth_user["_id"],
        "expires_at": datetime.fromtimestamp(g.token_claims["exp"], tz=timezone.utc),
        "revoked_at": datetime.now(timezone.utc),
    }}, upsert=True)
    return jsonify({"data": {"message": "Logged out."}})
