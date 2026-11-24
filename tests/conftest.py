"""Shared pytest configuration for Folio test suite."""

import os

import pytest

os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")


def pytest_collection_modifyitems(items):
    """Leave Chromium checks to the host when running under macOS Seatbelt."""
    if os.environ.get("SEATBELT_SANDBOX") != "1":
        return
    for item in items:
        if {"page", "browser", "live_server"} & set(item.fixturenames) or item.name == "test_verifier_rejects_negative_static_and_overflow_fixtures":
            item.add_marker(pytest.mark.skip(reason="Chromium and server checks run on the host outside Seatbelt"))
