#!/usr/bin/env bash
# Build sdist+wheel and upload to the real PyPI (or TestPyPI).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
# Use "pypi" (default) or "testpypi". Requires ~/.pypirc or TWINE_USERNAME/TWINE_PASSWORD.
REPOSITORY="${LITELLM_CURSOR_PYPI_REPOSITORY:-pypi}"
cd "$ROOT"

PYTHON="${ROOT}/.venv/bin/python"
if [[ ! -x "$PYTHON" ]]; then
  PYTHON="$(command -v python3 || command -v python)"
fi
"$PYTHON" -m pip install -q 'build>=1.2' 'twine>=5.0'

rm -rf dist build *.egg-info src/*.egg-info
"$PYTHON" -m build
"$PYTHON" -m twine upload -r "$REPOSITORY" dist/*

echo "Uploaded to repository '$REPOSITORY'" >&2
echo "Install with: pip install litellm-cursor" >&2
