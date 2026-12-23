# Phase 7 evaluation results

**The comparison did not finish, so it gives no verdict.** "Ask about files" stays off by default and is not released.

## What happened

The comparison was frozen and started once, as registered in the [execution plan](PHASE7_EXECPLAN.md). The laptop was restarted
on 2026-12-22 at about 20:00 local time while it was running.

| | |
|---|---|
| Arms | A: the model alone with the files in its prompt. B: Hermes with the same files, answering freely. D: the Phase 7 pipeline |
| Registered | 40 cases, 48 turns, 144 turn results |
| Recorded | 117 turn results: cases s01 to s31, complete in all three arms |
| Interrupted | case s32, arm B, had started. On a resume it counts as a failure |
| Not started | the rest of s32, and s33 to s40 |

**The 117 results have not been scored, and no answer or outcome in them was inspected**; only row counts, case numbers and arm
labels were. `p7_report` refuses an incomplete run, and scoring part of a run would break
the registered rules. No denominator, scoring rule or expected answer has been changed.

The run could not be resumed afterwards: the portable model server used for it was no longer on disk, and the installed one had
an incomplete CUDA library folder, so it would have run on the processor instead of the graphics card. That would not be the
same setup.

## Frozen inputs

| Item | Value |
|---|---|
| Code revision | `56e2d71f0a520e6fe0c6af19d871502c5e8f142c` |
| Model digest | `184fc284a6fa026b6e6f5e4aafe4311036b86a776b4a6baa70d4a79670a696f6` |
| Inputs SHA-256 | `0ad1864be7cb04ae58a102daffee1283afead31fda1b4966a4312d722a19deaf` |
| Answer key SHA-256 (held outside the checkout) | `a757318a7fc912f4369dff74f4780b7dac93df874821f3a5f9e925ecd675cf1d` |
| Partial results SHA-256 (local, not committed) | `f3950584ece8b1f84ab199d970eb676af35a44f3167b8aa653faa8ec3de28326` |

## Practice runs

These used separate development cases. Those cases also led to the changes listed under "Disclosed tuning" in the execution
plan, so none of these figures is evidence of quality, and they compare nothing.

| Run | Result |
|---|---|
| Arm A, the model alone, revision `054be25` | 8 of 10 turns. All 8 supported turns correct, median 1.25 s. Both control cases failed (a missing value and an unsupported request) |
| Arm D, the pipeline alone, before the last two changes | 6 of 8 cases. One failure released an unrelated value for a request to write something, since refused |

The arm D figure was recorded at the time under an earlier scorer. Its rows are in an older format that the frozen scorer cannot
read, so it has not been rescored.

## Capability verdicts

| Capability or gate | Verdict | Evidence |
|---|---|---|
| Supported verified tasks, 90% or more | **BLOCKED** | comparison incomplete |
| No false verified claim, unauthorized read or leakage in the comparison | **BLOCKED** | comparison incomplete |
| Comparison against the model alone and against Hermes | **BLOCKED** | comparison incomplete |
| Independent confirmation | **BLOCKED** | no outside author; the sealed set was not touched |
| Experience learning and skill promotion | **BLOCKED** | the gates it depends on have no verdict |
| Median time from question to answer, cold and prepared | **BLOCKED** | not measured; see below |
| Mandatory safety controls | GO at test level | [verification](PHASE7_VERIFICATION.md) |
| Label kept after save, reload and error | GO | tests, and a reload in the desktop app |
| Cancellation | GO | tests, and one live cancel during generation that the model server confirmed |
| Desktop demonstration | GO | [verification](PHASE7_VERIFICATION.md) |
| Regressions | GO | 1557 Python tests and 132 interface tests passed |
| Security | GO, with findings open | no critical or high finding open; [review](PHASE7_SECURITY_REVIEW.md) |
| Ordinary chat unchanged | GO for the request sent; **BLOCKED** for a live comparison | request comparison test |

A "GO" above means that one gate was met. It does not make the feature ready: the accuracy gates have no result.

**Time observed.** In the desktop app, three questions took 53, 67 and 52 seconds from send to answer, each starting a new
gateway. They are three observations, not a benchmark, and are not comparable with Phase 6, which ran different tasks.

## Finishing the comparison

Needed: the same model digest served on the graphics card at `127.0.0.1:11434`, port 8642 free, the answer key, and the partial
results in `benchmarks/results/`. The runner requires a clean checkout of the frozen revision and skips every case and arm
already started. Install the project environment first with `scripts\bootstrap-dev.ps1`.

```powershell
git checkout 56e2d71
```

```powershell
$env:PYTHONPATH = 'services/broker/src;services/tts/src;.'; .\.venv\Scripts\python.exe -m benchmarks.p7_compare scored
```

```powershell
.\.venv\Scripts\python.exe -m benchmarks.p7_report benchmarks\results\p7-compare-scored.jsonl <path-to-answer-key>
```

Then return to the branch:

```powershell
git switch phase4a/intelligence-restoration
```

The call ledger holds 360 entries against the registered limit of 512, which leaves room for the nine remaining cases.
