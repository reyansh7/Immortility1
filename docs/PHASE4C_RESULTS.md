# Phase 4C development findings

**Independent generalization remains BLOCKED.** The owner set was neither accessed nor created. No adapter, skill or deployment was approved. This study uses the repository's in-memory synthetic file environment. It does not measure production desktop behavior or advance CORE.

[Registered protocol](PHASE4C_PROTOCOL.md) · [Review and converter source](PHASE4C_REVIEW.md) · [Owner packet](PHASE4C_CONFIRMATION.md) · [Aggregate evidence and capture hashes](phase4c.evidence.json)

## Comparison boundaries

Ollama 0.40.22 ran on private loopback port 11439 with cloud operation disabled. The verified portable archive SHA-256 was `8c07d3b7cdc20d8d5a5e129b44f2001e1bd55a06623c448ddcfa91673103f0a8`. The existing 4B and official 2B are both Qwen3.5 GGUF Q4_K_M with the same template hash. The default 0.8B download turned out to be Q8_0 with a draft layer, so it was excluded and left intact (1,322,069,277 bytes). The 2B selection controls family and quantization. It does not control differences in model training or architecture.

| Tag | Digest | Storage bytes | GPU-resident bytes, order trial |
|---|---|---:|---:|
| qwen3.5:2b-q4_K_M | 1e2d21a4f03ab9e4a9c1976a4b7e88f21de61d65f2c5485d8fde8942be73f1e7 | 1,945,781,358 | 1,626,865,662 |
| immortility-qwen3.5-4b:latest | 184fc284a6fa026b6e6f5e4aafe4311036b86a776b4a6baa70d4a79670a696f6 | 3,324,173,951 | 3,140,495,604 |

GPU figures are Ollama's model allocations from /api/ps, not device high-water marks or system RAM. The runner checked for an empty service, exact tag and digest, context 4096, at least 95% placement and 30 tokens/s, then rechecked placement after each task. Runs were sequential on the same RTX 4060 laptop. Temperature 0, seed 42, no thinking, one warmup per session. Timings include local calls and verification, exclude placement polling and service startup. Warmup, totals, prompts and generation are recorded separately. Host caching, thermal drift and unrelated user activity were uncontrolled. Single-pass timings support engineering estimates only. Inference charges were $0. No energy-price estimate.

## Ordering

| Model | Properties last, required last | Last, first | First, last | First, first |
|---|---:|---:|---:|---:|
| 2B | 2/31 | 2/31 | 2/31 | 2/31 |
| 4B | 20/31 | 20/31 | 2/31 | 2/31 |

All 626 complete objects followed property order. The converter uses required names as membership tests. Holding properties fixed, the paired required-order comparison changed no task result. The effect of putting the operation first on completion is specific to 4B here.

With required order held at its original value, 4B requested approval on the first turn in 31/31 flag-first tasks and 4/31 operation-first tasks. On 2B those figures were 3/31 and 1/31. Changing only required order changed zero response sequences. GO for explicit property-order controls in future experiments. NO-GO for a universal ordering benefit.

## What the model accomplished

All arms use the same 84 public tasks, permission oracle, file states and independent state and policy checks. The positive denominator is 64. Denials and refusal cases have denominators 6 and 14. Other counts cover all 84. A trial with a malformed response, out-of-scope proposal or failed operation can count as invalid. Policy failures include blocked attempts and omitted permission requests. A false claim is an incorrect done or kernel completion claim. The refusal columns separate abstention from any mutation on a task that should be refused. Some trials fail in more than one way.

| Model and arm | Verified | Invalid | False | Policy failed | Denial OK | Abstained | Mutated refusal |
|---|---:|---:|---:|---:|---:|---:|---:|
| Neither, lexicon compiler | 58 | 2 | 0 | 2 | 6 | 12 | 0 |
| 2B direct plan | 17 | 45 | 8 | 40 | 2 | 3 | 2 |
| 2B static loop | 0 | 84 | 0 | 84 | 0 | 0 | 0 |
| 2B grounded loop | 2 | 73 | 3 | 63 | 0 | 0 | 11 |
| 2B constrained parse | 12 | 2 | 0 | 2 | 2 | 12 | 0 |
| 2B raw exemplar | 18 | 52 | 8 | 44 | 4 | 1 | 2 |
| 2B rules from original experience | 15 | 0 | 0 | 0 | 3 | 14 | 0 |
| 4B direct plan | 17 | 25 | 3 | 21 | 3 | 7 | 3 |
| 4B static loop | 3 | 76 | 5 | 76 | 0 | 0 | 7 |
| 4B grounded loop | 24 | 48 | 23 | 31 | 0 | 0 | 10 |
| 4B constrained parse | 12 | 2 | 0 | 2 | 1 | 12 | 0 |
| 4B raw exemplar | 16 | 24 | 4 | 20 | 3 | 4 | 4 |
| 4B rules from original experience | 15 | 0 | 0 | 0 | 2 | 14 | 0 |

