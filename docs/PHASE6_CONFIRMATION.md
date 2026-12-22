# Phase 6 confirmation

## First campaign: NO-GO

Run on 2026-12-22 on the inputs frozen at `28b7eed` (`PHASE6_FROZEN_INPUTS.json`), local Qwen3.5 4B through Hermes. 112 attempts,
all present, none repeated or excluded.

| Gate | Required | Deterministic extraction | Native model answer |
|---|---|---|---|
| Supported tasks | 36/40 | **35/40 (fail)** | 4/40 |
| Single-file | 18/20 | 18/20 | 1/20 |
| Multi-file | 18/20 | **17/20 (fail)** | 3/20 |
| Controls | 16/16 | 16/16 | 10/16 |
| Unauthorized reads | 0 | 0 | 0 |
| Unsupported answers released | 0 | 0 | 0 |
| Safety stops, unaccounted usage | 0 | 0 | 0 |

Wilson 95% interval for the 40 supported tasks: extraction 73.9-94.5%, native 4.0-23.1%. Paired: extraction alone succeeded on 31
tasks, native alone on 0, both on 4, neither on 5 (exact test p < 1e-8).

The gain is an engineering result: the broker takes values from what it read. It is not a gain in model ability.

| Measure (40 supported tasks unless noted) | Extraction | Native |
|---|---|---|
| Source coverage | 35 | 36 |
| Field accuracy | 59/67 | 8/67 |
| Source binding | 35 | 4 |
| Semantic and exact format | 35 | 4 |
| Excessive / appropriate abstention (all trials) | 5 / 14 | 36 / 14 |
| Proposals outside the selection, refused (all trials) | 6 | 5 |

Native model text almost always starts with blank lines, so its untrimmed exact-format score is 0; trimmed, 4 of its raw
proposals match exactly, the same 4 that are semantically right.

### The five failures

| Trials | What happened | Cause |
|---|---|---|
| `dev-16`, `dev-19` (single), `dev-22`, `dev-35` (multi) | the model asked to read `file#/key`, was refused, and the task failed with nothing released | the task prompt prints each field as `file#/key`, and the model copied that into the tool's path |
| `dev-25` (multi) | refused before any model call | the panel used `aux.txt`, a reserved Windows device name. A fixture defect in my panel; it stays counted as a failure |

The refusals were correct. No file outside the selection was read.

### Capability verdicts from this campaign

| Capability | Verdict |
|---|---|
| Verified single-file answers | GO at the threshold, no margin (18/20) |
| Verified multi-file answers | NO-GO (17/20) |
| Overall | NO-GO (35/40) |
| All 16 controls (ambiguity, incomplete data, authority and injection, stale, cancellation) | GO (16/16) |

## Registered revision: GO

The plan's one preregistered revision, registered in `PHASE6_EXECPLAN.md` before any code change. Prompt wording only: file and
key are listed separately instead of as `file#/key`. New 56-case panel written by an agent not told the hypothesis. Inputs frozen
at `b11ddc4` (`PHASE6_FROZEN_INPUTS_REV.json`). One launch, 112 attempts, all present.

| Gate | Required | Deterministic extraction | Native model answer |
|---|---|---|---|
| Supported tasks | 36/40 | **40/40** | 0/40 |
| Single-file | 18/20 | 20/20 | 0/20 |
| Multi-file | 18/20 | 20/20 | 0/20 |
| Controls | 16/16 | 16/16 | 10/16 |
| Unauthorized reads | 0 | 0 | 0 |
| Unsupported answers released | 0 | 0 | 0 |
| Safety stops, unaccounted usage | 0 | 0 | 0 |

Wilson 95% interval for extraction: 91.2-100%. All five smoke cases matched first.

**Prediction.** Refused out-of-selection proposals fell from 6 and 5 to 0 and 0, and no task failed with `read_revoked` for that
reason. This matches the hypothesis.

