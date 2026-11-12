from __future__ import annotations

import os

import pytest


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "live: tests that call the real Cursor API (set LITELLM_CURSOR_LIVE=1)",
    )


def pytest_runtest_setup(item: pytest.Item) -> None:
    if item.get_closest_marker("live") and os.environ.get("LITELLM_CURSOR_LIVE") != "1":
        pytest.skip("set LITELLM_CURSOR_LIVE=1 to run live tests")
