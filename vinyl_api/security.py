"""JWT validation and database-backed permissions shared by protected routes."""
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path
import os
import re
import secrets
import time
import uuid
import jwt
from flask import current_app, g, request
from .common import APIError, database

USER_PROJECTION = {field: 1 for field in ["_id", "username", "role", "created_at", "is_demo"]}


def jwt_secret():
    """Use an explicit environment key or a persistent, ignored local dev key.

Never commit the key, print it, or generate a different key on every restart.
It is loaded only for authentication, not for public reads.
"""
    configured = current_app.config.get("JWT_SECRET")
    if configured is not None:
        if not isinstance(configured, str) or not 32 <= len(configured.encode("utf-8")) <= 512:
            raise RuntimeError("JWT_SECRET must contain 32-512 UTF-8 bytes")
        return configured
    if "jwt_secret" in current_app.extensions:
        return current_app.extensions["jwt_secret"]
    path = Path(current_app.config["JWT_SECRET_FILE"])
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        pass
    else:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.write(secrets.token_urlsafe(48) + "\n")
    # A second worker may observe the file just before the first writes it.
    for _ in range(10):
        key = path.read_text(encoding="utf-8").strip()
        if len(key.encode("utf-8")) >= 32:
            current_app.extensions["jwt_secret"] = key
            return key
        time.sleep(0.01)
    raise RuntimeError("Local JWT key is incomplete; no key was overwritten")


def issue_token(user):
    ttl = current_app.config["JWT_TTL_SECONDS"]
    if type(ttl) is not int or not 1 <= ttl <= 86400:
        raise RuntimeError("JWT_TTL_SECONDS must be an integer between 1 and 86400")
    now = int(datetime.now(timezone.utc).timestamp())
    claims = {"sub": str(user["_id"]), "jti": uuid.uuid4().hex,
              "iat": now, "nbf": now, "exp": now + ttl,
              "iss": current_app.config["JWT_ISSUER"], "aud": current_app.config["JWT_AUDIENCE"]}
    return jwt.encode(claims, jwt_secret(), algorithm="HS256"), ttl


def authenticated_user():
    if hasattr(g, "auth_user"):
        return g.auth_user
    header = request.headers.get("Authorization", "")
    parts = header.split()
    if len(parts) != 2 or parts[0].lower() != "bearer" or len(parts[1]) > 4096:
        raise APIError(401, "AUTH_REQUIRED", "A Bearer access token is required.")
    try:
        claims = jwt.decode(parts[1], jwt_secret(), algorithms=["HS256"],
                            issuer=current_app.config["JWT_ISSUER"], audience=current_app.config["JWT_AUDIENCE"],
                            options={"require": ["sub", "jti", "iat", "nbf", "exp", "iss", "aud"]})
        if not isinstance(claims["sub"], str) or not re.fullmatch(r"[0-9a-f]{24}", claims["sub"]):
            raise jwt.InvalidTokenError()
        if not isinstance(claims["jti"], str) or not re.fullmatch(r"[0-9a-f]{32}", claims["jti"]):
            raise jwt.InvalidTokenError()
        if any(type(claims[field]) is not int for field in ["iat", "nbf", "exp"]):
            raise jwt.InvalidTokenError()
        if not 0 < claims["exp"] - claims["iat"] <= 86400 or claims["nbf"] != claims["iat"]:
            raise jwt.InvalidTokenError()
    except jwt.ExpiredSignatureError:
        raise APIError(401, "TOKEN_EXPIRED", "Access token has expired.") from None
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise APIError(401, "INVALID_TOKEN", "Access token is invalid.") from None
    if database()["_auth_revocations"].find_one({"_id": claims["jti"]}, {"_id": 1}):
        raise APIError(401, "TOKEN_REVOKED", "Access token has been revoked.")
    from bson import ObjectId
    user = database().users.find_one({"_id": ObjectId(claims["sub"])}, USER_PROJECTION)
    if not user or user.get("role") not in ("admin", "user"):
        raise APIError(401, "ACCOUNT_UNAVAILABLE", "Account is no longer available.")
    # Role comes from the current account, NOT a client field or stale JWT claim.
    g.auth_user, g.token_claims = user, claims
    return user


def require_auth(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        authenticated_user()
        return view(*args, **kwargs)
    return wrapped


def require_role(role):
    def decorate(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if authenticated_user()["role"] != role:
                raise APIError(403, "FORBIDDEN", "This operation requires administrator permission.")
            return view(*args, **kwargs)
        return wrapped
    return decorate


def require_comment_owner(comment):
    """Authorize edits/deletes using the raw DB comment's ObjectId author."""
    user = authenticated_user()
    if user["role"] != "admin" and comment.get("user_id") != user["_id"]:
        raise APIError(403, "FORBIDDEN", "You may only manage your own comments.")
