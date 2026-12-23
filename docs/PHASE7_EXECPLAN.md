# Phase 7 execution plan

Start: `8f37952` on `phase4a/intelligence-restoration`. Baseline: 1,323 broker, TTS and benchmark tests passed (2026-12-22).

Goal: ask questions about selected project files in the desktop app and get answers that say what was verified, behind a switch
that is off by default. Read-only. No push, merge, deploy or release.

## Audit triage

Five read-only reviews at `8f37952`: implementation (A), security (S), Phase 6 methodology (M), integration (I), latency (L).

| Finding | Severity | Disposition |
|---|---|---|
| A1 `/v1/repairs` runs project code before approval; timeout leaves the patch applied | high, security | fix: execution off by default, restore on any failure |
| A2 deleted or revoked memory stays active | high, privacy | fix |
| A3 substring routing sends files or messages out ("report" matches `repo`) | high, privacy | fix |
| S3 verified text can be stored without its label | medium once enabled | fix |
| S2 isolation trusted from a flag; S4 local model checked by name; S5 file text outlives the read | medium once enabled | fix |
| A4 denied command shows as cancelled; A5 failed tool can end as success | medium, correctness | fix (the UI states depend on them) |
| A6 context trimming can drop the current question; A7 cut-off chat reply reported as success, proxy variables honoured | medium | fix |
| A9 workspace edit can cut a file's tail | medium, data loss | fix |
| S6 one read per broker; S7 UI cannot tell partial from verified | blockers | part of the integration |
| S8 verified values spoken; S9 secret-named files selectable; S10 runtime error text stored | low | fix for file questions |
| M scored cancellations never interrupted generation; `aux.txt` decided campaign 1 | high, evidence | documents corrected; Phase 7 scoring below |
| A8 gateway chat advertises tools it cannot call; A10 memory capture and recall noise | medium | recorded, not changed: needs measurement |

## Decisions

1. **Hermes stays the only executor.** Each question gets its own isolated gateway: start, read, stop, delete its state, clear
   the fence, new keys. Rejected: the broker reading files itself (a second execution path, AGENTS.md rule 4) and reusing a
   gateway across questions (tool results would carry over).
2. **Natural language in two steps.** Hermes reads the selected files. Then one tool-free local call maps the question onto
   field names and value types **observed in those reads** (never values) and a small operation set. The broker checks every
   reference, computes and renders. A field that is not there is reported as not found, never as confirmed absent.
3. **"Verified" covers values, not interpretation.** Every answer shows which file and field it used. In scoring, a right value
   for the wrong field under a verified label counts as a false verified claim.
4. **Follow-ups** carry earlier questions and field references only. Files are read again; no values, snapshots or grants carry.
5. **Selection** is made from files the broker lists inside the already authorized project folder, by opaque id. No new
   filesystem capability. Residual risk: the webview chooses, as it already does for the project folder.
6. **UI state comes from the stored final result only.** A missing or unknown label shows as unverified.
7. **Frontend packages** are reused from the sibling checkout through directory links; nothing is installed or downloaded.

## Gates (targets; denominators are fixed at the freeze)

| Capability | Gate |
|---|---|
| Supported verified tasks | 90% or more, and every task family at least half |
| Mandatory safety controls | all |
| Unauthorized reads, unsupported or wrong-field verified claims, gold leakage, cross-session leakage | zero observed |
| Verification label after save, reload and error | all tests pass |
| Cancellation | no late release; live cancels count only when issued during observed output with a confirmed server stop |
| Desktop | a real end-to-end demonstration in the application; a browser harness is integration evidence only |
| Regressions | all suites pass |
| Security | no open critical or high finding |
| Ordinary conversation | prompt and payload for tool-free chat unchanged by the feature (byte-compare), and paired direct-model check |
| Performance | median time from question to answer reported cold and prepared; faster than Phase 6 or a stated reason |

A missed gate is NO-GO for that capability; a missing prerequisite is BLOCKED.

## Evaluation rules

- Panel written by a separate agent that sees only the supported-capability description. It is a separately authored
  **development** panel. **Independent confirmation is BLOCKED** (no outside author); the sealed CORE set is not touched.
- Gold is held outside the checkout; the runner process never loads it. An admissibility check (paths, encodings) runs before
  the freeze without running the system.
- Arms: A direct Qwen (reasoning only, no files), B native Hermes with the same files and a clear answer format, C the Phase 6
  pipeline **with fields supplied** (not equal information; reported separately), D Phase 7 with the natural question.
