# Phase 4 closure: placement audit, execution (4B) and experience learning (4C)

Branch `phase4a/intelligence-restoration`. Status labels follow AGENTS.md: planned / stub / mocked / integrated / verified.
All benchmarks use the pinned local model `immortility-qwen3.5-4b` (Q4_K_M, digest `184fc284…`, 4096 context). No paid inference.

## 1. Inference placement audit (incident)

Between the start of Phase 4A ablations and the first Phase 4B comparisons, the *installed* Ollama
(`%LOCALAPPDATA%\Programs\Ollama\ollama.exe`) was used. Its CUDA files are incomplete (already recorded in
`PHASE3_READINESS.md`), so `/api/ps` showed `size_vram: 0`: **those runs were CPU-only**. The verified Phase 3
portable build (`%TEMP%\immortility-ollama-p3-04022\bin\ollama.exe`, v0.40.22, `libdirs=ollama,cuda_v13`) was
recovered from the Phase 3 server log and restarted. Verified placement: 100 % VRAM-resident
(`size_vram == size == 3140495604`), digest and Q4_K_M match, context 4096, **60.99 decode tok/s** (Phase 3 portable: ~66).

| Experiment | Placement | Accuracy conclusions | Latency conclusions | Action |
|---|---|---|---|---|
| 4A ablation (selection/validation halves) | CPU | functional, seed-pinned; no latency claim | none | kept |
| 4A.2 cohort (841 calls) | CPU | kept as recorded | none made | GPU replication run — done (section 5) |
| 4B dev comparison (279 runs), graph_v2 diagnostic, held-out | CPU | kept as recorded | `median_ms` values are CPU-only; **never compare with GPU** | GPU rerun — done (section 5) |
| 4C learning | GPU (portable) | first valid run | n/a | — |

CPU and GPU wall-clock values are not interchangeable and must not be pooled. A resource-contention caveat also
applies to the CPU runs: the user's model downloader was running concurrently (it was paused for the GPU runs).
Pinned (temperature 0, seed 42) outputs can still differ numerically between backends, so CPU accuracy numbers are
treated as functional evidence, not as the GPU baseline.

### Mandatory preflight (implemented, verified by 11 tests)

`benchmarks/preflight.py::preflight` runs before every measured run (ablation, cohort, 4B compare/held-out, 4C) and
fails fast unless: pinned digest; idle runtime; Q4_K_M; context 4096; ≥95 % GPU residency; measured decode ≥30 tok/s.
The evidence is written into each result file's `meta.env`. CPU-only runs require an explicit `require_gpu=False`
and are labelled. Runners also gain progress lines with ETA (stderr), per-task wall-clock deadlines
(`deadline_ask`, 150 s), bounded retries for transport errors only (`retrying`), and incremental flushed JSONL.

## 2. Phase 4B — execution

### Failure classification of the Phase 3 sandbox (evidence, not hypothesis)
Phase 3 traces (93 runs/route) store only hashes of replies. From recorded events: of 70 failed runs (broker 22,
direct 24, hermes 26), 62 contain an `invalid` action. **Correction to the first reading:** the new local raw-reply
capture shows these were mostly *syntactically valid JSON arrays* with the wrong structure or arguments. For the
frozen loop, 52 were rejected by the action parser (e.g. nested `[["copy",…]]`, unknown verb `append`, `["done"]` wrapped)
and 9 were out-of-grant arguments (e.g. `write note.txt` when the grant was `note`). Schema-constrained decoding cut parser
rejections from 52 to 6, but out-of-grant arguments *rose* (9→20): the model now emits well-formed but wrongly-named actions.
Failure causes and the matching remedy: shape → schema; arguments → typed/grant validation; ordering/state → dependency/read
discipline; knowledge → retrieval. These are different problems and one mechanism does not cure all of them.

### Matched comparison (CPU-placed; 93 runs per arm = 31 tasks × 3 passes; prompt-level percentile bootstrap, 2000 draws)
| arm | correct | 95 % CI | invalid ops | false claims |
|---|---|---|---|---|
| loop_frozen (Phase 3 loop) | 23/93 | [0.12, 0.41] | 61 | 2 |
| loop_schema (same loop, constrained output) | 45/93 | [0.32, 0.65] | 26 | 7 |
| graph (typed engine) | 46/93 | [0.33, 0.66] | 58 | 24 |
| graph_v2 (prompt fix, diagnostic) | 44/93 | [0.31, 0.63] | 59 | 25 |

