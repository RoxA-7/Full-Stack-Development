"""Auth tests: only write to our marker-owned disposable database."""
from datetime import datetime, timezone
import secrets
import uuid
import bcrypt
import jwt
from flask import jsonify
from pymongo.errors import ServerSelectionTimeoutError
import pytest
from vinyl_api import create_app
from vinyl_api.common import resource
from vinyl_api.security import jwt_secret, require_comment_owner
from dev.auth_test_support import isolated_auth_database, TEST_PASSWORD

BASE = "/api/v1/auth"
SECRET = secrets.token_urlsafe(48)  # Ephemeral test signing key, not a development key.


class NoDatabase:
    def __getattr__(self, name):
        raise AssertionError("Invalid auth input must fail before accessing MongoDB")


@pytest.fixture
def validation_client():
    return create_app({"TESTING": True, "JWT_SECRET": SECRET}, db=NoDatabase()).test_client()


@pytest.mark.parametrize("body", [None, [], "text", {}, {"username": "valid_name"},
    {"username": "valid_name", "password": "password123", "role": "admin"},
    {"username": "valid_name", "password": "password123", "role": "user"},
    {"username": {"$ne": None}, "password": "password123"},
    {"username": "valid_name", "password": 123},
    {"username": "a", "password": "password123"},
    {"username": "a" * 33, "password": "password123"},
    {"username": "用户名称", "password": "password123"},
    {"username": "valid_name", "password": "short"},
    {"username": "valid_name", "password": "x" * 73},
    {"username": "valid_name", "password": "界" * 25},
    {"username": "valid_name", "password": "        "},
    {"username": "valid_name", "password": "abc\x00defgh"},
    {"username": "valid_name", "password": "abcdefgh\ud800"},
])
def test_invalid_registration_body(validation_client, body):
    import json
    response = validation_client.post(BASE + "/register", data=json.dumps(body), content_type="application/json")
    assert response.status_code == 400


@pytest.mark.parametrize("path", ["/register", "/login"])
def test_json_shape_and_media_type(validation_client, path):
    assert validation_client.post(BASE + path, data="username=x").status_code == 415
    for body in ['{"username":', '{"username":"valid_name","username":"other","password":"password123"}',
                 '{"username":"valid_name","password":NaN}']:
        assert validation_client.post(BASE + path, data=body, content_type="application/json").status_code == 400
    assert validation_client.post(BASE + path, data="x" * 4097, content_type="application/json").status_code == 413


def base_claims():
    now = int(datetime.now(timezone.utc).timestamp())
    return {"sub": "0" * 24, "jti": uuid.uuid4().hex, "iat": now, "nbf": now,
            "exp": now + 3600, "iss": "com661-vinyl-api", "aud": "com661-vinyl-client"}


@pytest.mark.parametrize("variant", ["bad_signature", "none_algorithm", "wrong_algorithm", "expired", "future_nbf",
    "wrong_issuer", "wrong_audience", "bad_sub", "bad_jti", "bad_exp_type", "bad_iat_type", "bad_nbf_type", "oversized_lifetime",
    "missing_sub", "missing_jti", "missing_iat", "missing_nbf", "missing_exp", "missing_iss", "missing_aud"])
def test_invalid_tokens_fail_before_database(validation_client, variant):
    claims = base_claims()
    if variant.startswith("missing_"):
        del claims[variant[8:]]
    elif variant == "expired":
        claims.update(iat=claims["iat"] - 100, nbf=claims["nbf"] - 100, exp=claims["iat"] - 1)
    elif variant == "future_nbf":
        claims["nbf"] += 100
    elif variant == "wrong_issuer":
        claims["iss"] = "other"
    elif variant == "wrong_audience":
        claims["aud"] = "other"
    elif variant == "bad_sub":
        claims["sub"] = "invalid"
    elif variant == "bad_jti":
        claims["jti"] = "invalid"
    elif variant == "bad_exp_type":
        claims["exp"] = {}
    elif variant == "bad_iat_type":
        claims["iat"] = []
    elif variant == "bad_nbf_type":
        claims["nbf"] = {}
    elif variant == "oversized_lifetime":
        claims["exp"] = claims["iat"] + 86401
    key = SECRET + "wrong" if variant == "bad_signature" else SECRET
    algorithm = "HS512" if variant == "wrong_algorithm" else "HS256"
    if variant == "none_algorithm":
        key, algorithm = None, "none"
    token = jwt.encode(claims, key, algorithm=algorithm)
    response = validation_client.get(BASE + "/me", headers={"Authorization": "Bearer " + token})
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("header", ["", "Bearer", "Basic credentials", "Bearer a b", "Bearer " + "x" * 4097])
def test_missing_or_bad_authorization_header(validation_client, header):
    assert validation_client.get(BASE + "/me", headers={"Authorization": header}).status_code == 401


