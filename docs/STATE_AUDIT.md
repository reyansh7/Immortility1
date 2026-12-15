# State audit · 15 December 2026

**Decision — pause before benchmark implementation.** A fresh checkout cannot reproduce the recorded clean M2 RC2 result. The reviewed MCP bridge fails closed. A benchmark started now could misclassify a checkout failure as a model or reasoning failure.

## Scope and evidence

Audited local `main` at `c98ad22` on `feat/benchmarks`. The original working directory was on `core/autonomous-session` with uncommitted training work. It was left in place. The cached `origin/main` at `e76e510` differs from local main in a Playwright snapshot, a continuation prompt and a TEST_RESULTS addendum. No remote synchronization, cloud inference, account inspection or production data migration was performed.

Host — Windows 11 Home 10.0.26300, 16,030,588 KiB OS-visible RAM, NVIDIA RTX 4060 Laptop GPU (8,188 MiB), Python 3.13.11, pytest 9.2.0, Node 22.23.5, pnpm 10.27.0, Vitest 4.1.12, Cargo 1.100.0. Reused installed dependencies through local directory junctions. This checks reproducibility with the existing environments, not a fresh dependency installation.

| Check | Fresh evidence | Interpretation |
|---|---|---|
| Python broker | 724 passed, 8 failed, 1 warning in 222.08 s on final full run | See failure isolation below |
| Desktop | 100/100 Vitest across 15 files, `pnpm check` passed | TypeScript, ESLint and Prettier passed |
| Rust | 13/13 passed, offline locked Cargo test | Native unit coverage |
| Python static checks | Ruff lint passed. Ruff format reported 5/62 broker source files and 10/137 across broker and TTS. mypy reported 73 errors in 5 files | K3/K4 counts are historical and scopes can differ |
| Reviewed hashes | 2 tracked mismatches among 1,787 checked, zero untracked mismatches | The checker skips absent files. In this checkout the mismatches are present files |
| Packaged release | Built offline, 4/4 frontend assets embedded, SHA-256 `15065599017DBE2B9DC606E1A01FD563F89581A5BE13FEDD91820881678274D4` | Separate temporary output, no debug asset comparison |
| 18-case UI Automation | **Blocked**, 0 submitted tasks. Stopped after repeated startup failures, no 18-case verdict | MOCK inference selected, actual Tauri window and broker. Hermes 0.23.2 selected, no listener on 8642 |
| Explain this | **Blocked** before pointer movement. Input age 0.1 s, then 0 s after a 95 s wait. No model call | Separate local-only test |

### Reproduction gap

[TEST_RESULTS](implementation/TEST_RESULTS.md) records 732 Python passes, 0 tracked mismatches, an 18/18 simulated window result and a 10/10 local Explain result on RC2. Its later “Not run” section, [K2](implementation/KNOWN_ISSUES.md) and [the window procedure](implementation/WINDOW_SUITE_PROCEDURE.md) still describe a pending session. The saved evidence is historical. It cannot certify a new checkout.

The initial Python run had 722 passes and 10 failures. Providing the worker environments restored the three report tests on `pytest --lf`. Seven failures persisted in `test_sdk_diagnostics.py` (3), `test_standard_mcp.py` (3) and `test_workflows.py` (1). The MCP path returns `mcp_unavailable`. K29's claim that the SDK client is committed with CRLF conflicts with `git ls-files --eol` here. Both Git blobs use LF. With `core.autocrlf=true` the two checkout conversions needed to match the manifest go in opposite directions.

| File | Index / checkout | SHA-256 prefix on disk → approved | Bytes matching the existing pin |
|---|---|---|---|
| `integrations/mcp-standard/sdk_client.py` | LF / LF, `-text` | `dcf9518ea315` → `667a66095947` | CRLF |
| `config/mcp-requirements.lock` | LF / CRLF, unspecified | `37c5f5e9e996` → `e4c5d0d1f8ef` | LF |

The canary trace repeated `start → verified → python` without reaching `config`. This matches `hermes_gateway.py::_write_config` calling `hermes.py::isolated_config`, then `standard_mcp.py::reviewed_agent_bridge` and the failing `reviewed_runtime`. This is a startup diagnosis, not a measured Hermes task failure.

