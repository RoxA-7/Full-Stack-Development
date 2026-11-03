# -*- coding: utf-8 -*-
"""Build the two CW1 submission archives.

Outputs (into submission/):
  CW1_API_Code.zip        - all backend source, tests, tooling and Postman collections
  CW1_MongoDB_JSON.zip    - the mongoexport collection JSON files

Excludes secrets, credentials, caches, virtualenvs and anything git-ignored.
"""
import json
import os
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(os.environ.get("CW1_OUTPUT_DIR", ROOT / "submission")).resolve()
if not OUT.is_relative_to(ROOT / "submission"):
    raise ValueError("Submission output must stay inside submission/")
OUT.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------- code archive
CODE_PATTERNS = [
    "app.py",
    "pytest.ini",
    "README.md",
    "CW1_最新版录视频指导.md",
    ".gitignore",
    "vinyl_api/*.py",
    "tests/*.py",
    "data/*.py",
    "dev/*.py",
    "dev/requirements*.txt",
    "dev/*.md",
    "postman/COM661_Vinyl_Record_Discussion_API.postman_collection.json",
    "postman/COM661_Vinyl_API_Documentation.postman_collection.json",
    "postman/*.md",
    "postman/environments/cw1_vinyl.local_environment.TEMPLATE.json",
    "docs/**/*.md",
    "submission/*.py",
    "plan/*.py",
    "plan/*.json",
    "plan/*.md",
]

# never ship these, whatever the patterns say
EXCLUDE_SUBSTRINGS = (
    "__pycache__",
    ".pytest_cache",
    "demo_credentials",
    "_seed_probe",
    ".local_environment.json",
    "auth_stage.local",
    "Postman-win64-Setup.exe",
    ".venv",
    "venv/",
    # per-collection Postman printouts are merged into CW1_API_Documentation.pdf;
    # the stage files stay on disk so merge_api_docs.py can be re-run.
    "CW1_API_Documentation_Stage",
)

code_files: list[Path] = []
for pattern in CODE_PATTERNS:
    for path in sorted(ROOT.glob(pattern)):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT).as_posix()
        if any(bad in rel for bad in EXCLUDE_SUBSTRINGS):
            continue
        code_files.append(path)

code_zip = OUT / "CW1_API_Code.zip"
with zipfile.ZipFile(code_zip, "w", zipfile.ZIP_DEFLATED) as zf:
    for path in code_files:
        zf.write(path, path.relative_to(ROOT).as_posix())

# ---------------------------------------------------------------- data archive
DATA_DIR = OUT / "mongoexport"
validation = json.loads((DATA_DIR / "export_validation.json").read_text(encoding="utf-8"))
expected = {entry["collection"] + ".json" for entry in validation["exports"]} | {"README.md"}
data_files = sorted(DATA_DIR / name for name in expected)
if not all(p.is_file() for p in data_files):
    raise ValueError("Missing native collection export or data README")

data_zip = OUT / "CW1_MongoDB_JSON.zip"
with zipfile.ZipFile(data_zip, "w", zipfile.ZIP_DEFLATED) as zf:
    for path in data_files:
        zf.write(path, path.name)

# ---------------------------------------------------------------- report
def describe(zp: Path, files: list[Path]) -> None:
    with zipfile.ZipFile(zp) as zf:
        names = zf.namelist()
    print(f"\n{zp.name}  ({zp.stat().st_size / 1024:.1f} KB, {len(names)} files)")
    for name in names:
        src = next((f for f in files if f.relative_to(ROOT).as_posix() == name or f.name == name), None)
        size = f"{src.stat().st_size / 1024:.1f} KB" if src else "?"
        print(f"   {name:<58} {size}")


describe(code_zip, code_files)
describe(data_zip, data_files)

# ---------------------------------------------------------------- leak check
print("\n-- leak check across both archives --")
BANNED = ("password", "secret", "credential", "token")
hits = 0
for zp in (code_zip, data_zip):
    with zipfile.ZipFile(zp) as zf:
        for name in zf.namelist():
            low = name.lower()
            if any(b in low for b in BANNED):
                print(f"   !! filename flagged: {zp.name}:{name}")
                hits += 1
print("   clean" if hits == 0 else f"   {hits} flagged name(s)")
