"""Environment smoke test: proves the corrected interpreter can run the CW1 backend stack.

Covers: Flask + Blueprint routing, PyMongo read/write against local mongod,
bcrypt hashing, PyJWT encode/decode, tempfile, and __pycache__ creation.
Writes only to a scratch dir inside the workspace; drops a scratch database.
"""
import datetime as dt
import json
import pathlib
import shutil
import sys
import tempfile
import traceback

import bcrypt
import jwt
from flask import Blueprint, Flask, jsonify
from pymongo import MongoClient

WS = pathlib.Path(__file__).resolve().parents[1]
SCRATCH = WS / "_envcheck"
SCRATCH.mkdir(exist_ok=True)

results = []


def check(name, fn):
    try:
        detail = fn()
        results.append((True, name, detail))
    except Exception as exc:  # noqa: BLE001
        results.append((False, name, f"{type(exc).__name__}: {exc}"))
        traceback.print_exc()


def t_interpreter():
    return f"{sys.executable} (Python {sys.version.split()[0]})"


def t_write():
    p = SCRATCH / "write_probe.txt"
    p.write_text("ok", encoding="utf-8")
    assert p.read_text(encoding="utf-8") == "ok"
    return f"wrote+read {p.relative_to(WS)}"


def t_mkdir():
    d = SCRATCH / "nested" / "deeper"
    d.mkdir(parents=True, exist_ok=True)
    assert d.is_dir()
    return "created nested dirs"


def t_tempfile():
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as fh:
        json.dump({"ok": True}, fh)
        path = fh.name
    assert pathlib.Path(path).exists()
    pathlib.Path(path).unlink()
    return f"tempfile usable at {tempfile.gettempdir()}"


def t_pycache():
    mod = SCRATCH / "pycache_probe.py"
    mod.write_text("VALUE = 42\n", encoding="utf-8")
    import importlib.util

    spec = importlib.util.spec_from_file_location("pycache_probe", mod)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.VALUE == 42
    return "imported module from workspace"


def t_mongo():
    client = MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=5000)
    info = client.server_info()
    db = client["cw1_vinyl_envcheck"]
    db.probe.drop()
    db.probe.insert_one({"kind": "envcheck", "ts": dt.datetime.now(dt.timezone.utc)})
    doc = db.probe.find_one({"kind": "envcheck"})
    n = db.probe.count_documents({})
    db.probe.drop()
    client.drop_database("cw1_vinyl_envcheck")
    leftovers = "cw1_vinyl_envcheck" in client.list_database_names()
    assert not leftovers, "scratch db not dropped"
    return f"mongod {info['version']}, insert+find+drop OK, scratch db removed"


def t_bcrypt():
    pw = "S3cret-Passw0rd"
    h = bcrypt.hashpw(pw.encode(), bcrypt.gensalt(rounds=12))
    assert bcrypt.checkpw(pw.encode(), h)
    assert not bcrypt.checkpw(b"wrong", h)
    return f"bcrypt rounds=12, hash len {len(h)}"


def t_jwt():
    secret = "dev-secret"
    payload = {"sub": "user-1", "role": "user",
               "exp": dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=30)}
    token = jwt.encode(payload, secret, algorithm="HS256")
    decoded = jwt.decode(token, secret, algorithms=["HS256"])
    assert decoded["sub"] == "user-1" and decoded["role"] == "user"
    try:
        jwt.decode(token, "other-secret", algorithms=["HS256"])
        raise AssertionError("tampered token was accepted")
    except jwt.InvalidSignatureError:
        pass
    return "HS256 encode/decode + signature rejection OK"


def t_flask():
    bp = Blueprint("probe_bp", __name__)

    @bp.get("/probe")
    def probe():
        return jsonify(status="success", results=1, data=[{"ok": True}])

    app = Flask(__name__)
    app.register_blueprint(bp, url_prefix="/api/v1")
    client = app.test_client()
    r = client.get("/api/v1/probe")
    body = r.get_json()
    assert r.status_code == 200, r.status_code
    assert body["status"] == "success" and body["results"] == 1
    routes = sorted(str(rule) for rule in app.url_map.iter_rules() if "static" not in str(rule))
    return f"blueprint route 200 OK, routes={routes}"


check("interpreter", t_interpreter)
check("workspace write", t_write)
check("mkdir", t_mkdir)
check("tempfile", t_tempfile)
check("module import from workspace", t_pycache)
check("MongoDB round-trip", t_mongo)
check("bcrypt hash/verify", t_bcrypt)
check("JWT encode/decode", t_jwt)
check("Flask + Blueprint", t_flask)

print("\n" + "=" * 68)
for ok, name, detail in results:
    print(f"[{'PASS' if ok else 'FAIL'}] {name:<32} {detail}")
print("=" * 68)
failed = [r for r in results if not r[0]]
print(f"{len(results) - len(failed)}/{len(results)} checks passed")

shutil.rmtree(SCRATCH, ignore_errors=True)
print(f"scratch dir removed: {not SCRATCH.exists()}")

sys.exit(1 if failed else 0)