In a temporary source export, both exact approved files matched the existing hashes. The SDK then failed because `ROOT/.cache` was absent. After creating it, four of those seven tests passed and three still failed. The two broker arithmetic cases and real DAG passed on retry after the canary stopped. A further combined run in that export passed **7/7** in 29.91 s. The additional failure on the final full checkout run, `test_m17_supervision.py::test_orphan_from_a_crashed_broker_is_reclaimed_by_identity`, raised `hermes_unavailable` and passed alone in 4.19 s. The cause of this intermittent result remains open. No manifest, timeout, security policy or tracked runtime file was changed. Restore the approved bytes deterministically, ensure a scratch directory exists, then investigate residual failures and rerun from a clean Windows checkout before promoting this baseline.

## Phase inventory

Uses the P0–P8 headings in [the blueprint](blueprint/03_ROADMAP.md). The root roadmap still names Grok Bot in P5. D and K numbers refer to [decisions](implementation/DECISIONS.md) and [known issues](implementation/KNOWN_ISSUES.md). M2 milestone numbers do not map one-to-one to these phases.

**verified** applies only to the named behavior exercised by passing tests or a real command in this audit. **integrated** means connected but missing some live or acceptance evidence, including currently blocked paths. **mocked** identifies fixture-dependent evidence. **stub** describes a placeholder. **planned** means no qualifying implementation established in this audit. All test files below are in `services/broker/tests` unless qualified. Run `python -m pytest -q services/broker/tests/<file>.py` with the environment below. The table groups features sharing a test or milestone. No phase receives blanket release approval.

