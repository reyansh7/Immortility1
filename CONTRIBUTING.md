# Contributing

Read [AGENTS.md](AGENTS.md) first. Its rules apply to people and coding agents alike.

## Sending a pull request

1. Fork the repository and create a branch from `main`.
2. Make one focused change and run the checks below.
3. Open a pull request against `main` and fill in the template.

The maintainer reviews every pull request before it is merged.

## Licence of contributions

Contributions are accepted under the [Apache License 2.0](LICENSE), as section 5 of the licence describes. Only send work you have the right to share: no third-party code, art, models or audio unless its licence allows it, and say where it came from.

## Set up

Follow [Getting started](README.md#getting-started). Windows 10 or 11 is required; screen and window control do not work under WSL.

## Before opening a pull request

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\check.ps1
```

```powershell
.\.venv\Scripts\python.exe -m pytest -q benchmarks/tests
```

For changes to the Rust shell, also run:

```powershell
. .\scripts\dev-env.ps1; cargo test --locked --manifest-path apps/desktop/src-tauri/Cargo.toml
```

## How changes are expected to look

- One change per pull request, with a short description of why.
- A bug fix comes with a test that failed before the fix.
- Never weaken or skip a test to make it pass.
- Say what you verified and what you did not. A visual demo is not proof that something works.
- Mark features `planned`, `stub`, `mocked`, `integrated` or `verified`.
- Ask before adding a production dependency.
- Never commit keys, `.env`, model files, recordings or databases.

## Tests that need extra runtimes

Some broker tests use optional local runtimes: `ffmpeg`, the MCP SDK environment (`.venv-mcp`) and the report environment (`.venv-artifacts`). Without them those tests fail. They are not part of the default install.

The two Python environments are checked file by file before use, so build them exactly as the Windows workflow does: with uv 0.12.10 and Python 3.13.11. The report environment must be relocatable:

```powershell
uv venv --relocatable .venv-artifacts --python 3.13.11 --no-managed-python
```

```powershell
uv pip sync --python .venv-artifacts\Scripts\python.exe config\artifact-requirements.lock --require-hashes --only-binary :all:
```

A report environment built without `--relocatable` is rejected. Delete it and build it again. It is also rejected if it holds any file that was not reviewed (do not `pip install` into it), or if it was built on a different Python from the broker's own `.venv`.

## Commit messages

Conventional prefixes, for example `fix(broker): …`, `feat(desktop): …`, `docs: …`.
