# -*- coding: utf-8 -*-
"""Build the source-dataset archive: the prepared JSON that seeds the database.

The code archive alone is not runnable because seeding needs the prepared
dataset. This archive carries the prepared collections plus the raw Discogs
subset they were derived from, so the whole pipeline is reproducible.
"""
import os
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(os.environ.get("CW1_OUTPUT_DIR", ROOT / "submission/candidate")).resolve()
if not OUT.is_relative_to(ROOT / "submission"):
    raise ValueError("Candidate output must stay inside submission/")
OUT.mkdir(parents=True, exist_ok=True)

# prepared seed data (what prepare_dataset.py reads / what seeds cw1_vinyl)
# The expanded bundle is the current one; data/prepared holds the 1,500 baseline.
prepared = sorted(
    p for p in (ROOT / "data" / "prepared_10000").glob("*.json")
    if "credentials" not in p.name.lower() and p.is_file()
)

# raw verified source subset (traceability back to Discogs)
expanded = sorted(
    p for p in (ROOT / "data" / "expanded_10000").iterdir()
    if p.is_file() and p.suffix in (".json", ".md")
)

files = prepared + expanded
zp = OUT / "CW1_Source_Dataset.zip"
with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as zf:
    for p in prepared:
        zf.write(p, f"prepared/{p.name}")
    for p in expanded:
        zf.write(p, f"expanded/{p.name}")

print(f"{zp.name}  ({zp.stat().st_size / 1024:.1f} KB, {len(files)} files)\n")
for p in prepared:
    print(f"   prepared/{p.name:<42} {p.stat().st_size / 1024:8.1f} KB")
for p in expanded:
    print(f"   expanded/{p.name:<42} {p.stat().st_size / 1024:8.1f} KB")

print("\n-- leak check --")
bad = [p.name for p in files if any(b in p.name.lower() for b in ("password", "secret", "credential"))]
print("   clean" if not bad else f"   !! {bad}")
