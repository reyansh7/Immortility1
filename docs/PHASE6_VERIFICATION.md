# Phase 6 verification

## Revision and pins

| Item | Pin |
|---|---|
| Base | `604c214` |
| Code under test | `b11ddc4`; later commits change documents only |
| Model | `immortility-qwen3.5-4b:latest`, Q4_K_M, digest `184fc284a6fa026b6e6f5e4aafe4311036b86a776b4a6baa70d4a79670a696f6` |
| Ollama | 0.40.22, portable, loopback |
| Hermes | 0.23.2, `ae2a81ccc00e9b7c06301523e5bb09608397149c` |
| Frozen inputs | `PHASE6_FROZEN_INPUTS.json` (first campaign), `PHASE6_FROZEN_INPUTS_REV.json` (revision) |
| Raw evidence | local, ignored by git; hashes in `PHASE6_EVIDENCE_INDEX.json` |

## Checks on the final code, 2026-12-22

| Check | Result |
|---|---|
| Broker, TTS and benchmark tests | 1,323 passed |
| Phase 6 tests (harness, reads, fence, supervision) | 129 passed |
| Memory tests | 35 passed |
| ruff check and format | clean (246 files) |
| mypy (broker sources and Phase 6 harness) | clean |
| Pinned file hashes | 1,787 checked, 0 mismatched |
| `uv lock --check --offline` | current |
| Contract types and blueprint validation | current and passing |
| Launcher and resource-control tests | passed |
| Frontend: tsc, eslint, prettier, vitest, build | passed, 101 tests |
| Live smoke with multi-file answer and cancellation | 5 of 5, in the revision launch |

The frontend checks ran in another local checkout whose `apps`, `packages` and package lock trees are identical to this one;
this worktree has no installed node modules.

## Not run

- Rust `cargo check` and `cargo test`: Phase 6 changes no Rust file.
- `pnpm audit` and `pip-audit`: Phase 6 changes no dependency.
- The Claude Security plugin scan; independent review agents were used instead.
- A desktop app demonstration: no product switch exists.

## Reproduce

Offline, from the worktree root, with a Python environment holding the locked dependencies:

```powershell
$env:PYTHONPATH = 'services/broker/src;services/tts/src'; python -m pytest -q services benchmarks/tests
```

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/test-phase5-capacity.ps1
```

Recompute both campaigns from the local journal:

```powershell
python -m benchmarks.p6_report dev
```

```powershell
python -m benchmarks.p6_report rev
```

Live stages (`scripts/phase5-local.ps1 -Panel p6smoke -Python <python>`) need the pinned model and runtime. Do not run more of
them against this journal: the engineering budget stands at 30 of 32 calls and the scored stages do not repeat.
