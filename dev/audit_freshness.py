"""Audit the single current submission pack; never compare it to the old 77-run pack.

The detailed audit checks current source/ZIP equality, genuine evidence,
Postman provenance, frozen-history hashes and exclusion of local secrets.
It does not start services or read/write a running MongoDB database.
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dev.audit_candidate import main

if __name__ == "__main__":
    main()
