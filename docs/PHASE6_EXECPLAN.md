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
- [ ] Commit recovered work
- [ ] Contract, extraction and renderer defects (tests first)
- [ ] Live single-read check on the engineering budget; timing projection for 112 trials
- [ ] Harness (`p6_live.py`), label-isolation test, freeze hashes
- [ ] Four-method pilot
- [ ] 112-attempt comparison
- [ ] Reviews, remediation, final live smoke, reports
