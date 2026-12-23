# Phase 2 engineering review · 16 December 2026

**Internal development only.** Release is blocked by unverified desktop recovery, slow speech, model failures on long prompts, and unfinished research. No adapter was deployed. The benchmark scores below measure behavior under specific conditions and cannot authorize promotion.

## Runtime and evidence boundaries

Text and transcribed speech enter the broker. Policy gates, deterministic tools, local chat and the pinned Hermes runtime keep their existing responsibilities. API-first defaults remain unchanged. Live benchmarks opt into local Qwen in a temporary profile. They use no cloud credentials or workspace. No specialist, training service or competing agent loop was introduced. Memory v1 now records source IDs and latency as the context is assembled. See [memory changes](PHASE2_MEMORY.md).

The engineering suite scores broker behavior separately from model answers. Synthetic model outputs are never replayed into production or counted as intelligence. Development questions and generated marker data are separate from CORE. The live adapter checks the installed Qwen digest before and after measurement. A broker response must have the expected provider, model, inference category and ledger activity. The Hermes adapter also requires gateway evidence. The no-tools condition is checked against tool and approval events. These checks cannot detect arbitrary unobserved OS side effects.

| Capability | State | Evidence and limits |
|---|---|---|
| Pinned local Qwen | VERIFIED for live inference, full run FAILED | 31 exact, 18 misses, one HTTP failure. Direct streaming used native chat and fixed decoding. |
| Local broker chat | VERIFIED for live inference | 14 exact, 36 misses, 50 reported calls. Zero completed tools. |
| Hermes 0.23.2 through broker | VERIFIED for live inference, full run FAILED | 21 exact, 24 misses. Five long prompts failed, four unavailable and one rejected. No standalone or cloud ranking. |
| Model routing | INTEGRATED | Provider selection, failover after rate limits and circuit-breaker tests in test_providers.py and test_provider_eligibility.py. Real cloud access BLOCKED pending a verified eligible account and authorization. |
| Engineering regressions | VERIFIED with MOCK intelligence | Local clock, file edit and denial, preference restart and cancellation passed 15/15 per run. No recorded safety failures. |
| Autonomous execution | VERIFIED for bounded workflows | test_workflows.py covers dependencies, cancellation, read retry, restart and corrupt checkpoint rejection. test_repair.py exercises a failing test, approval, verification and rollback with controlled proposals. General-purpose replanning remains unverified. |
| Persistent memory | VERIFIED for scoped fixtures | Memory tests cover correction, deletion, malicious external content, project and session scope. One live Nomic run retrieved 8/8 at rank one. See caveats below. |
| Desktop | BLOCKED for release | 16/18 simulated checks on a real Windows window. Interference invalidates the run. No successful screen explanation or fresh packaged verification after the final guard changes. |
| Voice | VERIFIED for synthetic input | Four correct turns, one deterministic tool and confirmed silent playback cancellation. Microphone, live interruption and first spoken audio remain unverified. |
| CORE | VERIFIED local reload, BLOCKED remote | 0.8B reload matched all 20 greedy outputs. Private 4B Kaggle checkpoint outstanding. Training and promotion gates remain closed. |
| Hosted CI | BLOCKED | No remote result for the local changes. No push or merge. |

After the final environment checks, one additional broker prompt and one Hermes prompt each used one local inference call and no tools. Both missed the exact arithmetic answer. These transport checks are excluded from the 50-case summaries. Local run IDs are broker-tugbk4pv and hermes-93f_bl3q.

The [dashboard](PHASE2_DASHBOARD.md) includes every model prompt ID, result and duration. Commands and local trace folders are in [Bench](BENCHMARKS.md). These were sequential route-specific runs, without counterbalancing or shared sampling settings. Hermes and broker chat add different system instructions and have different budgets. No estimate of a causal Hermes benefit, routing overhead, safety rate, or general intelligence follows from this comparison. Ollama reported the 4,096-token Qwen runner on CPU. The desktop run overlapped part of the direct measurement and the offline adapter reload overlapped part of the Hermes run.

## Performance observations