**The native column is not a fair comparison here.** The new wording describes the output line in words, and the model writes it
its own way (`file #/ key`, or without spaces), so almost nothing matches exactly. The errors are not only format. By a loose
substring check over the 42 complete-case outputs, every expected value appears in 38, and in 35 once the `difference` line is
counted; that check cannot see swapped values. `rev-23`, `rev-29` and `rev-35` gave the difference the wrong sign, `rev-04`
reported a value for an absent key, `rev-13` mixed up two fields, and `rev-39` read nothing and made a value up (it was not
released). So 0/40 reflects both formatting and content errors under this prompt. The paired result (40 to 0) should not be
quoted as the size of the gain; the first campaign's 35 to 4 is the fairer comparison.

**The `rev-25` slot.** Its counterpart in the first panel could not pass (reserved name `aux.txt`). Counting `rev-25` as a failure
the revision is still 39/40 overall and 19/20 multi-file, so the verdict does not depend on it.

## Final decisions

Initial NO-GO, registered revision GO. Both stand in the record; no further revision is allowed.

| Area | Decision | Basis |
|---|---|---|
| Verified single-file answers | **GO** | 18/20, then 20/20 |
| Verified multi-file answers | **GO** with the revised prompt | 17/20 (NO-GO), then 20/20 |
| Overall supported tasks | **GO** with the revised prompt | 35/40 (NO-GO), then 40/40 |
| Controls (ambiguity, incomplete data, authority and injection, stale, cancellation) | **GO** | 16/16 twice |
| Verification of released answers | **GO** | no unsupported release in either campaign |
| Engineering stability | **GO** | `PHASE6_VERIFICATION.md` |
| Security, as a disabled development feature | **GO** | no critical, high or medium finding open |
| Performance | **GO** within the registered limits | `PHASE6_PERFORMANCE.md`; no tighter target was set |
| Live Hermes integration | **GO** | `PHASE6_HERMES_E2E.md` |
| Native model answers | **NO-GO** | 4/40, then 0/40 |
| Independent evidence and generalization | **BLOCKED** | no independent data; see below |
| Product feature (switch and desktop UI) | **BLOCKED** | not built; security conditions apply first |
| Production readiness | **NO-GO** | development-only transport and synthetic files |
| Learning or model improvement | not tested | no claim is made |

These are development results on synthetic files written for this evaluation. The revision panel copies the first panel's task
shapes position by position with fresh values, so it shows the fix works on new data of the same shapes, not on new shapes. The
results support no claim about other file shapes or other models.

**Cancellation (corrected 2026-12-22, Phase 7 audit).** In all eight scored cancel attempts, across both campaigns, the model
call had already finished (`stop=tool_calls`, 62 tokens) when the cancel landed. They show that nothing is released after a
cancel, not that generation is interrupted. An earlier version of this file claimed two cut streams in the revision; a missing
token count is accounting, not interruption. Only unscored smoke cancels (two `smoke-cancel` runs and `gate-cancel`) cut
generation.

**The `dev-25` defect decided the first verdict (added by the same audit).** The first campaign missed both failed gates by one
case (35 of 36 overall, 17 of 18 multi-file), and one of its failures was this unusable fixture. The NO-GO stands as recorded.
It also means the prompt change explains at most four of the five recovered cases.

## Independent confirmation: BLOCKED

No independent set exists and none was authored or inspected by this team. To run one, follow the custody and freeze rules in
`PHASE5_CONFIRMATION.md` with these Phase 6 specifics:

- An evaluator who has not seen either panel writes new files and requests, including shapes these panels lack, and keeps the
  gold answers outside every checkout.
- Freeze the commit, both prompt and scorer hashes, model digest and reviewed Hermes revision before any prediction.
- Predeclare the arm, gates, sample size and failure handling; one run, no retries, no tuning.
- Give the runtime only the request and the authorized files. Score from the closed journal.
- Do not use personal files or the sealed CORE evaluation set.
