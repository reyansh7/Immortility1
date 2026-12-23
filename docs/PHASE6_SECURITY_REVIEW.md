# Phase 6 security review

Scope: the runtime diff from `604c214` (broker sources, launch scripts, integrations, config). Feature: verified local reads,
disabled by default. The product never sets `isolated_read`, so a local read task is refused with 403 outside tests and the
evaluation harness.

**Result: no open critical, high or medium finding.** Low findings listed under "Accepted" remain.

## How it was reviewed

| Round | Reviewer | Covered | Outcome |
|---|---|---|---|
| 0 | Codex, four read-only investigations before implementation | design at `604c214` | three high-risk dependencies named; built as controls |
| 1 | independent Claude security subagent | runtime diff | no critical or high; 2 medium, 1 low; fixed |
| 1 | independent Claude review of implementation and method | runtime and harness | 1 critical and 9 others, all in evaluation integrity; fixed |
| 2 | independent Claude code reviewer | fixes made after round 1 | no critical or high; 2 medium, 4 low; fixed. Re-check: 3 further low, 2 fixed, 1 accepted |
| 3 | independent Claude security subagent | whole runtime diff at `28b7eed` | no critical, high or medium; 4 low, accepted |
| 4 | the same reviewer | runtime changes after `28b7eed` (prompt wording, one panel name) | no findings |

Rounds 1 to 3 were static reviews with targeted tests written afterwards for each fix. The multi-agent scan of the Claude
Security plugin was not run.

## Controls built from round 0

- Routing: only the reviewed local model id, no paid, simulated or cloud path, no memory, recall or history carried in or out.
- Evidence: taken from what the broker itself read, never from expected answers, and complete before any compaction.
- Revocation: cancel, expiry, changed file or refused call ends the task up to the moment of delivery.

## Fixed

| Severity | Finding | Fix |
|---|---|---|
| Medium | Hermes kept file text and withheld model output in its shared home | per-run home, deleted with the gateway (`48e8d28`) |
| Medium | a local route was trusted by name alone | reviewed default model id required (`48e8d28`); identity check still open, see below |
| Low | refusals made before the fence did not fail the task | any refused authorized tool call ends the read (`48e8d28`, `6cd0241`) |
| Medium | a crashed read's state was swept only by another isolated start | every gateway start that passes its pre-checks sweeps (`6cd0241`); see the Phase 7 review |
| Medium | state that could not be deleted could be reported removed | the report counts every leftover (`6cd0241`) |
| Low | failed or cancelled start left the child and its state | teardown runs on every exit (`6cd0241`) |
| Low | a reap timeout skipped deletion | deletion runs regardless (`6cd0241`) |
| Low | malformed tool call did not fail the read | handled by status on the tool route (`6cd0241`) |
| Low | owner record lost when its directory was missing | directory created first (`6cd0241`) |
| Low | temporary files of an isolated read were written outside its state | `TEMP` and `TMP` point inside it (`6cd0241`) |
| Low | a second cancel during teardown could orphan the child | detach only after reaping (`dae8759`) |
| Low | an unhandled error on the tool route left the read alive | the read fails (`dae8759`) |

## Accepted

Each is unreachable in the product as shipped, or fails closed. The first three must be closed before any product switch for
`isolated_read` is added.

| # | Severity | Finding | Why accepted now | Needed before enabling |
|---|---|---|---|---|
| 1 | Low | "Local" is checked by model name, not digest or remote status. A person with local access could re-create the alias over a cloud model | needs local control of Ollama; the evaluation launcher verifies the pinned digest and sets `OLLAMA_NO_CLOUD=1`; not tested whether Ollama permits it | verify digest and non-remote status before dispatch |
| 2 | Low | After a hard kill, file text stays until a later gateway start in the same data directory; never if the gateway is disabled | no product path creates that state | sweep at broker startup, independent of the gateway |
| 3 | Low (suspected) | Up to 160 characters of a Hermes `run.failed` detail are stored with the task | not shown that Hermes puts file text there | fixed error message for verified reads |
| 4 | Low | A selected file containing a run-binding marker makes the next model call fail with 403 | fails closed, nothing disclosed | take the binding verdict from system messages only |
| 5 | Low | A tool call over 512 kB is refused before authentication and does not end the read | ending it there would let any local process cancel tasks; the pinned model's output cap cannot produce such a call | none |
| 6 | Low (evaluation only) | The launcher kills its child after 30 s, the harness allows 45 s for shutdown; canary directories are not reused | only disposable fixture text is involved | none |
| 7 | Low | If saving fails with a non-broker error after verification, the verified text is stored without `verification` and `finalization` | not triggered; the text is the broker's, not the model's; a runtime change now would not have been tried live | attach both, or fail the read |

## Not verified

- Behaviour inside Hermes, including any write outside the home, `TEMP` and `TMP` it is given.
- Ollama's runtime logging.
- Dependency vulnerability scan: Phase 6 changes no dependency file, and none was run.
- Cancellation racing a real child tree beyond the cases in `test_m17_supervision.py`.

## Privacy of what is kept

Released values are stored in the broker's `state.sqlite3` with the task, by design. Read tasks are excluded from memory, recall
and history. Raw evaluation evidence stays in `benchmarks/results/`, which git ignores.
