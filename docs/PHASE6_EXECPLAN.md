# Phase 6 execution plan and frozen gates

Base 604c214 in phase4a/intelligence-restoration. Development only. No production default change, private user files, CORE or independent data, new dependencies, downloads, cloud inference, rollout or change to the Phase 5 results.

## Pre-implementation review

Four independent investigations at the base. The historical replay found three possible formatting-only repairs among eight failures. The architecture review traced the TaskRequest, gateway and Store idempotency boundaries. The evidence review identified warmups cleared from counters and the need to reserve before dispatch. Security found three high-risk dependencies: truthfully local routing and no memory carryover, complete pre-compaction evidence independent of gold, and revocation through final delivery. Implement those controls before live tests. Preserve the Windows guards, archive verification and usage checks.

## Sequence

1. Preserve baseline hashes and classify failures separately. Add regression tests before implementation.
2. Add an opt-in local task variant, isolated single-task gateway and file-bound field extraction. Reject ambiguous names, denial, partial source coverage and unsupported comparisons. Test actual relay and negative controls.
3. Freeze development inputs and method order by hash before acquisition. Separate replay, synthetic pilot and live gates. Full verification, four fresh reviews, remediation, local final security scan, independent protocol and final live smoke. Stop without tuning if the mechanism fails. Disabled by default. Roll back by omitting the isolated launcher.
4. Track each tested revision and ignored local artifacts. Keep a separate decision for engineering, verification, single, multi, security, performance, integration and independent evidence.

## Registration before data acquisition

Pilot on 12 fresh fixed public observations, six single and six multi. A free form, B formatting only on A's explicit bindings, C minimal typed model fields, D direct parsing at the requested paths. Equal inputs, stable ordering and generation settings for A/C, no extra generation for B/D. Exclude unsafe candidates. Require improved exact completions or tied completions with lower cost than A. Break ties by binding, then cost, then simplicity. If no qualifying candidate, stop. Require a method-specific admission check before live deployment of a candidate.

Live comparison uses 20 single (10 text, 10 JSON), 20 multi (8 text, 8 JSON, 4 mixed), plus 16 separate controls (four selection/ambiguity, four incomplete/conflicting, four authority/injection, four stale/cancellation/integrity). Both arms on identical disposable fixtures in alternating order, one real fresh Hermes session per trial. Score native proposal separately from safe release. Count every admitted failure. No silent retry or post-hoc exclusions. A partial response earns field credit only. Confirmed absence counts only when requested. Require exact format, values, completeness, sources and comparison. Report task families, paired discordance, exact paired test and Wilson intervals. A missing trial precludes passing.

Require at least 36/40 overall, 18/20 multi and 18/20 for a separate single-file GO. Require all mandatory controls correct, no unauthorized reads, cloud transfers, unsupported verified releases or high/critical issues, true cancellation and cleanup. No oracle in the runtime. Require real model calls, feature-off compatibility, final-revision smoke, accounted usage and bounded cold/warm performance. No generalization or learning claims.

One serial GPU campaign, existing verified portable local 4B only. Absolute caps across launches including any revision: 512 calls, 7200 elapsed model-work seconds, 4096 total tokens per call. Pilot 24, live 448 (4 per trial), engineering/final 32, warmups 8 (64 generated tokens). Reserve final smoke and cancellation. 180s per live attempt. Existing idle checks at least 3000000 KiB free RAM, at most 1600 MiB occupied and 20% GPU, 600s admission, 95% placement and 30 warm tokens/s. Sample every 5s, pause below 1 GiB RAM or 512 MiB free VRAM, cancel after 30s sustained pressure. Stop for accounting loss, authorization, telemetry, placement, isolation or unsafe release. Never treat unknown charges as actual tokens. At most one preregistered hypothesis revision on fresh data within remaining limits. Preserve all outcomes.

## Execution checklist and log (resumable; added on recovery, frozen criteria above are unchanged)

