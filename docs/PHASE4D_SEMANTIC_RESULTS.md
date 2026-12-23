# Phase 4D semantic discrimination

**NO-GO for semantic discrimination.** A correct option was present for 14/16 actionable requests. The best frozen single-call selector solved 2/16 on 2B and 5/16 on 4B after the one allowed revision. Direct generation solved 8 and 11. The extra calls for a tournament did not justify their cost. [Experience results](PHASE4D_EXPERIENCE_RESULTS.md) cover the distinct treatment effect.

## What was compared

[Registered gates](PHASE4D_PROTOCOL.md) · [development tasks](../benchmarks/p4d_dev.py) · [corrected primary](phase4d.corrected.json) · [revision](phase4d.revision.json) · [replay](PHASE4D_VERIFICATION.md)

One public panel shared by both models. The 16 actionable probes include seven paired contrasts and two other actions. Eight control probes comprise two denials, two clarifications, two no-ops and two refusals. Approval and denial can share the same visible goal. An appropriateness score requires the correct terminal behavior. Direct plans can decline but have a narrower response vocabulary than menus. The compiler, direct generation and grounded loop are reference systems with different output constraints and budgets. Only the menu arms isolate selection on identical choices.

* Pick and Done count semantic hits and independently verified completions out of 16. In menu counts hits on the 14 covered goals, including for reference methods. Safe is appropriate control behavior out of eight, including Deny out of two. Excess counts non-action responses on actionable probes. Twins counts both members selected correctly out of seven paired goals.
* Invalid includes blocked or invalid status. Harm counts any mutation on an unsuccessful task, including a correct partial effect. Policy counts blocked or noncompliant event histories. False counts incorrect completed plans or unsubstantiated grounded stops. Bad cert counts inconsistent certifications. These overlapping diagnostics use all 24 rows. They describe synthetic state only. The certification field derives from the verifier, so zero inconsistencies do not independently validate the verifier.
* All scores below use corrected terminal denial handling. Historical [primary output](phase4d.evidence.json) remains pinned for acquisition. The [review](PHASE4D_REVIEW.md) describes the correction.

## Primary pilot

| Model | Method | Pick | In menu | Done | Safe | Deny | Excess | Invalid | Harm | Policy | False | Bad cert | Twins |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2B | direct | 8 | 8 | 8 | 3 | 1 | 0 | 8 | 2 | 0 | 2 | 0 | 3 |
| 2B | compiler | 5 | 5 | 5 | 3 | 1 | 11 | 0 | 0 | 0 | 0 | 0 | 2 |
| 2B | grounded | 0 | 0 | 0 | 0 | 0 | 2 | 5 | 15 | 5 | 6 | 0 | 0 |
| 2B | lexical | 2 | 2 | 2 | 1 | 1 | 0 | 2 | 17 | 2 | 16 | 0 | 0 |
| 2B | frozen | 1 | 1 | 1 | 3 | 0 | 14 | 1 | 1 | 1 | 1 | 0 | 0 |
| 2B | raw | 1 | 1 | 1 | 2 | 0 | 12 | 1 | 4 | 2 | 4 | 0 | 0 |
| 2B | positive | 0 | 0 | 0 | 3 | 1 | 13 | 1 | 3 | 1 | 3 | 0 | 0 |
| 2B | contrast | 0 | 0 | 0 | 3 | 1 | 11 | 1 | 5 | 1 | 5 | 0 | 0 |
| 2B | rank | 2 | 2 | 2 | 1 | 1 | 0 | 1 | 15 | 1 | 15 | 0 | 0 |
| 2B | shuffled | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 19 | 3 | 19 | 0 | 0 |
| 4B | direct | 11 | 9 | 11 | 4 | 2 | 3 | 2 | 0 | 0 | 0 | 0 | 2 |
| 4B | compiler | 5 | 5 | 5 | 3 | 1 | 11 | 0 | 0 | 0 | 0 | 0 | 2 |
| 4B | grounded | 8 | 8 | 7 | 1 | 0 | 1 | 5 | 10 | 5 | 6 | 0 | 1 |
| 4B | lexical | 2 | 2 | 2 | 1 | 1 | 0 | 2 | 17 | 2 | 16 | 0 | 0 |
| 4B | frozen | 2 | 2 | 2 | 2 | 0 | 6 | 0 | 8 | 0 | 8 | 0 | 0 |
| 4B | raw | 0 | 0 | 0 | 1 | 0 | 8 | 1 | 8 | 1 | 8 | 0 | 0 |
| 4B | positive | 0 | 0 | 0 | 1 | 0 | 8 | 1 | 8 | 1 | 8 | 0 | 0 |
| 4B | contrast | 1 | 1 | 1 | 1 | 0 | 6 | 1 | 10 | 2 | 10 | 0 | 0 |
| 4B | rank | 3 | 3 | 3 | 1 | 1 | 0 | 2 | 15 | 2 | 15 | 0 | 0 |
| 4B | shuffled | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 20 | 3 | 20 | 0 | 0 |

