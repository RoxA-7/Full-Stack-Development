"""Build the local CW2 candidate package; run `npm run docs` and tests first.

Run from the repository root: python -m dev.cw2_export
Requires Python markdown, Playwright, and locally installed Microsoft Edge.
"""
from codecs import BOM_UTF16_BE, BOM_UTF16_LE
from html import escape
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile
import argparse
import re
import shutil

import markdown
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
FRONT = ROOT / 'frontend'
DOCS = ROOT / 'docs'
TARGET = ROOT / 'submission' / 'CW2'
NAME = 'B01089309_WeiqiLuo_CW2_'
CONFIG_FILES = ['.compodocrc.json', 'angular.json', 'package.json', 'proxy.conf.json']
SUPPORT_FILES = ['CW2-API-SUMMARY.md', 'CW2-REVIEW-START.md', 'CW2-TESTING.md']

CSS = '''
@page { size: A4; }
body { margin:0; color:#24211c; font:10.6pt/1.5 'Segoe UI',sans-serif; }
h1,h2,h3 { color:#70361f; line-height:1.15; break-after:avoid; }
h1 { font-size:28pt; margin:8pt 0 14pt; letter-spacing:-.45pt; }
h2 { font-size:16pt; margin:18pt 0 7pt; } h3 {font-size:11pt;}
p { margin:0 0 9pt; } a { color:#70361f; }
.kicker { color:#70361f; font-size:9pt; font-weight:700; letter-spacing:1.5pt; }
.rule { border-top:2pt solid #b15c39; margin-bottom:18pt; }
table { width:100%; border-collapse:collapse; font-size:9pt; line-height:1.36; margin:8pt 0 13pt; }
th,td { border:1px solid #ded5c8; padding:5pt 6pt; text-align:left; vertical-align:top; }
th { background:#eee3d3; } tr {break-inside:avoid;} tr:nth-child(even) {background:#fbf8f3;}
code {font-family:Consolas,monospace; font-size:.92em; overflow-wrap:anywhere;}
pre {white-space:pre-wrap; overflow-wrap:anywhere; padding:8pt; background:#f6f1e9;}
.appendix { break-before:page; }
.source-heading { font-family:Consolas,monospace; overflow-wrap:anywhere; font-size:10pt; margin:14pt 0 5pt; padding:5pt; background:#eee3d3; }
.source { font:7.5pt/1.38 Consolas,monospace; border:1px solid #e8dfd5; }
.source-line {display:grid; grid-template-columns:25pt 1fr; break-inside:avoid;}
.source-line:nth-child(even) { background:#faf7f2; }
.source-n { color:#795f51; text-align:right; padding-right:5pt; user-select:none; }
.source-text {white-space:pre-wrap; overflow-wrap:anywhere; padding:0 4pt; }
'''


def md(text):
    return markdown.markdown(text, extensions=['tables', 'fenced_code'])


def rendered_source(label, text):
    rows = ''.join(f'<div class="source-line"><span class="source-n">{n}</span>'
                   f'<span class="source-text">{escape(line.expandtabs(2)) or "&nbsp;"}</span></div>'
                   for n, line in enumerate(text.splitlines(), 1))
    return f'<h2 class="source-heading">{escape(label)}</h2><div class="source">{rows}</div>'


def pdf(page, key, body):
    page.set_content(f'<!DOCTYPE html><html lang="en"><meta charset="utf-8">'
                     f'<title>Side A - {escape(key.replace("_", " "))}</title><style>{CSS}</style>'
                     f'<body><p class="kicker">COM661 / COURSEWORK 2</p><div class="rule"></div>{body}</body></html>')
    page.pdf(path=str(TARGET / f'{NAME}{key}.pdf'), format='A4', print_background=True,
             display_header_footer=True, margin={'top': '15mm', 'bottom': '18mm', 'left': '17mm', 'right': '17mm'},
             header_template='<div></div>',
             footer_template='<div style="width:100%;margin:0 17mm;border-top:1px solid #ded5c8;'
                             'padding-top:3mm;font:8pt Segoe UI;color:#653f2b;display:flex;justify-content:space-between">'
                             '<span>Side A · Weiqi Luo · B01089309</span>'
                             '<span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>')


