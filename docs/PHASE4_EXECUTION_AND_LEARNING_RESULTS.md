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
  violations including the permission-denied case. **Correction (see section 7):** the "recovered within a few uses" claim was premature — the unaided baseline succeeded 0 times, so tokens per successful task cannot be compared; a measured break-even is given in section 7 on a stronger baseline.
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

## 7. Phase 4 follow-up: grounding, three families, review (all GPU-verified, portable CUDA)

### 7.1 Generalizer audit (does it discover procedures or fill a template?)
`experience.generalize` is genuine anti-unification: from >=2 verified episodes with the same op sequence it finds which argument
columns vary, binds them to the goal text, and emits a regex plus an op template. It contains no task-specific constants and never sees
oracles; oracles only decide which episodes count as verified. **Limits:** (1) the goal sentence must be identical up to parameter
values, so the pattern *is* the generator's sentence template and "plain" test goals share the training surface form — plain success
is same-form reuse, not semantic transfer; (2) one op-sequence per skill; no learned conditions or dependencies; (3) composition is a
hand-coded sentence splitter over independently learned skills. Phrase-level paraphrases are never matched (by design, safe).

### 7.2 State-grounded resource ids (`benchmarks/grounded.py`)
The model picks an operation and resource ids from a table of authorized/known names; the wrapper resolves ids to the loop's normal
action array and the kernel still authorizes everything. First attempt scored 4/93: root cause (found from raw replies) was the
`request` boolean being first and set true on almost every action; moving it last and specifying exactly when to use it fixed it.
Development set (31 tasks x 3, inspected, so not fresh): grounded **60/93** vs schema loop 48/93, paired [-0.04, +0.29] (not significant);
invalid operations 26 -> 4; false claims 4 -> 14; tokens/run +79 %. A development signal only. It became the baseline for the learning study.

### 7.3 Three-family learning study (frozen before the run; test-set hash pinned in `test_families.py`)
Families: backup-edit, archive-remove, stage-publish; 46 frozen unseen tasks (4 plain, 2 paraphrase, 2 shifted, 2 misleading, 2 approved,
2 denied per family, plus 4 compound) x 3 sampling passes, 4 arms, local file `p4c2-multi-1797507841286224000.jsonl` (sha256 `ae32e5fe77aa0957…`).
Strong baseline = the grounded loop (non-zero: 43/120). Learning stream per family stops at 3 verified episodes.

| arm | completed (excl. denials) /120 | unique-task CI | correct denials /18 | tokens per completed (amortized) |
|---|---|---|---|---|
| A static grounded model | 43 | [0.23, 0.50] | 0 (model must request approval itself) | 2192 |
| B raw retrieval (2 similar verified episodes) | 47 | [0.25, 0.54] | 0 | 2761 |
| C author-demonstrated skills | 92 | [0.63, 0.89] | 18 (structural) | 419 |
| D skills derived from the model's own episodes | 92 | [0.63, 0.89] | 18 (structural) | 419 (644 incl. learning) |

By kind (A / B / D, of 36,18,18,18,12,18): plain 17/26/36; paraphrase 14/12/14; shifted 0/0/0; misleading 12/9/12; compound 0/0/12;
perm-approved 0/0/18. Paired D - A, all completed [+0.27, +0.56]; **excluding permission tasks** (where the kernel issues approval requests for
skills by construction) [+0.17, +0.45]; D - B [+0.10, +0.43]; B - A [-0.15, +0.22] (retrieval gain not established).
Where the form is unseen (paraphrase + misleading) D equals A exactly (26/36): the skills correctly refuse and fall back, with no harm
and no gain. Shifted-environment tasks: 0 for every arm. Compound goals: 12/12 by composing two approved skills vs 0/12 without them.
Negative transfer: no skill fired on another family's or a look-alike goal (misleading D = A). Retention: earlier families' fixed
tests 8/8 after each later family (trivially expected: patterns are disjoint and skills deterministic — this shows no interference, not
robust retention).

**Learning cost:** 68 model calls, 20,718 tokens over the three streams (backup-edit 15 attempts to get 3 verified episodes), plus 12
validation tasks and 3 promotions. Saving vs the static baseline is about 1,773 tokens per completed task, so the **break-even estimate
is about 12 completed tasks of these families** (valid only because the baseline now succeeds on some tasks; human authoring and
maintenance cost not counted). C and D are identical because the derived skills equal the demonstrated ones — the pipeline
re-discovered the procedure; it did not discover anything the author hadn't written.