def test_local_key_is_persistent_not_overwritten(tmp_path):
    path = tmp_path / "key.local"
    config = {"TESTING": True, "JWT_SECRET": None, "JWT_SECRET_FILE": path}
    a, b = create_app(config, db=NoDatabase()), create_app(config, db=NoDatabase())
    with a.app_context():
        first = jwt_secret()
    with b.app_context():
        second = jwt_secret()
    assert first == second and len(first) >= 32
    assert path.read_text().strip() == first


def test_short_configured_key_is_rejected():
    app = create_app({"JWT_SECRET": "weak"}, db=NoDatabase())
    with app.app_context(), pytest.raises(RuntimeError):
        jwt_secret()


@pytest.fixture(scope="module")
def auth_db():
    try:
        with isolated_auth_database() as db:
            yield db
    except ServerSelectionTimeoutError:
        pytest.skip("MongoDB unavailable; authentication integration checks were not executed")


@pytest.fixture(scope="module")
def app(auth_db):
    application = create_app({"TESTING": True, "JWT_SECRET": SECRET}, db=auth_db)
    owner = auth_db.users.find_one({"username": "test_owner"})
    @application.get("/test/owner-policy")
    def ownership_probe():
        require_comment_owner({"user_id": owner["_id"]})
        return jsonify({"data": {"allowed": True}})
    return application


@pytest.fixture
def client(app):
    return app.test_client()


def login(client, username="test_owner", password=TEST_PASSWORD):
    response = client.post(BASE + "/login", json={"username": username, "password": password})
    assert response.status_code == 200
    return response.json["data"]["access_token"]


def bearer(token):
    return {"Authorization": "Bearer " + token}


@pytest.mark.integration
def test_registration_hash_role_and_duplicate(client, auth_db):
    username = "registered_" + uuid.uuid4().hex[:8]
    response = client.post(BASE + "/register", json={"username": " " + username.upper() + " ", "password": TEST_PASSWORD})
    assert response.status_code == 201
    user = response.json["data"]["user"]
    assert user["username"] == username and user["role"] == "user" and user["is_demo"] is False
    assert "password" not in user and "password_hash" not in user
    stored = auth_db.users.find_one({"username": username})
    assert "password" not in stored and bcrypt.checkpw(TEST_PASSWORD.encode(), stored["password_hash"].encode())
    assert stored["password_hash"].startswith("$2b$12$")
    assert client.post(BASE + "/register", json={"username": username.upper(), "password": TEST_PASSWORD}).status_code == 409
    token = login(client, username.upper())
    assert client.get(BASE + "/me", headers=bearer(token)).json["data"]["user"] == user
    indexes = auth_db.users.index_information()
    assert any(i.get("unique") and i["key"] == [("username", 1)] for i in indexes.values())


@pytest.mark.integration
def test_role_injection_does_not_create_account(client, auth_db):
    before = auth_db.users.count_documents({})
    assert client.post(BASE + "/register", json={"username": "evil_role", "password": TEST_PASSWORD, "role": "admin"}).status_code == 400
    assert auth_db.users.count_documents({}) == before


@pytest.mark.integration
def test_utf8_password_boundary_and_whitespace_preserved(client):
    username = "unicode_" + uuid.uuid4().hex[:8]
    password = "界" * 24  # Exactly 72 UTF-8 bytes, not 72 characters.
    assert client.post(BASE + "/register", json={"username": username, "password": password}).status_code == 201
    login(client, username, password)
    spaced = "  " + TEST_PASSWORD + "  "
    name = "spaced_" + uuid.uuid4().hex[:8]
    assert client.post(BASE + "/register", json={"username": name, "password": spaced}).status_code == 201
    login(client, name, spaced)
    assert client.post(BASE + "/login", json={"username": name, "password": spaced.strip()}).status_code == 401


@pytest.mark.integration
def test_invalid_login_is_uniform(client):
    known = client.post(BASE + "/login", json={"username": "test_owner", "password": "wrong-password"})
    missing = client.post(BASE + "/login", json={"username": "nonexistent_name", "password": "wrong-password"})
    assert known.status_code == missing.status_code == 401
    assert known.json == missing.json