def make_zip():
    if not (FRONT / 'documentation/index.html').is_file():
        raise FileNotFoundError('Run the frontend Compodoc build before packaging.')
    # Only intended project roots are copied. Do not package a working tree wholesale.
    top_level = ['.compodocrc.json', '.editorconfig', '.gitignore', '.prettierrc', 'README.md',
                 'angular.json', 'package.json', 'package-lock.json', 'proxy.conf.json',
                 'tsconfig.json', 'tsconfig.app.json', 'tsconfig.spec.json']
    excluded = {'node_modules', '.angular', 'dist', '.git', '.env', '.secrets', '__pycache__'}
    paths = [FRONT / name for name in top_level]
    for directory in ['src', 'public', 'guide', 'documentation']:
        paths.extend(sorted(path for path in (FRONT / directory).rglob('*') if path.is_file()
                            and not excluded.intersection(path.relative_to(FRONT).parts)))
    with ZipFile(TARGET / f'{NAME}Frontend.zip', 'w', ZIP_DEFLATED, compresslevel=8) as archive:
        for path in paths:
            if path.is_symlink() or any(part.startswith('.env') for part in path.relative_to(FRONT).parts):
                raise ValueError(f'Unexpected sensitive or linked input: {path.name}')
            archive.write(path, 'side-a/' + path.relative_to(FRONT).as_posix())
        for filename in SUPPORT_FILES:
            archive.write(DOCS / filename, f'side-a/support/{filename}')
        archive.write(ROOT / 'dev/cw2_browser_smoke.py', 'side-a/support/cw2_browser_smoke.py')
        for filename in ('__init__.py', 'catalogue.py', 'library.py', 'artwork.py'):
            archive.write(ROOT / 'vinyl_api' / filename, f'side-a/support/backend-overlay/vinyl_api/{filename}')
        assert not any(excluded.intersection(Path(name).parts) for name in archive.namelist())


def build_reports(vitest_log):
    api = md((DOCS / 'CW2-API-SUMMARY.md').read_text(encoding='utf-8'))
    test_source = (DOCS / 'CW2-TESTING.md').read_text(encoding='utf-8')
    tests = md(test_source)
    captured = vitest_log.read_bytes()
    vitest = captured.decode('utf-16' if captured.startswith((BOM_UTF16_LE, BOM_UTF16_BE)) else 'utf-8-sig')
    # Only keep test status lines, not the absolute workstation path or local profile names.
    vitest = re.sub(r'\x1b\[[0-9;]*m', '', vitest)
    status = '\n'.join(line.strip() for line in vitest.splitlines()
                       if line.strip().startswith(('Test Files', 'Tests ', 'Duration')))
    expected = re.search(r'\*\*(\d+) passed across (\d+) spec files\*\*', test_source)
    if (not expected or not re.search(rf'^Tests\s+{expected[1]} passed\b', status, re.M)
            or not re.search(rf'^Test Files\s+{expected[2]} passed\b', status, re.M) or 'failed' in status):
        raise ValueError('Vitest output does not match the passing counts in the report.')
    tests += f'<h2>Vitest run excerpt</h2><pre>{escape(status)}</pre>'
    tests += '<h2 class="appendix">Appendix — browser test code</h2>'
    script = ROOT / 'dev/cw2_browser_smoke.py'
    tests += rendered_source(script.relative_to(ROOT).as_posix(), script.read_text(encoding='utf-8'))
    listing_paths = [FRONT / file for file in CONFIG_FILES]
    listing_paths.extend(sorted(p for p in (FRONT / 'src').rglob('*') if p.is_file()
                                and p.relative_to(FRONT).as_posix() not in {'src/main.ts', 'src/app/app.css'}))
    listing_paths.extend(sorted((FRONT / 'public').glob('*.svg')))
    listing = '<h1>Side A — frontend code listings</h1><p>New or edited Angular application source, feature tests, and project configuration. Unchanged CLI scaffolding, managed lock data, generated docs, and CW1 backend are excluded.</p><ol>'
    for i, path in enumerate(listing_paths, 1):
        label = path.relative_to(FRONT).as_posix()
        listing += f'<li><a href="#file-{i}"><code>{escape(label)}</code></a></li>'
    listing += '</ol>'
    for i, path in enumerate(listing_paths, 1):
        listing += f'<section id="file-{i}">' + rendered_source(path.relative_to(FRONT).as_posix(), path.read_text(encoding='utf-8')) + '</section>'
    notice = ('<h1>Side A — application documentation</h1><p>The application documentation is provided as the '
              'Compodoc-generated <code>documentation/</code> folder inside the frontend ZIP.</p>'
              '<p>Open <code>side-a/documentation/index.html</code> after extracting the ZIP. '
              'The <strong>Application guide → Design and development</strong> page explains the data flow and design decisions.</p>')
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', headless=True)
        page = browser.new_page()
        for key, body in [('API_Endpoints', api), ('Testing_Summary', tests), ('Code_Listing', listing), ('Application_Documentation', notice)]:
            pdf(page, key, body)
        browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vitest-log', type=Path, required=True)
    args = parser.parse_args()
    TARGET.mkdir(parents=True, exist_ok=True)
    build_reports(args.vitest_log)
    make_zip()
    templates = sorted(ROOT.glob('CW2*/*Self-Assessment Grid.xlsx'))
    if len(templates) == 1:
        draft = TARGET / f'{NAME}Self_Assessment_TO_COMPLETE.xlsx'
        if not draft.exists():
            shutil.copyfile(templates[0], draft)
    print('Candidate coursework files written to submission/CW2.')


if __name__ == '__main__':
    main()
