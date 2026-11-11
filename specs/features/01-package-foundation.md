# F-01 Package foundation

| | |
| --- | --- |
| Depends on | None |
| Required by | Every other feature |
| Phase | Pre-spike scaffold |

## Purpose

Stand up the installable Python package skeleton, empty bridge directory, CLI entry points, and test commands so later features land into a known layout instead of inventing structure ad hoc.

## Architecture

Creates the layout in [System architecture](../architecture/system.md). No Cursor network calls yet.

- Package name: `litellm-cursor`; import: `litellm_cursor`.
- Console script: `litellm-cursor` → stub CLI (`login`, `logout`, `models`, `serve` may print “not implemented” until their features land).
- `pyproject.toml` declares runtime dep on `litellm` (pin loosely enough for CustomLLM) and a Node/Bun bridge as a separate subtree (not a Python wheel dependency yet).

## Work blocks

1. **Scaffold repo** — `pyproject.toml`, `src/litellm_cursor/__init__.py`, `README.md` placeholder (name + one-line “subscription upstream, not IDE downstream”), `LICENSE` if desired.
2. **Module stubs** — empty or docstring-only `provider.py`, `register.py`, `auth.py`, `auth_cli.py`, `bridge_client.py`, `models.py`.
3. **CLI stub** — `litellm-cursor --help` lists planned subcommands; unimplemented ones exit nonzero with a clear message.
4. **Bridge placeholder** — `bridge/README.md` stating Node/Bun chassis and that F-02 decides vendor vs rewrite.
5. **Test harness** — `pytest` wired; one smoke test that imports `litellm_cursor` and asserts package version/metadata.
6. **Examples dir** — placeholders `examples/sdk_completion.py`, `examples/in_app_pkce.py`, `examples/litellm_proxy_config.yaml` (commented stubs).

## Acceptance criteria

1. `pip install -e .` succeeds in a clean venv with Python 3.10+.
2. `litellm-cursor --help` works.
3. `pytest` passes the import smoke test.
4. Layout matches the target tree (files may be stubs).

## Out of scope

OAuth, bridge process, CustomLLM behavior, live Cursor calls.

## Test plan

### Unit

- Package imports.
- CLI `--help` exit 0.
- Unimplemented subcommand exits nonzero with message containing the subcommand name.

### Live

- N/A.

## Done when

- Work blocks complete; unit tests pass; layout matches architecture doc.
