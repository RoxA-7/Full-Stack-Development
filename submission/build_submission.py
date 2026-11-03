"""Build the single current CW1 submission pack; historical packs are frozen.

Requires genuine validation evidence and native mongoexport output. No test run,
PDF screenshot or Postman-generated documentation is fabricated by this build.
"""
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = Path(os.environ.get("CW1_OUTPUT_DIR", ROOT / "submission")).resolve()
if not OUT.is_relative_to(ROOT / "submission"):
    raise ValueError("Submission output must stay inside submission/")
OUT.mkdir(parents=True, exist_ok=True)
os.environ["CW1_OUTPUT_DIR"] = str(OUT)

from bson import json_util
import openpyxl
from openpyxl.styles import Alignment, Font
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.platypus import (Image, PageBreak, Paragraph, SimpleDocTemplate,
                               Spacer, Table, TableStyle, XPreformatted)

spec = importlib.util.spec_from_file_location("cw1_pdf_helpers", ROOT / "submission/build_pdfs.py")
pdf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pdf)
from dev.document_postman import walk
from vinyl_api import create_app
from dev.collection_identity import recorded_collection_matches


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def facts():
    export = OUT / "mongoexport"
    report = read_json(export / "export_validation.json")
    for entry in report["exports"]:
        p = export / (entry["collection"] + ".json")
        if hashlib.sha256(p.read_bytes()).hexdigest() != entry["sha256"]:
            raise ValueError("Export fingerprint changed: " + p.name)
    releases = json_util.loads((export / "releases.json").read_text(encoding="utf-8"))
    tracks = [t for r in releases for t in r.get("tracks", [])]
    comments = [c for t in tracks for c in t.get("comments", [])]
    validation = read_json(ROOT / "dev/cw1_review/validation_summary.json")
    tree = ET.parse(ROOT / "dev/cw1_review/final_pytest.xml")
    suites = list(tree.getroot().iter("testsuite"))
    test_stats = {key: sum(int(s.get(key, 0)) for s in suites) for key in ["tests", "failures", "errors", "skipped"]}
    if test_stats["failures"] or test_stats["errors"] or test_stats["skipped"]:
        raise ValueError("Full pytest evidence must have no failures/errors/skips")
    if validation["failure_count"] or not validation["main_database_unchanged"]:
        raise ValueError("Newman validation or main-database preservation failed")
    if not recorded_collection_matches(validation["collection_sha256"]):
        raise ValueError("Collection changed since Newman execution; rerun validation before building")
    gui = read_json(ROOT / "dev/cw1_review/gui_run_summary.json")
    session = read_json(ROOT / "dev/cw1_review/gui_session_summary.json")
    if gui["failed"] or gui["requests"] != validation["stats"]["requests"]["total"] or not gui["source_requests_match"]:
        raise ValueError("Current desktop Runner evidence is incomplete or failed")
    if gui["collection_sha256"] != validation["collection_sha256"] or session["collection_sha256"] != gui["collection_sha256"]:
        raise ValueError("Desktop/CLI executions are not for the same current collection")
    if not session["main_database_unchanged"] or not session["review_database_removed"]:
        raise ValueError("Desktop review session was not safely cleaned up")
    screenshot = ROOT / "docs/evidence/postman_runner_current.png"
    if hashlib.sha256(screenshot.read_bytes()).hexdigest() != gui["screenshot_sha256"]:
        raise ValueError("Current Runner screenshot changed after evidence processing")
    return {"operations": len(list(create_app(db=object()).url_map.iter_rules())), "gui": gui, "gui_session": session, "releases": len(releases), "tracks": len(tracks), "comments": len(comments),
            "demo_comments": sum(c.get("is_demo") is True for c in comments),
            "missing_year": sum(r.get("year") is None for r in releases),
            "missing_country": sum(r.get("country") is None for r in releases),
            "missing_duration": sum(t.get("duration_seconds") is None for t in tracks),
            "countries_nonnull": len({r["country"] for r in releases if r.get("country") is not None}),
            "genres": len({g for r in releases for g in r.get("genres", [])}),
            "styles": len({g for r in releases for g in r.get("styles", [])}),
            "artists": len({a["name"] for r in releases for a in r.get("artists", [])}),
            "users": len(json_util.loads((export / "users.json").read_text(encoding="utf-8"))),
            "collections": {e["collection"]: e["documents"] for e in report["exports"]},
            "pytest": test_stats, "newman": validation,
            "video": "The current recording is the student's responsibility; this packaging step does not verify a video."}


