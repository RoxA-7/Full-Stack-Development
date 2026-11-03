# -*- coding: utf-8 -*-
"""Cross-check every request name cited in VIDEO_SCRIPT.md against the real collection."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
coll = json.loads((ROOT / "postman" / "COM661_Vinyl_API_Test_Suite.postman_collection.json")
                  .read_text(encoding="utf-8"))

real = set()


def walk(items):
    for it in items:
        if "item" in it:
            walk(it["item"])
        else:
            real.add(it["name"])


walk(coll["item"])

script = (ROOT / "submission" / "VIDEO_SCRIPT.md").read_text(encoding="utf-8")

# request names cited in backticks, e.g. `Read 09 Combined genre and text filter`
refs = sorted(set(re.findall(r"`((?:Read|Auth|CRUD|Stats) \d{2}[^`]{0,60})`", script)))

print(f"collection has {len(real)} requests")
print(f"script cites {len(refs)} names")
print()
ok = bad = 0
for ref in refs:
    if ref in real:
        print(f"  OK      {ref}")
        ok += 1
        continue
    matches = [n for n in real if n.endswith(ref)]
    if matches:
        print(f"  RENAME  {ref}")
        print(f"          -> {matches[0]}")
        bad += 1
    else:
        print(f"  MISSING {ref}   (no request ends with this)")
        bad += 1

print()
print(f"exact: {ok}   needs update: {bad}")

# also list any bare stage references that might be stale
print()
print("-- stage / collection references in the script --")
for pat in ["Stage 1", "Stage 2", "Stage 3", "Stage 4", "291", "1,500", "7,240", "14,496", "223"]:
    n = script.count(pat)
    if n:
        print(f"   {pat}: {n} occurrence(s)")
