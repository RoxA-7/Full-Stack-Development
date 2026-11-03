"""Validate recorded collection hashes while allowing only its formal display rename.

Historical evidence is never rewritten. A changed request, script, variable,
ordering or description cannot pass the original recorded SHA-256 check.
"""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COLLECTION = ROOT / 'postman/COM661_Vinyl_Record_Discussion_API.postman_collection.json'
DISPLAY_NAME = 'COM661 Vinyl Record Discussion API'
PREVIOUS_DISPLAY_NAME = 'COM661 Vinyl API - Current Regression'


def recorded_collection_matches(expected_sha256, path=None):
    raw = (Path(path) if path is not None else COLLECTION).read_bytes()
    if hashlib.sha256(raw).hexdigest() == expected_sha256:
        return True
    document = json.loads(raw.decode('utf-8-sig'))
    if document.get('info', {}).get('name') != DISPLAY_NAME:
        return False
    current = json.dumps(DISPLAY_NAME).encode('ascii')
    previous = json.dumps(PREVIOUS_DISPLAY_NAME).encode('ascii')
    restored = raw.replace(current, previous, 1)
    lf = restored.replace(b'\r\n', b'\n')
    # Git/Windows may normalize line endings. All JSON content apart from the
    # declared top-level display name still has to reproduce the recorded hash.
    candidates = {restored, lf, lf.replace(b'\n', b'\r\n')}
    return any(hashlib.sha256(candidate).hexdigest() == expected_sha256 for candidate in candidates)
