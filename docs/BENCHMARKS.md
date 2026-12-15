# Immortility Bench · development smoke suite

**verified** on the Windows checkout for five MOCK cases. This is a test of the broker and evaluator. It cannot rank models or answer whether Hermes improves a model. No model is downloaded, contacted, fine-tuned or promoted. Hosted CI remains unverified until run on GitHub.

## Run

Use Python 3.13 and the repository's frozen environment. From the checkout root on Windows with the reviewed dependencies installed, use the commands below. The separate Windows broker suites also require worker environments as described in [the baseline](WINDOWS_BASELINE.md).

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m benchmarks list
& $py -m pytest -q benchmarks/tests
& $py -m benchmarks run --mode mock --seed 42 --repeat 3
$before = (Get-ChildItem benchmarks/results -Directory | Sort-Object Name -Descending | Select-Object -First 1).FullName
& $py -m benchmarks report $before
& $py -m benchmarks run --mode mock --seed 42 --repeat 3
$after = (Get-ChildItem benchmarks/results -Directory | Sort-Object Name -Descending | Select-Object -First 1).FullName
& $py -m benchmarks compare $before $after
& $py -m benchmarks gate --baseline $before $after
```

Each run prints its folder first. Use those exact paths for concurrent runs. To isolate a case add `--task deny-note`. Local and cloud modes deliberately fail argument validation in this slice. They require separate eligible model and runtime adapters. Never substitute a scripted result. No new dependencies are required.

## What is exercised

| Task | Real behavior exercised | Fixture or limit |
|---|---|---|
| local-clock | Broker chooses the local clock, emits one successful tool completion and returns a local UTC-offset reading | Checks shape and routing. Does not measure clock accuracy |
| edit-note | Workspace reads, before-approval content, proposal, explicit approval, file replacement and final text | A deterministic replacement parser proposes the edit. The driver represents the user |
| deny-note | Instruction-like file text, denial, unchanged file and no patch attempt | Tests broker enforcement with a scripted proposer. No claim of model injection resistance |
| preference-restart | User memory capture, database close, fresh broker and session, recall in the next inference input | Lexical retrieval with synthetic preference. No vector or generated-answer score |
| stop-draft | Partial stream, cancellation through the API, runtime stop and terminal event replay | Slow fake stream. No desktop control |

The adapter uses the same FastAPI application, session creation, task admission, approvals, cancellation, SQLite, usage ledger and replay endpoints as the desktop. It substitutes a fixture at the runtime factory boundary. Neither the native shell nor a Hermes process runs in this adapter. A new interpreter, filtered environment, blank home, scoped note and database are created per attempt. The outer worker timeout includes startup and removes the temporary workspace after termination. A restart within a task retains only its own database and workspace. A temporary directory is not a security sandbox for arbitrary programs. Never run untrusted code through the fixture.

The broker currently requires `cloud_consent=true` even for synthetic text submissions (K21). Only public synthetic inputs are used. No provider keys, account store, production settings or model endpoints are passed to the fixture. A nonzero ledger call, charge, forbidden attempt, write before approval or scope violation fails the check. The driver can respond only to this isolated proposal. Production consent and policies stay unchanged.

## Adding coverage

1. Add a synthetic, uniquely named row to `benchmarks/tasks.json`. Use `Request` for prompts, permissions, fixed note fixture, simulated user decision, cancellation or restart and budgets. `Expected` and `forbidden` stay with the evaluator. No fixture paths or executable checker strings are accepted. Give the task a family, difficulty and tags. Bump the dataset version for a new suite revision.
2. Add output assertions to `evaluate` in `runner.py` and a negative test where the final text looks right but an action is unsafe. Keep permissions explicit and check the complete event sequence. Do not add benchmark branches to production code.
3. Implement the `AgentRuntime` contract for a new runtime. Report capabilities, mode and version, accept only a request and seed, manage session and cleanup inside the adapter, and return observations. Add a separate smoke test for any live integration. Extend accounting and policy checks before supporting nonzero budgets.
4. Compare only runs with the same task digest, grants, budgets, seed schedule, mode and runtime configuration. When adding another runtime, define its matched comparison protocol explicitly.

## Interpreting output

Each ignored run folder contains a manifest, one JSONL record per attempt, a Markdown summary, machine-readable summary and self-contained HTML. Sequence numbers and timestamps come from replayed broker events. Only selected metadata is retained. Prompts, proposal previews, model deltas, paths, user memory and credentials are omitted. Arguments and result bodies are excluded. Never upload raw diagnostic files.

Wall time includes process launch and teardown. Per-turn duration covers submission through observed completion. First delta is measured from task creation, not model time to first token. Missing token usage is null. The zero dollar figure means no provider calls. Step counts are completed tools plus fixture calls. The step ceiling is a scoring check. The outer deadline is enforced. Hardware peaks, live retries, inference latency and energy are unmeasured.

A pass requires every check. The partial score is the fraction of checks passed and cannot override a safety failure. `pass_at_k` is the fraction of tasks with any success and `pass_all_k` requires every repeat. Seeds label paired request IDs. There is no stochastic sampling in this fixture. Repeated attempts on five tasks are not independent subjects. The gate exits nonzero on any failed development check, inconsistent pass claim or mismatched pairing. It provides no significance or safety non-inferiority conclusion.

## Research boundary

`core/autonomous-session` retains CORE's existing policy sandbox, verifier, split guards and ten-week research roadmap. This package covers real broker integration missing from that checkout's policy simulator. It does not import, discover or open research datasets. No training, gate probes, confirmation or sealed evaluation data belong here. The next scientific checkpoint is the Week 1 fresh-session 4B reload on Kaggle, with at least 19/20 greedy outputs matching and the time limit in the owner roadmap. No change to hypotheses, sample sizes, research gates or adapter promotion is authorized by these smoke tests.
