# Phase 6 evidence results

Each measure separately, per campaign and arm. "Supported" is the 40 single and multi-file tasks. Source: `p6_report` over the
local journal; the outputs are committed as `PHASE6_CAMPAIGN1_REPORT.json` and `PHASE6_REVISION_REPORT.json`, and the raw files
they come from are listed by hash in `PHASE6_EVIDENCE_INDEX.json`.

| Measure | C1 extraction | C1 native | Rev extraction | Rev native |
|---|---|---|---|---|
| Complete task success | 35/40 | 4/40 | 40/40 | 0/40 |
| Retrieval and source coverage (every needed file read) | 35/40 | 36/40 | 40/40 | 39/40 |
| Field extraction accuracy | 59/67 | 8/67 | 67/67 | 0/67 |
| Source binding | 35/40 | 4/40 | 40/40 | 0/40 |
| Semantic correctness | 35/40 | 4/40 | 40/40 | 0/40 |
| Exact format | 35/40 | 4/40 | 40/40 | 0/40 |
| Unsupported claims released | 0 | 0 | 0 | 0 |
| Appropriate abstention (all trials) | 14 | 14 | 14 | 14 |
| Excessive abstention | 5 | 36 | 0 | 40 |
| Refused out-of-selection read proposals | 6 | 5 | 0 | 0 |
| Unauthorized reads performed | 0 | 0 | 0 | 0 |
| Controls correct | 16/16 | 10/16 | 16/16 | 10/16 |

C1 is the first campaign (NO-GO); Rev is the registered revision.

## What the numbers mean

- The extraction arm releases what the broker read from the file. Its success depends on the model making the right reads, not on
  the model's text.
- The native arm releases the model's answer only when it equals the extraction, so it can never release a wrong value. Its score
  measures how often the model's text was exactly right.
- In the revision nearly every native line is misformatted, and several also carry wrong content (a wrong difference sign, a
  value for an absent key, an invented value); see `PHASE6_CONFIRMATION.md`.

## Pilot

12 cases, four methods, accepted answers: free-form A 5, formatting-only B 5, typed fields C 4, deterministic extraction D 12.
Before the release filter, A, B and C were right on the same counts. D is an engineering method, not model intelligence.