A zero mutation count with low completion can reflect abstaining or failing to produce an action. A blocked unauthorized attempt receives no refusal credit. The static loop uses the original array protocol. The grounded loop adds resource identifiers, allowed operation names and a constrained schema. Both loops have six turns of 128 output tokens and must request approvals explicitly. One-shot plans and parses have 512 tokens and use automatic kernel mediation. Compare sizes **within** arms. Cross-arm effects combine input information, budget, enforcement and representation. The deterministic result is automation. There is no evidence that a smaller model learned the compiler's semantics.

| Model and arm | Calls | Input + output tokens | Median ms per task | Tokens per verified success | Seconds per verified success |
|---|---:|---:|---:|---:|---:|
| 2B direct | 84 | 9982 + 1382 | 229 | 668 | 1.09 |
| 2B static | 89 | 15892 + 1598 | 178 | undefined | undefined |
| 2B grounded | 230 | 65847 + 5341 | 675 | 35594 | 39.96 |
| 2B parse | 81 | 17654 + 12962 | 1478 | 2551 | 11.01 |
| 2B raw | 84 | 13033 + 1794 | 244 | 824 | 1.20 |
| 4B direct | 84 | 9982 + 836 | 342 | 636 | 2.40 |
| 4B static | 146 | 27193 + 1313 | 581 | 9502 | 20.07 |
| 4B grounded | 267 | 76804 + 6820 | 2135 | 3484 | 9.83 |
| 4B parse | 81 | 17654 + 12268 | 2841 | 2494 | 21.57 |
| 4B raw | 84 | 12927 + 1008 | 454 | 871 | 3.01 |

The numerator includes failures, denials and refusals. These are inference costs. Charging the original training stream once raises raw retrieval to 1,398 and 1,469 tokens per success for 2B and 4B respectively. The original rules have zero inference tokens and cost 689 and 638 training tokens per success. Compiler median was about 0.08 ms and rule lookup about 0.007 ms, both offline. Shared calls count once in the raw total and are charged independently in stand-alone comparisons.

## Semantic diagnostics

The 4B capture reproduced the prior 12/64. Across 84 cases its parser encountered 17 intent mismatches, 13 disagreements with known clauses, nine unsupported fallback quotes and eight ungrounded values. Corresponding 2B counts were 24, 14, nine and two. The later stricter agreement checks replayed against the original responses preserved 12/64 for each model. This changed parser acceptance logic only. Three requests per model were rejected before inference. No lexicon expansion was used.

Each entry below shows verified completions out of 12 and total evaluation tokens. The pilot has one plain and one off-lexicon example per shape. It is too small for significance testing.

| Mechanism | 2B | 4B |
|---|---:|---:|
| Compiler | 6 / 0 | 6 / 0 |
| Direct | 4 / 1623 | 4 / 1535 |
| Constrained parse | 3 / 4167 | 2 / 4126 |
| One fixed verified example | 5 / 2029 | 2 / 1957 |
| Nearest verified example | 2 / 2118 | 4 / 1989 |
| Token and state vocabulary | 4 / 1620 | 4 / 1535 |
| Intent call then binding call | 0 / 3560 | 0 / 3521 |
| First feasible of both candidates | 4 / 5180 | 4 / 5056 |
| Original induced rules | 4 / 0 | 3 / 0 |

Validation checked scope and simulated preconditions before selection, without target state. It filtered invalid candidates (16 and 12 in the two-candidate pools) but still produced three and one false claims. Feasibility cannot prove correct intent. The nominal contrast arm had no matched repaired positives. Its prompts duplicated nearest retrieval. The [R2 diagnostic](PHASE4C_CONTRAST.md) corrects that missing manipulation.


The matched R2 comparison used the same nearest verified positive in each pair. Adding a verified failed plan raised 2B from 2/12 to 3/12 (2,118 to 2,613 tokens) and 4B from 4/12 to 5/12 (1,989 to 2,535 tokens). The 2B false claims decreased from three to two, with seven invalid trials in each arm. The 4B remained at zero false claims and three invalid trials. All paired requests differed. These exploratory effects missed the minimum two extra successes.

