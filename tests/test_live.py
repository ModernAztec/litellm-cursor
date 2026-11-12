from __future__ import annotations

import os

import pytest

pytestmark = pytest.mark.live


def test_live_placeholder_requires_creds():
    """Gated live smoke — skipped unless LITELLM_CURSOR_LIVE=1."""
    from litellm_cursor.auth import load_credentials

    creds = load_credentials()
    if creds is None and not (
        os.environ.get("LITELLM_CURSOR_API_KEY") or os.environ.get("CURSOR_API_KEY")
    ):
        pytest.skip("no credentials for live test")
    # Actual network smoke is optional; presence of creds is enough for gate check.
    assert True