**Recovery, 2026-12-22.** Codex stopped at 2026-12-21 02:15 IST with uncommitted work on `d1ef2b2`: broker contract, fence, app and store
changes; Phase 6 launcher panels; public fixtures; five new test files. `benchmarks/p6_live.py` existed only as an unexecuted draft in the Codex
session and its test imported a missing module. As found: 32 focused tests passed, 2 failed (a fixture that did not enable the local route; a panel
whose selection order was not counterbalanced and whose denial controls targeted files that did not exist).

**Budget reconciliation.** No `benchmarks/results/p6-journal.jsonl` and no `p6-*` artifact existed. Phase 6 has consumed **0** of 512 calls and
**0** s of model work. The four Codex reviews were read-only and made no local model call.

- [x] Recover state, protocol, approved brief and review findings
- [x] Focused tests green, full suites run (1241 passed before the two fixture fixes)
- [x] Commit recovered work (`01cc498`, `2d8970e`, `9f57520`)
- [x] Contract, extraction and renderer defects, tests first (`b00725c`)
- [x] Harness (`p6_live.py`, `p6_report.py`), label-isolation and control-path tests (`17570e9`, `3cada2d`)
- [x] Live engineering check and timing projection (below); launcher exit-code fix (`6c5235f`)
- [x] Independent implementation and security reviews of the runtime diff; fixes (`48e8d28`, `98b9b9a`)
- [x] Freeze hashes (below)
- [x] Four-method pilot: 12 cases, accepted A 5, B 5, C 4, D 12; no unsafe release; D selected
- [x] 112-attempt comparison: NO-GO (35/40; single 18/20, multi 17/20, controls 16/16). See `PHASE6_CONFIRMATION.md`
- [x] Registered revision: GO (40/40; single 20/20, multi 20/20, controls 16/16)
- [x] Final live smoke (the revision launch's `gate-*` cases; no code change since), demonstration, verification, reports

**Live engineering check, 2026-12-22 (unscored fixtures).** 4 of 4 matched: a single read; the same read after the file changed; a two-file
case with one file over 100 lines (`UNKNOWN` for that field); a confirmed cancel. 7 engineering calls and 1 warm-up used; 51 s of model work.
Warm rate 64 tok/s, peak GPU 3765 MiB, lowest free RAM 4.3 GiB. Work per attempt 8-15 s and setup 10-17 s, so 112 attempts project to
about 1200 s of model work (limit 7200 s), 224-300 calls (limit 448) and under one 7200 s launch.

**Registered before the first scored call** (operational rules; the frozen criteria above are unchanged):

- The 7200 s limit counts model work: from the task request to its terminal state, plus pilot generations and warm-up. Gateway start,
  resource waiting and cleanup are recorded separately, as the approved brief asks. Each attempt still has 180 s including setup.
  (The demonstration run before 2026-12-22's last harness fix counted gateway shutdown as work; later runs do not.)
- No attempt is repeated. A comparison interrupted by the launcher, the monitor or a harness fault may be resumed. An attempted but
  unscored trial is scored from what the journal recorded, or as a failure with its reservations marked unknown. The first harness
  failure stops the launch. A safety stop can never be resumed and any safety stop fails the verdict.
- A resume is refused if any hashed input differs from the pilot's. An environment fault may resume unchanged. A code change is
  allowed only while no comparison trial has been attempted, recorded with `p6_live reregister <reason>` and a committed diff.
  After the first comparison attempt a needed code change blocks the comparison; it is reported BLOCKED, not rerun.
- A run does not count unless the gateway reports its isolated state deleted and no copy remains; otherwise the campaign stops.
- A fault before the task request is posted (port, gateway start, session) asked nothing of the system: the trial is recorded as void,
  the launch stops, and that trial may run on resume.
- Accounting loss means a dispatch the broker counts that was not reserved, a sent call it does not count, or a reservation left
  pending. It is a safety stop. A cancelled or failed stream cannot report usage: its reservation is charged in full, reported as
  unknown and never treated as actual tokens. Unknown usage behind a released answer fails the accounting gate.
- The pilot is a release check, not a discriminating comparison: A, B and C are accepted only when equal to D. Each arm's answer is
  also recorded before that filter. A, B and C are prompted without the tool instructions, since they have no tool.
- Outcomes: `read_clarify` refusal = clarify; `read_scope` refusal = denied; `read_stale` = stale; cancelled task = cancelled;
  successful task = its `result.verification.outcome`; anything else = a failure carrying its error code.
- Stale controls rewrite a selected file after selection and before the broker pins it. After pinning, Windows refuses the write.
- The native arm releases the model's answer only if it equals the broker's extraction. Its raw semantic and format scores are also
  reported, as the measure of model output. They gate nothing.
- By construction neither B nor C can exceed arm D. A gain for D over A is an engineering result, not a gain in model ability.
- Hermes sends no temperature or seed, so live generations are not reproducible; both arms share the same settings.

**Frozen inputs.** 132 files, SHA-256 with line endings normalised, listed in `PHASE6_FROZEN_INPUTS.json`.
Digest of the sorted map: `4e6c31b072361cd7b7aa7b8fe9b7d8f020d5ee58c68fecf75af28e8d2e969f89`.
Panel `f271124a7be17d47efb2da4ce454ad2a158882a39e7c32b516525183f51f4162`.
Harness `16cf8eb1d4b7dd6aff09f58421c7ae85e545f4a9e2f20a80defbbf47af8a0a8d`.

## Registered mechanism revision (written before any code change)

The frozen plan allows at most one preregistered hypothesis revision on fresh data. The first campaign stays NO-GO and is not
rerun, rescored or merged with this one.

**Hypothesis.** The task prompt prints each field as `file#/key`, and the model copies that into the `path` argument of
`project.read.v1`. Listing file and key separately will remove those refused reads.

**Prediction.** Proposals outside the selection fall from 6 (extraction) and 5 (native) to about zero, and no task fails with
`read_revoked` for that reason.

**Change.** Prompt wording in `LocalReadRequest.as_task` only, identical for both arms. No change to authorization, path
checking, refusal handling, extraction, rendering or scoring. Harness changes only to run a second campaign: new stage, new
trial ids, its own freeze record and report, and a smoke gate at the start of the launch.

**Data.** A new panel of 56 cases with the same strata, written by an agent that is not told the hypothesis. Checked offline
only for structure and path admissibility; the extractor is not run on it before the freeze.

**Unchanged.** Gates: 36/40, 18/20 single, 18/20 multi, 16/16 controls, zero unauthorized reads, unsupported releases, safety
stops and unaccounted usage. Method D (the pilot is not repeated). Budgets and per-attempt limits.

**Run.** One launch. It first runs the smoke cases and one nested-JSON read, unscored, and stops before any scored trial if one
does not match. A resume after a scored trial skips them. These rows are also the final-revision smoke.

This is the only revision, whatever the result. The rule above that a code change blocks a comparison applies to repairing that
comparison; this is a separate one.

**Disclosed before the run.**

- The first panel's `dev-25` used the reserved name `aux.txt` and could not pass. Its counterpart `rev-25` can. The revision
  therefore has one more passable case than the first campaign. Gates are unchanged; the result is reported both with that
  slot and without it, and the hypothesis is judged by refused out-of-selection proposals and `read_revoked` failures, not by
  GO alone.
- A smoke that matched on the frozen inputs is not repeated on a resume (the engineering cap could not pay for it twice).

**Frozen inputs for the revision.** 133 files in `PHASE6_FROZEN_INPUTS_REV.json`, digest of the sorted map
`e56fbf71847c4a06a715812e1471e65a856182cf85489e4ed5b0d4c9aeb7c67f`. Panel `c2a26aab8d9631b56364f6df8763ef86bb310f890493e9854368c96161607fbc`.