def para(text, style="body"):
    return pdf.para(text, style)


def make_pdf(name, title, story, *, pagesize=A4):
    doc = SimpleDocTemplate(str(OUT / name), pagesize=pagesize, rightMargin=16*mm,
                            leftMargin=16*mm, topMargin=18*mm, bottomMargin=18*mm,
                            title=title, author="Weiqi Luo - B01089309")
    def footer(c, d):
        c.setFont("Body", 8)
        c.setFillColor(colors.HexColor("#526274"))
        c.drawString(16*mm, 10*mm, "Weiqi Luo | B01089309 | Current submission")
        c.drawRightString(pagesize[0]-16*mm, 10*mm, str(d.page))
    doc.build([para(title, "h1"), para(datetime.now(timezone.utc).strftime("%d %B %Y") + " | Current submission; historical test execution times are stated separately.", "small"), *story], onFirstPage=footer, onLaterPages=footer)


def build_assessment(f):
    rows = [
        ("Choice of Dataset", 15, 8.0, "J", "10,000 official-source editions; two populated ID-bearing embedded collection levels, varied BSON types and explained transformations. Multiple subdocument collections support the rubric's additional-merit example. Capped selection is not representative; synthetic comments are explicitly labelled."),
        ("Database Functionality", 25, 8.0, "J", "Three-level CRUD plus compound/range queries, aggregation and explainable weighted set-intersection recommendations. Ordered reasons, stable facets, idempotent PUT and revision conflicts are independently tested, including a full-dataset oracle. Operator references and alternatives documented; no unmeasured index speedup claimed."),
        ("API Structure", 25, 8.0, "J", f"{f['operations']} operations in five Blueprints, RESTful resources, full metadata PUT and unchanged partial PATCH. The similar-edition endpoint directly supports a music detail-page feature with transparent reasons. Quality and domain usefulness, not endpoint count, justify the proposed band. No OpenAPI/production claim."),
        ("Usability", 25, 8.2, "J", "Type/range/size/duplicate-key validation, informative errors, stable pagination, JWT revocation, author/admin permissions and safe reviewer setup. Similarity reasons and honest empty results are explicit. These address the rubric's polishing examples; optional frontend/deployment absence is not an automatic deduction. No throttling/password-reset claim."),
        ("Submission Package", 10, 8.0, "J", f"Current source/data, listing, route summary, official grid and Postman reference supplied. Real current GUI Runner: {f['gui']['requests']} requests/{f['gui']['passed']} passed assertions; separate pytest/Newman and clean-restore evidence. Proposed band is conditional on student-confirmed off-device video quality; video was not reviewed here."),
    ]
    workbook = openpyxl.load_workbook(ROOT / "CW1 Assessment Grid.xlsx")
    sheet = workbook.active
    sheet["B2"] = "Name: Weiqi Luo"
    sheet["D2"] = "Student ID: B01089309"
    for index, (_, weight, score, column, comment) in enumerate(rows):
        comment_row, score_row = 5 + 2*index, 6 + 2*index
        for col in range(4, 11):
            sheet.cell(comment_row, col).value = None
            sheet.cell(score_row, col).value = None
        sheet[f"{column}{comment_row}"] = comment
        sheet[f"{column}{comment_row}"].alignment = Alignment(wrap_text=True, vertical="top")
        sheet[f"{column}{score_row}"] = score
        sheet[f"{column}{score_row}"].number_format = '0.0" / 10"'
        sheet.row_dimensions[comment_row].height = 155
    sheet["B18"] = "PROPOSED SELF-ASSESSMENT - student confirmation required; not an awarded mark."
    sheet["B18"].font = Font(bold=True, color="9C3D10")
    sheet.print_options.horizontalCentered = True
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A3
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 1
    sheet.print_area = "B1:J18"
    workbook.save(OUT / "CW1_Assessment_Grid_Completed.xlsx")
    total = sum(weight * score / 10 for _, weight, score, _, _ in rows)
    story = [para("Completed values from the supplied Assessment Grid. Each criterion selects one band column only. All proposed scores must be reviewed and confirmed by the student before use.", "body"),
             para(f"Indicative weighted self-assessment: {total:.2f}/100. This is neither an awarded grade nor a prediction.", "body")]
    story.append(pdf.make_table(["Criterion", "Weight", "Selected band", "Proposed /10", "Short justification"],
                               [[n, f"{w}%", "80+ (J)" if band == "J" else "70-79 (I)", f"{s:.1f}", c] for n,w,s,band,c in rows],
                               [90, 38, 68, 55, 259], align_center=(1,2,3)))
    story += [Spacer(1, 8*mm), para("Verified submission facts", "h2"),
              para(f"{f['releases']:,} releases; {f['tracks']:,} tracks; {f['comments']:,} comments, all {f['demo_comments']:,} labelled demonstration data. {f['users']} exported users. {f['countries_nonnull']} non-null country/market values; {f['genres']} genres; {f['styles']} styles; {f['artists']:,} distinct artist name strings."),
              para(f"Missing values retained honestly: {f['missing_year']} release years, {f['missing_country']} release countries and {f['missing_duration']:,} track durations. No listening opinion or market popularity is inferred from demo comments."),
              para(f"Current pytest: {f['pytest']['tests']} passed, zero failures/errors/skips. Current Newman: {f['newman']['stats']['requests']['total']} requests / {f['newman']['stats']['assertions']['total']} assertions / zero failures. Historical Postman GUI: 77 requests / 127 assertions / zero failures. These are separate executions."),
              para(f["video"]),
              para(f"Current desktop Postman Runner: {f['gui']['requests']} requests / {f['gui']['passed']} passed assertions / {f['gui']['failed']} failed. Proposed bands remain student-confirmation items, not awarded marks. Off-device video content/duration not inspected. See docs/HIGH_BAND_EVIDENCE.md and docs/SIMILAR.md for rationale and limits.")]
    make_pdf("CW1_Self_Evaluation.pdf", "CW1 Self-Evaluation - Proposed Completed Assessment Grid", story)
    (OUT / "SELF_EVALUATION_CONFIRMATION.txt").write_text("Proposed /10 scores: 8.0, 8.0, 8.0, 8.2, 8.0. Weighted total: %.2f/100. Student review/confirmation required. Do not treat these as awarded marks.\n" % total, encoding="utf-8")


