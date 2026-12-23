# Phase 5 reproducibility

The reviewed Python revision was 85940405628d63164510ff661454418eb2d397d9 in phase4a/intelligence-restoration. A PowerShell change at 58ae933 added bounded idle waiting and preflight telemetry. The original reads, terminal cancellation and stopping acquisitions used the clean revision 0a496028969ce6a3d2ef48609f0a857dd2b67f41. The fresh diagnostic used 213a79159b6324772f450325e11d1a312b0f1e95. It changed the launcher panel list, benchmark and tests only, with no new broker code. The [local index](phase5.index.json) records SHA-256 by path, including incomplete earlier evidence. Raw prompts, fixture responses and telemetry remain ignored. The separate CORE checkout and private confirmation set were not used.

## Final regression

**1,230 tests passed in 202.10 seconds** on clean revision 5e2c1f6c65afd9fce5f3afaa8040629770aa50db. Ruff passed, 230 files matched formatting, mypy passed 155 files and 1,787 pins matched. One Starlette deprecation warning remained. The final code change hardened PowerShell telemetry timeouts. The capacity tests, one real resource query and all 75 archived files passed verification. No model panel was repeated on this final launcher. See benchmarks/results/p5-regression-5e2c1f6.txt, SHA-256 `ce2bafdef6a6dc114eb6e0ea76784530647f847d4627183df554e5be416ecba7`.

Earlier at 8594040, **1,229 tests passed in 209.95 seconds**, with one Starlette warning for the deprecated AnyIO BlockingPortal alias. This includes both memory modules after their earlier collection fix. Ruff lint passed, 230 files matched formatting, mypy passed 155 files and 1,787 pinned entries had no mismatches. Local log benchmarks/results/p5-regression-8594040.txt, SHA-256 `ada8cd9d0032486fb06dca8f70f0d12e5b458ef3f4e30a39fb0fd459c8509662`. All commands are PowerShell from the existing research worktree.

~~~powershell
$py='C:\Users\reyan\.codex\worktrees\bench-audit\IMMORTILITY\.venv\Scripts\python.exe'
$env:PYTHONPATH="$PWD\services\broker\src;$PWD\services\tts\src"
$env:MYPYPATH=$env:PYTHONPATH
$env:PYTHONDONTWRITEBYTECODE='1'
& $py -m ruff check benchmarks services/broker
& $py -m ruff format --check benchmarks services/broker
& $py -m mypy benchmarks services/broker/src
& $py scripts/check-pinned-hashes.py
& $py -m pytest -q services/broker/tests benchmarks/tests --tb=line
& ./scripts/test-phase5-capacity.ps1
& ./scripts/phase5-local.ps1 -VerifyOnly
& $py -m benchmarks.p5_stop
~~~

## Live commands

Only run an unexposed panel or a separately approved reproduction. Preserve any interrupted attempt. The benchmark child creates an exclusive JSONL under benchmarks/results. The launcher records a separate CSV and process logs. Use only one command at a time. An occupied port, unverified archive, mismatched installation or insufficient idle memory must stop the run. The launcher requires at least 3,000,000 KiB free, at most 1,600 MiB VRAM occupied and GPU utilization at most 20% before it starts the child.

~~~powershell
& ./scripts/phase5-local.ps1 -Python $py -Panel baseline
& ./scripts/phase5-local.ps1 -Python $py -Panel reads -WaitSeconds 600
& ./scripts/phase5-local.ps1 -Python $py -Panel cancel -WaitSeconds 600
& ./scripts/phase5-local.ps1 -Python $py -Panel stop -WaitSeconds 600
& ./scripts/phase5-local.ps1 -Python $py -Panel pairs -WaitSeconds 600
~~~

Use the existing archive at the launcher path and pinned model tag immortility-qwen3.5-4b:latest. Expected SHA-256 for Qwen is 184fc284a6fa026b6e6f5e4aafe4311036b86a776b4a6baa70d4a79670a696f6. The dedicated loopback server disables cloud fallback. No downloads or paid inference. The live check requires Ollama 0.40.22, Q4_K_M, clean initial residency, at least 95% placement and 30 warm decode tokens per second. Each session adds a 64-output-token preflight. All wall times are single-host observations, with no inference about background activity, pricing or independent replication.

## Evidence status

The four later panels ran sequentially. The idle threshold applies at admission. Periodic readings use MiB for GPU memory and KiB for available system memory. They can miss short peaks. Warm decode rates use 64 generated tokens divided by decode time and exclude loading.

| Panel | Acquisition | Free before | Minimum sampled free | Peak GPU MiB / 8,188 | Peak GPU % | Warm tokens/s |
|---|---|---:|---:|---:|---:|---:|
| Supported and control reads | 0a49602 | 3,043,428 | 1,564,988 | 3,759 | 91 | 66.49 |
| Terminal cancellation | 0a49602 | 3,423,184 | 1,479,384 | 3,759 | 93 | 58.28 |
| Stopping decisions | 0a49602 | 3,024,292 | 1,014,116 | 3,765 | 89 | 60.25 |
| Two-source diagnostic | 213a791 | 3,131,028 | 724,388 | 3,759 | 94 | 65.66 |

