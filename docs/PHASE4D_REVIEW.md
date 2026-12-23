# Phase 4D review and decision register

The [architecture](PHASE4D_ARCHITECTURE.md), [failure analysis](PHASE4D_FAILURE_ANALYSIS.md) and [protocol](PHASE4D_PROTOCOL.md) precede implementation. The protocol history separates the one follow-up from the primary test. These are development decisions under local engineering thresholds. The same author controlled the tasks, implementation and analysis.

| Decision | Verdict | Evidence and limit |
|---|---|---|
| Semantic discrimination | NO-GO | Best frozen menu 2/16 and 5/16, versus direct 8 and 11. |
| Candidate generation | GO | 14/16 at the fixed coverage floor, only for the closed simulator. Both binding contrasts in the roles family missed. |
| Experience-conditioned ranking | NO-GO | Primary 2B 0 vs 1. R1 6 vs 2 is promising but still below direct, with 10 harmful executions. No literal-format label control. |
| Held-wording transfer | NO-GO | Primary treatment failed. One revised within-panel gain spans three families, but every gain shortened a two-step proposal and only one was in the order test. Independent generalization is blocked. |
| Continual learning | BLOCKED | Semantic feasibility failed. Acquisition was offline and frozen. |
| Small-model amplification | BLOCKED | No scaling gate. Equal 6/16 R1 treated counts mask very different harm and cost. |
| Hermes integration | BLOCKED | Scripted broker reads verified. No attested live Hermes plan, relay and answer path for bound references. |
| Standalone Hermes comparison | BLOCKED | Registry, effective sampling, initialization, permission and learning parity unverified. |
| Production readiness | NO-GO | Unsafe proposals, order sensitivity, incomplete domain and no independent confirmation. |

[Semantics](PHASE4D_SEMANTIC_RESULTS.md) · [Experience](PHASE4D_EXPERIENCE_RESULTS.md) · [Broker and Hermes](PHASE4D_HERMES_INTEGRATION.md) · [Independent protocol](PHASE4D_CONFIRMATION.md) · [Verification](PHASE4D_VERIFICATION.md)

## Independent reviews and dispositions

* Methods review identified how a narrow authorization scope or incidental read prerequisite could reveal the target. Candidate construction receives only the public view. The pilot includes broad competing actions, identical visible inputs across different approval states, paired opposite goals, a shuffled label control and deranged displays. Generated resource names still simplify identification. Delexicalized split checks cannot eliminate conceptual overlap.
* Implementation review identified mistaken refusal credit and potential certification using a new simulation. Retain the raw grounded proposal and use its actual executed trace and final state digest. Preserve untouched resources at every prefix. Reject forged or repeated acquisition records and recompute labels before query use. Keep unlabelled retrieval separate from the signed store. Neither the simulator nor these checks establish real desktop safety.
* Security review identified missing workflow, session, manifest, expiry, approved step, stale reference and answer checks in the read experiment. The probe now enters via workflow submission, validates the precise step and grants, and checks the resulting evidence and answer. Negative tests cover manifest drift, forged evidence, foreign and expired references, traversal, in-flight cancellation and version changes. See the [broker tests](../benchmarks/tests/test_p4d_broker.py). The fixture exercises no production privilege expansion.
* A final independent static review found that task or workflow cancellation could bypass the probe's settings-only recheck. Both statuses must now be running before issue and after invoke. Four timing/state combinations reproduced failures before the fix and pass afterward. A post-dispatch cancellation discards evidence. It cannot undo a read that has already occurred.
* That review also caught the denied-request terminal mismatch and limitations of replay authentication. Corrected scoring and hash pinning are described below. Reviewers advised on engineering and methods. They did not independently validate model outputs, blind the data or certify the final patch. No private evaluation data was used.

## Historical correction

The sandbox policy checker requires the denied request to be followed by exactly one terminal done event. The plan executor used to return immediately. A new test reproduced the erroneous policy failure on a proper denial. The executor now emits the required non-mutating terminal step. The policy checker is unchanged. A wrong plan that happens to encounter a denial still fails the appropriateness test.

[Offline replay](../benchmarks/p4d_audit.py) accepts the historical denial only if its fields match the old trace exactly after the known terminal difference is accounted for. The historical files are unchanged. Of 24 primary and seven R1 plan denials, 11 and four respectively were correct proposals. Policy failures fell by 24 and seven, appropriate outcomes rose by 11 and four. No model decision, actionable completion, training label or mutation changed. The independent grounded loop kept its original event history. This correction confers no intelligence gain.

Replay requires pinned raw file bytes, complete counts, model settings, the acquisition document digest with normalized line endings, actual acquisition IDs, request hashes, token presence, finite nonnegative times and a constant reported freeze time. Captures predate these local pins. A digest detects subsequent drift. It cannot authenticate the original provider, elapsed time or absence of concurrent user activity. Costs remain observational.

## Scope of the stop

Keep Hermes canonical, leave broker settings and the CORE methodology untouched, and keep the [confirmation packet](PHASE4D_CONFIRMATION.md) under independent custody. No owner panel was created or opened. No hybrid ranker, second revision, training, deployment or live comparison was authorized by these results. A future study would need independent words and task families, controls for example content and plan length, and matched permissions. The present panel is exhausted for that purpose.