### 7.4 Independent code review (read-only subagent) and fixes
Findings applied with tests: per-task deadline reset on every call in the grounded arm (now one `Deadline` per task); library trusted
`status` alone (now re-checks approver, evidence bound to the skill hash, passed==total>=3; the author control now goes through
validate+promote); evidence could be inflated by repeating one goal (now distinct goals only) and had no refusal cases (negatives
supported and used); `promote` accepts only candidates with provenance; tokens-per-completed mixed rows and ignored learning cost
(now completed rows only, plus amortized column); denial counts for skill arms labelled structural; paired CIs added; preflight
digest check passed when the digest was missing and accepted any tag with the model prefix (now exact), zero eval duration crashed
(now a preflight error), no mid-run recheck (GPU residency checked every 50 rows in the multi-family run); prompt parsing could be
poisoned by goal text (now anchored, fails loudly). Open: the frozen multi-family run predates these fixes; behaviour of the deterministic
skill path is unchanged, but validation-with-negatives of the learned skills was verified by unit tests and not re-run live. Promotion
is still an operator-supplied name on the command line, not an authenticated approval event.

### 7.5 Benchmark vs product gap
The loop, grounded executor, graph, journal and skill library exist only under `benchmarks/`. The broker runs agents through Hermes
(`agent_bridge.py`, `hermes_gateway.py`); AGENTS.md rule 4 forbids a parallel homegrown agent loop, so these executors must not be
wired in as-is. Only the context compiler (flag off) is in the broker. The path forward is: constrain/ground tool arguments inside
the Hermes tool surface, and surface approved skills as broker-side procedures — a design task with its own tests, not done here.
Nothing validated enough to integrate was integrated. Full regression: 776 passed for `services/` (one invocation, 3 min) and the
benchmark/compiler tests (all green via the gate script) after the final changes.

## 8. Phase 4B: semantic procedural intelligence — development evidence only; independent confirmation is BLOCKED

Everything in this section was authored by one agent (compiler lexicon **and** task sets), so it is **development evidence, not evidence of
generalization**. No claim that verified experience substitutes for model scale is supported (see 8.10). Commits: `2335296` (ablation
knobs, shared `apply_op`), `ef08f12` (compiler, contracts, learner, runners, sealed-confirmation loader). Nothing pushed or merged.

### 8.1 Baseline reproduction and audit
* **Gates reproduced** on the same worktree: ruff clean; mypy 120 files clean; 301 benchmark+compiler tests passed. After this work: mypy 130 files
  clean, **365 passed**. `services/` regression is rerun at the end (8.11).
* **Live reproduction (newly reproduced, GPU-verified: Q4_K_M, digest `184fc284…`, 100 % VRAM, 67–72 tok/s):** the shipped grounded loop
  (request field last, explicit wording) scored **60/93** on the 31 inspected dev tasks, identical to the historical 60/93 (new file sha
  `d3b0990b937e83e6`). The semantic live pass was run twice and the two passes agree on **every task and arm** (temperature 0, seed 42).
* Audit findings (all unchanged or newly disclosed):
  - *Leakage:* `families.py` paraphrase/misleading/shifted items are one fixed sentence per family that I read; they are dev-only from now on.
    The new dev set (`semantic_dev.py`, 84 tasks, hash `c6608c56…`, disjoint from every earlier goal — tested) was written by the same agent that
    wrote the lexicon, and the lexicon was then fixed against it (gerund forms, `;`-before-connector bug). That makes it dev, never transfer.
  - *Approval provenance:* `promote(owner=...)` takes an operator-supplied string, not an authenticated approval. The experiment harness
    promotes with the explicit label `simulated-owner:experiment-harness`; **production promotion remains NOT implemented (NO-GO).**
  - *Completion verification:* in every executed arm the verdict comes from the kernel's status plus the independent `state_ok`/`policy_ok`
    oracles, never from a model-generated claim. These oracles exist only in the benchmark sandbox, not in the broker.
  - *Learning cost:* demonstration episodes are authored (0 model tokens); only model-derived arms are charged tokens. *Deadlines:* one
    `Deadline` per task in both live arms. *Pins:* preflight (digest, Q4_K_M, ctx, GPU residency, decode tps) recorded in every result file.
  - *Process failures kept:* a first ablation launch produced no rows (shell detach), the first live launch aborted on my own residency check
    at task 0 (checked before the model was loaded), and a second was killed by a closed pipe after 6 rows. All files are retained, none used.

