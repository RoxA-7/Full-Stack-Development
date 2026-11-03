"""Build the single current CW1 submission pack under submission/.

Requires a verified native snapshot under submission/mongoexport and genuine
pytest/Newman evidence. Historical packs are frozen separately in _frozen/.
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from submission.build_submission import main


if __name__ == "__main__":
    main()
