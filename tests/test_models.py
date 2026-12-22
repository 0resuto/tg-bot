"""Tests for framework-agnostic domain models."""

from __future__ import annotations

from bot.models import MemberIdentity


def test_member_identity_display_name_variants():
    assert MemberIdentity(1, first_name="Alice", last_name="Smith").display_name == "Alice Smith"
    assert MemberIdentity(1, first_name="Alice").display_name == "Alice"
    assert MemberIdentity(1, username="alice").display_name == "alice"
    assert MemberIdentity(42).display_name == "42"