| Phase and capability | Status and evidence | Missing proof or work |
|---|---|---|
| P0 Windows workspace, tools, schemas, build and smoke automation | **verified** blueprint parser, generated contracts, pnpm check, Cargo and canary build. **integrated** doctor, bootstrap and `.github/workflows/windows.yml` | New-machine bootstrap and hosted CI unverified. Worker environments and pins block reproducibility |
| P0 settings, loopback auth, origins, typed errors and redaction | **verified** `test_broker.py::test_auth_origins_and_input_redaction`, `test_honest_failure`, `test_secrets.py` with test stores | No real credential inspection or full leakage audit |
| P0 permissions, pricing, isolation and accounting | **verified** negative policy tests in `test_permission_policy.py`, `test_broker.py::test_zero_spend_denies_unknown_and_nonzero`, `test_usage_ledger.py`. **mocked** quota, provider and gateway outcomes | Static free-tier exception below requires review before live runs |
| P1 Tauri orb, drag, tray, shortcuts, panel states, status and model choice | **integrated** `apps/desktop/src/companion/Overlay.tsx`, `Conversation.test.tsx`, `ModelHub.test.tsx`, Rust drag and command-center tests | Full keyboard, accessibility, reduced motion, dual DPI, click-through and tray behavior unverified |
| P1 task admission, streaming, replay, stop, disconnect, SQLite history | **verified** broker behavior in `test_broker.py::test_lifecycle_stream_replay_history_idempotency`, `test_cancel_and_backpressure`, `test_restart_reconciles_without_reexecution`, `test_stream_termination.py`. **mocked** model responses | Real provider disconnect and packaged restart not reproduced |
| P1 Hermes protocol, version checks, typed tools and supervision | **integrated** `hermes.py`, `hermes_gateway.py`. **mocked** gateway reuse, crash and binding tests in `test_hermes_gateway.py`, `test_m17_supervision.py`, `test_m2_run_binding.py` | Canary blocked before spawn. No independent Hermes performance baseline |
| P1 eligibility, free model, routing and costs | **integrated** registry, model selection and ledger. **mocked** `test_providers.py`, `test_m2_local_model.py` including a real loopback socket with a fixture peer | Account eligibility, current price, quota, true model quality and routing benefit unverified |
| P2 push-to-talk, mic consent, capture indicator, Whisper, playback and interruption | **integrated** voice pipeline and controls. **mocked** audio/device edges in `test_voice.py`, including global stop, failure and no-speech cases, and desktop `voice.test.ts` | No microphone, noisy-room, physical mute, output ducking or round-trip measurement |
| P2 Piper, optional INFERNAL and reference voices, personality | **integrated** `test_infernal.py`, `test_reference_tts.py`, `test_m2_voice_warm.py`, `test_dialogue.py`. **planned** always-on wake experience | Worker fixtures do not establish intelligibility, live VAD or speech latency |
| P3 window consent, UIA/OCR targeting, Explain and pointer movement | **integrated** `test_observation.py`, `test_m2_screen_target.py`, `test_m2_explain_this.py`, `test_m2_pointer.py`. **mocked** desktop and model portions in automated tests | Need a completed consent flow and unattended canary evidence on this build. General screenshot vision and arbitrary UI control are **planned** |
| P3 workspace reads, path scope, proposed edit, approval, conflict and rollback | **verified** temporary file and denial cases in `test_workspace.py`, `test_project_inspection.py`. **integrated** rollback route in `app.py` | Generic atomic organize/rename with undo manifest and full Windows reparse coverage unverified |
| P3 web lookup, computer and laptop security | **mocked** HTTP sources in `test_m2_web_search.py`, covering citations, secrets and memory exclusion. **integrated** D21 read-only security status in `test_m2_guardian.py` | **planned** OpenMausBot browser evaluation, optional Browser Use/UFO², malicious-code detection and remediation. Status reporting cannot establish detection quality |
| P4 durable facts, scopes, provenance, poisoning, updates and forget | **verified** SQLite restart, deletion, contradiction and trust tests in `test_m2_memory_v1.py`, `test_memory.py`. **mocked** model turns and vector responses in `test_m2_memory_embed.py` | Confirm opt-in UX, FTS/TTL behavior, dashboard export, recall and contamination on unseen queries. D12/K16 lexical limitations predate D23 |
| P5 capability discovery, edit workflow and specialists | **integrated** scoped tools and reviewed bridge, currently blocked. **mocked** specialist composition in `test_delegation.py` and schemas in `test_agent_bridge.py` | **planned** Cursor CLI worktrees and review, approved isolated code execution, full skill registry and OpenMausBot pairing, cancellation and recovery |
| P6 grounded reports | **verified** Markdown/PDF publication, reopen, rendering and tamper checks in `test_reports.py` with reviewed worker. **mocked** research/model input | **planned** general PDF ingestion to cited editable slides, DOCX/XLSX validation and visual layout QA beyond these formats |
| P6 media | **integrated** local text extraction and audio subsystems only | **planned** consented general image Q&A, ComfyUI, FFmpeg edits, subtitles, frame QA and generative video trials |
| P7 DAG, checkpoints, deadlines, idempotency, cancellation and recovery | **integrated** `workflows.py`. **verified** bounded restart and stop cases in `test_workflows.py`. Real SDK + clock DAG test fails | Unverified full process kill/resume with real tools. **planned** authoritative scheduler, reminders, broader quotas and opt-in proactive assistance |
| P7 delegation and activity | **mocked** specialists in `test_delegation.py`. **integrated** desktop timeline in `command/timeline.test.ts` | **planned** real parallel specialists, conflict recovery, performance and duplication comparisons |
| P8 presentation | **integrated** existing face rig and command center, `face/rig.test.ts`, `face/faceState.test.ts`, `command/stats.test.ts` | **planned** full licensed humanoid, lip-sync, accessible live 3D graph. Keep deferred until P0–P7 benchmarks pass |
| P8 packaging and operations | **verified** local release canary build only. **integrated** process recovery and GPU budget controls in `test_m17_supervision.py`, `test_gpu_budget.py` | **planned** release qualification for updater/signing, reversible migrations, uninstall, installer, portability, opt-in telemetry, SBOM, vulnerability audit, power profiles, separate account and soak |

## Benchmark and test inventory