def build_test_report(f):
    data = read_json(ROOT / "dev/cw1_review/newman_review_run.json")
    story = [para("1. Current regression (Newman)", "h2"),
             para(f"Executed: {f['newman']['executed_at_utc']}. Imported 10,000 releases into an owned disposable database, created a new local reviewer admin, and ran {f['newman']['stats']['requests']['total']} requests with preserved stage assertions and PUT/recommendation checks."),
             para(f"{f['newman']['stats']['requests']['total']} requests, {f['newman']['stats']['assertions']['total']} assertions, zero failed assertions/requests. Main cw1_vinyl database fingerprints matched before and after. Temporary database/server were removed. Evidence JSON contains redacted credentials and tokens."),
             para(f"Recorded full pytest run: {f['pytest']['tests']} passed; zero failures, errors or skipped tests. XML evidence retains its original execution date; repackaging is not a new full regression run."),
             para("The current import is formally named COM661 Vinyl Record Discussion API. Historical runs keep their original collection name; only the display name and filename changed, with the request content and original recorded SHA-256 verified separately."),
             para("2. Actual current Postman Collection Runner", "h2"),
             para(f"Desktop GUI execution: {f['gui']['requests']} requests / {f['gui']['passed']} passed assertions / {f['gui']['failed']} failed, captured at {f['gui']['executed_at_utc']}. The owned HTTP log matches the full current request sequence, statuses, query keys and literal query values. Screenshots are actual application captures, not CLI renderings or an older run relabelled. Native GUI JSON export requires a paid plan; it was not purchased or bypassed. This screenshot/log summary is not misrepresented as a native export. The original 77/127 historical evidence is retained separately.")]
    screenshot = ROOT / "docs/evidence/postman_runner_current.png"
    if screenshot.exists():
        image = Image(str(screenshot)); image.drawWidth=178*mm; image.drawHeight=178*mm*800/1280
        story.append(image)
    else:
        story.append(para("Runner screenshot unavailable; this requirement remains outstanding."))
    setup_image = Image(str(ROOT / "docs/evidence/postman_runner_current_setup.png"))
    setup_image.drawWidth = 178*mm
    setup_image.drawHeight = 178*mm*800/1280
    story += [PageBreak(), para("Desktop Runner setup: 94 of 94 selected", "h2"), setup_image,
              para("The actual desktop setup capture identifies the complete selected collection. The results screenshot and independently correlated owned-server log identify the completed run. CLI request/assertion details below are separately labelled as Newman evidence.")]
    story += [PageBreak(), para("3. Current request-by-request results (Newman)", "h2")]
    rows = []
    for index, e in enumerate(data["run"]["executions"],1):
        assertions = e.get("assertions", [])
        failed = sum(bool(a.get("error")) for a in assertions)
        rows.append([str(index), e["item"]["name"], str(e["response"]["code"]), str(len(assertions)), str(failed)])
    story.append(pdf.make_table(["#", "Meaningful request/test purpose", "HTTP", "Assertions", "Failed"], rows,
                                [22, 352, 40, 55, 41], align_center=(0,2,3,4)))
    story += [PageBreak(), para("4. Individual assertion results", "h2")]
    for e in data["run"]["executions"]:
        story.append(para(e["item"]["name"], "h3"))
        for a in e.get("assertions", []):
            story.append(para(("FAIL" if a.get("error") else "PASS") + " - " + a["assertion"], "small"))
    make_pdf("CW1_Postman_Test_Report.pdf", "CW1 Postman / Newman Automated Test Report", story)


