# Experience, decision changes and cost

**Local effect observed. Research NO-GO for expansion.** The registered 2B ID treatment solved 0/16 against frozen 1/16. The only revision produced 6/16 against frozen literal 2/16. All four gains came from a single retrieved contrast pair and all four involved dropping an extra action. The revised result motivates a hypothesis about stopping behavior. It does not demonstrate independent semantic learning.

## Acquisition before any probe

The models made two distinct choices for each of 16 public training goals. The second excluded the first choice regardless of outcome. No demonstration answer was supplied. The simulator rechecked the choice and its observed outcome. Only compliant completed attempts entered the signed store. Evaluation never updated it.

| Model | Attempts | Verified | Wrong executable | Excluded | Labels flipped in shuffle | Acquisition tokens | Seconds with freeze |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2B | 32 | 10 | 14 | 8 | 12 | 5598 | 5.622 |
| 4B | 32 | 14 | 13 | 5 | 18 | 5582 | 8.216 |

Raw retrieval used one earlier attempt without its outcome. Positive and contrast used the same verified example. Contrast added a wrong executable attempt for that goal. A matched pair was available on every probe. Retrieval used overlap of normalized word sets, replacing entity names with mention positions. Four wordings repeated over four pairs of names in acquisition, so 32 attempts do not represent 32 independent problems. Frozen and treated arms saw the same menus. No signed examples were carried between models.

The standard-library ranker sums signed operation and local role features from frozen labels at each query. The same code with seed-42 permutation preserves label counts. Training-derived ranking scored 2 and 3 against 0 and 0 shuffled, but lexical matching alone scored 2 and 2. The learned ranker caused 15 harmful mutations on each model. This did not justify a hybrid. Raw and positive scored 1 and 0 on 2B and 0 and 0 on 4B. The contrast arm scored 0 and 1. These are original ID results.

## What changed in R1

Holding feedback, visible options and verifier fixed, R1 replaced the opaque answer with a constrained action string. The table lists **all** discordant actionable outcomes on the default 2B menu. Both methods also solved 6 and 14. No frozen wins were lost.

| Probe | Request | Frozen literal | With matched feedback |
|---|---|---|---|
| 4 | Erase milk, preserve tea | delete milk then copy tea milk | delete milk |
| 10 | Rename red to blue | move red blue then delete blue | move red blue |
| 11 | Duplicate red into blue | move red blue then delete blue | copy red blue |
| 15 | Remove draft, leave live untouched | delete draft then move live draft | delete draft |

Frozen 2B returned two operations on **16/16** actionable requests. Contrast returned two on 12 and one on exactly these four. For 10 and 11 it changed the operation correctly on identical resources and menu. It still missed the mirrored deletion on 5 and the required sequence on 7. Direct 2B missed both transfer cases but solved eight overall. The compiler solved five overall, including both 10 and 11. Direct 2B already solved 4 and 15. Every treated 2B success was therefore also solved by direct 2B or the compiler. That union is a diagnostic of complementarity, not an implementable oracle baseline.

A post hoc check of the captured primary example text and R1 request hashes shows 17/24 2B probes retrieved the same mint/lime duplicate example pair, including all four gains. The other seven retrieved one of two pairs. Equal-overlap ties favor earlier examples. R1 did not separately retest positive-only, unrelated demonstrations or shuffled examples in the new format. A difference from the ID controls cannot establish that the negative label or retrieval relevance caused improvement. Shorter plans, example priming and lexical cues remain plausible.

* Within the matched literal comparison 2B gained 25 percentage points across negation, transfer and permission. Harm fell from 15 to 10, policy errors from two to one and appropriate controls rose from two to five. No wrong certification. Including acquisition, tokens per success fell from 3,122 to 2,137 and seconds from 2.556 to 1.728. That clears the numerical within-format screen. Absolute spend increased from 6,244 to 12,824 tokens for the panel.
* The first eight probes favored contrast 2–1 on the original display and 2–0 reordered. The two contrast wins changed from 4 and 6 to 4 and 5. Only one of the four added successes was in the reorder subset. The other three cannot be claimed robust. No trial was repeated to improve the result.
* On 4B literal, 6/16 versus 5/16 falls short of two additional successes. Both arms solved 3/8 reordered. Harm fell from eight to two, with eight excessive abstentions under treatment. Including acquisition, tokens per success were 2,117 versus 1,242 and seconds 2.643 versus 1.731, both above the 1.25× ceiling.
* The best treated selector still lost to direct generation on both models, with harm 10 vs 2 and 2 vs 0. There is no demonstrated advantage over the strongest available decision method. Semantic feasibility and evidence beyond shortcuts were prerequisites for scaling. No chronological, amplification or adaptive policy run followed. There was no training of model weights.

