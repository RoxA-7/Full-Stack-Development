"""A formal display rename must not silently accept changed collection content."""
import hashlib
import json
import pytest

from dev.collection_identity import DISPLAY_NAME, PREVIOUS_DISPLAY_NAME, recorded_collection_matches


def renamed_file(tmp_path, newline='\n'):
    document = {'info': {'name': PREVIOUS_DISPLAY_NAME}, 'item': [{'name': 'Read', 'request': {'method': 'GET'}}]}
    old = json.dumps(document, indent=2).replace('\n', newline).encode()
    raw = old.replace(json.dumps(PREVIOUS_DISPLAY_NAME).encode(), json.dumps(DISPLAY_NAME).encode(), 1)
    path = tmp_path / 'collection.json'
    path.write_bytes(raw)
    return path, hashlib.sha256(old).hexdigest()


@pytest.mark.parametrize('newline', ['\n', '\r\n'])
def test_accept_only_formal_name_change(tmp_path, newline):
    path, previous_hash = renamed_file(tmp_path, newline)
    assert recorded_collection_matches(previous_hash, path)


def test_accept_original_exact_hash(tmp_path):
    path, _ = renamed_file(tmp_path)
    assert recorded_collection_matches(hashlib.sha256(path.read_bytes()).hexdigest(), path)


def test_reject_changed_request(tmp_path):
    path, previous_hash = renamed_file(tmp_path)
    path.write_bytes(path.read_bytes().replace(b'"GET"', b'"DELETE"'))
    assert not recorded_collection_matches(previous_hash, path)


def test_reject_unrelated_display_name(tmp_path):
    path, previous_hash = renamed_file(tmp_path)
    path.write_bytes(path.read_bytes().replace(DISPLAY_NAME.encode(), b'Unrelated API'))
    assert not recorded_collection_matches(previous_hash, path)

