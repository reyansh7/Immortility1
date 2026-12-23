# Phase 7 verification

What was run, on which revision, and what was not checked. Machine: Windows 11, RTX 4060 8 GB, 16 GB RAM, the pinned
Qwen3.5 4B Q4_K_M model (digest `184fc284...`) served by a locally started Ollama on `127.0.0.1:11434`.

## Build the desktop app without touching the installed one

From `apps/desktop` in this checkout, offline, into a temporary folder:

```powershell
node_modules\.bin\vite.cmd build
```

```powershell
$env:CARGO_TARGET_DIR = "$env:TEMP\immortility-p7-build"; cargo build --release --locked --offline --features custom-protocol --manifest-path src-tauri\Cargo.toml
```

Launch it on its own data folder (it must be named `canary-*`). That folder needs `local-model.json`,
`local-file-answers.json` (`{"schema_version":1,"enabled":true}`) and `workspace.json` pointing at a project folder.

```powershell
$env:IMMORTILITY_CANARY_DATA = "$env:LOCALAPPDATA\Immortility\canary-p7-desktop"; $env:WEBVIEW2_USER_DATA_FOLDER = "$env:TEMP\immortility-p7-webview"; & "$env:TEMP\immortility-p7-build\release\immortility-desktop.exe"
```

## Desktop demonstration

Two small fixture files (`trip.json`, `limits.txt`) in a throwaway project. The app was driven through its own buttons over the
WebView debugging port; screenshots were read to check what was on screen.

| Step | Result shown | Send to answer |
|---|---|---|
| "If the flight cost is less than the travel ceiling, who approves it?" | Condition true; flight 412, ceiling 500, approver Dinesh; labelled "field is a best guess" | 53 s |
| Edit `limits.txt` (approver to Farah), then "And who approves it now?" | Farah, read from the edited file | 67 s |
| "Write me a short note to the organiser about the trip." | "Cannot check this" | 52 s |
| Cancel while the gateway was starting | "Cancelled. Nothing was verified."; no model request had been made | - |
| Cancel while the model was generating | Same text; the server log shows `cancel task` for that request and no answer was released | - |
| Reload the window | All five labels shown as before | - |

The demonstration found three screen defects, fixed in `974bcee` and checked again in the rebuilt app (see the audit). No
gateway run folder and no listener on port 8642 remained after closing the app.

A later rebuild was checked for one more screen rule: with file mode on, the idle "Explain this" box is hidden and its
countdown and preview states stay visible.

Not shown in the demonstration: a verified (not best-guess) label, a missing value, an ambiguous name and a refused permission.
Those are covered by `services/broker/tests/test_question.py` and `test_file_run.py` and by `FileAnswers.test.tsx`.

## Checks

| Check | Result |
|---|---|
| Python tests: `pytest -q services benchmarks/tests` | 1557 passed, 1 warning (5 min 53 s), on `6071dfd` |
| `ruff check` and `ruff format --check` on `services` and `benchmarks` | clean, 266 files |
| `mypy` (broker sources) | no issues, 68 files |
| `scripts/validate-blueprint.py`, `scripts/generate-contracts.py --check`, `scripts/check-pinned-hashes.py` | passed, no mismatch |
| `scripts/test-phase5-capacity.ps1` | passed |
| Mock benchmark (`python -m benchmarks run --mode mock --repeat 3 --seed 42`) | pass_at_k 1.0, pass_all_k 1.0, no flaky tasks |
| Desktop `vitest run` | 132 passed, 16 files |
| Desktop `tsc --noEmit`, `eslint src`, `prettier --check` (the project's file list) | clean |
| `cargo build --release` of the desktop app | succeeded (no Rust source changed in Phase 7) |

`ruff check scripts` reports 97 errors and 30 unformatted files. Phase 7 changed nothing under `scripts`, and the repository's
own check does not lint that folder.

Python tests ran with the existing environment of the audit checkout; nothing was installed.

## Not verified

- The NSIS installer and an upgrade of the installed app. Nothing was installed or released.
- Voice, screen capture and Cursor paths beyond their existing tests.
- Rust tests (no Rust change).
- A reboot, sleep or a low-VRAM condition during a question.
- Live model checks of ordinary chat quality (see the evaluation results).