## Cost accounting

Times are seconds. Calls, tokens and seconds cover evaluation only, including the controls for each full arm. Pairwise only covers the first eight. Eval columns divide those costs by verified actionable successes. Loaded columns add one full acquisition and freeze per experience-dependent arm before division, including raw, rank and shuffled. Deterministic evaluation can use zero model tokens. A dash means no successes. Arms are alternative treatments, so adding their loaded costs double-counts the shared acquisition.

| Study | Model | Method | Done | Calls | Tokens | Time | Eval tok/ok | Eval s/ok | Loaded tok/ok | Loaded s/ok |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ID pilot | 2B | compiler | 5/16 | 0 | 0 | 0.014 | 0 | 0.003 | 0.0 | 0.003 |
| ID pilot | 2B | contrast | 0/16 | 24 | 7136 | 4.353 | — | — | — | — |
| ID pilot | 2B | direct | 8/16 | 24 | 2525 | 4.903 | 315.62 | 0.613 | 315.6 | 0.613 |
| ID pilot | 2B | frozen | 1/16 | 24 | 6132 | 4.301 | 6132 | 4.301 | 6132.0 | 4.301 |
| ID pilot | 2B | grounded | 0/16 | 110 | 35638 | 39.412 | — | — | — | — |
| ID pilot | 2B | lexical | 2/16 | 0 | 0 | 0.017 | 0 | 0.009 | 0.0 | 0.009 |
| ID pilot | 2B | pairwise | 0/8 | 140 | 16642 | 19.568 | — | — | — | — |
| ID pilot | 2B | positive | 0/16 | 24 | 6625 | 4.215 | — | — | — | — |
| ID pilot | 2B | rank | 2/16 | 0 | 0 | 0.155 | 0 | 0.077 | 2799.0 | 2.888 |
| ID pilot | 2B | raw | 1/16 | 24 | 6581 | 4.403 | 6581 | 4.403 | 12179.0 | 10.025 |
| ID pilot | 2B | shuffled | 0/16 | 0 | 0 | 0.143 | — | — | — | — |
| ID pilot | 4B | compiler | 5/16 | 0 | 0 | 0.015 | 0 | 0.003 | 0.0 | 0.003 |
| ID pilot | 4B | contrast | 1/16 | 24 | 7072 | 8.962 | 7072 | 8.962 | 12654.0 | 17.177 |
| ID pilot | 4B | direct | 11/16 | 24 | 2424 | 7.224 | 220.36 | 0.657 | 220.4 | 0.657 |
| ID pilot | 4B | frozen | 2/16 | 24 | 6128 | 10.706 | 3064 | 5.353 | 3064.0 | 5.353 |
| ID pilot | 4B | grounded | 7/16 | 75 | 24077 | 54.981 | 3439.57 | 7.854 | 3439.6 | 7.854 |
| ID pilot | 4B | lexical | 2/16 | 0 | 0 | 0.017 | 0 | 0.008 | 0.0 | 0.008 |
| ID pilot | 4B | pairwise | 2/8 | 140 | 16652 | 34.392 | 8326 | 17.196 | 8326.0 | 17.196 |
| ID pilot | 4B | positive | 0/16 | 24 | 6595 | 7.496 | — | — | — | — |
| ID pilot | 4B | rank | 3/16 | 0 | 0 | 0.229 | 0 | 0.076 | 1860.7 | 2.815 |
| ID pilot | 4B | raw | 0/16 | 24 | 6595 | 7.866 | — | — | — | — |
| ID pilot | 4B | shuffled | 0/16 | 0 | 0 | 0.180 | — | — | — | — |
| Literal | 2B | contrast | 6/16 | 24 | 7226 | 4.745 | 1204.33 | 0.791 | 2137.3 | 1.728 |
| Literal | 2B | frozen | 2/16 | 24 | 6244 | 5.112 | 3122 | 2.556 | 3122.0 | 2.556 |
| Literal | 4B | contrast | 6/16 | 24 | 7118 | 7.640 | 1186.33 | 1.273 | 2116.7 | 2.643 |
| Literal | 4B | frozen | 5/16 | 24 | 6212 | 8.653 | 1242.4 | 1.731 | 1242.4 | 1.731 |

The [primary](phase4d.corrected.json) and [R1](phase4d.revision.json) tables include reorder costs, raw counts, by-family errors and per-probe hit IDs. Elapsed times cover recorded decisions including in-call retrieval, scoring and verification. Freeze is measured once with acquisition. R1 reuses those costs without charging new training calls. Fixed setup, R1 memory reconstruction, model warmup and placement probes are outside decision timing. No isolated estimates for each CPU substage or authenticated service charges are inferred.
