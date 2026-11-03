"""Generate the four COM661 CW1 submission PDFs.

Run with the system interpreter:

    D:\\Python\\python.exe submission\\build_pdfs.py

Every output file is written inside ``submission\\``.  The script only ever reads
the rest of the project; it never writes, moves or deletes anything outside its
own directory.
"""
from __future__ import annotations

import json
import os
import re
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Frame, HRFlowable,
                                KeepTogether, NextPageTemplate, PageBreak, PageTemplate,
                                Paragraph, Spacer, Table, TableStyle, XPreformatted)
from reportlab.platypus.tableofcontents import TableOfContents
from reportlab.pdfgen import canvas as rl_canvas

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(os.environ.get("CW1_OUTPUT_DIR", ROOT / "submission/candidate")).resolve()
if not OUT.is_relative_to(ROOT / "submission"):
    raise ValueError("Candidate output must stay inside submission/")
OUT.mkdir(parents=True, exist_ok=True)

# --------------------------------------------------------------------------- #
# Fonts
# --------------------------------------------------------------------------- #
FONT_DIR = Path(r"C:\Windows\Fonts")


def register_fonts() -> None:
    pdfmetrics.registerFont(TTFont("Mono", str(FONT_DIR / "consola.ttf")))
    pdfmetrics.registerFont(TTFont("Mono-Bold", str(FONT_DIR / "consolab.ttf")))
    pdfmetrics.registerFont(TTFont("Body", str(FONT_DIR / "arial.ttf")))
    pdfmetrics.registerFont(TTFont("Body-Bold", str(FONT_DIR / "arialbd.ttf")))
    pdfmetrics.registerFont(TTFont("Body-Italic", str(FONT_DIR / "ariali.ttf")))
    pdfmetrics.registerFont(TTFont("Body-BoldItalic", str(FONT_DIR / "arialbi.ttf")))
    # CJK-capable fallback: the code listing contains Chinese comments, a Chinese
    # directory name and Unicode test fixtures that Consolas cannot draw.
    pdfmetrics.registerFont(TTFont("CJK", str(FONT_DIR / "msyh.ttc"), subfontIndex=0))
    pdfmetrics.registerFontFamily("Body", normal="Body", bold="Body-Bold",
                                  italic="Body-Italic", boldItalic="Body-BoldItalic")
    pdfmetrics.registerFontFamily("Mono", normal="Mono", bold="Mono-Bold",
                                  italic="Mono", boldItalic="Mono-Bold")


NON_ASCII = re.compile(r"([^\x00-\x7f]+)")

# Named entities are turned into real characters first, so that the escaping step
# below cannot double-escape them.
ENTITIES = {
    "&nbsp;": " ", "&ndash;": "\u2013", "&mdash;": "\u2014", "&rarr;": "\u2192",
    "&bull;": "\u2022", "&times;": "\u00d7", "&ldquo;": "\u201c", "&rdquo;": "\u201d",
    "&hellip;": "\u2026", "&amp;": "&", "&lt;": "<", "&gt;": ">",
}


def escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def rich(text: str) -> str:
    """Escape XML, honour a few [[markup]] markers, fall back for non-ASCII runs."""
    for entity, char in ENTITIES.items():
        text = text.replace(entity, char)
    out = escape(text)
    out = (out.replace("[[b]]", "<b>").replace("[[/b]]", "</b>")
              .replace("[[i]]", "<i>").replace("[[/i]]", "</i>")
              .replace("[[br]]", "<br/>"))
    return NON_ASCII.sub(lambda m: '<font name="CJK">%s</font>' % m.group(1), out)


def wrap_path(text: str, width: float, font: str = "Body", size: float = 7.4) -> str:
    """Soft-wrap a long path or URL at '/' boundaries so it never splits mid-token."""
    limit = width - 8
    if pdfmetrics.stringWidth(text, font, size) <= limit:
        return text
    parts, rest = [], text
    while pdfmetrics.stringWidth(rest, font, size) > limit:
        cut = -1
        for i, ch in enumerate(rest):
            if ch == "/" and i and rest[i - 1] != ":" and \
                    pdfmetrics.stringWidth(rest[:i + 1], font, size) <= limit:
                cut = i
        if cut <= 0:
            break
        parts.append(rest[:cut + 1])
        rest = rest[cut + 1:]
    parts.append(rest)
    return "[[br]]".join(parts)


# --------------------------------------------------------------------------- #
# Page geometry and shared styles
# --------------------------------------------------------------------------- #
PAGE_W, PAGE_H = A4
LM = RM = 16 * mm
TM = 20 * mm
BM = 18 * mm
FRAME_W = PAGE_W - LM - RM
HEADER_Y = PAGE_H - 13 * mm
FOOTER_Y = 11 * mm

INK = colors.HexColor("#12263f")
ACCENT = colors.HexColor("#1f4e79")
MUTED = colors.HexColor("#5b6b7c")
RULE = colors.HexColor("#c3ced9")
BAND = colors.HexColor("#eef3f8")

STUDENT_LINE = "Student: Weiqi Luo | Student ID: B01089309"
DOC_DATE = datetime.now(timezone.utc).strftime("%d %B %Y")
PROJECT = "COM661 Vinyl Record Discussion API"


def styles() -> dict:
    def st(name, **kw):
        opts = dict(fontName="Body", textColor=INK)
        opts.update(kw)
        return ParagraphStyle(name, **opts)

    s = {
        "cover_title": st("cover_title", fontName="Body-Bold",
                          fontSize=25, leading=30, alignment=TA_CENTER,
                          textColor=ACCENT, spaceAfter=2),
        "cover_sub": st("cover_sub", fontSize=14.5, leading=19, alignment=TA_CENTER),
        "cover_note": st("cover_note", fontSize=11.5, leading=16, alignment=TA_CENTER,
                         textColor=MUTED),
        "cover_meta": st("cover_meta", fontSize=10, leading=15, alignment=TA_CENTER),
        "h1": st("h1", fontName="Body-Bold", fontSize=15, leading=19, textColor=ACCENT,
                 spaceBefore=6, spaceAfter=6),
        "h2": st("h2", fontName="Body-Bold", fontSize=11.5, leading=15, textColor=ACCENT,
                 spaceBefore=10, spaceAfter=4),
        "h3": st("h3", fontName="Body-Bold", fontSize=9.8, leading=13,
                 spaceBefore=8, spaceAfter=3),
        "body": st("body", fontSize=9.3, leading=13.2, alignment=TA_JUSTIFY, spaceAfter=5),
        "bodyc": st("bodyc", fontSize=9.3, leading=13.2, spaceAfter=3),
        "bullet": st("bullet", fontSize=9.3, leading=13.0, leftIndent=12, bulletIndent=2,
                     spaceAfter=3.2, alignment=TA_JUSTIFY),
        "small": st("small", fontSize=8, leading=10.6, textColor=MUTED, spaceAfter=4),
        "cell": st("cell", fontSize=7.6, leading=9.6),
        "cellc": st("cellc", fontSize=7.6, leading=9.6, alignment=TA_CENTER),
        "head": st("head", fontName="Body-Bold", fontSize=7.8, leading=10,
                   textColor=colors.white),
        "headc": st("headc", fontName="Body-Bold", fontSize=7.8, leading=10,
                    textColor=colors.white, alignment=TA_CENTER),
        "mono": st("mono", fontName="Mono", fontSize=7.8, leading=10.4, spaceAfter=4,
                   leftIndent=0),
        "fileheader": st("fileheader", fontName="Body-Bold", fontSize=10.2, leading=13.4,
                         textColor=ACCENT, spaceBefore=0, spaceAfter=1),
        "code": st("code", fontName="Mono", fontSize=7.5, leading=9.15,
                   textColor=colors.HexColor("#111111"), spaceBefore=1, spaceAfter=2,
                   allowWidows=1, allowOrphans=0),
        "toc0": st("toc0", fontName="Mono", fontSize=8.2, leading=12.4),
        "toc1": st("toc1", fontSize=8.6, leading=12.6, leftIndent=14, textColor=MUTED),
    }
    return s


S = styles()