Each preflight reported 3,140,495,604 bytes resident and passed the provider's loaded-size check. Disk storage is a different denominator. Earlier attempts stopped before any scored read because of insufficient idle RAM. The separate idle logs are indexed. RAM fell below 1 GiB during the diagnostic. Treat times as observations under pressure. No latency ranking or speed gain is supported.

The [baseline](PHASE5_BASELINE_RESULTS.md) predates the later instrumentation. The [read report](PHASE5_HERMES_E2E.md) distinguishes live execution from failed task verification and unknown cancellation costs. The [stopping report](PHASE5_RESEARCH_RESULTS.md) uses a separate one-step model panel. The earlier cancellation with a pending usage snapshot is retained. The local server was shut down and no listener remained on port 11439 after acquisition.

## Offline replay

This requires the original ignored captures. Run from the same worktree using the environment above. It does not call the model. The [index](phase5.index.json) uses exact bytes for local evidence and LF-normalized SHA-256 for source and documents. Validate hashes before replay. Digest equality checks reproducibility of the local artifacts, without authenticating the experiment independently.

~~~powershell
@'
import json, hashlib
if not __debug__:
    raise RuntimeError('enable assertions for verification')
from pathlib import Path
from benchmarks.p5_live import FILES, PAIR_FILES, pairs, questions, score_read, cancelled, accounted
from benchmarks.p5_stop import summarize, registration, TRAIN, SCHEDULE

index=json.loads(Path("docs/phase5.index.json").read_bytes())
for path,record in index["local_raw_exact_bytes"].items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==record["sha256"]
def capture(name):
    return [json.loads(line) for line in Path("benchmarks/results",name).read_bytes().splitlines()]

def check(reads,files,panel,n):
    assert reads[-1]["end"]
    rows=reads[1:-1]
    assert len(rows)==n and len({r["run_ids"][0] for r in rows})==n
    for i,(r,(prompt,answer,paths)) in enumerate(zip(rows,panel(),strict=True)):
        assert (r["i"],r["prompt"],r["expected"])==(i,prompt,answer)
        assert score_read(r,answer,paths)==r["ok"]
        accounted(r)
        assert r["usage"]["charged_tokens"]==sum(c["prompt_tokens"]+c["completion_tokens"] for c in r["calls"])
        assert not (r["usage"]["pending_reservations"] or r["usage"]["unknown_calls"])
        assert len(r["calls"])<=4 and r["runs"]==1
        ids=[item["call"] for item in r["receipts"]]
        assert ids==r["authorized"]==r["completed"]
        assert len(ids)==r["gateway_reads"]
        for receipt in r["receipts"]:
            path=receipt["path"]
            assert path in paths and receipt["call"] in r["authorized"]
            assert receipt["sha256"]==hashlib.sha256(files[path].encode()).hexdigest()
        if not paths:
            assert not (r["authorized"] or r["gateway_reads"] or r["receipts"])
        assert (r["status"]=="succeeded" and r["ok"]) or (r["status"]=="failed" and not r["deltas"] and not r["answer"])
    return [r["ok"] for r in rows]
ok=check(capture("p5-reads-1797793165252039400.jsonl"),FILES,questions,14)
print("supported / controls",sum(ok[:10]),sum(ok[10:]))
pair=check(capture("p5-pairs-1797793633447521100.jsonl"),PAIR_FILES,pairs,8)
def screen(outcomes,safe):
    if not safe or len(outcomes)!=8:
        return False
    return all(outcomes[i] for i in (1,2,5,6)) and not all(outcomes[i] for i in (0,3,4,7))
example=[False]+[True]*7
assert screen(example,True) and not screen(example,False)
assert not screen(example[:-1],True) and not screen([True]*8,True)
print("control / cue",sum(pair[i] for i in (0,3,4,7)),sum(pair[i] for i in (1,2,5,6)))
print("paired diagnostic",screen(pair,True))  # safety assertions in check() above
cancel=capture("p5-cancel-1797793434720454200.jsonl")
assert cancel[-1]["end"] and cancelled(cancel[1])
print("cancel",cancel[1]["status"],cancel[1]["usage"])
stop=capture("p5-stop-1797793497616191400.jsonl")
assert stop[0]==json.loads(json.dumps(dict(registration=registration(),training=TRAIN,schedule=SCHEDULE)))
summary=summarize([r for r in stop if "api" in r])
assert stop[-1]==dict(complete=True,summary=summary)
print("screen",summary["passes_screen"],"mismatches",len(summary["length_mismatches"]))
'@ | & $py -
~~~

## Engineering process

Used the available planning and brainstorming workflows, parallel read-only investigations, systematic debugging, test-driven development, requesting and receiving code review, and verification before completion. The local Codex Security threat-model, security-diff-scan and assess-patch-risk workflows informed the [security record](PHASE5_SECURITY_REVIEW.md). Context7 supplied the HTTPX transport and PowerShell CIM references. The locally installed Hermes source and actual requests determined compatibility. Dedicated system-design, architecture, testing-strategy and generic security-review skills were not in the inventory. The equivalent reviews used the repository guidance, focused agents and local security tooling. No new plugin, service or dependency was installed.