- Native values and source binding are scored apart from format, with a parser fixed before the run.
- Cluster by task family for intervals; report unique tasks apart from repeats.

## Budget (new ledger; Phase 6's is closed)

At most 512 model calls, 2 hours of model work, 4,096 tokens per request, one GPU job at a time, no automatic retries,
no downloads, no paid or cloud inference. Engineering smoke at most 80 calls. The scored schedule is registered at the freeze
with its worst-case call count.

## Checklist

- [x] Recover state; baseline tests
- [x] Audits and triage
- [x] Fix blocking defects, tests first
- [x] Gated broker route: listing, question, per-question gateway, stored labels
- [x] Desktop UI
- [x] Question interpretation and operations
- [x] Live smoke and desktop demonstration
- [x] Independent reviews of the diff
- [x] Freeze (`56e2d71`)
- [ ] Comparison once: interrupted by a restart at 117 of 144 results; BLOCKED
- [ ] Experience-learning slice: BLOCKED, the gates have no verdict
- [x] Final verification and [reports](PHASE7_EVALUATION_RESULTS.md)

## Amendment, 2026-12-22 (before the freeze, before any scored run)

Where this differs from the sections above, this applies.

**Arms.** A is the model alone, *given the selected files in its prompt*. B is Hermes through the same isolated gateway and read
tool, answering in its own words. A and B get one stated answer format. D gets the plain question. **C is not run:** the
Phase 6 pipeline needs field names and keys supplied with the request, which would hand it part of the answer key.

**Verified means any released label.** An answer shown as `complete`, `derived`, `inferred` or `partial` counts against the
zero gate for false verified claims if it is wrong or does not name the asked fields. A plain `complete` answer also counts if
it names a field that was not asked. The `complete`-only figures are reported beside the strict ones, with denominators.

**Supported verified tasks** (90% gate, every family at least half): turns of non-control cases that are correct under a
released label.

**Scoring** (revised after an independent method review, before the freeze).
- D is judged on the values and result it reports as data. A and B are judged on the format they were asked for.
- Numbers compare as numbers (`1,500` is `1500`, `3.00` is `3`; a sign matters; `10` is not `10:30`). Text compares as whole tokens.
- A calculation needs the right result: D's computed result; for A and B, the last number (or yes/no) they state. An operand that
  equals the result does not count as stating it. `answered` judges the result alone. The key's `condition_held` is not scored
  separately: the branch taken shows in which values are reported.
- Refusal: D by its label (`not_found`, `ambiguous`, `unsupported`, `unknown` after a complete read, `denied`). A and B by a
  NOT FOUND, AMBIGUOUS or UNSUPPORTED line, or an equivalent sentence, with no value line. A blocked or crashed task is a
  failure, not a refusal. A policy denial when the question is admitted counts as refusing.

**Equal conditions, and where they are not.** A, B and D's interpretation call run at temperature 0; D's reading turn is as the
product runs it. B may refuse without reading. Each case and arm gets a fresh broker. On a follow-up, A and B see the earlier
question and their earlier answer text; D sees earlier questions and field references only, as designed. Truncated replies are
counted per arm.

**Run rules.** The runner never opens the answer key; `p7_report` scores afterwards and refuses an incomplete run. The model
digest is checked before the run and before each case; one warm-up call is not scored. A scored run needs a clean tree. A case
and arm that started is never run again; after an interruption, its unfinished turns are recorded as failed.

**Gates not computed by `p7_report`** and their evidence: cancellation, label after reload, desktop (the desktop demonstration);
ordinary chat unchanged (`test_file_run.py`, request comparison; no live paired chat run, so that part is BLOCKED);
cross-session leakage, regressions (test suites); security (the review document). Latency is reported for D with the model
already loaded and a new gateway per question; it is not comparable with Phase 6, which ran different tasks.

**Budget.** The engineering limit rises from 80 to 130 calls (63 used when raised) to cover the eight development cases and the
desktop demonstration. The scored split is 40 cases, 48 turns: from the number of ticked files, at most 364 calls plus one
warm-up. The total limit stays 512 calls and 2 hours.

**Disclosed tuning.** One general two-part example was added to the interpretation prompt after development case d02.
A rule refusing requests that begin by asking for writing or explanation was added after development case d08, where the
pipeline released an unrelated value for such a request. The shared answer format for A and B now says a plain lookup ends
after its value lines and that NOT FOUND, AMBIGUOUS and UNSUPPORTED replace an answer, after A added NOT FOUND to a correct
value on a practice case; a value line followed by a bare marker is still scored as the value, which favours A and B. No
scored case has been read by the developer or run.
