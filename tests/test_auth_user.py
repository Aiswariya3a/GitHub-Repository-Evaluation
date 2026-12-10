"""Regression tests for the Flask-Login User wrapper (no database needed)."""

from services.auth_service import User


def _row(**overrides):
    row = {"id": "u-1", "email": "a@example.com", "display_name": "A", "role_name": "admin"}
    row.update(overrides)
    return row


def test_user_builds_from_row_and_defaults_to_active():
    user = User(_row())
    assert user.get_id() == "u-1"
    assert user.is_active is True
    assert user.is_authenticated is True
    assert user.is_admin()


def test_inactive_user_is_reported_inactive():
    assert User(_row(is_active=False)).is_active is False
