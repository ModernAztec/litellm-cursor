# litellm-cursor

LiteLLM **CustomLLM** provider that burns a **Cursor Pro/seat** for inference (app → Cursor).

> **Not** LiteLLM’s official [Cursor Integration](https://docs.litellm.ai/docs/tutorials/cursor_integration) (Cursor IDE → your keys). This package is **subscription upstream**.

**Unofficial / ToS:** Cursor’s agent wire protocol is undocumented and can change. Use as private tooling; this project is not endorsed by Cursor.

## Install

Requires **Python 3.10+** and **[Bun](https://bun.sh)** (bridge HTTP/2 chassis). The wheel ships the bridge sources; `litellm-cursor serve` runs `bun install` on first start.

```bash
pip install litellm-cursor
```

### Editable (contributors)

```bash
pip install -e .
cd bridge && bun install && cd ..
```

(`bridge/` is a symlink to `src/litellm_cursor/bridge`.)

## Publish

Build artifacts land in `dist/`. Use a **local simple index** when one is already running, otherwise upload to **PyPI**.

### Local index

Assumes a PEP 503 index is reachable (default `http://127.0.0.1:3141/`) and that pip is configured to use it as an `extra-index-url` (keep official PyPI as `index-url`).

```bash
./scripts/publish_local.sh
# override: LITELLM_CURSOR_REPOSITORY_URL=http://127.0.0.1:3141/ ./scripts/publish_local.sh

pip install litellm-cursor
```

### Remote PyPI

```bash
./scripts/publish_pypi.sh
# TestPyPI: LITELLM_CURSOR_PYPI_REPOSITORY=testpypi ./scripts/publish_pypi.sh
```

Requires Twine credentials (`~/.pypirc` or `TWINE_USERNAME` / `TWINE_PASSWORD`).

## Auth

Credentials default to `~/.config/litellm/cursor/` (override `LITELLM_CURSOR_CONFIG_DIR`).

### CLI PKCE

```bash
litellm-cursor login              # opens browser
litellm-cursor login --print-url  # headless-friendly
```

### API key

```bash
litellm-cursor login --api-key 'crsr_…'
# or: export LITELLM_CURSOR_API_KEY='crsr_…'
```

### In-app library PKCE

```python
from litellm_cursor import auth

start = auth.start_pkce_login()
# show start.login_url in your UI / WebView
tokens = auth.poll_pkce_login(start.uuid, start.verifier)
auth.complete_pkce_login(tokens)  # persists to config dir
```

See `examples/in_app_pkce.py`.

```bash
litellm-cursor logout
```

## Models

```bash
litellm-cursor models
litellm-cursor models --refresh
```

Always includes **`cursor/auto`** (Cursor Auto; wire id `default`). Optional alias `cursor/default`. Parity with open-cursor `cursor-acp/auto`.

## Bridge

```bash
litellm-cursor serve --port 8765
```

Listens on `127.0.0.1` only: `/health`, `/v1/models`, `/v1/chat/completions`.

## SDK usage

```python
from litellm import completion
from litellm_cursor import register

register()

resp = completion(
    model="cursor/auto",
    messages=[{"role": "user", "content": "Hello"}],
)
print(resp.choices[0].message.content)
```

Streaming and tools work through the normal LiteLLM shapes. See `examples/sdk_completion.py` and `examples/tool_loop.py`. Tool subset: [`docs/tools.md`](docs/tools.md).

**Project guide (LiteLLM + Cursor seat in an app):** [`docs/using-litellm.md`](docs/using-litellm.md) — API keys, local models, subscriptions, Path A vs Path B, proxy checklist.

## LiteLLM proxy

1. `litellm-cursor login` and `litellm-cursor serve` on the **same host** as the proxy.
2. Use `examples/litellm_proxy_config.yaml` (`custom_provider_map` → `litellm_cursor.provider.cursor_llm`).
3. Costs are reported as **$0 / subscription** (no fake metered prices).

Manual `custom_provider_map` is the portable path across LiteLLM versions; `register()` is enough for in-process SDK scripts.

## Live tests

```bash
export LITELLM_CURSOR_LIVE=1
# credentials must exist
pytest -m live
```

Default CI runs mocked unit tests only.

## Known gaps

- Cursor protocol may break without notice (isolated in `bridge/`).
- Tool mapping is a documented subset vs OpenCode’s full native remap.
- No multi-tenant credential vault (pass `LITELLM_CURSOR_CONFIG_DIR` / hooks per user).

Contributor specs: [`specs/README.md`](specs/README.md).
