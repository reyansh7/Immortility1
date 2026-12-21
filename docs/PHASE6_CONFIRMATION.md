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

| Measure (supported tasks and controls) | Extraction | Native |
|---|---|---|
| Source coverage | 35 | 36 |
| Field accuracy | 59/67 | 8/67 |
| Source binding | 35 | 4 |
| Semantic and exact format | 35 | 4 |
| Excessive / appropriate abstention | 5 / 14 | 36 / 14 |
| Proposals outside the selection (refused) | 6 | 5 |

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
| Refusal of unauthorized, ambiguous, stale and cancelled cases | GO (16/16) |
