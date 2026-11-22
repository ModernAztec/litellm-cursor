from __future__ import annotations

import litellm_cursor
from litellm_cursor.bridge_client import bridge_package_dir


def test_package_version():
    assert litellm_cursor.__version__ == "0.1.0"


def test_register_export():
    assert callable(litellm_cursor.register)


def test_bridge_shipped_with_package():
    bridge = bridge_package_dir()
    assert (bridge / "package.json").is_file()
    assert (bridge / "src" / "server.ts").is_file()
