# Phase 4D verification

Code under test was 41be996586d068af19635fe87a67b45b45a4ab58 on phase4a/intelligence-restoration. The later reporting commit changes documentation only. [Evidence index](phase4d.index.json) contains SHA-256 hashes, model pins and repository-relative paths. Versioned text hashes use LF. Ignored local capture and log hashes use exact bytes. Raw traces are available in the research checkout only. A fresh clone has the summaries, attempts, tests and harness but cannot replay the exact model responses without these four files.

## Regression

**1,185 passed in 213.18 s**, with one Starlette deprecation warning about the AnyIO BlockingPortal alias. The focused Phase 4D suite passed all 36 tests. Ruff lint passed and 223 files already matched format. Mypy passed 150 source files. All 1,787 pin checks passed. The raw regression log is benchmarks/results/p4d-regression.txt, SHA-256 `ea9bfcb787e0a7f857e87ac59f32da47ae0ff82d3fa0c8817436414c6de86b5d`.

Python 3.13.11, Ruff 0.11.10 and mypy 1.15.0 were used. The full run includes services/broker/tests/test_memory.py and benchmarks/tests/test_benchmark_memory.py together. The two modules also passed all 12 tests together in isolation. No model benchmark ran during regression. Run from the research checkout with the existing environment. The interpreter used here was the bench-audit virtual environment, with source imports directed at this checkout.

~~~powershell
$py='C:\Users\reyan\.codex\worktrees\bench-audit\IMMORTILITY\.venv\Scripts\python.exe'
$env:PYTHONPATH="$PWD\services\broker\src;$PWD\services\tts\src"
$env:MYPYPATH=$env:PYTHONPATH
$env:PYTHONDONTWRITEBYTECODE='1'
& $py -m ruff check benchmarks services/broker
& $py -m ruff format --check benchmarks services/broker
& $py -m mypy benchmarks services/broker/src
& $py scripts/check-pinned-hashes.py
& $py -m pytest -q benchmarks/tests -k p4d --tb=line
& $py -m pytest -q services/broker/tests benchmarks/tests --tb=line
~~~

## Offline reproduction

No live inference or evaluator data is required. Run the following with the same interpreter and local captures. The replay transport serves captured text and token counts only after matching each request hash. Compare the resulting JSON to the corrected scores. The broker command creates an isolated disposable project and exercises real read capabilities with scripted proposals.

~~~powershell
& $py -m benchmarks.p4d_broker
& $py -E -s -B -m benchmarks.p4d_confirm --help
foreach ($name in 'corrected','revision') {
    $expected = Get-Content "docs/phase4d.$name.json" -Raw
    $paths = ($expected | ConvertFrom-Json) | ForEach-Object { Join-Path benchmarks/results $_.path }
    $actual = & $py -m benchmarks.p4d_audit @paths
    if ($LASTEXITCODE -or (($actual -join "`n") -cne ($expected.Replace("`r","").TrimEnd()))) {
        throw "Replay drift in $name"
    }
}
~~~

The historical summary remains in [phase4d.evidence.json](phase4d.evidence.json) because R1 derives its memory from those exact attempts. Only the [rescored primary](phase4d.corrected.json) and [rescored revision](phase4d.revision.json) should be used for policy and control outcomes. A changed local capture must fail verification. The replay is intentionally specific to these archived runs.

## Live acquisition record

Only public development inputs. Ollama 0.40.22, Q4_K_M, temperature 0, seed 42, context 4096, thinking off. The private portable server used loopback 127.0.0.1 port 11439 with OLLAMA_NO_CLOUD=1. Before each study the launcher checked the existing archive SHA-256 `8c07d3b7cdc20d8d5a5e129b44f2001e1bd55a06623c448ddcfa91673103f0a8`, required an unused port and checked listener ownership against the newly launched process. The process handle was retained for cleanup. No further download was required.

Commands below document acquisition history. They generate new traces and should be kept separate from the pinned replay. The primary ran at 078338a. R1 ran at 78f6a27 after registration at 36d8088 using the original acquisition. The studies took place in separate sessions. Each sequence used a dedicated server and ran one model at a time. The p4c- prefix comes from the shared capture writer.

~~~powershell
& $py -m benchmarks.p4d_pilot 'qwen3.5:2b-q4_K_M'
& $py -m benchmarks.p4d_pilot 'immortility-qwen3.5-4b:latest'
# Separate registered R1 session
& $py -m benchmarks.p4d_revision 'qwen3.5:2b-q4_K_M'
& $py -m benchmarks.p4d_revision 'immortility-qwen3.5-4b:latest'
~~~

No paid inference. Model digest, quantization, empty-server state, at least 95% resident fraction and warm decode at least 30 tokens/s were required. A single warmup per model and study used 25 input and 64 generated tokens. Each ID choice allowed eight generated tokens, a literal answer 48, direct 128 and a grounded episode up to six 128-token calls. The study gate reserves at most 650 calls and 90 minutes per model per study. Timings cover recorded decision work. They exclude placement polling, model startup and warmups. Cache effects, fixed model order, thermal variation and unrelated host activity preclude causal speed claims.

| Study | Model | Records | Calls | Tokens | Seconds | Warm decode tok/s |
|---|---|---:|---:|---:|---:|---:|
| Primary | 2B | 296 | 418 | 91623 | 90.277 | 108.9 |
| Primary | 4B | 296 | 383 | 79855 | 145.170 | 61.5 |
| R1 | 2B | 64 | 64 | 18296 | 13.921 | 110.2 |
| R1 | 4B | 64 | 64 | 18106 | 22.262 | 62.5 |

Each primary contains 32 acquisition and 264 evaluation rows. Each revision contains 48 standard and 16 reordered rows. Additional acquisition cost for R1 comparisons is charged analytically once per experience arm. The table uses measured calls only. Four warmups add 356 tokens outside the table. No chronological extension or second revision was run.
