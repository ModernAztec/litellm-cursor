"""litellm-cursor console entry point."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional, Sequence

from litellm_cursor import __version__
from litellm_cursor.auth_cli import add_auth_subparsers
from litellm_cursor.bridge_client import bridge_package_dir
from litellm_cursor.models import get_catalog, list_litellm_model_ids


def cmd_models(args: argparse.Namespace) -> int:
    models = get_catalog(config_dir=args.config_dir, refresh=args.refresh)
    for mid in list_litellm_model_ids(models):
        print(mid)
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    bridge_dir = bridge_package_dir()
    server = bridge_dir / "src" / "server.ts"
    bun = shutil.which("bun") or str(Path.home() / ".bun" / "bin" / "bun")
    if not Path(bun).exists():
        print(
            "error: Bun is required to run the bridge. Install from https://bun.sh",
            file=sys.stderr,
        )
        return 1
    if not server.exists():
        print(f"error: bridge server not found at {server}", file=sys.stderr)
        return 1

    # Ensure deps
    if not (bridge_dir / "node_modules").exists():
        print("Installing bridge dependencies…", file=sys.stderr)
        subprocess.check_call([bun, "install"], cwd=str(bridge_dir))

    port = str(args.port)
    cmd = [bun, "run", str(server), "--port", port]
    print(f"Starting bridge on 127.0.0.1:{port} …", file=sys.stderr)
    try:
        return subprocess.call(cmd, cwd=str(bridge_dir))
    except KeyboardInterrupt:
        return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="litellm-cursor",
        description=(
            "LiteLLM provider that spends a Cursor Pro/seat for inference "
            "(subscription upstream — not the official Cursor IDE → proxy path)."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    sub = parser.add_subparsers(dest="command")

    add_auth_subparsers(sub)

    models = sub.add_parser("models", help="List cursor/<id> models (always includes auto)")
    models.add_argument("--refresh", action="store_true", help="Force network/bridge refresh")
    models.add_argument("--config-dir", default=None)
    models.set_defaults(func=cmd_models)

    serve = sub.add_parser("serve", help="Run the local OpenAI↔Cursor bridge")
    serve.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("LITELLM_CURSOR_BRIDGE_PORT", "8765")),
        help="Listen port (default 8765)",
    )
    serve.set_defaults(func=cmd_serve)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    if not getattr(args, "command", None):
        parser.print_help()
        return 0
    func = getattr(args, "func", None)
    if func is None:
        print(f"error: subcommand {args.command!r} is not implemented", file=sys.stderr)
        return 1
    return int(func(args))


if __name__ == "__main__":
    raise SystemExit(main())
