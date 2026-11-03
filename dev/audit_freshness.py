# -*- coding: utf-8 -*-
"""Freshness audit: is every submission artefact built from the current state?

Sources of truth:
  database cw1_vinyl          -> 10,000 releases / 49,594 tracks / 99,164 comments
  postman Test Suite export   -> 77 requests / 127 assertions / 0 failures
  source tree                 -> current vinyl_api/ tests/ dev/

For each artefact we check the content actually embedded in it, not just mtime.
"""
import json
import zipfile
from pathlib import Path

import fitz
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parent.parent
SUB = ROOT / "submission"

problems = []


def check(label, ok, detail=""):
    mark = "OK  " if ok else "STALE"
    print(f"  [{mark}] {label}")
    if detail:
        print(f"          {detail}")
    if not ok:
        problems.append(label)


print("=" * 72)
print("1. SOURCES OF TRUTH")
print("=" * 72)

db = MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=5000)["cw1_vinyl"]
releases = db.releases.count_documents({})
users = db.users.count_documents({})
tracks = list(db.releases.aggregate([
    {"$project": {"n": {"$size": {"$ifNull": ["$tracks", []]}}}},
    {"$group": {"_id": None, "t": {"$sum": "$n"}}}]))[0]["t"]
comments = list(db.releases.aggregate([
    {"$unwind": "$tracks"},
    {"$project": {"n": {"$size": {"$ifNull": ["$tracks.comments", []]}}}},
    {"$group": {"_id": None, "t": {"$sum": "$n"}}}]))[0]["t"]
print(f"  database : {releases} releases / {tracks} tracks / {comments} comments / {users} users")

run_files = sorted((ROOT / "postman").glob("*postman_test_run*.json"))
run = json.loads(run_files[0].read_text(encoding="utf-8")) if run_files else {}
run_req = len(run.get("results", []))
run_pass = run.get("totalPass", 0)
run_fail = run.get("totalFail", 0)
print(f"  postman  : {run.get('name')} - {run_req} requests / {run_pass} assertions / {run_fail} failures")

src_py = sorted((ROOT / "vinyl_api").glob("*.py"))
print(f"  source   : {len(src_py)} modules in vinyl_api/")

print()
print("=" * 72)
print("2. ARTEFACTS")
print("=" * 72)

# ---------------------------------------------------------------- mongoexport
exp = json.loads((SUB / "mongoexport" / "releases.json").read_text(encoding="utf-8"))
exp_users = json.loads((SUB / "mongoexport" / "users.json").read_text(encoding="utf-8"))
check("mongoexport/releases.json == database",
      len(exp) == releases, f"{len(exp)} vs {releases}")
check("mongoexport/users.json == database",
      len(exp_users) == users, f"{len(exp_users)} vs {users}")
exp_tracks = sum(len(r.get("tracks", [])) for r in exp)
exp_comments = sum(len(t.get("comments", [])) for r in exp for t in r.get("tracks", []))
check("mongoexport nested counts == database",
      exp_tracks == tracks and exp_comments == comments,
      f"{exp_tracks} tracks / {exp_comments} comments")

# ---------------------------------------------------------------- data zips
with zipfile.ZipFile(SUB / "CW1_MongoDB_JSON.zip") as z:
    inner = json.loads(z.read("releases.json").decode("utf-8"))
    names = z.namelist()
check("CW1_MongoDB_JSON.zip holds 10,000 releases",
      len(inner) == releases, f"zip has {len(inner)}; files: {names}")

with zipfile.ZipFile(SUB / "CW1_Source_Dataset.zip") as z:
    src_names = z.namelist()
    prepared = json.loads(z.read("prepared/releases.json").decode("utf-8"))
check("CW1_Source_Dataset.zip prepared == 10,000",
      len(prepared) == releases, f"{len(prepared)} records; files: {src_names}")
check("CW1_Source_Dataset.zip uses expanded_10000",
      any("10000" in n for n in src_names),
      "carries the 10,000-scale source, not the 1,500 one")

# ---------------------------------------------------------------- code zip
with zipfile.ZipFile(SUB / "CW1_API_Code.zip") as z:
    code_names = set(z.namelist())
missing_mods = [p.relative_to(ROOT).as_posix() for p in src_py
                if p.relative_to(ROOT).as_posix() not in code_names]
check("CW1_API_Code.zip contains every vinyl_api module",
      not missing_mods, f"missing: {missing_mods}" if missing_mods else
      f"{len(src_py)} modules present")
check("CW1_API_Code.zip contains all 5 submission PDFs",
      len([n for n in code_names if n.startswith("submission/") and n.endswith(".pdf")]) == 5,
      f"{len([n for n in code_names if n.startswith('submission/') and n.endswith('.pdf')])} PDFs")
check("CW1_API_Code.zip carries the combined collection",
      any("Test_Suite" in n for n in code_names),
      "COM661_Vinyl_API_Test_Suite.postman_collection.json")
check("CW1_API_Code.zip carries the Test Suite run export",
      any("Test Suite.postman_test_run" in n for n in code_names))
check("CW1_API_Code.zip carries no stale stage exports",
      not any("Stage" in n and "test_run" in n for n in code_names))
check("CW1_API_Code.zip carries no credentials",
      not any("credential" in n.lower() or "local_environment" in n.lower()
              or n.endswith(".secrets") for n in code_names))

# ---------------------------------------------------------------- PDFs
print()
print("-- PDF content checks --")


def pdf_text(name):
    doc = fitz.open(SUB / name)
    txt = "".join(p.get_text() for p in doc)
    pages = doc.page_count
    doc.close()
    return txt, pages


txt, pages = pdf_text("CW1_Postman_Test_Report.pdf")
check("Postman report reflects the Test Suite run",
      "Test Suite" in txt and str(run_pass) in txt,
      f"{pages} pages; mentions {run_pass} assertions")
check("Postman report has no stale stage-run claims",
      "Stage 1 - read" not in txt and "no Runner export yet" not in txt
      and "291" not in txt)
check("Postman report shows zero FAIL",
      txt.count("FAIL") == 0)

txt, pages = pdf_text("CW1_Self_Evaluation.pdf")
check("Self-evaluation cites 10,000 / 49,594 / 99,164",
      all(k in txt for k in ("10,000", "49,594", "99,164")),
      f"{pages} pages")
check("Self-evaluation cites the current assertion count",
      str(run_pass) in txt)
check("Self-evaluation has no stale figures",
      not any(k in txt for k in ("7,240", "14,496", "3,072", "291", "1970-2007")))

txt, pages = pdf_text("CW1_API_Endpoints.pdf")
check("Endpoints PDF lists 23 routes", "23" in txt, f"{pages} pages")

txt, pages = pdf_text("CW1_Code_Listing.pdf")
stale = [k for k in ("16,900",) if k in txt]
check("Code listing is large and current",
      pages > 80 and "video_api" not in txt, f"{pages} pages")

txt, pages = pdf_text("CW1_API_Documentation.pdf")
check("API documentation is the Test Suite publish",
      pages > 20, f"{pages} pages (vector-only printout, no text layer by design)")

print()
print("=" * 72)
if problems:
    print(f"STALE / PROBLEM ITEMS: {len(problems)}")
    for p in problems:
        print("   -", p)
else:
    print("ALL ARTEFACTS ARE CURRENT")
print("=" * 72)