def build_supplement():
    """Explicit supplement: not misrepresented as Postman-generated output."""
    data = read_json(ROOT / "postman/COM661_Vinyl_API_Documentation.postman_collection.json")
    story = [para("Supplemental readable reference generated from the documented Postman collection. This document is NOT Postman's own generated PDF; the formal Postman-generated document is supplied separately."),
             para(data["info"]["description"])]
    for item in data["item"]:
        story += [PageBreak(), para(item["name"], "h2")]
        for line in item["request"]["description"].splitlines():
            if line.strip():
                story.append(para(line.replace("**", "").replace("`", ""), "bodyc"))
        for response in item.get("response", []):
            story.append(para(response["name"], "h3"))
            text = response.get("body", "") or "(No response body)"
            # Keep large pagination samples readable without pretending this is the full JSON.
            if len(text) > 6000:
                text = text[:6000] + "\n... [excerpt; complete real response is saved in the collection]"
            # Backend's line-aware wrapper handles long values without clipped text.
            story.append(XPreformatted(pdf.code_markup(text), pdf.S["code"]))
    make_pdf("CW1_API_Reference_Supplement.pdf", "CW1 API Reference - Parameter and Response Supplement", story)


def build_listing_and_endpoints():
    pdf.MAIN_FILES = ["app.py"] + [p.relative_to(ROOT).as_posix() for p in sorted((ROOT / "vinyl_api").glob("*.py"))] + [p.relative_to(ROOT).as_posix() for p in sorted((ROOT / "tests").glob("*.py"))]
    pdf.APPENDIX_FILES = ["dev/auth_test_support.py", "dev/stats_test_support.py", "dev/bootstrap_admin.py"] + [p.relative_to(ROOT).as_posix() for p in sorted((ROOT / "data").glob("*.py"))]
    pdf.build_code_listing()
    pdf.build_endpoints_from_app()


