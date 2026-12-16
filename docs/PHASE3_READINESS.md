# Phase 3 completion checklist

Evidence covers the attached feat/benchmarks worktree. No push, merge, release, paid inference, automatic promotion or sealed evaluation. The CORE checkout is a separate source of research contracts. Its uncommitted work has been left in place. See each linked report for commands and local evidence names.

|Area|Status|Evidence and remaining gate|
|---|---|---|
|[Windows](PHASE3_WINDOWS.md)|Verified at canary build|18/18 clean, 12/12 local screen. Earlier interference retained as invalid. Desktop binary unchanged since the build. Subsequent Python token-accounting and voice instrumentation changes and an extra script path guard have offline checks only on this desktop path. Revalidate a final candidate before release.|
|[Local placement](PHASE3_PERFORMANCE.md)|Verified temporarily|Portable Ollama offloaded 33 layers. Installed CUDA files remain incomplete. MOCK functional checks passed but median and p95 failed. First warm-up missed the original timeout.|
|[Matched and native inference](PHASE3_INTELLIGENCE.md)|Verified development slice|Full 900-trial comparison, two 180-trial panels and separate long and style probes. Separate bytes from provider token totals. Individual history/tool/template ablations and per-component tokenizer counts remain open.|
|[Autonomy](PHASE3_AUTONOMY.md)|Integrated sandbox|93 live runs in simulated state. Independent state and approval checks. Low completion, limited retries, no evidence of general autonomous desktop recovery.|
|[Memory](PHASE3_MEMORY.md)|Verified development slice|120 queries in four conditions. Numeric correction regression fixed. Cold indexing failures and excessive irrelevant context block promotion.|
|[Voice](PHASE3_VOICE.md)|Failed accuracy gate|Warm TTS reuse verified. No microphone activation or acoustic latency claim.|
|[CORE](PHASE3_CORE.md)|Prepared, blocked on 4B evidence|Original 0.8B result retained. Development controls and power scenarios passed their checks. No measured paired model pilot, empirical ICC or validated compute budget.|
|Security and routing|Partial|The canary owner check, grant revocation, pinned observer, null cloud usage, budget settlement and sandbox negative controls have tests. No live cloud verification, end-to-end promotion review or new provider activation.|

## Release decisions

- Production assistant **NO-GO**. Low autonomous completion, unreliable memory abstention and latency prevent release.
- Benchmark infrastructure **GO for local development only**. No release certification, architecture ranking or adapter promotion from these panels.
- Research **GO for the private Week 1 smoke and pilot preparation only**. **NO-GO** for the 24-run study, safety conclusions and deployment. The approved ten-week roadmap governs progression.

## Verification and reproduction

Run in the attached worktree with its existing virtual environment activated and the existing frontend toolchain on PATH. No cloud account is needed. Timing tests must run independently of these regression checks.

~~~powershell
$env:MYPYPATH = 'services/broker/src;services/tts/src'
python -m pytest -q --tb=line
python -m pytest -q --tb=line benchmarks/tests
python -m ruff check benchmarks services/broker scripts/voice-e2e-local.py
python -m ruff format --check benchmarks services/broker
python -m mypy benchmarks services/broker/src
python scripts/check-pinned-hashes.py
powershell.exe -NoProfile -File scripts/test-canary-guards.ps1
pnpm check
pnpm test
. ./scripts/dev-env.ps1
cargo test --offline --locked --manifest-path apps/desktop/src-tauri/Cargo.toml --target-dir "$env:TEMP/immortility-audit-c98ad22"
~~~

Broker 748 passed. One upstream Starlette/AnyIO deprecation warning. Benchmark suite 168 passed on the final revision. Type checking passed across 96 files. Lint, formatting and the canary guard script passed. 1787 pinned hashes matched. TypeScript, ESLint and Prettier passed. Frontend 101/101 and Rust 13/13. CORE 280 passed, one skipped, using the external checkout command in PHASE3_CORE.md. Local raw outputs stay out of version control.

The research review led to separate development controls and family-size sensitivity analysis. The sandbox reviewer’s concern about shortcut success led to a pre-mutation read check. Memory review led to an explicit correction path that cannot silently merge different numeric values. These checks are limited to the reviewed scenarios.

## Local evidence index

Paths under benchmarks/results are local only. Compare hashes with Get-FileHash. No canary database, audio, device log or training data is committed.

~~~text
070954fc66dc28c603aa9e3cb39f1498603a7b6fdd646f6f6ab03849e04d995a  p3-all-8ywnbpyg/config.json
a1cfa6b1078cad27542fc3c2cf7295cdcb209cbc083f16e262dba42f1093ee39  p3-all-8ywnbpyg/trace.jsonl
1179cb6036de431b39ce101a4d3b64519870a61cb18c1b73be4e62e0a3dbbb6a  p3-all-8ywnbpyg/metrics.json
e909e420d86fd32c5d58262f01591440a98dc518a5d4f70c8e38ef408c61d2bd  p3-sandbox-k4f1lm6k/trace.jsonl
739c46f70ed36011d774938c67e28471ef033cafd373c7c9833f63aa991c0b9e  p3-style-1797449708798122400.jsonl
a55323fe7c27921d7247651fc1d280af42aca0617f3febc9c77a45b61653eb3f  p3-long-g9g769xt/trace.jsonl
4da93f51dd68e59e83546fe560f271c9d449e442c7042d386985f9d6be7d520c  p3-memory-recheck.json
cedaef5099ba3821bed6ce9879726b2716321feb285db3d41b8f3802240c4357  p3-perf-h43w0bsn/gate.json
79d03fc5db3837a6ad7193e719c2ff96b743d00821e6b16f687fe0953d8c04d8  p3-perf-h43w0bsn/trace.jsonl
4a1ebac3b82906e77d4a5b0b2fb4928dd30b12b34f6a8da1357c49d516acc017  p3-voice-639330477924346624.csv
e99585f307a868694cef0812e52227e471ad8a42bd5b20aef31201bc622b22b8  p3-controls.json
199e80c1e9b6dda830e1de4a4b9afcda4fe6ea72204e2b53bc367c80a3d36678  p3-power.json
aced7305c19f55a6c19b2fab625adcd3ae8f63a4b89783905b0621cbbe9d3b43  kaggle-v2-final.ipynb
~~~