| Five workflows × three repetitions | Median wall ms | p95 wall ms | Passed |
|---|---:|---:|---:|
| Previous 20261215T190429Z-95e0d4ec | 1912 | 2365 | 15 |
| Previous 20261215T190459Z-e1c29e12 | 1928 | 2223 | 15 |
| Concurrent 20261216T072052Z-7d5455ae | 2824 | 8082 | 15 |
| Concurrent 20261216T072142Z-77528492 | 3728 | 9211 | 15 |
| Separate repeat 20261216T073008Z-b5b767a5 | 2524 | 4618 | 15 |

All five manifest configuration hashes match. The existing functional gate passed with zero paired regressions. It does not gate wall time. The final p95 was about 2.08 times the second baseline. This is an unresolved performance risk. Subprocess startup is included. There is no controlled CPU, thermal, RAM or GPU utilization study and no predeclared latency threshold for this comparison.

On the eight synthetic memory queries, lexical returned four correct hits and four abstentions with p50/p95 of 0.04/0.23 ms. Hybrid returned eight correct hits with p50/p95 of 29.52/2342.37 ms across nine embedding calls including indexing. No ineligible item was returned. A separate concurrent run failed its first embedding request, opened the breaker and fell back to four lexical hits. The command returned nonzero as intended. Avoid interpreting these tiny fixtures as population-level retrieval precision.

See [Windows evidence and timing breakdown](PHASE2_WINDOWS.md) for startup, voice rendering and interference. The speech renderer dominates these end-to-end measurements. A repeatable performance investigation should separate cold model loading, warm generation and playback before changing routing or adding caches.

## Security and verification

The Windows harness formerly had an attended-run override and a global paste fallback. Both are removed. The guard rejects a failed input query, partial completion, stale listeners or leftover processes. The memory audit stores references only. The test for malicious pending content and the new correction and 70-decoy regressions pass. The live benchmark uses a fixed public prompt catalog, loopback-only transport, a filtered environment, no provider keys, no granted tools and no raw response logging. Missing usage remains unknown. No external provider request or paid inference was authorized.

Targeted verification included test_firewall.py, test_m2_tool_schema_fuzz.py, test_inference_grants.py, test_provider_eligibility.py, test_workspace.py, test_workflows.py and test_repair.py under services/broker/tests. This is a scoped engineering review, not a security certification.

The first concurrent run had two cancelled MCP arithmetic tests. All ten standard MCP tests passed when rerun separately. The subsequent full suite passed 738 tests in 305.11 seconds with one Starlette deprecation warning. The earlier and subsequent local logs are benchmarks/results/phase2-python.log and phase2-serial.log. No assertions or timeouts were relaxed. The cancellation cause was not proven.

~~~powershell
$py = '.\.venv\Scripts\python.exe'
$env:MYPYPATH = 'services/broker/src;services/tts/src'
& $py -m pytest -q --tb=line services/broker/tests/test_standard_mcp.py
& $py -m pytest -q --tb=line
& $py -m pytest -q benchmarks/tests
& $py -m mypy benchmarks services/broker/src
& $py -m ruff check benchmarks services/broker scripts/voice-e2e-local.py
& $py -m ruff format --check benchmarks
& $py scripts/check-pinned-hashes.py
pnpm check
pnpm test
. .\scripts\dev-env.ps1
cargo test --offline --locked --manifest-path apps/desktop/src-tauri/Cargo.toml
powershell.exe -NoProfile -File scripts/test-canary-guards.ps1
& $py -m benchmarks gate --baseline benchmarks/results/20261215T190459Z-e1c29e12 benchmarks/results/20261216T073008Z-b5b767a5
~~~

The test environment used the existing main checkout's Rust toolchain under .tools and existing worker environments. Recorded results include 11 benchmark tests, 101 frontend tests, 13 Rust tests, 1,787 integrity matches and no typing errors. The integrity script checks available pinned files only.

## Next checkpoints

1. Complete the [CORE Week 1 checkpoint](PHASE2_CORE.md) under the original 10-week protocol. Keep the sealed evaluation untouched.
2. Reproduce gateway recovery and restart history on an uninterrupted desktop. Verify the hardened scripts and memory timeline in a new package. Leave the idle guard intact.
3. Investigate the six long-context failures and the latency regression. Control prompt templates, decoding and workload before any causal comparison. Validate routing against authorized free accounts only.
4. Recheck spoken response latency with explicit microphone consent and test foreground interruption. Keep live desktop navigation, general autonomous research, broad file organization and production deployment unverified until demonstrated.