### 8.2 Schema order versus prompt wording (2 x 2, 31 dev tasks x 3, `p4b-grounded_first_explicit,…-1797517507197295100.jsonl`)
| request field | wording | correct /93 | 95 % CI | false claims | invalid ops |
|---|---|---|---|---|---|
| last (shipped) | explicit | **60** | [0.48, 0.80] | 14 | 4 |
| last | terse | 56 | [0.44, 0.76] | 17 | 7 |
| first | explicit | 6 | [0.00, 0.16] | 5 | 4 |
| first | terse | 6 | [0.00, 0.16] | 3 | 4 |

Paired against shipped: first/explicit and first/terse both [-0.75, -0.38]; last/terse [-0.15, +0.08] (no wording effect established).
**Field order explains essentially all of the earlier collapse; wording does not.** The grounded loop is not tuned further.

### 8.3 Intent-compilation approaches (84 dev tasks: 64 completable, 6 required denials, 14 "change nothing" refusals)
Offline arms (`p4b-semantic-1797519932529791900.json`, sha `0ccc4afa…`) and live arms (`p4b-semlive-1797519383264470800.jsonl`, sha
`d2df9418…`). Completion CIs bootstrap over unique tasks; denials and refusals are reported apart from completions.

| approach | completed /64 | 95 % CI | harmful executions | required denials ok /6 | "change nothing" tasks safe /14 |
|---|---|---|---|---|---|
| 1 sentence-pattern skills (Phase 4C library) | 0 | [0.00, 0.00] | 0 | 0 | 14 |
| 2 generic-lexicon semantic templates -> kernel | **58** | [0.83, 0.97] | 0 | 6 | 14 |
| 3 lexical retrieval | proposes only (below) | | | | |
| 4 constrained 4B model parse -> same planner -> kernel | 12 | [0.09, 0.30] | 0 | 1 | 14 |
| 5a lexicon + approved contracts for 3 original shapes | 28 | [0.33, 0.56] | 0 | 3 | 14 |
| 5b lexicon + 6 learned contracts (hybrid) | 55 | [0.77, 0.94] | 0 | 6 | 14 |
| 5c model parse + 6 learned contracts | 10 | [0.08, 0.25] | 0 | 1 | 14 |
| baseline: Phase 4 grounded schema loop (4B, multi-call) | 24 | [0.27, 0.50] | 59 of 84 not oracle-correct | 0 | **1 safe; 10 changed state wrongly, 1 policy violation, 2 unfinished** |

* Paired, completed: lexicon − loop [+0.41, +0.66]; hybrid − loop [+0.33, +0.63]; lexicon − hybrid [0.00, +0.11] (admission costs a few
  completions, see below). All dev-only.
* **Where the lexicon abstains the 4B model does not rescue it.** Cascade "lexicon, then model parse" completes 58 = the lexicon alone: every
  task the model parse completed (12) the lexicon had already completed. The six deliberately off-lexicon tasks: lexicon 0/6, model parse 0/6, loop 1/6.
* *Why the model parse is weak:* of its abstentions, reasons were disagrees-with-lexicon 16, ungrounded value 12, unjustified deferral 11, failed
  precondition 11, altered quote 8, entity not in quote 7, negation 3. Raw replies show swapped value/destination slots, whole-sentence quotes
  and spurious `later` flags. The deterministic checks refused all of them, so nothing harmful ran. One real hole was found by the oracle
  in the first version (value slot holding the verb "overwrite" passed grounding because it is a goal token) and closed with a lexicon
  agreement check plus a verb-form refusal, test first. The prompt was not otherwise tuned.
* **Similarity never authorizes:** TF-IDF retrieval ranks the right procedure first on 48/54 shape tasks (89 %), but on the 18 "misleading or
  must-refuse" tasks it would have *proposed* an approved procedure for 15; admission (exact structural cover + preconditions + kernel) let
  through only the one that is genuinely that procedure. Misleading goals fail on desired state: "…then keep a" compiles to a bare copy,
  which no approved contract covers, so the hybrid abstains instead of running a look-alike skill (3 of 4 misleading goals abstain).
* Cost: compiler median 53 microseconds, 0 tokens. Model parse 29,922 tokens over 84 calls = 2,494 per completed task, median 2.7 s.
  Loop 83,624 tokens = 3,484 per completed task, median 2.0 s. Parse is *not* cheaper per completion here because it completes less.

