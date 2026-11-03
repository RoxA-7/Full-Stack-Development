# -*- coding: utf-8 -*-
"""Merge the per-collection Postman documentation printouts into one PDF.

The specification asks for "a printout of the API documentation generated
through Postman" - one document. Postman's Publish docs covers a single
collection at a time, so each stage is printed separately and the four
printouts are merged here.

Usage:
    python submission/merge_api_docs.py

Reads  submission/CW1_API_Documentation_Stage{1..4}.pdf
Writes submission/CW1_API_Documentation.pdf
"""
import sys
from pathlib import Path

import fitz

OUT = Path(__file__).resolve().parent
STAGES = [f"CW1_API_Documentation_Stage{i}.pdf" for i in (1, 2, 3, 4)]
MERGED = OUT / "CW1_API_Documentation.pdf"


def main() -> int:
    present = [OUT / name for name in STAGES if (OUT / name).exists()]
    missing = [name for name in STAGES if not (OUT / name).exists()]

    if missing:
        print("Missing stage printouts:")
        for name in missing:
            print("   -", name)
        if not present:
            print("\nNothing to merge.")
            return 1
        print("\nMerging the ones that exist.")

    merged = fitz.open()
    for path in present:
        with fitz.open(path) as doc:
            merged.insert_pdf(doc)
        print(f"   + {path.name:<44} {fitz.open(path).page_count:>3} pages")

    merged.set_metadata({
        "title": "COM661 CW1 - API Documentation",
        "subject": "Generated through Postman (Publish docs), printed to PDF",
        "author": "",
        "keywords": "COM661, CW1, Postman, API documentation",
    })
    merged.save(MERGED, deflate=True, garbage=3)
    pages = merged.page_count
    merged.close()

    print(f"\nMerged -> {MERGED.name}  ({pages} pages, "
          f"{MERGED.stat().st_size / 1024:.1f} KB)")

    check = fitz.open(MERGED)
    empty = [i + 1 for i in range(check.page_count)
             if len(check[i].get_drawings()) < 5 and not check[i].get_text().strip()]
    print(f"   verification: {check.page_count} pages, "
          f"blank pages: {empty or 'none'}")
    check.close()
    return 0 if not empty else 1


if __name__ == "__main__":
    raise SystemExit(main())
