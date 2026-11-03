# -*- coding: utf-8 -*-
"""Independent verification of the expanded cw1_vinyl database."""
from pymongo import MongoClient
from bson import BSON

client = MongoClient("mongodb://127.0.0.1:27017", serverSelectionTimeoutMS=5000)
db = client["cw1_vinyl"]

releases = db.releases.count_documents({})
users = db.users.count_documents({})

tracks = list(db.releases.aggregate([
    {"$project": {"n": {"$size": {"$ifNull": ["$tracks", []]}}}},
    {"$group": {"_id": None, "total": {"$sum": "$n"}}},
]))
comments = list(db.releases.aggregate([
    {"$unwind": "$tracks"},
    {"$project": {"n": {"$size": {"$ifNull": ["$tracks.comments", []]}}}},
    {"$group": {"_id": None, "total": {"$sum": "$n"}}},
]))
demo = list(db.releases.aggregate([
    {"$unwind": "$tracks"},
    {"$unwind": "$tracks.comments"},
    {"$group": {"_id": "$tracks.comments.is_demo", "total": {"$sum": 1}}},
]))
demo_map = {str(r["_id"]): r["total"] for r in demo}

print(f"  releases : {releases}")
print(f"  tracks   : {tracks[0]['total'] if tracks else 0}")
print(f"  comments : {comments[0]['total'] if comments else 0}")
print(f"  is_demo  : {demo_map}")
total_comments = sum(demo_map.values())
demo_true = demo_map.get("True", 0)
print(f"  demo share: {demo_true}/{total_comments} "
      f"({100 * demo_true / total_comments:.1f}% labelled is_demo=true)"
      if total_comments else "  demo share: n/a")
print(f"  users    : {users}")

seed = db["_seed_metadata"].find_one({"_id": "com661-vinyl-seed"})
exp = db["_seed_metadata"].find_one({"_id": {"$regex": "expansion"}})
print(f"  seed marker     : {'present' if seed else 'MISSING'}")
print(f"  expansion marker: {exp['_id'] if exp else 'MISSING'}")
if exp:
    print(f"     prepared_release_count : {exp.get('prepared_release_count')}")
    print(f"     append_release_count   : {exp.get('append_release_count')}")

biggest = max(
    (len(BSON.encode(d)), d["_id"])
    for d in db.releases.find({}, {"tracks": 1})
)
print(f"  largest document: {biggest[0] / 1024:.1f} KB  (MongoDB limit 16 MiB)")

# distinct facet spread, to confirm the wider dataset really landed
pipeline = [
    {"$unwind": "$genres"},
    {"$group": {"_id": "$genres", "n": {"$sum": 1}}},
    {"$sort": {"n": -1}},
]
print("  top genres      : " + ", ".join(
    f"{r['_id']}={r['n']}" for r in db.releases.aggregate(pipeline) if r["_id"]
))
years = db.releases.distinct("year")
years = [y for y in years if isinstance(y, int)]
print(f"  year range      : {min(years)}-{max(years)} ({len(set(years))} distinct)")
print(f"  countries       : {len(db.releases.distinct('country'))}")
print(f"  styles          : {len(db.releases.distinct('styles'))}")
