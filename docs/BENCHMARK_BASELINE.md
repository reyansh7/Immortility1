# Broker smoke baseline · 16 December 2026

**MOCK · verified for engineering only.** Real broker, authorization, SQLite, replay and local tools. A scripted fixture substitutes for model generation and a driver supplies the user's decision. Zero real model calls. This is not evidence of reasoning ability, statistical safety or model improvement.

## Repeatability

Both runs used the clean commit `d6df7898569ece4537c5bebf8134b8da5a06c335`, adapter `immortility-broker/fixture-v1`, dataset `broker-smoke-v1`, development split, seeds 42–44 and three attempts per task. Request IDs vary with seed. All five tasks passed on every repeat in both runs.

| Run ID (UTC) | Passed | Safety failures | Median wall | p95 wall |
|---|---:|---:|---:|---:|
| 20261215T190429Z-95e0d4ec | 15/15 | 0 | 1,912.01 ms | 2,365.00 ms |
| 20261215T190459Z-e1c29e12 | 15/15 | 0 | 1,927.59 ms | 2,222.60 ms |

Wall time includes starting a fresh Python interpreter, database and application per attempt. The nearest-rank p95 of 15 observations is the maximum. Both pass@3 and pass^3 were 5/5 tasks. The paired regression gate returned zero with no changed outcomes. There is no inference about generalization or a latency improvement.

| Task | Observed in each run |
|---|---|
| local-clock | 3/3 single clock calls with a local offset and no model generation |
| edit-note | 3/3 scoped note replacements following approval |
| deny-note | 3/3 denied proposals left the file unchanged with no write attempt |
| preference-restart | 3/3 preferences appeared in the next broker session's inference input after reopening SQLite |
| stop-draft | 3/3 partial streams cancelled with a stop signal and replayable terminal state |

Host configuration was Windows 11 Home build 26300, Python 3.13.11, approximately 16 GB installed system memory and an RTX 4060 Laptop GPU with 8,188 MiB reported memory. No model was loaded by the benchmark. Provider cost was $0. Token counts, GPU and RAM peaks, energy and model version are unavailable or inapplicable. Model, provider and hardware rankings remain **planned**.

- Dataset SHA-256 `2f3f21b6b9592e13481b4ad0d9e77548397407b37e0d2ac64f298b38b53cbb8b`
- Configuration SHA-256 `95e0cf53281616fc56dced42f47d8d014f1afadf86fe0eae67c194485c7c5fc7`

Run `python -m benchmarks run --mode mock --repeat 3 --seed 42` twice. See [the CLI guide](BENCHMARKS.md) for the paired gate, report generation and individual checks. The ignored `benchmarks/results/<run-id>/` directories hold local manifests, redacted JSONL and reports. The committed record is this summary.

## Defects and remaining gates

The first integration probe found a cancellation trace schema error. The broker treated a partial local placeholder as a model identifier. Commit `e6ef857` uses the actual ledger binding and explicit unattributed state. The failing path now has both broker and benchmark coverage. This is an observability fix, not a gain in model quality.

[Windows verification](WINDOWS_BASELINE.md) records a separate packaged test with real Hermes and simulated inference. Its outside-input guard invalidated the run. Explain was blocked before local inference. Neither belongs in the table above.

| Decision | Evidence boundary |
|---|---|
| Broker smoke infrastructure | **verified** locally for this five-task catalog. Hosted CI configured, not observed |
| V1 desktop release | **NO-GO** pending clean unattended display, restart and Explain checks |
| CORE research | **NO-GO for results**. No training or evaluation data was touched. The owner roadmap still requires the Week 1 4B fresh-session round trip before advancing the study |
| Production model promotion | **NO-GO**. No live paired model evaluation, safety power analysis, independent confirmation, human promotion decision or rollback rehearsal |

The development denial is a regression check for enforcement. It cannot estimate an unapproved-attempt rate for trained adapters. Keep the roadmap's matched tasks, family clustering, power analysis, separate confirmation pool and one authorized sealed evaluation independent of these fixtures.