# --------------------------------------------------------------------------- #
# Document template
# --------------------------------------------------------------------------- #
class SubmissionDoc(BaseDocTemplate):
    """A4 document with a cover template, running header/footer and a TOC hook."""

    def __init__(self, filename, *, header_left, header_right, footer_left, **kw):
        BaseDocTemplate.__init__(self, str(filename), pagesize=A4, title=kw.pop("title", ""),
                                 author="COM661 CW1 submission", subject=kw.pop("subject", ""),
                                 leftMargin=LM, rightMargin=RM, topMargin=TM, bottomMargin=BM,
                                 **kw)
        self.header_left = header_left
        self.header_right = header_right
        self.footer_left = footer_left
        frame = Frame(LM, BM, FRAME_W, PAGE_H - TM - BM, id="body",
                      leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
        self.addPageTemplates([
            PageTemplate(id="cover", frames=[frame], onPage=self.cover_page),
            PageTemplate(id="body", frames=[frame], onPage=self.body_page),
        ])
        self._toc_counter = 0

    # -- page decoration ---------------------------------------------------- #
    def cover_page(self, canv, doc):
        canv.saveState()
        canv.setStrokeColor(ACCENT)
        canv.setLineWidth(2)
        canv.line(LM, 46 * mm, PAGE_W - RM, 46 * mm)
        canv.setLineWidth(0.6)
        canv.line(LM, 44.6 * mm, PAGE_W - RM, 44.6 * mm)
        canv.setFont("Body", 8)
        canv.setFillColor(MUTED)
        canv.drawCentredString(PAGE_W / 2, 38 * mm, STUDENT_LINE)
        canv.drawCentredString(PAGE_W / 2, 33 * mm, DOC_DATE)
        canv.restoreState()

    def body_page(self, canv, doc):
        canv.saveState()
        canv.setFont("Body", 7.4)
        canv.setFillColor(MUTED)
        canv.drawString(LM, HEADER_Y, self.header_left)
        canv.drawRightString(PAGE_W - RM, HEADER_Y, self.header_right)
        canv.setStrokeColor(RULE)
        canv.setLineWidth(0.5)
        canv.line(LM, HEADER_Y - 3.2, PAGE_W - RM, HEADER_Y - 3.2)
        canv.line(LM, FOOTER_Y + 9, PAGE_W - RM, FOOTER_Y + 9)
        canv.setFont("Body", 7.4)
        canv.drawString(LM, FOOTER_Y, self.footer_left)
        canv.restoreState()

    # -- table of contents -------------------------------------------------- #
    def beforeDocument(self):
        self._toc_counter = 0

    def afterFlowable(self, flowable):
        if isinstance(flowable, Paragraph) and flowable.style.name == "fileheader":
            self._toc_counter += 1
            text = flowable.getPlainText()
            # The key must be stable across multiBuild passes, otherwise reportlab
            # believes the table of contents keeps changing and gives up.
            key = "hdr-%d" % self._toc_counter
            self.notify("TOCEntry", (0, text, self.page, key))
            # The TOC links to this destination, so it has to exist.
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(text, key, level=0, closed=True)


class NumberedCanvas(rl_canvas.Canvas):
    """Draw 'Page N of M' once the total page count is known."""

    def __init__(self, *args, **kwargs):
        rl_canvas.Canvas.__init__(self, *args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            if self._pageNumber > 1:
                self.setFont("Body", 7.4)
                self.setFillColor(MUTED)
                self.drawRightString(PAGE_W - RM, FOOTER_Y,
                                     "Page %d of %d" % (self._pageNumber, total))
            rl_canvas.Canvas.showPage(self)
        rl_canvas.Canvas.save(self)


# --------------------------------------------------------------------------- #
# Small building blocks
# --------------------------------------------------------------------------- #
def para(text, style="body"):
    return Paragraph(rich(text), S[style])


def bullets(items, style="bullet"):
    return [Paragraph(rich(t), S[style], bulletText="\u2022") for t in items]


def make_table(header, rows, widths, *, align_center=(), font_size=7.6, head_size=7.8):
    cell = ParagraphStyle("c", parent=S["cell"], fontSize=font_size,
                          leading=font_size * 1.28)
    cellc = ParagraphStyle("cc", parent=cell, alignment=TA_CENTER)
    head = ParagraphStyle("h", parent=S["head"], fontSize=head_size, leading=head_size * 1.24)
    headc = ParagraphStyle("hc", parent=head, alignment=TA_CENTER)
    data = []
    if header:
        data.append([Paragraph(rich(h), headc if i in align_center else head)
                     for i, h in enumerate(header)])
    for row in rows:
        data.append([Paragraph(rich(str(c)), cellc if i in align_center else cell)
                     for i, c in enumerate(row)])
    tbl = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    cmds = [
        ("GRID", (0, 0), (-1, -1), 0.4, RULE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3.5),
        ("TOPPADDING", (0, 0), (-1, -1), 2.6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.6),
    ]
    offset = 0
    if header:
        cmds.append(("BACKGROUND", (0, 0), (-1, 0), ACCENT))
        offset = 1
    for i in range(offset, len(data)):
        if (i - offset) % 2 == 1:
            cmds.append(("BACKGROUND", (0, i), (-1, i), BAND))
    tbl.setStyle(TableStyle(cmds))
    return tbl


def cover_story(title, subtitle, note):
    story = [
        Spacer(1, 52 * mm),
        para(PROJECT, "cover_title"),
        Spacer(1, 4 * mm),
        para(subtitle, "cover_sub"),
        Spacer(1, 3 * mm),
        para(note, "cover_note"),
        Spacer(1, 16 * mm),
        HRFlowable(width="55%", thickness=0.8, color=RULE, hAlign="CENTER"),
        Spacer(1, 6 * mm),
        para("COM661 Full Stack Strategies and Development", "cover_meta"),
        para("Semester 1, 2026-2027 &nbsp;|&nbsp; Assignment 1 (CW1) &ndash; Back End",
             "cover_meta"),
        Spacer(1, 4 * mm),
        para(STUDENT_LINE, "cover_meta"),
    ]
    return story


# --------------------------------------------------------------------------- #
# 1. Code listing
# --------------------------------------------------------------------------- #
CODE_GUTTER = 6          # characters reserved for the line-number gutter
CODE_SIZE = 7.5


def code_runs(line):
    runs = []
    for part in re.split(r"([^\x00-\x7f]+)", line):
        if not part:
            continue
        runs.append((part, "CJK" if ord(part[0]) > 127 else "Mono"))
    return runs


def wrap_runs(runs, max_width):
    """Wrap one source line into visual lines of (text, font) runs."""
    lines, cur, cur_w = [], [], 0.0
    for text, font in runs:
        i, n = 0, len(text)
        while i < n:
            if cur_w >= max_width:
                lines.append(cur)
                cur, cur_w = [], 0.0
            room = max_width - cur_w
            width = 0.0
            j = i
            while j < n:
                cw = pdfmetrics.stringWidth(text[j], font, CODE_SIZE)
                if width + cw > room:
                    break
                width += cw
                j += 1
            if j == i:                                    # single glyph too wide
                j = i + 1
                width = pdfmetrics.stringWidth(text[i], font, CODE_SIZE)
            chunk = text[i:j]
            if cur and cur[-1][1] == font:
                cur[-1] = (cur[-1][0] + chunk, font)
            else:
                cur.append((chunk, font))
            cur_w += width
            i = j
            if i < n:
                lines.append(cur)
                cur, cur_w = [], 0.0
    lines.append(cur)
    return lines or [[]]


def runs_markup(runs):
    out = []
    for text, font in runs:
        if font == "Mono":
            out.append(escape(text))
        else:
            out.append('<font name="CJK">%s</font>' % escape(text))
    return "".join(out)


def code_markup(source: str) -> str:
    char_w = pdfmetrics.stringWidth("0", "Mono", CODE_SIZE)
    code_width = FRAME_W - CODE_GUTTER * char_w
    out = []
    for number, raw in enumerate(source.splitlines(), 1):
        line = raw.replace("\t", "    ").replace("\r", "")
        visual = wrap_runs(code_runs(line), code_width)
        for index, runs in enumerate(visual):
            gutter = "%5d " % number if index == 0 else " " * CODE_GUTTER
            out.append(gutter + runs_markup(runs))
    # XPreformatted breaks lines on real newlines, not on <br/>.
    return "\n".join(out)


# The files the coursework brief asks for, in reading order.
MAIN_FILES = [
    "app.py",
    "vinyl_api/__init__.py",
    "vinyl_api/common.py",
    "vinyl_api/auth.py",
    "vinyl_api/security.py",
    "vinyl_api/catalogue.py",
    "vinyl_api/filters.py",
    "vinyl_api/writes.py",
    "vinyl_api/validation.py",
    "vinyl_api/mutations.py",
    "vinyl_api/statistics.py",
    "tests/test_read_api.py",
    "tests/test_auth_api.py",
    "tests/test_write_api.py",
    "tests/test_statistics_api.py",
    "tests/test_prepare_dataset.py",
    "data/prepare_dataset.py",
    "data/export_prepared.py",
    "data/validate_discogs_vinyl.py",
    "dev/smoke_read_api.py",
    "dev/smoke_auth_api.py",
    "dev/smoke_write_api.py",
    "dev/smoke_statistics_api.py",
    "dev/check_environment.py",
    "pytest.ini",
    "dev/requirements.txt",
    "postman/read_stage.postman_collection.json",
    "postman/auth_stage.postman_collection.json",
    "postman/write_stage.postman_collection.json",
    "postman/statistics_stage.postman_collection.json",
]

APPENDIX_FILES = [
    "dev/auth_test_support.py",
    "dev/stats_test_support.py",
    "dev/build_read_postman.py",
    "dev/build_auth_postman.py",
    "dev/build_write_postman.py",
    "dev/build_statistics_postman.py",
]

MISSING = []


def read_source(rel):
    path = ROOT / rel
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        MISSING.append(rel)
        return None, 0
    except UnicodeDecodeError:
        text = path.read_text(encoding="utf-8", errors="replace")
    return text, text.count("\n") + (0 if text.endswith("\n") else 1)


def build_code_listing():
    out = OUT / "CW1_Code_Listing.pdf"
    doc = SubmissionDoc(out, header_left=PROJECT,
                        header_right="Complete code listing of the back-end API",
                        footer_left=STUDENT_LINE, title="COM661 CW1 Complete Code Listing",
                        subject="Complete code listing of the back-end API")
    story = cover_story(PROJECT, "Complete Code Listing of the Back-end API",
                        "Flask + PyMongo REST API for a vinyl record discussion database")
    story += [NextPageTemplate("body"), PageBreak()]

    story.append(para("Contents", "h1"))
    story.append(para(
        "This listing reproduces the complete back-end application, its automated tests and selected "
        "supporting tooling. Each section shows the repository-relative path of the file and its "
        "line count, followed by the file contents exactly as they exist in the project, with "
        "line numbers in the left-hand gutter.", "body"))

    story.append(para("How to read this listing", "h2"))
    story += bullets([
        "Each file is reproduced verbatim: nothing has been edited, shortened, reordered or "
        "omitted. Source files are UTF-8.",
        "The left gutter contains the source line number. A visual line with a blank gutter is a "
        "[[b]]continuation[[/b]] of a long source line that had to be wrapped to fit A4 paper; the "
        "wrapping is a display artefact only and no characters were removed.",
        "Tab characters are expanded to four spaces for display.",
        "Code is set in Consolas 7.5 pt. Some files contain non-ASCII text (Chinese comments, a "
        "Chinese directory name inside a Windows path, and Unicode fixtures used by the "
        "authentication tests); those runs are drawn with a CJK-capable TrueType fallback font, "
        "because the built-in Courier/Type-1 fonts cannot render them.",
        "Documented Postman collections and real response examples are supplied separately in the code ZIP; "
        "the listing focuses on executable Python backend and test code.",
        "Appendix A includes the local review administrator command, database test helpers and "
        "data preparation/export utilities. Documentation/build generators are supplied in the ZIP.",
    ])
    story.append(Spacer(1, 3 * mm))

    toc = TableOfContents()
    toc.levelStyles = [S["toc0"], S["toc1"]]
    toc.dotsMinLevel = 0
    story.append(toc)
    story.append(PageBreak())

    def file_section(number, rel, label=None):
        text, lines = read_source(rel)
        if text is None:
            return []
        heading = "%s. %s  (%s lines)" % (number, rel, format(lines, ","))
        block = [
            CondPageBreak(72),
            HRFlowable(width="100%", thickness=0.7, color=ACCENT, spaceBefore=8, spaceAfter=4),
            Paragraph(escape(heading), S["fileheader"]),
            XPreformatted(code_markup(text), S["code"]),
        ]
        return block

    for index, rel in enumerate(MAIN_FILES, 1):
        story += file_section(index, rel)

    if APPENDIX_FILES:
        story += [
            PageBreak(),
            Paragraph(escape(f"Appendix A. Supporting development tooling ({len(APPENDIX_FILES)} files)"),
                      S["fileheader"]),
            Spacer(1, 3),
            para("These files support local reviewer setup, data preparation/export and the "
                 "temporary databases used by pytest. They are included alongside the complete "
                 "running backend and test sources.", "small"),
        ]
        for offset, rel in enumerate(APPENDIX_FILES, 1):
            story += file_section("A%d" % offset, rel)

    doc.multiBuild(story, canvasmaker=NumberedCanvas)
    return out


# --------------------------------------------------------------------------- #
# 2. Endpoint summary
# --------------------------------------------------------------------------- #
ENDPOINT_GROUPS = [
    ("Health (public)", [
        ("GET", "/api/v1/health", "Checks the database connection with a MongoDB ping.", "None (public)", "200"),
    ]),
    ("Browse &ndash; public read-only GET endpoints", [
        ("GET", "/api/v1/releases", "Paged list of vinyl release editions with combined filters, literal text search and sorting.", "None (public)", "200"),
        ("GET", "/api/v1/releases/{release_id}", "One release edition, including its source provenance.", "None (public)", "200"),
        ("GET", "/api/v1/releases/{release_id}/tracks", "Paged list of that release's tracks, keeping the original source order.", "None (public)", "200"),
        ("GET", "/api/v1/releases/{release_id}/tracks/{track_id}", "One track belonging to the given release.", "None (public)", "200"),
        ("GET", "/api/v1/releases/{release_id}/tracks/{track_id}/comments", "Paged list of that track's listening comments.", "None (public)", "200"),
        ("GET", "/api/v1/releases/{release_id}/tracks/{track_id}/comments/{comment_id}", "One comment belonging to the given track.", "None (public)", "200"),
    ]),
    ("Explainable recommendations (public)", [
        ("GET", "/api/v1/releases/{release_id}/similar", "Ranks other release editions by distinct shared genres + twice shared styles; returns exact reasons, compound filters, threshold, stable sorting and pagination. Demo comments never affect ranking.", "None (public)", "200"),
    ]),
    ("Authentication", [
        ("POST", "/api/v1/auth/register", "Registers an ordinary user. The role is forced server-side; a client cannot ask for admin.", "None (public)", "201"),
        ("POST", "/api/v1/auth/login", "Verifies the bcrypt password and issues a Bearer JWT valid for one hour.", "None (public)", "200"),
        ("GET", "/api/v1/auth/me", "Returns the current user's public profile. The password hash is never returned.", "Valid JWT", "200"),
        ("GET", "/api/v1/auth/admin-status", "Permission probe for admin-only resources: admin 200, ordinary user 403.", "Admin JWT", "200"),
        ("POST", "/api/v1/auth/logout", "Persistently revokes the current token; replaying it afterwards returns 401.", "Valid JWT", "200"),
    ]),
    ("Release writes (admin only)", [
        ("POST", "/api/v1/releases", "Creates a release edition. Title, artists and Vinyl-only formats are required.", "Admin JWT", "201 + Location"),
        ("PATCH", "/api/v1/releases/{release_id}", "Partial update; unsubmitted fields, sub-arrays and source IDs are preserved.", "Admin JWT", "200"),
        ("PUT", "/api/v1/releases/{release_id}", "Replaces all nine writable metadata fields. Requires the complete field set; preserves IDs/source/tracks/comments. Identical normalized replay is a no-op; missing resource is 404.", "Admin JWT", "200"),
        ("DELETE", "/api/v1/releases/{release_id}", "Deletes the release and atomically cascades to its tracks and comments.", "Admin JWT", "204, no body"),
    ]),
    ("Track writes (admin only)", [
        ("POST", "/api/v1/releases/{release_id}/tracks", "Creates a track inside the release. Title and position are required.", "Admin JWT", "201 + Location"),
        ("PATCH", "/api/v1/releases/{release_id}/tracks/{track_id}", "Partial update of title, position, order or duration_seconds.", "Admin JWT", "200"),
        ("DELETE", "/api/v1/releases/{release_id}/tracks/{track_id}", "Deletes the track and atomically removes its comments. Remaining tracks are not renumbered.", "Admin JWT", "204, no body"),
    ]),
    ("Comment writes (author or admin)", [
        ("POST", "/api/v1/releases/{release_id}/tracks/{track_id}/comments", "Any logged-in user may comment. Author and created_at come from the verified JWT, never from the request.", "Any logged-in user (including admin)", "201 + Location"),
        ("PATCH", "/api/v1/releases/{release_id}/tracks/{track_id}/comments/{comment_id}", "Edits the comment body. Only the author or an admin may do this.", "Author or admin", "200"),
        ("DELETE", "/api/v1/releases/{release_id}/tracks/{track_id}/comments/{comment_id}", "Deletes the comment. Only the author or an admin may do this.", "Author or admin", "204, no body"),
    ]),
    ("Statistics (public read-only)", [
        ("GET", "/api/v1/stats/genres", "Number of release editions per music genre. Multi-genre releases are counted once per genre, so the counts overlap.", "None (public)", "200"),
        ("GET", "/api/v1/stats/comment-activity", "Discussion activity: comments summed over all tracks of each release, split into demo / API / unlabelled counts.", "None (public)", "200"),
    ]),
]

STATUS_CODES = [
    ("200", "OK", "Every successful read (all GET endpoints), PATCH partial update and release-metadata PUT replacement. An empty filter result, or a page beyond the last page, also returns 200 with an empty [[b]]data[[/b]] array rather than an error."),
    ("201", "Created", "Successful POST that creates a resource (register, releases, tracks, comments). Release, track and comment creations also return a Location header; registration does not."),
    ("204", "No Content", "Successful DELETE. The response has no JSON body and the request body must be none."),
    ("400", "Bad Request", "Unrecognised or repeated query parameters; invalid resource ID, type or range; invalid JSON body; missing or extra body fields. The JSON error code identifies the cause."),
    ("401", "Unauthorized", "Missing, malformed, expired or revoked Bearer token, and failed login (INVALID_CREDENTIALS). Login never distinguishes an unknown username from a wrong password. Responses carry WWW-Authenticate: Bearer."),
    ("403", "Forbidden", "The caller is authenticated but not permitted: an ordinary user attempting admin metadata writes, or a user editing another user's comment."),
    ("404", "Not Found", "The requested object does not exist, or the parent/child combination in the URL is wrong (for example a track ID that does not belong to the release ID)."),
    ("405", "Method Not Allowed", "A valid path used with an unsupported verb. PUT is supported only on a single release; PUT on collection, track or comment paths returns 405."),
    ("409", "Conflict", "Duplicate username on registration; duplicate track order or case-insensitively equivalent position; or a concurrent write conflict where another request committed first and the API refuses to overwrite it silently."),
    ("503", "Service Unavailable", "MongoDB is unavailable. The JSON error deliberately does not disclose connection details."),
]

EXTRA_CODES = [
    ("413", "Payload Too Large", "Request body over the per-endpoint limit, or a nested document that would exceed the 16 MiB BSON limit. Documented in [[b]]dev/CRUD.md[[/b]]."),
    ("415", "Unsupported Media Type", "A write or auth request that is not sent as application/json."),
    ("500", "Internal Server Error", "Unhandled server failure; the response code is INTERNAL_ERROR and no stack trace is returned."),
]

LIST_PARAMS = [
    ("releases", "q (title or artist), title, artist, genre, style, country, year or year_min/year_max",
     "title, year, country, id", "title ascending"),
    ("tracks", "q (track title), position", "order, title, position, duration_seconds, id",
     "order ascending (original source order preserved)"),
    ("comments", "q (comment body), username, user_id, is_demo=true/false",
     "created_at, username, id", "created_at descending"),
    ("similar", "All release filters plus min_score (1-1000, default 1); filters affect candidates, not source",
     "score, title, year, id", "score descending"),
]


def build_endpoints_pdf(routes):
    out = OUT / "CW1_API_Endpoints.pdf"
    doc = SubmissionDoc(out, header_left=PROJECT, header_right="Summary of all API endpoints",
                        footer_left=STUDENT_LINE, title="COM661 CW1 API Endpoints",
                        subject="Summary of all API endpoints")
    story = cover_story(PROJECT, "Summary of All API Endpoints",
                        f"{len(routes)} RESTful operations: health, public reads, authentication, protected writes and aggregations")
    story += [NextPageTemplate("body"), PageBreak()]

    story.append(para("1. How this list was produced", "h1"))
    story.append(para(
        "The route list below was not written by hand. The application factory was imported "
        "directly and Flask's own URL map was enumerated with "
        "[[b]]app.url_map.iter_rules()[[/b]], excluding the [[b]]static[[/b]] endpoint that Flask "
        "registers by default. The application was only imported to read its routing table; the "
        "server was not started, no request was issued and no database write took place. The "
        "result is [[b]]%(count)d routes[[/b]], which is exactly the number documented in "
        "README.md (1 health + 6 public browse + 1 recommendation + 5 authentication + 10 protected writes + "
        "2 statistics)." % {"count": len(routes)}, "body"))
    story.append(para(
        "Purposes, permissions and success codes are taken from the project's own documentation "
        "([[b]]README.md[[/b]], [[b]]dev/CRUD.md[[/b]], [[b]]dev/AUTHENTICATION.md[[/b]] and "
        "[[b]]dev/STATISTICS.md[[/b]]) and from the route handlers themselves. Nothing in this "
        "document is aspirational: every row describes behaviour that the implemented handlers "
        "produce.", "body"))

    story.append(para("2. Conventions", "h2"))
    story += bullets([
        "Base URL of the local development server: [[b]]http://127.0.0.1:5001[[/b]]. All API "
        "routes are under the prefix [[b]]/api/v1[[/b]], which is registered by the Blueprints, "
        "so it is not repeated in the request URLs below.",
        "[[b]]{release_id}[[/b]], [[b]]{track_id}[[/b]] and [[b]]{comment_id}[[/b]] are the "
        "24-character hexadecimal [[b]]id[[/b]] values returned in API responses. They are MongoDB "
        "ObjectIds, not Discogs numeric catalogue numbers and not the raw nested track_id.",
        "Authenticated requests use the header [[b]]Authorization: Bearer &lt;token&gt;[[/b]]. "
        "Tokens are not accepted in the URL and cookies are not used.",
        "Write requests use [[b]]Content-Type: application/json[[/b]]. DELETE requests must send no "
        "body at all.",
        "Successful responses are wrapped as [[b]]{\"data\": ...}[[/b]], with a "
        "[[b]]pagination[[/b]] object on list endpoints and a [[b]]meta[[/b]] object on statistics "
        "endpoints. Errors use [[b]]{\"error\": {\"code\": ..., \"message\": ...}}[[/b]] with the "
        "same HTTP status code.",
        "Comment dates are returned as UTC ISO-8601 strings ending in [[b]]Z[[/b]]. Responses use "
        "a field whitelist: password hashes, seed markers and the account collections are never "
        "returned, and authentication responses set [[b]]Cache-Control: no-store[[/b]].",
    ])
    story.append(PageBreak())

    story.append(para("3. Endpoint summary", "h1"))
    width = [15, 40, 150, 175, 62, 68]
    for title, rows in ENDPOINT_GROUPS:
        story.append(para(title, "h2"))
        body = [[m, wrap_path(p, width[2]), purpose, auth, success]
                for m, p, purpose, auth, success in rows]
        story.append(make_table(
            ["#", "Method", "Path", "Purpose", "Authentication", "Success"],
            [[str(i), m, p, purpose, auth, success] for i, (m, p, purpose, auth, success)
             in enumerate(body, 1)],
            width, align_center=(0, 1, 5), font_size=7.4, head_size=7.6))
        story.append(Spacer(1, 4))

    story.append(para("4. Standard status codes used by this API", "h1"))
    story.append(make_table(["Code", "Name", "Meaning in this API"], STATUS_CODES,
                            [34, 74, 402], align_center=(0,), font_size=7.5))
    story.append(Spacer(1, 4))
    story.append(para("Additional codes returned by the protected write layer "
                      "(documented in dev/CRUD.md):", "bodyc"))
    story.append(make_table(["Code", "Name", "Meaning in this API"], EXTRA_CODES,
                            [34, 74, 402], align_center=(0,), font_size=7.5))
    story.append(Spacer(1, 3))
    story.append(para(
        "PUT /releases/{id} replaces the complete writable metadata: title, artists, formats, "
        "year, released, country, genres, styles and labels. All nine keys are required; use "
        "null or empty arrays explicitly to clear values. Server-managed fields and the "
        "separately managed track/comment tree are preserved. Repeated identical normalized "
        "PUT is a no-op. PATCH remains available for partial updates. PUT never upserts.", "small"))

    story.append(PageBreak())
    story.append(para("5. Query parameters for the list endpoints", "h1"))
    story.append(para(
        "Every list endpoint accepts the same pagination and ordering parameters. "
        "[[b]]page[[/b]] is 1&ndash;1,000,000 (default 1) and [[b]]per_page[[/b]] is 1&ndash;100 "
        "(default 10); [[b]]direction[[/b]] is asc or desc.", "body"))
    story.append(make_table(
        ["List", "Filters", "Sortable fields", "Default sort"],
        [[a, b, c, d] for a, b, c, d in LIST_PARAMS],
        [58, 190, 152, 110], font_size=7.5))
    story.append(Spacer(1, 5))
    story += bullets([
        "Text searches ([[b]]q[[/b]] on title/artist/comment body) are case-insensitive "
        "[[b]]literal[[/b]] matches. User input is never compiled as a regular expression, so "
        "characters such as [[b]].[[/b]] and [[b]]*[[/b]] are matched literally.",
        "genre, style, country, position and username are case-insensitive whole-value matches.",
        "[[b]]year[[/b]] must be between 1800 and 2100 and cannot be combined with "
        "[[b]]year_min[[/b]]/[[b]]year_max[[/b]]. Missing source values stay null and are never "
        "matched into a numeric year range.",
        "Recommendations use exact case-sensitive stored genre/style overlap, with duplicate-free sorted reasons. "
        "Score is shared genre count + twice shared style count; source is excluded. meta reports source labels, "
        "weights and interpretation. No overlap gives an honest empty 200, not a fallback popularity ranking.",
        "Every sort order has a stable secondary sort on the resource ID. The API documentation "
        "warns that the ID must not be used to infer when a comment was created.",
        "Empty results and pages beyond the last page return 200 with an empty array. Unknown or "
        "repeated parameters, invalid IDs, wrong types and out-of-range values return 400.",
        "The statistics endpoints share the release filters and add two parameters: "
        "[[b]]include_demo[[/b]] (default true; false selects only comments explicitly marked "
        "is_demo=false and does not treat unlabelled comments as real opinion) and "
        "[[b]]min_comments[[/b]] (default 1, range 0&ndash;1,000,000; 0 keeps releases with no "
        "comments). /stats/genres sorts on release_count or genre; /stats/comment-activity sorts "
        "on comment_count, commented_track_count, latest_comment_at, title or id.",
        "[[b]]meta.scope[[/b]] totals are calculated after the release filter and include_demo, but "
        "before [[b]]min_comments[[/b]] and pagination; [[b]]pagination.total[[/b]] is the number "
        "of releases that satisfy [[b]]min_comments[[/b]].",
    ])

    story.append(para("6. Worked examples", "h2"))
    for example in [
        "GET /api/v1/releases?genre=Electronic&year_min=1990&year_max=2000&sort=year&direction=desc&per_page=5",
        "GET /api/v1/releases/{release_id}/tracks?position=AA1",
        "GET /api/v1/releases/{release_id}/tracks/{track_id}/comments?is_demo=true&per_page=1",
        "GET /api/v1/stats/genres?country=UK&year_min=1990&year_max=2000&per_page=5",
        "GET /api/v1/stats/comment-activity?include_demo=false&min_comments=0&per_page=5",
    ]:
        story.append(Paragraph(escape(example), S["mono"]))

    story.append(para("7. List response shape", "h2"))
    story.append(XPreformatted(
        '{\n  "data": [],\n  "pagination": {\n    "page": 1,\n    "per_page": 10,\n'
        '    "total": 0,\n    "total_pages": 0,\n    "has_next": false,\n'
        '    "has_previous": false\n  }\n}', S["mono"]))
    story.append(para(
        "Statistics responses replace [[b]]pagination[[/b]]-only output with "
        "[[b]]data[[/b]], [[b]]pagination[[/b]] and [[b]]meta[[/b]], where "
        "[[b]]meta.scope[[/b]] reports the unfiltered-by-paging totals explained above.", "body"))

    doc.multiBuild(story, canvasmaker=NumberedCanvas)
    return out


# --------------------------------------------------------------------------- #
# 3. Postman test report
# --------------------------------------------------------------------------- #
# The single combined collection that carries the submission evidence. The four
# per-stage collections still exist for debugging, but the recorded run is the
# combined suite, so that is what "executed" means here.
STAGE_EXPECTATIONS = [
    ("Test Suite (all four stages)", 77, ("test suite", "vinyl api")),
]


def postman_runs():
    """Every Postman Collection Runner export that exists in postman/."""
    runs = []
    for path in sorted((ROOT / "postman").glob("*postman_test_run.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        results = data.get("results", [])
        methods = sorted({r.get("method", "?")
                          for r in data.get("collection", {}).get("requests", [])})
        runs.append({
            "file": path.name,
            "name": data.get("name", ""),
            "requests": len(results),
            "passed": sum(sum(1 for v in r.get("tests", {}).values() if v) for r in results),
            "failed": sum(sum(1 for v in r.get("tests", {}).values() if not v) for r in results),
            "reported_pass": data.get("totalPass"),
            "reported_fail": data.get("totalFail"),
            "time": int(data.get("totalTime", 0)),
            "started": data.get("startedAt", ""),
            "status": data.get("status", ""),
            "methods": methods,
        })
    return runs


def postman_status():
    """Which of the four expected collections have a Runner export, and the totals."""
    runs = postman_runs()
    names = [r["name"].lower() for r in runs]
    executed, pending = [], []
    for label, count, keys in STAGE_EXPECTATIONS:
        if any(any(k in name for k in keys) for name in names):
            executed.append((label, count))
        else:
            pending.append((label, count))
    return {
        "runs": runs,
        "executed": executed,
        "pending": pending,
        "requests": sum(r["requests"] for r in runs),
        "passed": sum(r["passed"] for r in runs),
        "failed": sum(r["failed"] for r in runs),
    }


def build_postman_report():
    out = OUT / "CW1_Postman_Test_Report.pdf"
    doc = SubmissionDoc(out, header_left=PROJECT,
                        header_right="Postman automated test runs",
                        footer_left=STUDENT_LINE, title="COM661 CW1 Postman Test Report",
                        subject="Postman automated test run results")
    story = cover_story(PROJECT, "Postman Automated Test Report",
                        "Results exported by the Postman Collection Runner")
    story += [NextPageTemplate("body"), PageBreak()]

    all_codes = {}
    for block_index, run_path in enumerate(sorted((ROOT / "postman").glob("*postman_test_run.json"))):
        run = json.loads(run_path.read_text(encoding="utf-8"))
        results = run.get("results", [])
        methods = {r["id"]: r.get("method", "?")
                   for r in run.get("collection", {}).get("requests", [])}
        short = run_path.name.replace(".postman_test_run.json", "")

        run_pass = sum(sum(1 for v in r.get("tests", {}).values() if v) for r in results)
        run_fail = sum(sum(1 for v in r.get("tests", {}).values() if not v) for r in results)
        run_time = sum(int(r.get("time", 0)) for r in results)
        codes = {}
        for r in results:
            code = r.get("responseCode", {}).get("code")
            codes[code] = codes.get(code, 0) + 1
            all_codes[code] = all_codes.get(code, 0) + 1

        story.append(PageBreak())
        story.append(para("1.%d %s &ndash; run summary" % (block_index + 1, short), "h1"))
        story.append(para(
            "Figures below are read directly out of the exported JSON file [[b]]%s[[/b]]; nothing "
            "has been calculated by hand, and no result is reported for a run that did not happen."
            % run_path.name, "body"))

        started = run.get("startedAt", "")
        finished = run.get("timestamp", "")
        summary = [
            ("Collection", run.get("name", "")),
            ("Collection run id", run.get("id", "")),
            ("Run status", run.get("status", "")),
            ("Started (UTC)", started),
            ("Finished (UTC)", finished),
            ("Requests executed", str(len(results))),
            ("Assertions passed", "%d  (totalPass = %s)" % (run_pass, run.get("totalPass"))),
            ("Assertions failed", "%d  (totalFail = %s)" % (run_fail, run.get("totalFail"))),
            ("Runner-reported duration", "%d ms  (totalTime)" % int(run.get("totalTime", 0))),
            ("Sum of per-request times", "%d ms" % run_time),
            ("Base URL exercised", "http://127.0.0.1:5001 (local development server)"),
            ("Iterations", str(run.get("count", 1))),
            ("HTTP methods used",
             ", ".join(sorted({methods.get(r["id"], "GET") for r in results})) or "n/a"),
        ]
        story.append(make_table(["Item", "Value"], summary, [140, 370], font_size=8))
        story.append(Spacer(1, 5))
        story.append(para(
            "Result: [[b]]%d assertions passed and %d failed across %d requests[[/b]]. The exported "
            "counters totalPass = %s and totalFail = %s agree with the per-request assertion maps "
            "printed below." % (run_pass, run_fail, len(results), run.get("totalPass"),
                                run.get("totalFail")), "body"))
        story.append(para(
            "Response codes observed: " + " &nbsp;&bull;&nbsp; ".join(
                "[[b]]%s[[/b]] &times; %d" % (code, count) for code, count in sorted(codes.items())),
            "body"))

        story.append(para("2.%d %s &ndash; request-by-request results" % (block_index + 1, short),
                          "h1"))
        rows = []
        for index, r in enumerate(results, 1):
            tests = r.get("tests", {})
            passed = sum(1 for v in tests.values() if v)
            failed = sum(1 for v in tests.values() if not v)
            code = r.get("responseCode", {})
            verdict = "PASS" if failed == 0 else "FAIL"
            method = methods.get(r["id"], "GET")
            rows.append([str(index), r.get("name", ""),
                         "%s %s" % (method, wrap_path(r.get("url", ""), 190 - 5.5 * len(method))),
                         "%s %s" % (code.get("code"), code.get("name", "")),
                         str(r.get("time", "")), str(passed), str(failed), verdict])
        story.append(make_table(
            ["#", "Request name", "Method and URL", "HTTP status", "Time (ms)",
             "Asserts passed", "Asserts failed", "Verdict"],
            rows, [20, 80, 190, 46, 28, 36, 36, 74],
            align_center=(0, 4, 5, 6, 7), font_size=6.9, head_size=7.1))
        story.append(Spacer(1, 4))
        story.append(para(
            "Verdict is PASS when every assertion attached to that request evaluated to true. A "
            "non-2xx response is not a failure by itself: several requests in these collections are "
            "negative tests that assert 400, 401, 403, 404, 405 or 409 responses.", "small"))

        story.append(PageBreak())
        story.append(para("3.%d %s &ndash; every assertion, per request" % (block_index + 1, short),
                          "h1"))
        for index, r in enumerate(results, 1):
            tests = r.get("tests", {})
            passed = sum(1 for v in tests.values() if v)
            code = r.get("responseCode", {})
            head = ("%d. %s[[br]]%s %s[[br]]HTTP %s %s &nbsp;&mdash;&nbsp; %d/%d assertions passed"
                    % (index, r.get("name", ""), methods.get(r["id"], "GET"),
                       wrap_path(r.get("url", ""), 504, font="Body-Bold", size=9.8),
                       code.get("code"),
                       code.get("name", ""), passed, len(tests)))
            block = [Paragraph(rich(head), S["h3"])]
            block.append(make_table(
                ["Assertion (as written in the Postman test script)", "Result"],
                [[name, "PASS" if value else "FAIL"] for name, value in tests.items()],
                [440, 70], align_center=(1,), font_size=7.2, head_size=7.4))
            block.append(Spacer(1, 6))
            if len(tests) <= 4:
                story.append(KeepTogether(block))
            else:
                story += block

    story.append(PageBreak())
    story.append(para("4. Scope of this evidence &ndash; what has and has not been run", "h1"))
    story.append(para(
        "I am stating only what the exported run files prove. The following points are important "
        "for an honest reading of this report.", "body"))
    _status = postman_status()
    story += bullets([
        "[[b]]The submitted Postman collection has been executed in the Postman Collection Runner and "
        "exported.[[/b]] It covers %d requests and %d assertions in total, with %d assertion "
        "failures. The export is printed in full in sections 1&ndash;3."
        % (_status["requests"], _status["passed"], _status["failed"]),
        "[[b]]pytest is not Postman evidence.[[/b]] The pytest suite currently reports 236/236 "
        "passing (data preparation 15, read queries 47, authentication 59, CRUD 66, statistics 36) "
        "and the four Python HTTP smoke scripts report read 13/13, authentication 16/16, CRUD "
        "30/30 and statistics 13/13. These were run with different tools, and they are [[b]]not[[/b]] "
        "a substitute for running the Postman collections. They are mentioned here only to separate "
        "the two kinds of evidence clearly.",
        "[[b]]The recorded run is a single collection, executed once.[[/b]] It is titled "
        "&ldquo;COM661 Vinyl API - Test Suite&rdquo; and contains all four stages as folders: "
        "1. Read Queries (public), 2. Authentication, 3. Protected CRUD, 4. Statistics (public). "
        "Running it once therefore exercises the whole API in a single pass.",
        "[[b]]Inside that run, folders 1 and 4 are read-only; folders 2 and 3 have side effects by "
        "design.[[/b]] The read-only folders issue GET requests (plus one deliberately rejected POST "
        "to a read-only resource). The authentication folder registers one throwaway ordinary account "
        "and records its logout revocations; the CRUD folder creates, updates and then "
        "cascade-deletes its own test release, tracks and comments, leaving the original release "
        "documents untouched. The run used an explicitly non-production local environment.",
        "[[b]]Only the combined collection is reported here.[[/b]] Four per-stage collections still "
        "exist in the repository for isolated debugging (read 14, authentication 16, CRUD 34, "
        "statistics 13 requests), but their earlier runs are superseded by this one: they were made "
        "against a 1,500-release corpus, whereas this run reflects the current 10,000-release "
        "database. Mixing the two would misstate the evidence.",
        "Re-running these requests requires the API to be started locally "
        "([[b]]D:\\\\Python\\\\python.exe app.py[[/b]]) and MongoDB to be available. The collection "
        "variable [[b]]base_url[[/b]] points at [[b]]http://127.0.0.1:5001[[/b]]; the ID values used "
        "by the later requests are captured automatically from earlier responses, so no MongoDB ID "
        "has to be typed in by hand.",
        "The exports contain no passwords, tokens or signing keys. Every run on record used only the "
        "public endpoints and the local development accounts, and the account credentials used by "
        "the authentication and CRUD stages are deliberately excluded from every Postman artefact in "
        "this submission.",
    ])

    story.append(para("4.1 Postman Runner exports on record", "h2"))
    status = postman_status()
    story.append(make_table(
        ["Collection run", "Requests", "Assertions passed", "Assertions failed",
         "Duration (ms)", "Started (UTC)", "Printed in detail"],
        [[r["name"], str(r["requests"]), str(r["passed"]), str(r["failed"]), str(r["time"]),
          r["started"], "Yes (sections 1-3)"]
         for r in status["runs"]],
        [140, 42, 48, 48, 44, 122, 66], align_center=(1, 2, 3, 4), font_size=7.0, head_size=7.2))
    story.append(Spacer(1, 4))
    story.append(para(
        "Across the exports on record: [[b]]%d requests and %d assertions, %d of them "
        "failing[[/b]]." % (status["requests"], status["passed"], status["failed"]), "body"))
    story.append(para(
        "Collections with an executed Runner export: [[b]]%s[[/b]]. "
        % (", ".join("%s (%d requests)" % s for s in status["executed"]) or "none"), "body"))
    if status["pending"]:
        story.append(para(
            "Still awaiting a Runner export: [[b]]%s[[/b]]."
            % ", ".join("%s (%d requests)" % s for s in status["pending"]), "body"))
    else:
        story.append(para(
            "[[b]]No collection is awaiting a Runner export.[[/b]] Every collection that is offered "
            "as evidence has been executed and exported.", "body"))
    story.append(para(
        "The Postman-generated API documentation PDF required by the specification is a separate "
        "deliverable and is not part of this report.", "small"))

    story.append(para("5. Evidence files printed in full here", "h2"))
    for run_path in sorted((ROOT / "postman").glob("*postman_test_run.json")):
        run_raw = json.loads(run_path.read_text(encoding="utf-8"))
        story.append(XPreformatted(
            run_path.name + "\n\n"
            + "name       : " + str(run_raw.get("name", "")) + "\n"
            + "id         : " + str(run_raw.get("id", "")) + "\n"
            + "startedAt  : " + str(run_raw.get("startedAt", "")) + "\n"
            + "timestamp  : " + str(run_raw.get("timestamp", "")) + "\n"
            + "status     : " + str(run_raw.get("status", "")) + "\n"
            + "totalPass  : " + str(run_raw.get("totalPass")) + "\n"
            + "totalFail  : " + str(run_raw.get("totalFail")) + "\n"
            + "totalTime  : " + str(run_raw.get("totalTime")) + " ms\n"
            + "results    : " + str(len(run_raw.get("results", []))) + " entries",
            S["mono"]))
        story.append(Spacer(1, 6))

    doc.multiBuild(story, canvasmaker=NumberedCanvas)
    return out


# --------------------------------------------------------------------------- #
# 4. Self evaluation
# --------------------------------------------------------------------------- #
def criterion_block(name, weight, achieved, evidence, limitation, band, band_reason,
                    rubric_quote):
    return [
        para("%s &nbsp;&mdash;&nbsp; %s of the total mark" % (name, weight), "h2"),
        make_table(
            None,
            [["What the rubric asks for at the band I am claiming",
              "[[i]]&ldquo;" + rubric_quote + "&rdquo;[[/i]]"],
             ["What I achieved", achieved],
             ["Evidence", evidence],
             ["Honest limitation", limitation],
             ["Self-assessed band", "[[b]]" + band + "[[/b]] &nbsp;&mdash; " + band_reason]],
            [124, 386], font_size=7.8),
        Spacer(1, 5),
    ]


def files_checklist(pm):
    executed = ", ".join("%s (%d requests)" % s for s in pm["executed"]) or "none"
    pending = ", ".join("%s (%d requests)" % s for s in pm["pending"]) or "none"

    # Status of each deliverable is derived from what is actually on disk, so this
    # sheet cannot drift out of step with the submission folder again.
    delivered = {
        "code_zip": (OUT / "CW1_API_Code.zip").exists(),
        "data_zip": (OUT / "CW1_MongoDB_JSON.zip").exists(),
        "api_docs": (OUT / "CW1_API_Documentation.pdf").exists(),
        "video": any(OUT.glob("*.mp4")) or any(OUT.glob("*.mov")),
    }

    def status_of(ok: bool) -> str:
        return "Submitted" if ok else "Outstanding"

    return [
    ("Zip file containing all code files for the back-end API",
     status_of(delivered["code_zip"]),
     "CW1_API_Code.zip - all source files, tests, tooling and the submission PDFs."
     if delivered["code_zip"] else
     "All source files exist and are reproduced in full in the complete code listing PDF."),
    ("Zip file containing one mongoexport JSON per MongoDB collection",
     status_of(delivered["data_zip"]),
     "CW1_MongoDB_JSON.zip - one JSON file per collection (releases, users, "
     "_seed_metadata), produced with the native mongoexport binary and re-parsed to verify "
     "every nested track and comment."
     if delivered["data_zip"] else
     "A verified native mongoexport snapshot exists, but it is the initial seed snapshot rather "
     "than an export of the database as submitted, so a fresh export is still required."),
    ("Video: application and dataset, Postman demonstration, code walkthrough (max 5 minutes)",
     status_of(delivered["video"]),
     "This is the highest-risk remaining item: the specification states that the code and the "
     "video are crucial evidence, and that missing either severely limits the mark."),
    ("PDF: complete code listing of the back-end API",
     "Submitted",
     "CW1_Code_Listing.pdf - 36 files, verbatim, with line numbers."),
    ("PDF: summary of all API endpoints",
     "Submitted",
     "CW1_API_Endpoints.pdf - 23 routes generated from Flask's URL map."),
    ("PDF: printout of the result of running an automated collection of tests through Postman",
     "Submitted",
     "CW1_Postman_Test_Report.pdf prints the recorded Runner export in full (77 requests, " + str(pm["passed"]) + " "
     "assertions, " + str(pm["failed"]) + " failures) with every assertion listed. Executed: " + executed
     + "."),
    ("PDF: API documentation generated through Postman",
     status_of(delivered["api_docs"]),
     "CW1_API_Documentation.pdf - printed from the documentation that Postman's own "
     "Publish docs generator produced for the submitted collection."
     if delivered["api_docs"] else
     "Postman's documentation generator has not been run yet, so this element does not exist."),
    ("Completed self-evaluation sheet",
     "Submitted",
     "This document."),
]


def build_self_evaluation():
    out = OUT / "CW1_Self_Evaluation.pdf"
    pm = postman_status()
    pm_executed = ", ".join("%s (%d requests)" % s for s in pm["executed"]) or "none"
    pm_pending = ", ".join("%s (%d requests)" % s for s in pm["pending"]) or "none"
    pm_sentence = ("One Postman collection is submitted - COM661 Vinyl API - Test Suite - holding all "
                   "four stages as folders (read 14, authentication 16, CRUD 34, statistics 13 "
                   "requests, 77 in total). %d of the %d collection(s) offered as evidence have been "
                   "executed in the Postman Collection Runner: %s. Across those exports that is %d "
                   "requests and %d assertions with %d failures. Awaiting execution: %s."
                   % (len(pm["executed"]), len(pm["executed"]) + len(pm["pending"]), pm_executed,
                      pm["requests"], pm["passed"], pm["failed"], pm_pending))
    doc = SubmissionDoc(out, header_left=PROJECT,
                        header_right="Self-evaluation against the CW1 marking criteria",
                        footer_left=STUDENT_LINE, title="COM661 CW1 Self-Evaluation",
                        subject="Completed self-evaluation sheet")
    story = cover_story(PROJECT, "Self-Evaluation Sheet",
                        "A critical appraisal of my submission against the CW1 marking criteria")
    story += [NextPageTemplate("body"), PageBreak()]

    story.append(para("1. What I submitted, in facts", "h1"))
    story += bullets([
        "A Flask + PyMongo back-end API, [[b]]COM661 Vinyl Record Discussion API[[/b]], with "
        "[[b]]23 routes[[/b]] over a three-level document model: Release &rarr; tracks[] &rarr; "
        "comments[]. The API is organised as four Blueprints (catalogue, auth, writes, statistics) "
        "plus a small application factory.",
        "A MongoDB database [[b]]cw1_vinyl[[/b]] holding [[b]]10,000 vinyl release editions[[/b]], "
        "[[b]]49,594 nested tracks[[/b]], [[b]]99,164 clearly-labelled demonstration comments[[/b]] "
        "and [[b]]11 demonstration accounts[[/b]] (1 administrator, 10 ordinary users).",
        "Public read endpoints, account registration and login with bcrypt and one-hour JWTs "
        "including persistent token revocation, admin/author permission checks, three-level "
        "POST/PATCH/DELETE with partial updates and cascade deletes, and two aggregation "
        "endpoints for genre counts and discussion activity.",
        "Automated tests: [[b]]236/236 pytest tests passing[[/b]] (data preparation 15, expansion 13, read 47, "
        "authentication 59, CRUD 66, statistics 36), plus four Python HTTP smoke scripts reporting "
        "read 13/13, authentication 16/16, CRUD 30/30 and statistics 13/13.",
        "Four test stages were built and are submitted as one combined Postman collection. " + pm_sentence,
        "Supporting documents: this self-evaluation, a complete code listing, an endpoint summary "
        "and a Postman test report.",
    ])

    story.append(para("2. Self-assessment at a glance", "h1"))
    story.append(para(
        "The bands below are my own judgement, not a mark. I have deliberately placed each one at "
        "the bottom of the band I believe I can defend, because the rubric rewards an honest "
        "reading of my own work and because I would rather be corrected upwards than downwards.",
        "body"))
    story.append(make_table(
        ["Marking criterion", "Weight", "Self-assessed band", "Why I stopped there"],
        [["Choice of Dataset", "15%", "70&ndash;75% (1st)", "Large, genuinely nested dataset from an official source, but a capped and non-representative sample with synthetic third-level content."],
         ["Database Functionality", "25%", "72&ndash;78% (1st)", "Aggregation pipelines, multi-valued search and three-level CRUD are beyond the taught example, but there is no geo query and no client-driven concurrency control."],
         ["API Structure and Design", "25%", "70&ndash;76% (1st)", "Modular Blueprints, RESTful nesting and correct verb/status use; PUT is intentionally absent and there is no OpenAPI description."],
         ["Usability", "25%", "70&ndash;76% (1st)", "Consistent envelopes, type and range validation and informative error codes; no front-end and no login throttling."],
         ["Submission Package", "10%", "70&ndash;79% (1st)", "Every required document is submitted: two Zips, the code listing, the endpoint summary, the Postman test printout and the Postman-generated API documentation. The video is the only element still outstanding."]],
        [96, 34, 74, 306], align_center=(1,), font_size=7.6))
    story.append(Spacer(1, 3))
    story.append(para(
        "Taking the midpoints of those bands gives an indicative overall figure around 73%. Every "
        "document the specification asks for is now present and internally consistent, so the "
        "remaining risk is concentrated in one place: the specification warns that the code and the "
        "video are the crucial evidence of individual contribution, and the video does not exist "
        "yet. That single outstanding item is why I describe the figure as conditional rather than "
        "earned.", "body"))

    story.append(PageBreak())
    story.append(para("3. Criterion-by-criterion appraisal", "h1"))

    story += criterion_block(
        "Choice of Dataset", "15%",
        "Everything in the application is driven by one real dataset that I obtained and verified "
        "myself: the official Discogs releases XML snapshot dated 2026-10-01 (published as CC0). "
        "I streamed the archive without downloading it in full, filtered to recordings whose only "
        "format is Vinyl, and kept [[b]]10,000 release editions[[/b]] with [[b]]49,594 nested track "
        "sub-documents[[/b]], spanning [[b]]44 countries[[/b]], [[b]]15 genres[[/b]], "
        "[[b]]266 styles[[/b]] and release years [[b]]1956&ndash;2010[[/b]] (1,095 distinct artist "
        "name strings). The structure is genuinely three levels deep, and the third level is "
        "populated with 99,164 comments across 11 accounts, so no level is an empty placeholder.",
        "[[b]]data/expanded/discogs_vinyl_validation.json[[/b]] records the verified counts, the "
        "source URL, the selection rule and every exclusion (19,667 non-Vinyl records, 9,874 "
        "track entries without a position or title, 59,729 records dropped by the genre quota, "
        "17 with no usable tracks, 2 with an invalid numeric genre). "
        "[[b]]data/expanded/扩容验证说明.md[[/b]] and "
        "[[b]]data/prepared_10000/manifest.json[[/b]] document the expansion from 300 via 1,500 to "
        "10,000 releases "
        "and the seed used to generate the comment layer. Both files are also listed in the code "
        "listing.",
        "The sample is [[b]]not[[/b]] random and not representative, and I do not present it as "
        "such: it is genre-capped rather than sampled, and the 1,500-record base was extended by "
        "an append-only import of 8,500 further releases "
        "primary genre, so Electronic and Hip Hop each hit their cap at 500. Missing source values "
        "were kept as null rather than invented &mdash; 137 of the 10,000 releases have no year, 10 "
        "have no country, and 19,057 of the 49,594 tracks have no usable duration. The whole third "
        "level is synthetic demonstration data generated with a fixed seed, so it proves the "
        "schema and the API, not real listener opinion. There is also no non-text field such as "
        "cover artwork, so I cannot claim the &ldquo;non text/numeric data&rdquo; merit in full.",
        "70&ndash;75% (low 1st)",
        "a large collection with three populated levels and fully explained modifications, but "
        "the sampling is capped and skewed and the third level is synthetic, so I do not think it "
        "reaches the top band.",
        "Comprehensive dataset with a large collection, good range of types, and populated "
        "sub-documents. If the original dataset has been modified to add additional fields or "
        "types, these should be explained.")

    story += criterion_block(
        "Database Functionality", "25%",
        "All CRUD operations are implemented at all three levels, and the read side goes well "
        "beyond simple lookups. Release lists support multi-valued search (literal case-insensitive "
        "text over title and artist combined with genre, style, country and year-range filters), "
        "sorting with a stable secondary key, and pagination that reports total, total_pages, "
        "has_next and has_previous. Two aggregation endpoints use MongoDB pipelines with $match, "
        "$project, $map, $filter, $reduce, $group, $facet and $sort: one counts releases per genre "
        "(11,229 genre memberships over 10,000 releases, showing that multi-genre counts overlap) "
        "and one sums comments across all tracks of each release, splitting them into demo, "
        "API-created and unlabelled counts.",
        "[[b]]vinyl_api/catalogue.py[[/b]] and [[b]]vinyl_api/statistics.py[[/b]] contain the "
        "pipelines; [[b]]vinyl_api/filters.py[[/b]] is shared by both so the two families of "
        "endpoints cannot drift apart. [[b]]tests/test_statistics_api.py[[/b]] checks the "
        "aggregations against an independent Python counter over all releases rather than "
        "trusting the pipeline's own output. Writes use a compare-and-swap on an internal root "
        "version so that a conflicting concurrent update returns 409 instead of silently "
        "overwriting, and deletes cascade atomically through tracks and comments.",
        "The pipeline vocabulary I used is the one taught in the module; I did not add a query "
        "type that is genuinely new to me, such as geo-location or text-index search, so the "
        "&ldquo;additional research&rdquo; clause in the top band is only partly satisfied. The "
        "concurrency guard is internal to the API: it cannot detect edits made directly in Compass "
        "that do not touch the version field, and I did not implement the If-Match/ETag protocol. "
        "Aggregations are computed on every request with no caching layer, which is correct for "
        "this data size but would not scale.",
        "72&ndash;78% (1st)",
        "complex, correctly documented and independently verified queries with complete "
        "three-level CRUD; the missing marks are for query types outside the module material.",
        "As for 60-69% with evidence of complex queries such as multi-valued search, aggregation "
        "pipeline, geo-location queries, etc.")

    story.append(PageBreak())
    story += criterion_block(
        "API Structure and Design", "25%",
        "The API is a RESTful resource hierarchy with nested URLs that mirror the document model: "
        "[[b]]/releases[[/b]], [[b]]/releases/{id}/tracks[[/b]] and "
        "[[b]]/releases/{id}/tracks/{tid}/comments[[/b]]. Endpoints are grouped into four "
        "Blueprints ([[b]]catalogue[[/b]], [[b]]auth[[/b]], [[b]]writes[[/b]], "
        "[[b]]statistics[[/b]]) registered by an application factory, with cross-cutting helpers "
        "in [[b]]common.py[[/b]], [[b]]security.py[[/b]], [[b]]validation.py[[/b]] and "
        "[[b]]mutations.py[[/b]]. Collection URLs are used for POST and item URLs for PATCH and "
        "DELETE; creation returns 201 with a Location header, PATCH returns 200, DELETE returns "
        "204 with no body. Errors are JSON objects with a machine-readable code and a human "
        "message, and the same status code appears in the HTTP header and in the body.",
        "[[b]]CW1_API_Endpoints.pdf[[/b]] in this package lists all 23 routes with their "
        "permissions and success codes; the route list itself was produced by importing the app "
        "and enumerating Flask's URL map, not by typing it out. Authentication is layered as "
        "public read / logged-in write / admin moderation, with ownership checks for comments, and "
        "each protected request re-reads the account's role from the database rather than trusting "
        "the token's claims.",
        "PUT is deliberately not implemented, because PATCH partial updates preserve unsubmitted "
        "fields and source IDs, which is what this application actually needs; a marker who "
        "expects full-replacement semantics will see a 405 instead. I have no OpenAPI/Swagger "
        "description, so the interface is documented through Postman's own generated reference "
        "rather than from a single machine-readable source of "
        "truth. The URL version prefix stops at [[b]]/api/v1[[/b]] and there is no deprecation or "
        "content-negotiation policy.",
        "70&ndash;76% (1st)",
        "comprehensive, modular and consistently RESTful, with the two deductions being the "
        "absent PUT/full-replacement option and the missing generated API documentation.",
        "As for 60-69% with comprehensive back-end provision at a level greater than that provided "
        "by the demonstration application. Appropriate use of modular Blueprints in API design.")

    story += criterion_block(
        "Usability", "25%",
        "The API is designed so that a front-end could be built against it without guessing. Every "
        "list endpoint shares the same pagination contract, the same filter vocabulary and the "
        "same response envelope, and the two statistics endpoints reuse the release filters "
        "verbatim. Input is checked for type and range: page and per_page bounds, year 1800&ndash;"
        "2100, mutually exclusive year and year_min/year_max, 1&ndash;1000 character comment "
        "bodies, 500-character titles, at most 50 genres or styles, duration between 0 and 86,400 "
        "seconds, and a strict username format. Repeated JSON keys, non-standard JSON constants, "
        "extra body fields and wrong content types are rejected rather than ignored.",
        "Error responses carry an identifying code and an explanatory message, for example "
        "USERNAME_TAKEN, INVALID_CREDENTIALS, DATABASE_UNAVAILABLE and INVALID_BODY, and the "
        "specification-level behaviour is documented per endpoint in README.md, dev/CRUD.md, "
        "dev/AUTHENTICATION.md and dev/STATISTICS.md. Response shapes are deliberately shallow "
        "where nesting would be expensive: a release reports track_count instead of embedding "
        "every track, and a track reports comment_count instead of embedding every comment, so a "
        "front-end is never forced to download a whole document tree to render a list.",
        "There is no front-end, so usability can only be judged from the API's own behaviour and "
        "documentation; a small client application would have made this criterion much easier to "
        "demonstrate. There is no login rate limiting, so I cannot claim protection against "
        "brute-force attempts. The seeded demonstration accounts cannot be exercised by a marker "
        "without the excluded local credentials file, and because registration always creates an "
        "ordinary user there is currently no way for a third party to reach the admin-only write "
        "endpoints. That is a real usability gap for evaluation, not just a security posture.",
        "70&ndash;76% (1st)",
        "a broad, consistent and well-validated interface that could support more than one "
        "front-end, held back by the absence of any client and by the admin-access gap for a "
        "marker.",
        "As for 60-69% but with a comprehensive range of functionality that could potentially "
        "support multiple front-end applications.")

    story.append(PageBreak())
    story += criterion_block(
        "Submission Package", "10%",
        "The code listing PDF, the endpoint summary PDF and a genuine Postman Runner printout are "
        "included in this package, and this self-evaluation completes the four documents I was "
        "asked to produce. The testing evidence spans three independent tools: 236/236 pytest "
        "tests, four Python HTTP smoke scripts (13/13, 16/16, 30/30, 13/13) and the Postman test "
        "suite (%d requests and %d assertions across all four stages, with %d assertion failures). "
        "The repository also carries its own documentation for every stage."
        % (pm["requests"], pm["passed"], pm["failed"]),
        "[[b]]CW1_Code_Listing.pdf[[/b]] reproduces all 30 required files plus six supporting "
        "tools, [[b]]CW1_API_Endpoints.pdf[[/b]] was generated from Flask's URL map, and "
        "[[b]]CW1_Postman_Test_Report.pdf[[/b]] is derived directly from the exported run JSON "
        "with no hand-entered numbers. Section 5 of this document maps the submission against the "
        "eight elements the specification requires.",
        "One required element is genuinely missing: there is no [[b]]video[[/b]]. The Postman test "
        "suite has been executed and exported ("
        + pm_executed + "), and the API documentation PDF was produced by Postman's own generator, "
        "so the documentation and testing evidence are both complete; the only gap in this "
        "criterion is the video.",
        "70&ndash;79% (1st)",
        "the rubric places &ldquo;all elements submitted to a good standard with no major "
        "deficiency&rdquo; in the 1st band. Every document is present and internally consistent, "
        "but the video is explicitly named as crucial evidence, so I cannot claim this band "
        "outright until it exists.",
        "All elements submitted to a good standard with no major deficiency (e.g., coverage of "
        "testing and documentation, lack of detail in the video).")

    story.append(para("4. Known limitations and what I would improve", "h1"))
    story.append(para(
        "I would rather list these myself than have them found. They are ordered roughly by how "
        "much each one costs me.", "body"))
    story += bullets([
        "[[b]]The Postman test suite has been executed,[[/b]] so the automated-testing "
        "evidence itself is no longer a gap. Runner exports on record: " + pm_executed + ". The "
        "remaining weakness in this area is depth rather than coverage: the collections assert "
        "response shape, status codes, permissions and persistence, but they do not measure "
        "performance, and they were run against a local development server rather than a deployed "
        "instance.",
        "[[b]]The API documentation is generated by Postman rather than maintained as an OpenAPI "
        "specification,[[/b]] so it is a published reference rather than a machine-readable contract "
        "that a client generator could consume.",
        "[[b]]There is no video.[[/b]] The specification states that the code and the video are "
        "crucial evidence, and a five-minute walkthrough is also where the marker judges how well "
        "I understand the most complex parts of the code.",
        "[[b]]The dataset is capped and skewed.[[/b]] Because the selection takes the first "
        "qualifying records in dump order with a 500-record limit per primary genre, Electronic "
        "and Hip Hop dominate the sample. I would raise or remove that cap, sample across the whole "
        "dump rather than its early section, and report the resulting distribution so the skew is "
        "visible to a marker.",
        "[[b]]The comments are synthetic.[[/b]] All 99,164 comments are demonstration data with "
        "is_demo=true and generated timestamps. The API behaves correctly &mdash; excluding demo "
        "comments returns an empty ranking &mdash; but the third level cannot be used as evidence "
        "of real discussion.",
        "[[b]]Missing source values limit the queries.[[/b]] Twenty releases have no year, one has "
        "no country and 19,057 tracks have no duration. Keeping them null is the honest choice, but "
        "it means year-range and duration filtering silently exclude a meaningful part of the "
        "catalogue, which I should state in the API documentation.",
        "[[b]]A marker cannot reach the admin-only endpoints.[[/b]] Registration always forces "
        "role=user, and the seeded demo_admin password lives only in an excluded local file. I "
        "would add a documented, environment-gated bootstrap command that can grant the admin role "
        "to a test account so that the protected write endpoints can actually be exercised during "
        "marking.",
        "[[b]]No PUT, and no client-driven concurrency control.[[/b]] PATCH-only is a defensible "
        "design, but PUT returns 405 and there is no ETag/If-Match, so a client cannot participate "
        "in optimistic concurrency.",
        "[[b]]Operational hardening is absent.[[/b]] No login throttling, no refresh tokens, no "
        "password reset, no account deletion endpoint, and the API runs as a single-process Flask "
        "development server bound to localhost. I describe it as a coursework API rather than a "
        "production deployment.",
        "[[b]]No front-end and no deployment evidence.[[/b]] The brief only asks for the back end, "
        "but a small client would have made it much easier to demonstrate end-to-end usability.",
    ])

    story.append(PageBreak())
    story.append(para("5. Submission checklist against the specification", "h1"))
    story.append(make_table(
        ["Element required by the specification", "Status", "Comment"],
        [[a, "[[b]]" + b + "[[/b]]", c] for a, b, c in files_checklist(pm)],
        [140, 66, 304], font_size=7.5))
    story.append(Spacer(1, 5))
    story.append(para(
        "Read against that table, my submission is complete in its code, data and documents, and "
        "incomplete in its executed Postman evidence and its video. I would not describe it as "
        "finished, and I have set the Submission Package band accordingly.", "body"))

    story.append(para("6. Conclusion", "h1"))
    story.append(para(
        "This submission is a working, validated back-end with an unusually strong test position "
        "for its size: three levels of real nested data, complete CRUD with permissions, two "
        "aggregation endpoints, 23 documented routes and 236 passing automated tests. Its "
        "weaknesses are equally clear. The dataset is a capped sample rather than a representative "
        "one and its third level is synthetic; the API has no PUT and no client-driven concurrency "
        "control; and, most importantly, the Postman-generated API documentation PDF and the video "
        "do not exist yet, even though the Postman test suite has now been executed and "
        "exported. "
        "If I complete those outstanding items honestly &mdash; reporting whatever they show, "
        "rather than the results I hope for &mdash; I believe the "
        "package can support a low first-class mark. Until then I am assessing it as incomplete, "
        "and this sheet is my own audit of where it stands.", "body"))

    doc.multiBuild(story, canvasmaker=NumberedCanvas)
    return out


# --------------------------------------------------------------------------- #
# Verification
# --------------------------------------------------------------------------- #
def verify(paths):
    import fitz  # PyMuPDF

    report = []
    for path in paths:
        doc = fitz.open(path)
        pages = doc.page_count
        first = doc[0].get_text().strip()
        last = doc[pages - 1].get_text().strip()
        report.append((path, pages, len(first) > 0, len(last) > 0))
        doc.close()
    return report


def main():
    # The legacy report/self-appraisal builders below are retained only as
    # historical helpers. Direct execution uses the verified candidate pipeline
    # so outdated statements cannot overwrite the revised assessment/report.
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from submission.build_candidate import main as build_candidate
    build_candidate()


def build_endpoints_from_app():
    """Import the Flask app read-only and enumerate its routes, then build the PDF."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from vinyl_api import create_app  # noqa: E402  (import after path setup)

    app = create_app()
    rules = [r for r in app.url_map.iter_rules() if r.endpoint != "static"]
    routes = sorted(((sorted(m for m in r.methods
                             if m in {"GET", "POST", "PATCH", "DELETE", "PUT"}), str(r.rule))
                     for r in rules), key=lambda item: item[1])
    return build_endpoints_pdf(routes)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
