"""Audit candidate artifacts, consistency, preservation and local-secret exclusion."""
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
OUT = ROOT / "submission/candidate"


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
    check("Current GUI evidence matches current collection without inventing a paid native export", gui["failed"] == 0 and gui["source_requests_match"] and gui["collection_sha256"] == digest(ROOT / "postman/COM661_Vinyl_API_Test_Suite.postman_collection.json") and gui["native_gui_json_export"] is False)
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
    baseline = ROOT.parent / (ROOT.name + "_backup_20261030_132857")
    check("Verified prior-version backup exists", (baseline / "BACKUP_SHA256.csv").exists())
    originals = list((ROOT / "submission").glob("CW1_*.pdf")) + list((ROOT / "submission").glob("CW1_*.zip"))
    originals += [ROOT / n for n in ["COM661 CW1 Specification.pdf", "API Coursework Clinic - Detail.pdf", "API Coursework Clinic - Slides.pdf", "CW1 Assessment Grid.xlsx", "Top 5 Tips for Dataset Preparation.pdf"]]
    for path in originals:
        check("Original preserved: " + path.relative_to(ROOT).as_posix(), digest(path) == digest(baseline / path.relative_to(ROOT)))
    restore = json.loads((OUT / "evidence/clean_restore_validation.json").read_text())
    check("Clean extraction/restore evidence is for the current ZIPs", restore["code_zip_sha256"] == digest(code) and restore["data_zip_sha256"] == digest(OUT / "CW1_MongoDB_JSON.zip"))
    check("Clean extraction preserved main DB", restore["main_database_unchanged"])
    report = {"audited_at_utc": datetime.now(timezone.utc).isoformat(), "checks_passed": len(findings), "checks": findings,
              "originals_preserved": True, "local_secrets_excluded": True,
              "student_confirmations": ["Proposed assessment scores", "Off-device video content/duration"]}
    (OUT / "evidence/candidate_audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    manifest = {p.relative_to(OUT).as_posix(): digest(p) for p in OUT.rglob("*") if p.is_file() and p.name != "SHA256.json"}
    (OUT / "SHA256.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("Candidate audit passed:", len(findings), "checks; original artifacts unchanged; local secrets excluded.")


if __name__ == "__main__":
    main()
