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
- [ ] Fix blocking defects, tests first
- [ ] Gated broker route: listing, question, per-question gateway, stored labels
- [ ] Desktop UI
- [ ] Question interpretation and operations
- [ ] Live smoke and desktop demonstration
- [ ] Independent reviews of the diff
- [ ] Freeze, comparison once
- [ ] Experience-learning slice (only if gates pass; promotion needs real owner approval, otherwise BLOCKED)
- [ ] Final verification and reports
