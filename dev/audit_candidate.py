"""Audit the single current submission, historical evidence and secret exclusion."""
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import zipfile

import fitz
import openpyxl

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "submission"
sys.path.insert(0, str(ROOT))
from dev.collection_identity import COLLECTION, DISPLAY_NAME, recorded_collection_matches


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    findings = []
    def check(label, condition):
        findings.append({"check": label, "passed": bool(condition)})
        if not condition:
            raise AssertionError(label)
    code = OUT / "CW1_API_Code.zip"
    with zipfile.ZipFile(code) as archive:
        names = archive.namelist()
        check("Safe environment template included", "postman/environments/cw1_vinyl.local_environment.TEMPLATE.json" in names)
        check("Review bootstrap/setup included", "dev/bootstrap_admin.py" in names and "docs/REVIEW_SETUP.md" in names)
        check("Optional build dependencies included", "dev/requirements-build.txt" in names)
        check("No PDFs/caches/private credential files in code ZIP", not any(
            n.endswith(".pdf") or n.startswith(".secrets/") or "demo_credentials" in n or "__pycache__" in n or ".private." in n for n in names))
        for name in names:
            source = ROOT / name
            check("ZIP version matches workspace: " + name, source.is_file() and hashlib.sha256(archive.read(name)).hexdigest() == digest(source))
    with zipfile.ZipFile(OUT / "CW1_MongoDB_JSON.zip") as archive:
        check("All four actual collection exports included", set(archive.namelist()) == {"releases.json", "users.json", "_seed_metadata.json", "_auth_revocations.json", "README.md"})
        for name in archive.namelist():
            check("Collection ZIP matches native export: " + name, hashlib.sha256(archive.read(name)).hexdigest() == digest(OUT / "mongoexport" / name))
    workbook = openpyxl.load_workbook(OUT / "CW1_Assessment_Grid_Completed.xlsx")
    sheet = workbook.active
    check("Student details filled", "Weiqi Luo" in sheet["B2"].value and "B01089309" in sheet["D2"].value)
    for row in [6,8,10,12,14]:
        values = [sheet.cell(row,col).value for col in range(4,11)]
        check("Exactly one /10 score in assessment row " + str(row), sum(isinstance(v,(int,float)) for v in values) == 1 and all(v is None or 0<=v<=10 for v in values))
    provenance = json.loads((OUT / "CW1_API_Documentation.provenance.json").read_text(encoding="utf-8"))
    check("Formal PDF matches published Postman print", digest(OUT / "CW1_API_Documentation.pdf") == provenance["pdf_sha256"])
    check("Packaged reference fingerprint matches checked published contract", digest(ROOT / "postman/COM661_Vinyl_API_Documentation.postman_collection.json") == provenance["collection_sha256"])
    check("Actual public Postman payload retained and verified", digest(OUT / "evidence/published_reference_source.json") == provenance["published_payload_sha256"] and provenance["contract_validation"]["descriptions_bodies_headers_match"])
    gui = json.loads((OUT / "evidence/gui_run_summary.json").read_text())
    session = json.loads((OUT / "evidence/gui_session_summary.json").read_text())
    check("Current GUI evidence matches current collection without inventing a paid native export", gui["failed"] == 0 and gui["source_requests_match"] and recorded_collection_matches(gui["collection_sha256"]) and gui["native_gui_json_export"] is False)
    check("Current real GUI screenshot preserved", digest(OUT / "evidence/postman_runner_current.png") == gui["screenshot_sha256"])
    check("Owned desktop test session cleaned up safely", session["main_database_unchanged"] and session["review_database_removed"])
    for path in OUT.glob("*.pdf"):
        document = fitz.open(path)
        check("PDF opens with no blank pages: " + path.name, len(document)>0 and all(len(p.get_text().strip())>50 for p in document))
    doc = fitz.open(OUT / "CW1_API_Documentation.pdf")
    text = "\n".join(p.get_text() for p in doc)
    reference = json.loads((ROOT / "postman/COM661_Vinyl_API_Documentation.postman_collection.json").read_text(encoding="utf-8"))
    operation_count = len(reference["item"])
    compact_text = re.sub(r"\s+", "", text)
    expected_descriptions = ["Resourceoperation:" + re.sub(r"\s+", "", item["name"]) + "." for item in reference["item"]]
    # Browser page boundaries can repeat a clipped line; check every distinct
    # operation's actual description, not the raw count of repeated headings.
    check("Formal print contains every operation description, PUT and parameter rules", all(s in compact_text for s in expected_descriptions) and "year_min" in text and "Query parameters" in text and "ALL nine fields" in text)
    # Read real local secrets privately; only a pass/fail is ever emitted.
    private_values = []
    credentials = ROOT / "data/prepared/demo_credentials.local.json"
    if credentials.exists():
        for account in json.loads(credentials.read_text(encoding="utf-8-sig")).get("accounts", []):
            if len(account.get("password", "")) >= 8:
                private_values.append(account["password"])
    signing_key = ROOT / ".secrets/jwt_secret.local"
    if signing_key.exists():
        private_values.append(signing_key.read_text(encoding="utf-8").strip())
    def assert_clean(label, content):
        check("No actual local secret in " + label, not any(v and v in content for v in private_values))
    for path in OUT.rglob("*"):
        if not path.is_file() or path.name == "SHA256.json":
            continue
        if path.suffix == ".pdf":
            assert_clean(path.relative_to(OUT).as_posix(), "\n".join(p.get_text() for p in fitz.open(path)))
        elif path.suffix in {".zip", ".xlsx"}:
            with zipfile.ZipFile(path) as archive:
                for name in archive.namelist():
                    if Path(name).suffix in {".md", ".txt", ".py", ".json", ".xml", ".js"}:
                        assert_clean(path.name + ":" + name, archive.read(name).decode("utf-8", errors="replace"))
        elif path.suffix in {".md", ".txt", ".json", ".xml"}:
            assert_clean(path.relative_to(OUT).as_posix(), path.read_text(encoding="utf-8-sig"))
    lineage = json.loads((OUT / "evidence/packaging_lineage.json").read_text(encoding="utf-8"))
    restore = json.loads((OUT / "evidence/clean_restore_validation.json").read_text())
    check("Historical restore is identified honestly, not relabelled as a new run", restore["code_zip_sha256"] == lineage["verified_historical_code_zip_sha256"] and restore["data_zip_sha256"] == lineage["verified_historical_data_zip_sha256"])
    for name, expected in lineage["runtime_file_sha256"].items():
        check("Runtime source unchanged since verified restore: " + name, digest(ROOT / name) == expected)
    with zipfile.ZipFile(OUT / "CW1_MongoDB_JSON.zip") as current:
        check("Native exported collection JSON unchanged since verified restore", all(hashlib.sha256(current.read(n)).hexdigest() == expected for n, expected in lineage["native_collection_json_sha256"].items()))
    identity = json.loads((OUT / "evidence/collection_identity_change.json").read_text())
    check("Formal collection name and import hash match", json.loads(COLLECTION.read_text(encoding="utf-8-sig"))["info"]["name"] == DISPLAY_NAME and digest(COLLECTION) == identity["collection_sha256"])
    check("Only the display name changed from recorded requests", recorded_collection_matches(identity["previous_collection_sha256"]))
    check("Historical clean extraction preserved main DB", restore["main_database_unchanged"])
    check("Requested old-version archive removed", not (ROOT / "_frozen").exists())
    check("Only one active submission directory", not (OUT / "candidate").exists())
    report = {"audited_at_utc": datetime.now(timezone.utc).isoformat(), "checks_passed": len(findings), "checks": findings,
              "old_versions_removed_by_request": True, "runtime_preserved": True, "local_secrets_excluded": True,
              "student_confirmations": ["Proposed assessment scores", "Current video content/duration"]}
    report["restore_evidence_scope"] = "Historical restore hashes and pre-deletion comparison lineage retained; runtime/export JSON unchanged. Collection requests unchanged apart from formal display name. No new full restore or API regression run is claimed."
    (OUT / "evidence/submission_audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    manifest = {p.relative_to(OUT).as_posix(): digest(p) for p in OUT.rglob("*") if p.is_file() and p.name != "SHA256.json" and "__pycache__" not in p.parts}
    (OUT / "SHA256.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("Submission audit passed:", len(findings), "checks; one current version, runtime preserved, local secrets excluded.")


if __name__ == "__main__":
    main()