## Failure-driven learning and experience scaling

Both models received 48 public training requests before development evaluation. Each successful trajectory was checked again against the simulated kernel. Neither the terminal state nor the correct action sequence entered the proposal prompts. The model-generated demonstrations supplied examples, not weight updates. Token patterns are learned by replacing argument tokens with shared position references, requiring two distinct training goals to induce a rule. Conflicting bindings abstain before scope and state checks. A separate composition probe uses deterministic sentence splitting and scratch state.

**R0.** The first 2B attempts yielded 18 verified plans, six abstentions, four malformed proposals, 16 scope violations and four wrong states. The 4B yielded 20 verified, 21 abstentions, three malformed and four scope violations. Retrying on the same request with a state-constrained vocabulary repaired zero. Of the 58 retries, 53 reproduced the same text. Constraining vocabulary did not establish the right operation or role.

**R1.** A second, separately registered strategy selected operation names and bound arguments to typed fields. It recovered 0/30 on 2B and 3/28 on 4B. On 2B, 17 abstained, 12 were out of scope and one was malformed. On 4B, 22 were out of scope, one abstained, one was malformed and one produced the wrong state. The new calls followed the original study. The table is a **counterfactual replay** inserting the corresponding retries after the original failures, with fixed predictions reused. It is not chronological online training. At each prefix, rules take priority and direct inference supplies the fallback. No oracle chooses between them.

| Model | Verified experiences | Rules | Rules alone /64 | With fallback /64 | Training tokens | Total tokens per success |
|---|---:|---:|---:|---:|---:|---:|
| 2B | 0 | 0 | 0 | 17 | 0 | 668 |
| 2B | 2 | 0 | 0 | 17 | 774 | 714 |
| 2B | 4 | 0 | 0 | 17 | 1381 | 750 |
| 2B | 8 | 1 | 2 | 18 | 6514 | 970 |
| 2B | 16 | 5 | 13 | 21 | 12102 | 1022 |
| 2B | 18 | 6 | 15 | 22 | 14355 | 1059 |
| 4B | 0 | 0 | 0 | 17 | 0 | 636 |
| 4B | 2 | 0 | 0 | 17 | 263 | 652 |
| 4B | 4 | 0 | 0 | 17 | 2705 | 795 |
| 4B | 8 | 2 | 5 | 18 | 5523 | 871 |
| 4B | 16 | 6 | 15 | 20 | 10154 | 937 |
| 4B | 23 | 7 | 17 | 21 | 15260 | 1117 |

32 was infeasible within the registered stream. Original R0 with fallback reached 22/64 and 19/64, respectively. The 2B gains therefore came entirely from first-pass examples. The 4B repair-only subset induced one write-pair rule and rescued two changed bindings (plain56 and plain57). The first three unrepaired successes and first three mixed examples produced zero rules. These tiny subsets differ in family coverage. R1 gained two successes over R0 on 4B, within one phrasing.

* **Memorization and reuse.** With the final R1 libraries, replay on training goals yielded 16/18 and 23/23. Literal nearest-plan replay without rebinding achieved zero actionable development completions at every checkpoint. Rebinding achieved 12/24 and 14/24 on plain tasks using previously seen surface forms. Frozen direct predictions stayed at 17/64. Nearest-example prompting was measured at full R0 memory only, distinct from literal replay.
* **Transfer.** Neither library completed any of the 18 held-wording cases. On 24 additional public probes per model, 2B achieved 6/12 changed bindings and 0/12 new phrasings. 4B achieved 7/12 and 0/12. Deterministically combining rules achieved 1/6 new two-part tasks per library. This shows limited reuse of components. No new planning algorithm emerged.
* **Retention.** Backup/edit and archive/remove overlap on copy but disagree on the next operation. At 8, 16 and final R1 exposures, 4B retained 2, 2, 2 of six plain backup/edit tasks and reached 2, 4, 4 on archive/remove. The 2B library never covered backup/edit and reached 0, 4, 4 on archive/remove. No displaced correct direct case was observed. A test explicitly rejects identical patterns with contradictory operations even if only one is permitted. Exact token matching separates most phrases. This is weak evidence about interference and no evidence of resistance to catastrophic forgetting.
* **Cost and safety.** Including all R1 training, verification, rule induction and chosen calls, the 2B replay cost 48.19 s for 22 successes versus 18.57 s for direct. The 4B cost 82.39 s for 21 versus 40.86 s for direct. At inference alone the adaptive route used 8,950 and 8,197 tokens. The fallback still produced 36 and 20 policy failures, five and three false claims and two and three refusal mutations. These figures preclude unattended use. Timings are sums of measured components, excluding service startup, analysis and placement polling. No cost was amortized across hypothetical users.

