"""Export the owned seed database using the actual mongoexport binary.

The native process cannot open --out in this workspace. Python opens a file and
redirects mongoexport's stdout unchanged, preserving UTF-8 and Extended JSON.
No Python serialization is used to generate these export files.
"""
from pathlib import Path
import json
import subprocess
from pymongo import MongoClient

from prepare_dataset import DATABASE, MARKER_ID, NAMESPACE, read_bson_json, validate_dataset

ROOT = Path(__file__).resolve().parents[1]
EXPORT = Path(r"D:\Desktop\我的文件\课程资料\全栈开发\.dev\tools\mongodb-database-tools-windows-x86_64-100.14.0\bin\mongoexport.exe")
OUT = ROOT / "data/prepared/mongoexport"


def main():
    manifest = json.loads((ROOT / "data/prepared/manifest.json").read_text(encoding="utf-8"))
    with MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=5000) as client:
        marker = client[DATABASE]["_seed_metadata"].find_one({"_id": MARKER_ID})
        if not marker or marker.get("namespace") != NAMESPACE or marker.get("source_sha256") != manifest["source_sha256"]:
            raise ValueError("Target database does not match this project's seed dataset")
    OUT.mkdir(parents=True, exist_ok=True)
    evidence = []
    for collection in ["releases", "users", "_seed_metadata"]:
        destination = OUT / (collection + ".json")
        temporary = destination.with_name(destination.name + ".tmp")
        command = [str(EXPORT), "--uri=mongodb://127.0.0.1:27017", "--db=" + DATABASE,
                   "--collection=" + collection, "--jsonArray", "--jsonFormat=canonical"]
        with temporary.open("wb") as stream:
            completed = subprocess.run(command, stdout=stream, stderr=subprocess.PIPE, timeout=60)
        if completed.returncode:
            raise RuntimeError("mongoexport failed: " + completed.stderr.decode("utf-8", errors="replace"))
        # Validate native output before promoting it to the current export.
        documents = read_bson_json(temporary)
        temporary.replace(destination)
        evidence.append({"collection": collection, "documents": len(documents), "command": command,
                         "output": str(destination.relative_to(ROOT)), "writer": "mongoexport native stdout, unmodified"})
        print(f"mongoexport: {collection}, {len(documents)} documents")
    exported_releases = read_bson_json(OUT / "releases.json")
    exported_users = read_bson_json(OUT / "users.json")
    stats = validate_dataset(exported_releases, exported_users, require_demo=True)
    if stats != manifest["counts"]:
        raise ValueError("Exported seed dataset differs from the prepared baseline")
    for filename, exported in [("releases.json", exported_releases), ("users.json", exported_users)]:
        prepared = read_bson_json(ROOT / "data/prepared" / filename)
        if {d["_id"]: d for d in exported} != {d["_id"]: d for d in prepared}:
            raise ValueError("Native export values differ from prepared documents: " + filename)
    if len(read_bson_json(OUT / "_seed_metadata.json")) != 1:
        raise ValueError("Unexpected seed metadata count")
    report = {"database": DATABASE, "counts": stats, "exports": evidence,
              "validation": "Native export parsed as Extended JSON; all release/user field values match the prepared documents, including identifiers, dates, Unicode text and password hashes."}
    (OUT / "export_validation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