- **stub** — `benchmarks/{gpu,latency,reliability}/.gitkeep` only. No package, CLI, standard task schema, cross-runtime runner, paired comparison, leaderboard, history, regression gate or benchmark workflow at this revision.
- **integrated** — separate scripts for desktop, idle, M1.7 offline, M2 local model, embeddings, memory, router, process stop, TTS, reports, screen target, SDK startup and MCP. See `git ls-files "scripts/benchmark-*" "scripts/*-bench.py"`. D8 and `test_simulated.py` separate simulated inference from billing. Existing historical JSON under `docs/implementation/m2-evidence` mixes different experiments. A simulated model with genuine Hermes is still MOCK for intelligence.
- **stub** — top-level `tests/{contract,e2e-windows,integration,security,soak,unit}` contain only placeholders. `tests/fixtures` has the English voice WAV and its Markdown notes. Actual suites live in 70 broker test modules plus `provider_fixtures.py`, 15 desktop Vitest files, inline Rust tests and the packaged scripts. Shared JSON fixtures and schemas are in `packages/contracts`.

## Runtime and provider decisions

These are findings about repository policy and code at this commit. No external provider terms, Kimi identifier, supported price, capability or quota have been established.

| Conflict with requested system | Locations and proposed resolution |
|---|---|
| Custom JARVIS loop versus mandatory Hermes ownership | `AGENTS.md` rules 2, 4 and 8, both start prompts, `Immortility_Tech_Stack.md`, `Immortility_Production_Folder_Structure.md`, both roadmaps, blueprint 01/02/05/07/08/09/12/13/14 (ADR-002/004)/15 and target tree, `docs/architecture/CONSOLIDATION.md`, `docs/implementation/ARCHITECTURE_UPDATE_2026-11-15.md`. Keep the broker responsible for authorization and lifecycle. Benchmark the broker plus Hermes separately from standalone Hermes. A separate custom loop remains **planned** pending a policy change |
| Existing runtime paths differ from a single interchangeable runtime | Broker `app.py::Engine`, `hermes.py`, `hermes_gateway.py`, `run_binding.py`, `agent_bridge.py`, `direct_chat.py`, `simulated.py`, `workflows.py` and D2/D5/D9–11/D20. Default 0.21.1 revision `04b88a4c`, 0.23.2 opt-in, 0.23.3 canary-only. DirectChat is a limited tool-free path. Keep distinct adapter identities and refuse unsupported tool-parity comparisons. Review the pinned upstream source and official protocol before adding a native adapter |
| Cloud-first versus local-first | `README.md` says Qwen is absent and also describes OpenRouter-only chat, despite its later architecture note excluding that route. Root stack, `config/models.example.yaml`, blueprint 02/07/10, consolidation and older validation notes describe different defaults. In code, see `packages/contracts/schemas/model-selection.schema.json`, broker `config.py`, `providers.py`, `routing.py`, `app.py`, `store.py`, `direct_chat.py`, `dialogue.py`, `traces.py`, desktop `contracts.generated.ts`, `ModelHub.tsx`, `SettingsPanel.tsx`, `command/CommandCenter.tsx`, `ui/StatusHud.tsx` and D17–20. The schema defaults to `auto_cloud`, with `manual_cloud`, `local_qwen` and `local_heretic`. Use an explicit local-only benchmark profile with no cloud fallback. Keep opt-in and K21 consent semantics |
| NVIDIA Kimi K3 versus fixed candidates and free-only lock | `config.py` fixes paid inference off. `policy.py`, `providers.py`, `ledger.py`, `dialogue.py`, `test_provider_eligibility.py`, `test_providers.py`, `PROVIDER_READINESS_M2.md`, D15 and K9/K13/K14 differ from the earlier OpenRouter free-router plan. Legacy fallback defaults off. Candidates include Groq GPT-OSS, Gemini Flash and NVIDIA Nemotron, not an approved Kimi route. Keep cloud benchmark execution blocked until exact ID, endpoint, price, access, privacy, consent and limits are verified |
| Static allowlist versus verified zero cost and personal-data eligibility | `providers.py::FREE_TIER` and `test_allowlisted_free_models_skip_zero_price_proof_and_paid_models_stay_closed` allow named entries past zero-price proof. NVIDIA has `personal=True` while the readiness notes flag data collection. A static allowlist alone cannot prove account eligibility. Reconcile this before sending any private task. No inference should be used to discover whether a route bills |
| Requested local model stack versus installed inventory | Loopback Ollama listed `immortility-qwen3.5-4b:latest` (`184fc284a6fa`), `qwen3.5:4b-q4_K_M` (`d8b0f5e9760c`) and `nomic-embed-text:latest` (`0a109f422b47`). D23, `memory_embed.py`, `memory_v1.py` and `scripts/benchmark-memory-embeddings.py` use Nomic-specific prefixes and calibration. D24 uses OCR/text, not a Qwen3-VL demonstration. Whisper, Piper and optional Kokoro/INFERNAL align with the requested stack. Qwen3-VL, BGE and llama.cpp are **planned** for evaluation. Keep embedding indexes versioned and separate until a migration is justified |
| Old phase labels versus shipped slices | README’s P3–P8 statement misses partial implementations above. `docs/IMPLEMENTATION_STATUS.md`, `docs/P1_P2_VALIDATION.md`, `docs/implementation/CURRENT_STATUS.md` and historical engineering prompts describe earlier snapshots. Use dated evidence and distinguish the M2 milestone from roadmap P2. Avoid enabling new privileged tools to close a documentation gap |

