#!/usr/bin/env bash
# Build sdist+wheel and upload to a running local simple index (twine).
# Does not start or configure any index — point REPOSITORY_URL at yours.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REPOSITORY_URL="${LITELLM_CURSOR_REPOSITORY_URL:-http://127.0.0.1:3141/}"
cd "$ROOT"

PYTHON="${ROOT}/.venv/bin/python"
if [[ ! -x "$PYTHON" ]]; then
  PYTHON="$(command -v python3 || command -v python)"
fi
"$PYTHON" -m pip install -q 'build>=1.2' 'twine>=5.0'

rm -rf dist build *.egg-info src/*.egg-info
"$PYTHON" -m build

# Local indexes often have no auth; TWINE_USERNAME/TWINE_PASSWORD override if needed.
export TWINE_USERNAME="${TWINE_USERNAME:-}"
export TWINE_PASSWORD="${TWINE_PASSWORD:-}"
set +e
"$PYTHON" -m twine upload --repository-url "$REPOSITORY_URL" dist/*
status=$?
set -e
if [[ "$status" -ne 0 ]]; then
  echo "twine upload failed (exit $status). If the version already exists on the index, bump version or replace the artifact on the server." >&2
  exit "$status"
fi

echo "Uploaded to $REPOSITORY_URL" >&2
echo "Install with: pip install litellm-cursor" >&2
echo "(pip must list that index — e.g. extra-index-url in pip.conf)" >&2