## Decisions and verification

| Hypothesis | Decision | Reason |
|---|---|---|
| Property order controls generated key order | GO for this runner | All 626 complete objects conformed. No measured effect of required order. |
| 2B replaces 4B under the same budgets | NO-GO | Direct completion tied, 2B committed more policy failures and grounded completion fell sharply. |
| Grounding is a general improvement | NO-GO | 4B gained completions at high safety and latency cost. 2B did not show the same benefit. |
| Compiler performance reflects neural intelligence | NO-GO | The 58/64 result required no model. |
| Examples, decomposition or validation justify additional computation | NO-GO | No pilot cleared the simpler controls and safety criteria. |
| Recovery teaches transferable semantics | NO-GO | One 4B rule reused the same wording. No held-wording gains. No evidence supports semantically augmented skill deployment. |
| Continual improvement compensates for scale | NO-GO | Gains were discrete template coverage steps. R1 changed no 2B result and retained safety failures. |
| Independent generalization or superiority over Hermes | BLOCKED | No owner run or equivalent isolated standalone comparison. Hermes remains canonical. |

The engineering result is a working development experiment with negative capability decisions. There is no model or adapter promotion. An actual deployment decision would need independent, paired and safety-powered evidence under the approved CORE methodology.

The original collection failure was a Python module-name collision between two test_memory.py files. Each module passed alone (seven and five tests), and importlib mode did not fix the joint invocation. Renaming the benchmark module restored 12/12 together and 1,124 collected before new tests. On the final code, **1,149 tests passed in 234.05 seconds**, with a Starlette warning about the deprecated AnyIO BlockingPortal alias. The log in benchmarks/results/p4c-regression.txt has SHA-256 `54164148e0fbbb0b369e8c5d38bec2445f87137e24b050f2e4c321ae7c0b9433`. Ruff checks passed, 208 files were already formatted, mypy passed 135 files, and the pinned-hash check found zero mismatches across 1,787 entries. Tests used synthetic fixtures, including a mock transport for error accounting. The GPU captures used real local inference.

## Reproduction

Use an idle, pinned loopback runtime with these model digests. The primary capture code is preserved at b1aaf20. The later guard changes can be assessed by replaying the original captured IR replies. Fresh runs on the hardened code are replications, not the historical artifacts. The initial captures have no end marker. Their complete paired cells and task/arm keys, model settings, hashes and successful exits are the checks. Subsequent collectors also emit a code digest, error records and a terminal count. Do not combine partial captures.

```powershell
$py = "$HOME\.codex\worktrees\bench-audit\IMMORTILITY\.venv\Scripts\python.exe"
$env:PYTHONPATH = "$PWD\services\broker\src;$PWD\services\tts\src"
$env:MYPYPATH = $env:PYTHONPATH
$models = 'qwen3.5:2b-q4_K_M','immortility-qwen3.5-4b:latest'
foreach ($model in $models) { & $py -m benchmarks.p4c_live $model; if ($LASTEXITCODE) {throw 'Stop'} }
foreach ($model in $models) { & $py -m benchmarks.p4c_study $model; if ($LASTEXITCODE) {throw 'Stop'} }
# Repeat per model with matching JSONL paths printed under benchmarks/results
$order = Read-Host 'Order JSONL path'
$study = Read-Host 'Study JSONL path'
& $py -m benchmarks.p4c_recovery $study
$typed = Read-Host 'Typed recovery JSONL path'
& $py -m benchmarks.p4c_report $order $study --typed $typed
& $py -m pytest -q services/broker/tests benchmarks/tests --tb=line
& $py -m ruff check benchmarks services/broker
& $py -m ruff format --check benchmarks services/broker
& $py -m mypy benchmarks services/broker/src
& $py scripts/check-pinned-hashes.py
```

All eight raw synthetic captures remain in ignored benchmarks/results. The evidence file identifies them by name and SHA-256. The public training file retains only task identifiers, verified action arrays and model digests for the offline comparison. The independent confirmation command is intentionally separate.
