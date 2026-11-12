#!/usr/bin/env python3
"""In-app PKCE without shelling out to the CLI."""

from __future__ import annotations

from litellm_cursor import auth


def main() -> None:
    start = auth.start_pkce_login()
    print("Open this URL in the user's browser / WebView:")
    print(start.login_url)
    input("Press Enter after the user finishes login in the browser…")
    tokens = auth.poll_pkce_login(start.uuid, start.verifier, timeout_s=300)
    auth.complete_pkce_login(tokens)
    print("Stored credentials for the bridge / CustomLLM.")


if __name__ == "__main__":
    main()