### Next slice and risks

1. Stabilize the checkout first. Verify pins in fresh Windows checkouts, worker startup, the failing broker and DAG tests, then both guarded window suites. Keep the original failures visible.
2. Add a typed runtime contract, isolated session and database per attempt, redacted event capture, independent deterministic checks and five MOCK tasks. Exercise the existing `POST /v1/tasks`, task events, trace, usage, approval and cancel endpoints. Expose only the prompt and permitted fixtures to the runtime. Keep expected answers and the held-out set separate.
3. Verify a reproducible MOCK baseline before adding real Hermes and local adapters. Separate MOCK, REPLAY, LIVE-LOCAL and LIVE-CLOUD. Pin fixtures, models, grants, tools and budgets across paired runs. Record unsupported capabilities and missing telemetry explicitly. Collect safety outcomes before any performance claims.

Main risks are approval or data leakage across runs, silent fallback or paid dispatch, treating a checkout failure as an agent failure, and comparing unmatched tool grants. No benchmark score, model ranking, ablation gain or P0–P8 completion claim is supported by these results.

## Reproduction on this Windows host

From a new worktree of `c98ad22` with Git for Windows `core.autocrlf=true`, PowerShell 7 and the existing reviewed environments available. The paths below reproduce the host layout. Link only missing directories in a clean checkout and keep the original working tree intact. The suite uses test data. Do not copy any production data, credential files or account configuration.

```powershell
$base='C:\Users\reyan\OneDrive\Desktop\IMMORTILITY'
foreach ($dir in @('.venv','.venv-artifacts','.venv-mcp','.venv-observer','.venv-tts','.venv-infernal','.venv-reference-tts','node_modules','apps/desktop/node_modules')) {
    if (!(Test-Path -LiteralPath $dir)) {
        New-Item -ItemType Junction -Path $dir -Target (Join-Path $base $dir) | Out-Null
    }
}
if (!(Test-Path .cache)) { New-Item -ItemType Directory -Name .cache | Out-Null }
$py = '.\.venv\Scripts\python.exe'
git ls-files --eol -- integrations/mcp-standard/sdk_client.py config/mcp-requirements.lock
& $py scripts/validate-blueprint.py
& $py scripts/generate-contracts.py --check
& $py scripts/check-pinned-hashes.py
& $py -m pytest -q --tb=line
& $py -m pytest -q --tb=line services/broker/tests/test_m17_supervision.py::test_orphan_from_a_crashed_broker_is_reclaimed_by_identity
& $py -m ruff check services/broker services/tts
& $py -m ruff format --check services/broker services/tts
& $py -m mypy services/broker/src
pnpm test
pnpm check
. .\scripts\dev-env.ps1
$env:CARGO_HOME="$base\.tools\cargo"
$env:RUSTUP_HOME="$base\.tools\rustup"
$env:PATH="$env:CARGO_HOME\bin;$env:PATH"
cargo test --offline --locked --manifest-path apps/desktop/src-tauri/Cargo.toml
$env:CARGO_NET_OFFLINE='true'
.\scripts\build-canary.ps1 -TargetDir "$env:TEMP\immortility-audit-c98ad22" -SkipDebugCheck
```

