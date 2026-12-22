# Phase 7 engineering audit

Audited at `8f37952` on `phase4a/intelligence-restoration`. Baseline there: 1,323 broker, TTS and benchmark tests passed.
Five read-only reviews: implementation (A), security (S), Phase 6 methodology (M), integration (I), latency (L).

## Historical claims

| Claim | Result of the check |
|---|---|
| Phase 6 first campaign: 35/40 supported, 18/20 single, 17/20 multi, 16/16 controls, NO-GO | matches the stored report |
| Phase 6 revision: 40/40, 20/20, 20/20, 16/16, GO | matches the stored report |
| Native model answers: 4/40, then 0/40 | recorded; the second figure mixes formatting and content and is not a fair comparison, as the Phase 6 file says |
| Phase 6 cancellations cut generation | **wrong**: in all eight scored attempts the model call had finished. Only unscored smoke runs cut a stream. Corrected in `7bc9c38` |
| First verdict | **decided by an unusable fixture** (`dev-25`): both failed gates missed by one case. The NO-GO stands as recorded |

No denominator, scoring rule or expected result of a finished campaign was changed.

## Defects and repairs

Each repair has a test that failed before it, except where noted.

| ID | Defect | Root cause | Repair |
|---|---|---|---|
| A1 | A repair request ran project code before approval; a timeout left the patch applied | execution on by default; no restore path | `cf5039e` |
| A2 | Deleted or revoked memory stayed active | copies in other stores were not removed | `d2fa8d8` |
| A3 | A word inside a word could send files or messages out ("report" matched `repo`) | substring routing | `3d3ca17`, `cb71c68` |
| A4 | A denied command showed as cancelled | error path assumed a stop | `91c7bca`, `ea2d057` |
| A5 | A failed tool could end as success | only some failures were reported | `a02a654`, `d22427c` |
| A6 | Context trimming could drop the current question | newest-first fitting without reserving it | `0b67d4b` |
| A7 | A cut-off chat reply showed as success; proxy variables applied to local chat | finish reason ignored; client trusted the environment | `0e90369` |
| A9 | A workspace edit could cut off a file's tail | the model saw a truncated file and replaced the whole one | `919ef42` |
| S2, S4, S5 | Isolation trusted from a flag; local model checked by name; file text outlived the read | | single-use gateway, digest check, teardown (`91c7bca`, `54751c7`) |
| S3, S7 | Verified text could be stored or shown without its label | | label stored in the final result and read from it (`91c7bca`, `3c1ad0c`) |
| S8, S9 | Verified values could be spoken; secret-named files selectable | | `54751c7` |
| M | Cancellation overstated in Phase 6 documents | | `7bc9c38` (documents only) |
| Race | A cancel could release the next task's slot | release not tied to the owning task | `e48a958` |

Found after the integration was built, by a further review (see `PHASE7_SECURITY_REVIEW.md`): `e48a958`, `daefe6a`, `54751c7`.

One A1 test ("file edited during verification") was written with its repair and never seen failing.

## Found after the first pass

| Found by | Defect | Fix |
|---|---|---|
| Full suite | 12 Phase 6 tests failed: the gated read path now requires the gateway's run folder, and the tests' stand-in gateway had none | `8a7f0ce` (test only; no assertion changed) |
| Practice case | A request to write something released a picked value labelled as a best guess | `68ca0b0` |
| Using the app | The file picker squeezed answers into a strip about 50 px high in quick chat and covered the panel on Home | `974bcee` |
| Second security review | Stop did not end a proposal test; a failed restore could hide behind "cancelled"; file mode hid a screen read's Cancel; a why question could be shown as verified | `cbbb2a3` and the following commit |
| Using the app | A cancelled file answer said "partial response retained"; none is stored | `974bcee` |

## Behaviour changes a user can notice

- **Test-driven repair (`/v1/repairs`, the desktop repair action) is now off** unless `REPAIR_TESTS_ENABLED=true`, because it
  runs project code with your own permissions.
- A local chat reply cut off at the length limit now ends as failed, with the partial text kept (it showed as success).
- A task in which a tool call failed or was refused, with no later success for that tool, now ends failed. This includes a
  fifth call over the four-call limit.
- "Where is X" without naming the project no longer grants project tools.

## Left open in the repairs

| ID | Item |
|---|---|
| A1 | A broker crash during verification leaves the patch applied, with a rollback record the undo route refuses (Stop at proposal time was fixed later, `cbbb2a3`) |
| A2 | Facts deleted before the fix may be imported once more; earlier chat turns that mention them stay in history |
| A3 | A bare "fix the", "patch" or "bug" can still start the workspace edit route (which asks before writing) |
| A4 | An approval refused as expired likely ends as cancelled (read from code, not tested) |

## Recorded and not changed

| ID | Item | Why |
|---|---|---|
| A8 | Gateway chat advertises tools it cannot call | needs a measurement of effect on answers first |
| A10 | Memory capture and recall noise | same |
| S10 | Part of a Hermes failure detail can be stored with an error | low; suspected, not reproduced |
| L | A new gateway per question costs most of the latency | reuse would carry tool results between questions |

## Architecture decisions

See "Decisions" in `PHASE7_EXECPLAN.md`. The main alternative rejected: the broker reading files itself, which would be a second
execution path beside Hermes (repository rule 4).