def build_archive_readme(f):
    rows = "\n".join(f"| `{name}.json` | {count:,} |" for name,count in f["collections"].items())
    text = f"""# Native MongoDB collection export

Source: local cw1_vinyl. Generated and field-verified by MongoDB Database Tools
mongoexport 100.14.0 using --jsonArray --jsonFormat=canonical; files are native
stdout bytes, not Python-generated replacement JSON. Export validation and
SHA-256 manifest are supplied in evidence/.

| Collection file | Documents |
|---|---:|
{rows}

releases contains {f['tracks']:,} embedded tracks and {f['comments']:,} comments;
all comments are explicitly labelled demonstration data. Users contain bcrypt
hashes, never seed plaintext passwords. _auth_revocations is currently empty
because tokens expire; the collection is nevertheless exported.

Restore nonempty files into a NEW database using mongoimport --jsonArray;
see docs/REVIEW_SETUP.md in the code ZIP. Keep but do not import the empty []
revocation file: Database Tools 100.14.0 rejects empty arrays; the API creates
that collection lazily on logout. Do not use --drop. Indexes are not included
by mongoexport. Create a new administrator with the local bootstrap
tool and your own password; no original credential file is needed.
"""
    (OUT / "mongoexport/README.md").write_text(text, encoding="utf-8")


def build_readme(f):
    artifacts = []
    for p in sorted(OUT.glob("*")):
        if p.is_file() and p.suffix in {".pdf", ".zip", ".xlsx"}:
            artifacts.append(f"| `{p.name}` | {p.stat().st_size:,} |")
    text = """# CW1 current submission pack

Student: Weiqi Luo | B01089309

This is the single current submission directory. Old submission versions and
temporary restore copies have been deleted at the student's request.
There is no candidate subdirectory. Import
postman/COM661_Vinyl_Record_Discussion_API.postman_collection.json from the
project or code ZIP. Its formal name is COM661 Vinyl Record Discussion API
(94 requests). The separate Final API Reference documents 25 API operations.
This build does not upload to Blackboard or verify a video.

## Artifacts

| File | Bytes |
|---|---:|
""" + "\n".join(artifacts) + f"""

- Code ZIP: backend, tests, safe environment template and review setup docs.
- MongoDB ZIP: {len(f['collections'])} actual collections exported natively,
  including the empty revocation collection.
- Source Dataset ZIP: optional preparation/source evidence, not required for API restore.
- Completed assessment XLSX/PDF: **proposed** /10 scores requiring student confirmation.
- Test report: actual GUI Runner screenshots and correlated log evidence, plus separate Newman results; not a fabricated native GUI JSON export. Historical evidence keeps its original collection name; only the current import display name was changed, with the request content verified unchanged.
- API Reference Supplement: generated helper, not a substitute for Postman's own PDF.

## Verified facts

{f['releases']:,} releases / {f['tracks']:,} tracks / {f['comments']:,} demo comments;
{f['users']} exported users. Missing year {f['missing_year']}, country {f['missing_country']},
track duration {f['missing_duration']:,}. {f['operations']} API operations; PATCH retained,
administrator PUT replaces the complete writable release metadata. Explainable
similar-edition recommendations add score/reasons without using demo comments.

Recorded full pytest evidence: {f['pytest']['tests']} passed (zero failures/errors/skips); original execution date retained.
Current Newman: {f['newman']['stats']['requests']['total']} requests / {f['newman']['stats']['assertions']['total']} assertions / zero failures, isolated imported DB.
Current GUI Runner: {f['gui']['requests']} requests / {f['gui']['passed']} passed assertions / zero failures.
Historical GUI run: 77 requests / 127 assertions / zero failures, 13 October 2026.
Main database fingerprints matched across validation.

## Review before any upload

1. Confirm the proposed self-evaluation scores.
2. PUT and explainable recommendations are now implemented; PATCH remains unchanged. These are additional to the previously recorded video.
3. Confirm final Postman-generated documentation is present and readable.
4. The current video remains the student's responsibility; this build did not inspect it.
5. Decide personally whether and how to update an existing Blackboard submission.

Read docs/REVIEW_SETUP.md inside the code ZIP for a fresh-machine import and
administrator setup. Never upload .secrets, local credential files or the full backup.
"""
    (OUT / "README.md").write_text(text, encoding="utf-8")