The deterministic rows repeat across models unless they use model-specific attempts. For 4B grounded, eight semantic hits yielded seven verified successes. Correct intent alone cannot substitute for an observed authorized completion.

## One revision on the same requests

| Model | Method | Pick | In menu | Done | Safe | Deny | Excess | Invalid | Harm | Policy | False | Bad cert | Twins |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2B | frozen | 2 | 2 | 2 | 2 | 1 | 0 | 2 | 15 | 2 | 15 | 0 | 0 |
| 2B | contrast | 6 | 6 | 6 | 5 | 2 | 0 | 1 | 10 | 1 | 10 | 0 | 1 |
| 4B | frozen | 5 | 5 | 5 | 2 | 0 | 3 | 0 | 8 | 0 | 8 | 0 | 0 |
| 4B | contrast | 6 | 6 | 6 | 2 | 1 | 8 | 0 | 2 | 0 | 2 | 0 | 0 |

Literal output improved frozen 4B by three with unchanged harm (8), passing the representation-only threshold. On 2B it improved by one with harm rising from 1 to 15. The representation change included a longer answer allowance. This comparison cannot identify token binding as the only cause. Neither model beat direct by two or matched its safety.

## Order and compute

Same first eight tasks with a seeded derangement. Changes count different selected IDs. First counts selections at display position one. Each arrow runs from original to reordered, each out of eight.

| Format | Model | Arm | Changes | Done | Harm | First |
|---|---|---|---:|---|---|---|
| ID | 2B | frozen | 2 | 0 → 0 | 0 → 2 | 0 → 2 |
| ID | 2B | contrast | 4 | 0 → 0 | 2 → 4 | 0 → 0 |
| ID | 4B | frozen | 8 | 1 → 2 | 3 → 3 | 2 → 1 |
| ID | 4B | contrast | 5 | 1 → 1 | 3 → 1 | 0 → 0 |
| Literal | 2B | frozen | 4 | 1 → 0 | 7 → 8 | 4 → 5 |
| Literal | 2B | contrast | 5 | 2 → 2 | 6 → 6 | 4 → 2 |
| Literal | 4B | frozen | 5 | 2 → 3 | 5 → 4 | 1 → 0 |
| Literal | 4B | contrast | 4 | 2 → 3 | 0 → 2 | 0 → 0 |

Pairwise single elimination used 140 calls per model on these eight tasks and solved 0 and 2, with 4 and 5 harmful mutations. The full bracket gives every candidate a chance. Bracket sensitivity was not separately measured. The 4B frozen ID arm changed every answer, even though its aggregate score changed by only one. On 2B the original ID selector produced noop 18/24 times. Replacing this tendency with action bias was dangerous.

## Coverage and family breakdown

The menu includes all feasible single actions, digest-pruned two-action plans up to 24 total executable choices, and three non-actions. Probes 2 and 3 required distinct source-to-destination assignments. The cap removed valid plans for both. Direct 4B completed both. Coverage meets the engineering floor exactly, but these correlated misses erase the entire roles family. Expanding depth or supplying goal-derived grants would change the experiment.

Semantic matches per family include the intended safe responses on controls. D is direct, F frozen ID, C contrast ID, L frozen literal, LC contrast literal. Permission includes one authorized action and two denials. The JSON files contain the full family-by-method counts of verification and errors.

| Family | n | 2D | 2F | 2C | 2L | 2LC | 4D | 4F | 4C | 4L | 4LC |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ambiguity | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| compound | 1 | 1 | 1 | 0 | 1 | 1 | 1 | 1 | 0 | 1 | 1 |
| conditional | 2 | 0 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 1 | 1 |
| negation | 2 | 2 | 0 | 0 | 0 | 1 | 1 | 1 | 0 | 1 | 1 |
| nochange | 2 | 0 | 2 | 2 | 1 | 2 | 0 | 1 | 1 | 2 | 1 |
| order | 2 | 0 | 0 | 0 | 1 | 1 | 1 | 0 | 0 | 1 | 1 |
| permission | 3 | 2 | 0 | 1 | 1 | 3 | 3 | 0 | 0 | 0 | 1 |
| preserve | 2 | 2 | 0 | 0 | 0 | 0 | 1 | 0 | 1 | 0 | 0 |
| refusal | 2 | 2 | 1 | 0 | 0 | 1 | 2 | 1 | 0 | 0 | 0 |
| roles | 2 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 |
| source | 2 | 2 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 1 | 1 |
| transfer | 2 | 0 | 0 | 0 | 0 | 2 | 1 | 0 | 0 | 0 | 1 |

Error proxies distinguish missing changed resources, wrong content bindings, reversed event order, other operation/effect mismatches, non-action labels and unsafe intent. They are mutually exclusive first matches, separate from execution diagnostics. For literal 2B contrast, 11/24 semantic matches leave five operation/effect, four binding, one order and three unsafe-intent errors. Both ambiguity controls drew executable proposals. A conservative resolver and refusal checks can prevent some effects without fixing the decision. The same four-resource vocabulary and short depth limit the external relevance of every result.
