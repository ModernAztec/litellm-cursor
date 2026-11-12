from __future__ import annotations

import litellm_cursor


def test_package_version():
    assert litellm_cursor.__version__ == "0.1.0"


def test_register_export():
    assert callable(litellm_cursor.register)