def main():
    pdf.register_fonts()
    f = facts()
    (OUT / "verified_facts.json").write_text(json.dumps(f, ensure_ascii=False, indent=2), encoding="utf-8")
    build_archive_readme(f)
    evidence = OUT / "evidence"
    evidence.mkdir(exist_ok=True)
    for name in ["final_pytest.xml", "validation_summary.json", "newman_review_run.json", "newman_review_cli.txt", "gui_run_summary.json", "gui_session_summary.json", "gui_http_validation.json", "published_reference_source.json"]:
        shutil.copy2(ROOT / "dev/cw1_review" / name, evidence / name)
    shutil.copy2(OUT / "mongoexport/export_validation.json", evidence / "export_validation.json")
    for name in ["postman_runner_2026-10-13.png", "postman_runner_current.png", "postman_runner_current_setup.png"]:
        screenshot = ROOT / "docs/evidence" / name
        if screenshot.exists():
            shutil.copy2(screenshot, evidence / screenshot.name)
    build_assessment(f)
    build_test_report(f)
    build_supplement()
    build_listing_and_endpoints()
    # Preserve the genuine Postman-generated PDF; never substitute a generated
    # helper or an older printout for missing authenticated documentation.
    formal = OUT / "CW1_API_Documentation.pdf"
    if not formal.exists():
        raise ValueError("Genuine current Postman PDF is required; print it before packaging")
    if (OUT / "CW1_API_Documentation.provenance.json").exists():
        provenance = read_json(OUT / "CW1_API_Documentation.provenance.json")
        if provenance["collection_sha256"] != hashlib.sha256((ROOT / "postman/COM661_Vinyl_API_Documentation.postman_collection.json").read_bytes()).hexdigest():
            raise ValueError("Published Postman PDF is stale; update/reprint the reference before packaging")
        if provenance["pdf_sha256"] != hashlib.sha256(formal.read_bytes()).hexdigest():
            raise ValueError("Formal PDF changed after the authenticated provenance check")
        (OUT / "POSTMAN_DOCUMENTATION_STATUS.txt").unlink(missing_ok=True)
    for script in ["build_archives.py", "build_dataset_zip.py"]:
        subprocess.run([sys.executable, str(ROOT / "submission" / script)], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    for p in OUT.glob("*.zip"):
        with zipfile.ZipFile(p) as archive:
            if archive.testzip():
                raise ValueError("Corrupt archive: " + p.name)
    build_readme(f)
    manifest = {p.relative_to(OUT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in OUT.rglob("*") if p.is_file() and p.name != "SHA256.json" and "__pycache__" not in p.parts}
    (OUT / "SHA256.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("Current submission built:", OUT)
    print("Facts:", f["releases"], "releases;", f["pytest"]["tests"], "pytest passed;", f["newman"]["stats"]["requests"]["total"], "requests /", f["newman"]["stats"]["assertions"]["total"], "Newman assertions")
    print("Student confirmation required for proposed self-evaluation scores; no Blackboard action performed.")


if __name__ == "__main__":
    main()