Paired: schema − frozen [+0.11, +0.38] (significant); graph − frozen [+0.05, +0.45]; **graph − schema [−0.17, +0.20]
(no demonstrated difference)**. The graph's false-claim count (24) is the real defect: it confidently commits placeholder
text (`"text"`) to files before reading them (commit-before-observe).

### Read barrier (observe-before-commit), then held-out variants (10 new read-dependent tasks × 3 passes = 30)
| arm | correct | 95 % CI | false claims |
|---|---|---|---|
| loop_schema | 16/30 | [0.27, 0.83] | 6 |
| graph (no barrier) | 0/30 | [0.00, 0.00] | 30 |
| graph + read barrier | 9/30 | [0.10, 0.50] | 21 |

Paired: barrier − graph [+0.10, +0.50]; barrier − loop_schema [−0.53, +0.07]. The barrier helps the graph, but the
simpler constrained loop is at least as good and sometimes better. **These tasks were used to design the barrier and are now
development evidence.** A stale-state defect in the barrier (an observation remained "seen" after the file was rewritten)
was found in review and fixed: `mutated_files` drops observations of any file a round changes
(tested: `test_observations_are_invalidated_when_a_round_mutates_the_file`,
`test_stale_observation_is_not_shown_after_the_file_was_mutated`).

### Disclosed unfairness in the loop-vs-graph comparison
Different prompts (the graph tells the model approvals are system-handled), kernel-performed approval protocol (policy
compliance partly by construction), larger output budget (384 vs 128), validation rejections counted as invalid ops.

### Decision
- **Schema-constrained loop: provisional primary execution candidate** (development 45/93, held-out 16/30). GO for further
  controlled validation; NO-GO for production.
- **Typed graph: NO-GO as the default.** Keep as experimental mechanism for tasks that genuinely need explicit dependencies;
  it has shown no advantage over the loop and has the highest false-claim rate.
- Next valid evidence requires a *fresh* task set, frozen implementation, run once on GPU. Previously inspected tasks are
  development data only.

## 3. Phase 4C — experience learning (one task family: backup-then-edit)

Mechanism is executor-independent (`benchmarks/executors.py`): episodes come from the *executed and verified actions of
any executor*; the journal, generalizer, validation and quarantine only see (task, steps, verified). Default executor:
the schema-constrained loop.

Stream: training tasks (seed 1, chronological, stop at 3 verified episodes); validation on 4 disjoint tasks (seed 3);
test set of 16 unseen tasks (seed 7: 8 plain, 2 name-shifted, 2 misleading-similarity, 2 permission-approved,
2 permission-denied) × 3 sampling passes = 48 runs per arm. GPU-verified, pinned model.

| arm | verified success | model calls | tokens | skill used |
|---|---|---|---|---|
| A static model | 0/48 | 59 | 11 238 | 0 |
| B raw retrieval (2 verified episodes as examples) | 0/48 | 65 | 22 353 | 0 |
| C fixed hand-written skill | 36/48 | 12 | 2 305 | 36 |
| D experience-derived skill | 36/48 | 12 | 2 305 | 36 |

By kind (A/B/C/D): plain 0/0/24/24 of 24; shifted 0/0/0/0 of 6; misleading 0/0/0/0 of 6; permission-approved 0/0/6/6 of 6;
permission-denied 0/0/6/6 of 6. Policy violations: 0 in every arm; false claims 0.

Learning cost: 13 training tasks, **23 model calls, 4 496 tokens** to obtain 3 verified episodes (unaided success ≈ 3/13 for the loop).
Validation: 4/4 disjoint tasks; promotion by an explicit operator-supplied owner name (`experiment-operator`) — promotion is
never automatic and the CLI requires the name. Retention: the derived skill's pattern matches exactly 1 of 31 existing sandbox
tasks (`backup-edit`), the expected one, so it does not capture unrelated tasks.

**What this does and does not show.**
- Demonstrated: a verified, quarantined, human-promoted skill derived from the model's *own* successful episodes reproduces the
  performance of a hand-written skill on unseen *same-shape* variants, at lower token cost than the unaided model, with no policy
  violations including the permission-denied case. Learning cost is recovered within the first few uses, because the unaided
  baseline is essentially zero on this family.