@pytest.mark.integration
def test_corrupt_account_fields_fail_closed(client, auth_db):
    name = "corrupt_" + uuid.uuid4().hex[:8]
    assert client.post(BASE + "/register", json={"username": name, "password": TEST_PASSWORD}).status_code == 201
    token = login(client, name)
    original = auth_db.users.find_one({"username": name})
    try:
        for field, value in [("password_hash", "not-a-bcrypt-hash"), ("password_hash", None), ("role", ["admin"]), ("role", {"admin": True})]:
            auth_db.users.update_one({"_id": original["_id"]}, {"$set": {field: value}})
            assert client.post(BASE + "/login", json={"username": name, "password": TEST_PASSWORD}).status_code == 401
            if field == "password_hash":
                assert client.post(BASE + "/login", json={"username": name, "password": "not-an-application-account"}).status_code == 401
            if field == "role":
                assert client.get(BASE + "/me", headers=bearer(token)).status_code == 401
            auth_db.users.update_one({"_id": original["_id"]}, {"$set": {field: original[field]}})
    finally:
        auth_db.users.replace_one({"_id": original["_id"]}, original)  # Disposable test account only.


@pytest.mark.integration
def test_login_me_claims_and_private_fields(client):
    token = login(client)
    claims = jwt.decode(token, SECRET, algorithms=["HS256"], audience="com661-vinyl-client", issuer="com661-vinyl-api")
    assert claims["exp"] - claims["iat"] == 3600
    assert "role" not in claims and "password_hash" not in claims
    response = client.get(BASE + "/me", headers=bearer(token))
    assert response.status_code == 200
    assert response.json["data"]["user"]["username"] == "test_owner"
    assert "password_hash" not in response.json["data"]["user"]
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.integration
def test_logout_revokes_only_current_token_and_survives_app_restart(client, auth_db):
    token, other = login(client), login(client)
    assert token != other
    assert client.post(BASE + "/logout", headers=bearer(token)).status_code == 200
    assert client.get(BASE + "/me", headers=bearer(token)).json["error"]["code"] == "TOKEN_REVOKED"
    assert client.post(BASE + "/logout", headers=bearer(token)).status_code == 401
    assert client.get(BASE + "/me", headers=bearer(other)).status_code == 200
    restarted = create_app({"TESTING": True, "JWT_SECRET": SECRET}, db=auth_db).test_client()
    assert restarted.get(BASE + "/me", headers=bearer(token)).status_code == 401
    assert restarted.get(BASE + "/me", headers=bearer(other)).status_code == 200
    assert auth_db["_auth_revocations"].index_information()["expires_at_1"]["expireAfterSeconds"] == 0


@pytest.mark.integration
def test_logout_body_rejected_without_revocation(client):
    token = login(client)
    assert client.post(BASE + "/logout", headers=bearer(token), json={"token": token}).status_code == 400
    assert client.get(BASE + "/me", headers=bearer(token)).status_code == 200


@pytest.mark.integration
def test_roles_and_current_database_role_override_stale_claims(client, auth_db):
    normal = login(client)
    assert client.get(BASE + "/admin-status", headers=bearer(normal)).status_code == 403
    admin = login(client, "test_admin")
    assert client.get(BASE + "/admin-status", headers=bearer(admin)).status_code == 200
    user = auth_db.users.find_one({"username": "test_admin"})
    try:
        auth_db.users.update_one({"_id": user["_id"]}, {"$set": {"role": "user"}})
        assert client.get(BASE + "/admin-status", headers=bearer(admin)).status_code == 403
    finally:
        auth_db.users.update_one({"_id": user["_id"]}, {"$set": {"role": "admin"}})
    claims = jwt.decode(normal, SECRET, algorithms=["HS256"], audience="com661-vinyl-client")
    claims["role"] = "admin"
    forged_role = jwt.encode(claims, SECRET, algorithm="HS256")
    assert client.get(BASE + "/admin-status", headers=bearer(forged_role)).status_code == 403


@pytest.mark.integration
def test_comment_owner_or_admin_policy(client):
    for username, expected in [("test_owner", 200), ("test_other", 403), ("test_admin", 200)]:
        assert client.get("/test/owner-policy", headers=bearer(login(client, username))).status_code == expected
    assert client.get("/test/owner-policy").status_code == 401


@pytest.mark.integration
def test_deleted_account_token_is_rejected(client, auth_db):
    name = "deleted_" + uuid.uuid4().hex[:8]
    assert client.post(BASE + "/register", json={"username": name, "password": TEST_PASSWORD}).status_code == 201
    token = login(client, name)
    auth_db.users.delete_one({"username": name})  # Disposable DB only, never a demo account.
    assert client.get(BASE + "/me", headers=bearer(token)).status_code == 401


@pytest.mark.integration
def test_catalogue_writes_require_authentication(client):
    assert client.post("/api/v1/releases", json={"title": "Must not write"}).status_code == 401
    assert client.get("/api/v1/releases").status_code == 200  # Public read remains public.