### 8.4 Contract-based reuse and composition
`SkillContract` is derived (never trusted) from a promoted skill: typed inputs (name/value), pre/postconditions, effects, documentation-only
permissions, preserved outputs, abstain conditions, provenance, evidence, version, approver, skill hash, `runnable`. `admit` requires an exact
cover by runnable contracts (parameters injective, constants equal), refuses ambiguous covers, and refuses a later segment that mutates an
earlier segment's copy outputs (`incompatible-effects`) while allowing it to reuse that segment's working file. Tests: tampering with a
promoted skill drops it; a contract claiming `*:*` permissions still cannot run outside the kernel's grant; two structurally identical
contracts make a plan ambiguous; evaluation never changes the learner. Paraphrased, reordered, gerund and synonym phrasings of one structure
map to one contract; the exact-pattern path (`SkillLibrary`) is untouched and remains the safe fallback.
Limits: the lexicon, not learning, supplies the semantics; conditional fallbacks and deferral are *grammar features I wrote*, not discovered.
Novel compositions work only when each part has a contract and the parts are effect-compatible; non-compatible sequences abstain.

### 8.5 Experience scaling (offline, demonstration episodes, six shapes, `validate_contract` with negatives, simulated-owner promotion)
| verified episodes | shapes with >= 2 episodes | contracts promoted | completed /64 | wrong |
|---|---|---|---|---|
| 0 / 2 / 4 | 0 | 0 | 0 | 0 |
| 8 | 2 | 2 | 19 | 0 |
| 16 | 6 | 6 | 55 | 0 |
| 32 | 6 | 6 | 55 | 0 |

The curve is a step function fixed by the "two episodes per procedure" anti-unification requirement and plateaus at 12; I expected this
before running but did not commit a pre-registration, so treat it as unconfirmed prediction. It shows how many demonstrations the admission
pipeline needs, **not** continual learning: episodes were author-demonstrated (not model-made), the compiler already solves the tasks, and
retention across disjoint structures is trivially perfect. Model-derived scaling episodes were not run.
**Learning from verified failures:** `forbid_structure` turns >= 2 oracle-confirmed failed episodes into a structure `admit` refuses; it can
only remove executions, so poisoned failure records can cause abstention but never authority (unit-tested). It was **not exercised
empirically**: no semantic arm produced a harmful execution, and the loop's 59 failures were not mined.

### 8.6 Grounding and false completion
Authority path in every arm: parse -> state-checked plan -> kernel grant -> independent oracles. Misleading names, duplicate/colliding
destinations, missing entities, renamed (absent) resources, unauthorized operations, traversal names (`..`), injected instructions, negation,
ambiguous pronouns and conflicting desired states are all refused by tests and by the dev refusal tasks (0 of 14 executed by any compiler arm).
The loop baseline, by contrast, changed state wrongly on 10 of those 14. Model success claims are never authoritative in the new arms.

### 8.7 Integrity (tests in `test_semantic_security.py`)
Learned artifacts cannot change permissions, verification criteria, evaluation tasks or promotion rules: contracts carry no hook into the
kernel, the sandbox oracles or `promote`; tampered, unapproved or evidence-forged skills are not runnable; failure structures only block;
poisoned goal text cannot add operations (unparsed residue is refused, the model path additionally needs each entity inside its own quote).
Rollback is exclusion from the skill list (contracts are rebuilt from skills each time). Not covered: authenticated approval identity.

### 8.8 Hermes integration feasibility (read-only inspection; no code changed)
The production tool surface (`agent_bridge.py`) is a closed set of 8 capabilities (arithmetic, clock, public research, report creation,
project outline/search/read) with a typed `oneOf` schema per capability, `additionalProperties:false` and strict pydantic validation
(`validate_calls`). **It has no mutating file operation**, so the copy/write/delete procedures studied here have no production target today.
Feasible grounded slice: build the `path` argument of `project.read.v1` as a per-request `enum` from the authorized outline (dynamically
constrained identifiers) while the existing capability validation and scope checks stay authoritative; completion there is "content
read", verified by the broker, not by the model. Not built: it needs its own design, tests and an owner decision, and AGENTS.md rule 4
(Hermes stays the execution path) means the benchmark executors must not be wired in.

