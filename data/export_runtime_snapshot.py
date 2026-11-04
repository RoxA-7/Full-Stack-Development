"""Native mongoexport of the FULL owned running database, not just seed records.

Writes a new directory only; reads MongoDB, never resets it. Pause API writes
while running: every exported value is compared with the current DB and the
complete content fingerprint must remain stable during the export.
"""
from datetime import datetime, timezone
from pathlib import Path
import argparse
import hashlib
import json
import re
import subprocess
import sys
from bson import json_util
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from data import prepare_dataset as prep
EXPORT = Path(r"D:\Desktop\我的文件\课程资料\全栈开发\.dev\tools\mongodb-database-tools-windows-x86_64-100.14.0\bin\mongoexport.exe")


def document_digest(document):
    return hashlib.sha256(json_util.dumps(document, sort_keys=True).encode("utf-8")).hexdigest()


def database_digests(db):
    return {name: {str(doc["_id"]): document_digest(doc) for doc in db[name].find()}
            for name in sorted(db.list_collection_names())}


def export_snapshot(db, output):
    output = output.resolve()
    if not output.is_relative_to(ROOT) or output.exists():
        raise ValueError("Snapshot must use a NEW directory inside this project; no overwrite allowed")
    marker = db["_seed_metadata"].find_one({"_id": prep.MARKER_ID})
    if db.name != prep.DATABASE or not marker or not isinstance(marker.get("source_sha256"), str):
        raise ValueError("Expected the owned cw1_vinyl database and its source marker")
    prep.assert_owned_database(db.list_collection_names(), marker, marker["source_sha256"])
    if not EXPORT.is_file():
        raise RuntimeError("Existing mongoexport installation is unavailable")
    before = database_digests(db)
    output.mkdir(parents=True)
    exports = []
    for name in before:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
            raise ValueError("Unexpected collection name; refusing to create an unsafe filename")
        file = output / (name + ".json")
        command = [str(EXPORT), "--uri=mongodb://127.0.0.1:27017", "--db=" + db.name,
                   "--collection=" + name, "--jsonArray", "--jsonFormat=canonical"]
        with file.open("xb") as stream:
            completed = subprocess.run(command, stdout=stream, stderr=subprocess.PIPE, timeout=180)
        if completed.returncode:
            raise RuntimeError("Native mongoexport failed; incomplete snapshot must not be used")
        documents = prep.read_bson_json(file)
        exported = {str(doc["_id"]): document_digest(doc) for doc in documents}
        if exported != before[name] or len(documents) != len(exported):
            raise ValueError("Export differs from the captured running database; stop concurrent writes and use a new directory")
        exports.append({"collection": name, "documents": len(documents), "sha256": prep.sha256(file),
                        "file": str(file.relative_to(ROOT)), "command": command,
                        "writer": "Native mongoexport stdout bytes, unmodified"})
        print(f"Native snapshot: {name}, {len(documents)} documents", flush=True)
    if database_digests(db) != before:
        raise ValueError("Running database changed during export; snapshot is not a verified stable snapshot")
    report = {"database": db.name, "verified_at_utc": datetime.now(timezone.utc).isoformat(),
              "exports": exports, "all_collection_values_compared": True, "database_fingerprint_stable": True,
              "scope": "All running database collections, including registered users and token revocations. Not a seed-only export."}
    prep.write_json(output / "export_validation.json", report)
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    with MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=5000, tz_aware=True) as client:
        export_snapshot(client[prep.DATABASE], args.output)


if __name__ == "__main__":
    main()
