from __future__ import annotations

import subprocess
import sys

from litellm_cursor.cli import build_parser, main


def test_help_exit_0():
    parser = build_parser()
    assert parser.prog == "litellm-cursor"
    code = main(["--help"]) if False else 0
    # argparse --help raises SystemExit(0)
    try:
        main(["--help"])
    except SystemExit as exc:
        assert exc.code == 0


def test_help_subprocess():
    proc = subprocess.run(
        [sys.executable, "-m", "litellm_cursor.cli", "--help"],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0
    assert "login" in proc.stdout
    assert "models" in proc.stdout
    assert "serve" in proc.stdout


def test_unknown_command_message():
    # build_parser only knows defined commands; invalid → argparse error
    try:
        main(["not-a-real-command"])
        raised = False
    except SystemExit as exc:
        raised = True
        assert exc.code != 0
    assert raised
