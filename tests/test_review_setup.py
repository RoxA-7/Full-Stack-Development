"""Regression checks for non-destructive review setup, without MongoDB writes."""
import copy
from types import SimpleNamespace
from unittest.mock import Mock

import bcrypt
from pymongo.errors import DuplicateKeyError
import pytest

from dev.bootstrap_admin import MARKER, bootstrap_admin, validate_credentials
from vinyl_api import create_app


class FakeReviewDatabase:
    def __init__(self, name="cw1_vinyl_review", marker=True, existing=False):
        self.name = name
        self.metadata = Mock()
        self.metadata.find_one.return_value = copy.deepcopy(MARKER) if marker else None
        self.users = Mock()
        self.users.find_one.return_value = {"_id": "existing"} if existing else None

    def __getitem__(self, key):
        assert key == "_seed_metadata"
        return self.metadata


def test_database_environment_and_explicit_override(monkeypatch):
    monkeypatch.setenv("MONGO_DATABASE", "cw1_vinyl_review")
    db = SimpleNamespace()
    assert create_app(db=db).config["MONGO_DATABASE"] == "cw1_vinyl_review"
    assert create_app({"MONGO_DATABASE": "explicit"}, db=db).config["MONGO_DATABASE"] == "explicit"


def test_database_default_unchanged(monkeypatch):
    monkeypatch.delenv("MONGO_DATABASE", raising=False)
    assert create_app(db=SimpleNamespace()).config["MONGO_DATABASE"] == "cw1_vinyl"


@pytest.mark.parametrize("username,password", [
    ("Admin", "valid-test-password"), ("ab", "valid-test-password"),
    ("a-b", "valid-test-password"), ("x" * 33, "valid-test-password"),
    ("review_admin", "short"), ("review_admin", " " * 10),
    ("review_admin", "test\x00password"), ("review_admin", "x" * 73),
    ("review_admin", "é" * 37), ("review_admin", "password\ud800"),
])
def test_bootstrap_rejects_invalid_credentials_without_writes(username, password):
    db = FakeReviewDatabase()
    with pytest.raises(ValueError):
        bootstrap_admin(db, username, password)
    db.users.insert_one.assert_not_called()
    db.users.create_index.assert_not_called()


@pytest.mark.parametrize("name,marker,existing", [
    ("cw1_vinyl", True, False), ("unrelated", True, False),
    ("cw1_vinyl_review", False, False), ("cw1_vinyl_review", True, True),
])
def test_bootstrap_refuses_main_missing_marker_or_existing_account(name, marker, existing):
    db = FakeReviewDatabase(name, marker, existing)
    with pytest.raises(ValueError):
        bootstrap_admin(db, "review_admin", "Temporary-review-password!")
    db.users.insert_one.assert_not_called()
    db.users.create_index.assert_not_called()


def test_bootstrap_hashes_new_account_and_never_resets():
    db = FakeReviewDatabase()
    password = "Temporary-review-password!"
    result = bootstrap_admin(db, "review_admin", password)
    db.users.create_index.assert_called_once_with("username", unique=True)
    document = db.users.insert_one.call_args.args[0]
    assert str(document["_id"]) == result
    assert document["role"] == "admin" and document["is_demo"] is False
    assert bcrypt.checkpw(password.encode(), document["password_hash"].encode())
    assert password not in repr(document)
    db.users.update_one.assert_not_called()
    db.users.replace_one.assert_not_called()


def test_bootstrap_duplicate_race_is_not_an_update():
    db = FakeReviewDatabase()
    db.users.insert_one.side_effect = DuplicateKeyError("duplicate")
    with pytest.raises(ValueError, match="already exists"):
        bootstrap_admin(db, "review_admin", "Temporary-review-password!")
    db.users.update_one.assert_not_called()


def test_password_exact_byte_limit():
    assert len(validate_credentials("review_admin", "é" * 36)) == 72