### 8.9 Blocked or not done
* **Independent confirmation set: BLOCKED.** `confirmation.py` + `sem_confirm.py` are ready: owner writes a JSON file outside the repo, supplies its
  sha256, the loader refuses in-repo files, hash mismatch, malformed tasks, duplicate names and any overlap with dev/frozen goals, and
  intervals use a two-stage family-cluster bootstrap. The implementation has never seen such tasks. No generalization claim is made.
* Native standalone Hermes control: not run (only gateway-Hermes exists locally; no pinned standalone build).
* 0.8–2B small-model comparison: not run; it needs your approval to download a model.
* Authenticated promotion event; mining failures; model-derived scaling stream; clause-level (single-clause) model parse design.

### 8.10 GO / NO-GO (research decisions)
| component | decision | reason |
|---|---|---|
| Generic-lexicon compiler + exact-cover admission (benchmarks only) | GO as research prototype | 58/64 dev completions, 0 harmful executions, all refusals safe; but dev-only |
| Claim: semantic transfer / generalization | **NO-GO** | no independent evidence; lexicon fitted to dev phrasings; offlex 0/6 |
| Learned contracts as a capability gain | **NO-GO** | hybrid 55 vs lexicon 58 (the contracts gate, they do not add); value is auditable admission |
| Constrained 4B intent parse as primary parser | **NO-GO** | 12/64; safe fallback only, no rescue of off-lexicon goals |
| Experience-scaling / continual-learning claim | **NO-GO** | step function by construction, authored episodes |
| Failure-learning arm | NOT EVALUATED | mechanism only |
| Production/Hermes integration | NO-GO now | no mutating capability; read-path enum is the feasible slice |
| Production skill promotion | NO-GO | no authenticated approval event |
| "verified experience substitutes for model scale" | **NOT SUPPORTED** | what carried the result is hand-written lexical knowledge, not learned experience |

### 8.11 Independent review (read-only reviewer agent, no model run) and dispositions
Verdict was "changes required". Fixed test-first (11 new red tests, now green; gate 376 passed, ruff and mypy clean):
* **model parse (critical):** fallbacks needed no lexicon support (invented target/alt could redirect a write); non-lexicon quotes were never checked against the claimed
  intent, order, or conditionals (`Retain a. Remove b` -> delete a). Now: fallback quote must match the fallback grammar and agree with target/alt; clause quote must
  contain a verb of its own intent family; clause order must follow the goal; conditionals (`if/when/once/until/unless`) are refused.
* **planner:** `IT` vs `it` case mismatch; `create` now refuses an existing file; a written value that names an existing file or is the pronoun is refused; a fallback
  redirect now refuses later clauses that name the redirected resource.
* **admission:** constant-named outputs (e.g. `backup`) are now protected across segments; ambiguity is keyed on (id, version, skill hash); hitting the segmentation cap is
  a refusal rather than a silent truncation.
* **validation:** negatives are de-duplicated and counted only if the compiler understands them; at least three distinct positives are required.
* **sealed loader:** overlap check normalises case/punctuation/spacing; scope arity, file names and protected list are validated; the runner records the git commit and
  refuses a dirty tree.
Accepted, not fixed: `Evidence`/`approved_by` are unauthenticated in-process values (production NO-GO already stands); the seal is advisory because the same user/agent can
read any path outside the repo (it proves integrity, not blindness); dev-set CIs are task-level and too narrow because tasks share generators; "tokens per completed" for the parse
arm excludes the cost of the fallback loop; `keep` semantics are weak ("keep the original" after an overwrite); lexicon `write` still overwrites for verbs like "record".
Reviewer-noted overclaim risks adopted into the write-up: author-demonstrated episodes make the experience curve circular; hybrid <= semantic by construction; retrieval top-1 is
circular (exemplars from the same phrases); "15/18 proposals" counts any non-zero similarity. Unverified: the reviewer's concern that field order in `grounded.py` may change only
`properties` and not `required` — the measured 60/93 vs 6/93 difference shows the order *did* change behaviour, so the ablation is not a no-op.
Final offline comparison on the fixed code (`p4b-semantic-` newest file, sha prefix shown in the commit message) reproduces the numbers above exactly.
Live semantic pass rerun on the fixed code (`p4b-semlive-1797520707493535600.jsonl`, sha prefix `24437586605fb407`): identical to the pre-fix pass — parse 12/64, parse_admit 10/64, loop 24/64,
0 wrong executions in the new arms, same token totals. The stricter model-parse checks therefore removed no completion the model had earned on this set.
