"""CLI wrappers around litellm_cursor.auth (no PKCE reimplementation)."""

from __future__ import annotations

import argparse
import sys
import webbrowser
from typing import Optional, Sequence

from litellm_cursor import auth


def cmd_login(args: argparse.Namespace) -> int:
    config_dir = args.config_dir
    try:
        if args.api_key:
            path = auth.store_api_key(args.api_key, config_dir=config_dir)
            print(f"Stored API key credentials at {path}", file=sys.stderr)
            return 0

        start = auth.start_pkce_login()
        if args.print_url:
            print(start.login_url)
        else:
            print("Opening browser for Cursor login…", file=sys.stderr)
            print(
                f"If the browser does not open, visit:\n{start.login_url}",
                file=sys.stderr,
            )
            try:
                webbrowser.open(start.login_url)
            except Exception:
                print(start.login_url)

        tokens = auth.poll_pkce_login(start.uuid, start.verifier)
        path = auth.store_tokens(
            tokens["accessToken"],
            tokens["refreshToken"],
            config_dir=config_dir,
        )
        print(f"Login successful. Credentials stored at {path}", file=sys.stderr)
        return 0
    except auth.AuthTimeoutError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except auth.AuthError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


def cmd_logout(args: argparse.Namespace) -> int:
    removed = auth.clear_credentials(config_dir=args.config_dir)
    if removed:
        print("Credentials cleared.", file=sys.stderr)
    else:
        print("No credentials to clear.", file=sys.stderr)
    return 0


def add_auth_subparsers(sub: argparse._SubParsersAction) -> None:
    login = sub.add_parser("login", help="Authenticate with Cursor (PKCE or API key)")
    login.add_argument(
        "--api-key",
        help="Store a Cursor API key (crsr_…) instead of PKCE",
    )
    login.add_argument(
        "--print-url",
        action="store_true",
        help="Print the PKCE login URL instead of opening a browser",
    )
    login.add_argument(
        "--config-dir",
        default=None,
        help="Override credential directory (default ~/.config/litellm/cursor)",
    )
    login.set_defaults(func=cmd_login)

    logout = sub.add_parser("logout", help="Clear local Cursor credentials")
    logout.add_argument("--config-dir", default=None)
    logout.set_defaults(func=cmd_logout)