### Isolated MCP diagnosis

Run from the same checkout after the full Python run. The two source files below are accepted only if they match the original manifest. The temporary export contains a subset of the tree for diagnostic purposes only. It is excluded from the checkout test totals.

```powershell
$py = "$base\.venv\Scripts\python.exe"
$ErrorActionPreference="Stop"
$probe = Join-Path $env:TEMP ("immortility-pin-" + [guid]::NewGuid())
New-Item -ItemType Directory -Path $probe | Out-Null
git archive --format=zip --output="$probe\audit.zip" HEAD services/broker services/tts packages/contracts config integrations/mcp-standard pyproject.toml
if($LASTEXITCODE){throw 'archive failed'}
Expand-Archive -LiteralPath "$probe\audit.zip" -DestinationPath $probe
New-Item -ItemType Junction -Path "$probe\.venv-mcp" -Target "$base\.venv-mcp" | Out-Null
$manifest=Get-Content -LiteralPath "$probe\config\mcp-standard-runtime.json" -Raw | ConvertFrom-Json
foreach($name in @('integrations/mcp-standard/sdk_client.py','config/mcp-requirements.lock')){
  if((Get-FileHash -LiteralPath "$base\$name").Hash -ne $manifest.files.$name){throw 'mismatch'}
  Copy-Item -LiteralPath "$base\$name" -Destination "$probe\$name"
}
New-Item -ItemType Directory -Path "$probe\.cache" | Out-Null
$cases=(Get-Content .pytest_cache/v/cache/lastfailed -Raw | ConvertFrom-Json).PSObject.Properties.Name |
    Where-Object { $_ -match 'test_(sdk_diagnostics|standard_mcp|workflows)\.py::' }
if($cases.Count -ne 7){throw 'unexpected case list'}
Push-Location $probe
try { & $py -m pytest -q --tb=line @cases } finally {Pop-Location}
```

### Packaged tests

Requires a separate, uninterrupted unlocked desktop, no running Immortility instance, no listener on 1420 or 8642 and no WebView override. Reserve about ten minutes. The first suite can change the clipboard, interact with the canary and restart its own gateway. If startup cannot reach Ready, do not count timeouts as intelligence failures. The second suite reads a target in its own window and runs a **live local** model only after its idle guard passes. Do not suppress either guard. Run each separately. Use a new suffix for each attempt to avoid reusing prior data.

```powershell
$exe="$env:TEMP\immortility-audit-c98ad22\release\immortility-desktop.exe"
$suffix=[guid]::NewGuid().ToString("N").Substring(0,8)
$c="$env:LOCALAPPDATA\Immortility\canary-audit-$suffix"
$e="$env:LOCALAPPDATA\Immortility\canary-explain-audit-$suffix"
$ErrorActionPreference="Stop"
New-Item -ItemType Directory -Path $c | Out-Null
Set-Content -LiteralPath "$c\hermes-gateway.json" -Value '{"enabled":true,"version":"0.23.2"}' -Encoding ascii
Set-Content -LiteralPath "$c\simulated-inference.json" -Value '{"enabled":true,"category":"simulated_model"}' -Encoding ascii
Set-Content -LiteralPath "$c\local-tools.json" -Value '{"enabled":true}' -Encoding ascii
@{enabled=$false;root=$PWD.Path;project_read_enabled=$true} | ConvertTo-Json | Set-Content -LiteralPath "$c\workspace.json" -Encoding utf8NoBOM
powershell.exe -NoProfile -File .\scripts\desktop-window-suite.ps1 -Exe $exe -Canary $c
# After the first suite has exited and the PC has been idle for at least 90 seconds
powershell.exe -NoProfile -File .\scripts\explain-window-test.ps1 -Exe $exe -Source $c -Canary $e -Out "$env:TEMP\immortility-audit-c98ad22\explain.json"
```

Require all 18 scenarios, unattended and clean flags, no orphan processes and no residual gateway. For Explain require ten checks, no outside input, no cloud usage, no tools and no new memory. A blocked preflight is not a pass even if the surrounding shell exits successfully.
