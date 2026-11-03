"""Build the revised local candidate; original top-level deliverables are preserved.

Requires a verified native snapshot under submission/candidate/mongoexport and
real pytest/Newman evidence. See docs/REVIEW_SETUP.md and build_candidate.py.
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from submission.build_candidate import main


if __name__ == "__main__":
    main()