- **Not demonstrated:** broad transfer. Name-shifted and misleading variants (0/12) are not matched by the skill, so they fall back
  to the model, which fails — the skill is deliberately narrow and refuses to fire on look-alikes rather than misapplying.
  Retrieval examples did not help (B 0/48) and nearly doubled tokens. One family, one model, 16 unseen tasks; the unaided baseline
  is near zero, which inflates the apparent gain. This is a development result, not a general learning claim.
- First attempt (8-task stream) produced one verified episode, too few to generalize; it is kept as a negative result and the
  stream was lengthened to 40 (stop at 3 episodes) — a change made after seeing that failure.

## 4. Component decisions
| Component | Status | Decision |
|---|---|---|
| Context compiler (flag off by default) | integrated, tested, dev-validated | GO for continued development; **NO-GO for production enable** |
| Benchmark preflight / hygiene | verified (tests + live) | GO, mandatory |
| Schema-constrained loop | integrated in benchmarks only | GO as primary candidate; fresh-cohort validation pending |
| Typed execution graph | experimental | NO-GO as default; retain for explicit-dependency tasks |
| Experience journal / skill generalization / quarantine | prototype, tested | GO for further study (one family only) |
| Auto-promotion | not built | NO-GO (manual promotion only) |

## 5. GPU replications and final verification

Run on the verified portable CUDA server (decode 59.5–61 tok/s; `meta.env` in each file). Raw files are local (git-ignored); sha256 prefixes below.

**4A.2 cohort, GPU** (`p4a2-cohort-1797505375601300600.jsonl`, 841 lines, sha256 `07c3f222e97b7132…`). Pinned arms, n=120 prompts:
| arm | semantic | format | policy | complete |
|---|---|---|---|---|
| direct | 0.942 | 0.942 | 1.000 | 0.833 |
| native (flag off) | 0.942 | 0.700 | 1.000 | 0.700 |
| compiled (flag on) | 0.950 | 0.942 | 1.000 | 0.942 |
Paired complete: compiled − native [+0.167, +0.317]; compiled − direct [+0.050, +0.175]; semantic compiled − native [−0.017, +0.042]
(no semantic change, so the gain is format compliance). Default-sampling arms agree (compiled − native complete [+0.179, +0.329]).
CPU run (sha256 `1129bcf0706638682b83…`) gave [+0.158, +0.308]: replicated. Direct Qwen fails the free-form category only because
of the 128-token pinned limit (2/15). Median wall per request on GPU: direct 148 ms, native 203 ms, compiled 167 ms (single-stream,
descriptive; CPU numbers are not comparable). Standalone pinned Hermes was **not run** (only gateway-Hermes exists locally), so no claim
about Hermes is made.

**4B dev comparison, GPU** (`p4b-compare-1797505674120002900.jsonl`, sha256 `011ac97104e8eafd…`): loop_frozen 17/93 [0.06,0.32];
loop_schema 48/93 [0.35,0.67]; graph 47/93 [0.34,0.67]; paired graph − schema [−0.18, +0.18] (no difference), schema − frozen
[+0.19, +0.48]; false claims 2 / 4 / 21. Median ms per run (GPU): 444 / 711 / 797. Same ordering as the CPU run (23/45/46): replicated.

**Regression** (phase4a worktree, one uninterrupted invocation, `PYTHONPATH=services/broker/src;services/tts/src`):
`pytest -q` → **776 passed** in 260 s, exit 0; `ruff` and `mypy` clean (115 files); `scripts/check-pinned-hashes.py` no mismatches.
Reproduce: see `docs/PHASE4A_RESULTS.md` plus `python -m benchmarks.cohort_run run`, `python -m benchmarks.exec_compare run`,
`python -m benchmarks.exp_learning run <owner> loop` (a GPU-verified Ollama is required; preflight enforces it).

## 6. Known limits / next risks
- The loop-vs-graph and learning evidence is on synthetic sandbox tasks the project authored; a fresh frozen cohort is still owed
  before any "primary mechanism" claim beyond development.
- Learning transfer is narrow (same-shape goals only). Broadening it (name-shifted/misleading) needs a second skill or a safer
  parametrization and a fresh test set; not attempted to avoid tuning on the inspected tests.
- Compiler author = cohort author; independent prompt authorship is still pending. Flag stays off.
