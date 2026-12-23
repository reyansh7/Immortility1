# Phase 4C engineering and security review

Research harness only. No change to broker, production control flow, adapter registry or CORE. The independent reviewer first inspected 3900355, then the implementation through the capture revision b1aaf20. Both reviews were static and requested changes. The second pass covered collection and confirmation, before the R1 follow-up. Tests and the analysis below are the implementing engineer's responsibility.

## Field order

The source chain is specific to this runner. [Ollama 0.40.22](https://github.com/ollama/ollama/blob/v0.40.22/llm/llama_server.go#L1777-L1801) forwards the raw format as JSON schema to llama-server and uses a backend-derived grammar when appropriate. Its [build pin](https://github.com/ollama/ollama/blob/v0.40.22/LLAMA_CPP_VERSION) is b13085. The [schema reader](https://github.com/ggml-org/llama.cpp/blob/b13085/common/json-schema.cpp#L148-L164) builds a set of required names and appends properties in iterator order. The [grammar builder](https://github.com/ggml-org/llama.cpp/blob/b13085/common/json-schema-to-grammar.cpp#L728-L789) walks that vector, uses membership to partition it and emits the mandatory sequence in encounter order. The experiment uses all mandatory fields and no additional properties. This conclusion is specific to that conversion path.

Moving the boolean to the front forces its token choice before the operation, file, destination and text. The model still sees the task and instructions. This changes the preceding generated tokens at that decision. It does not change permission policy. For the 4B model, 14/196 calls requested approval when the flag followed the arguments and 62/80 when it came first, pooling both required orders. The 2B counts were 2/180 and 6/170. Later calls depend on earlier actions. These are descriptive rates with stopping bias. They do not identify a psychological explanation or an independent per-call effect. See the paired first-turn analysis in the results.

## Disposition register

The committed [4B report §8.11](PHASE4_EXECUTION_AND_LEARNING_RESULTS.md) groups the findings. These 21 entries reconstruct the subjects from that record. They are not original reviewer ticket IDs.

| # | Disposition | Evidence or limitation |
|---|---|---|
| 1 | Partial | Fallback quote and target/alternate must match the recognized grammar. Arbitrary English conditional scope remains unsupported. |
| 2 | Tightened | Reject combined, empty, deferred, conflicting, out-of-order and unsupported mutating quotes. Only the simple two-clause inversion has a model ordering exception. This is a conservative grammar, not an entailment proof. |
| 3 | Tightened | Case-insensitive IT and ambiguous antecedents tested in both planner and model path. |
| 4 | Tightened | Existing-file create, noncanonical create-as-write, pronoun and filename payloads have regression probes. |
| 5 | Retained | Redirected references fail closed in plan_ir. |
| 6 | Retained | Constant backup names stay protected during composition. |
| 7 | Bounded | Ambiguity uses id, version and digest for honestly constructed contracts. Untrusted in-process objects remain inadmissible as production evidence. |
| 8 | Tightened | Segmentation cap refuses. Empty templates cannot recurse. |
| 9 | Tightened | Positive and negative goals normalized, at least three distinct positives and a disjoint negative. Old exact-string hashes are incompatible. Rebuild disposable development evidence only. |
| 10 | Tightened | Separate grant and full action arities, exact protected scope, decision consistency, ordered transient observations, clean pinned checkout and normalized duplicate/overlap checks. No simulated promotion in the owner command. |
| 11 | Open | Evidence, runnable and approved_by are ordinary Python values. An earlier statement that forged evidence cannot run was too broad. No production trust or automatic activation. |
| 12 | Open | File digest and revision bind integrity. Independent blindness needs owner custody. |
| 13 | Open for historical results | Related task variants invalidate independent-task inference. Report counts here. Owner runner supplies a family bootstrap. |
| 14 | Superseded for this study | Historical parse-only cost omitted fallback. Here no silent fallback is used and adaptive replay charges the live path when chosen. |
| 15 | Open | keep checks existence only. |
| 16 | Open | write may replace. Scope and exact state remain separate checks. |
| 17 | Superseded for this study | No hardcoded verified demonstration flag. Re-execute accepted generated plans on training data. |
| 18 | Retained limitation | Admission after a successful compiler can only restrict coverage. R1 binds slots directly and reports the compiler independently. |
| 19 | Open | Retrieval shares generators and phrasing. Separate held wording from same-form reuse. |
| 20 | Superseded | No credit for nonzero similarity. Score verified state and policy. |
| 21 | Resolved on pinned path | Old manipulation changed only properties. New factorial changes both factors independently. |

Additional findings were a forged complete Files/History marker, an unauthorized proposal scored as a refusal, missing training/demo overlap, unsatisfiable permanent-fault completion, malformed output accounting, lost partial request costs, candidate ambiguity and unchecked state preconditions. Regressions are in test_phase4c.py, test_confirmation.py and test_semantic.py. A malformed response is an invalid trial even if the kernel is untouched. Contrastive context includes an additional positive, so the arm tests a bundle. Raw evidence is local synthetic output. It is untrusted, never executable and never an authorization input.

## Hermes feasibility

[Hermes' integration guide](https://hermesagent.com/docs/developer-guide/programmatic-integration) distinguishes the TUI JSON-RPC gateway, ACP and the API server. Local source inspection found the reviewed 0.23.2 checkout at ae2a81ccc00e9b7c06301523e5bb09608397149c with a gateway environment, the canary 0.23.3 source at caafe5389ae585ef77387a962aee05b1bcf17029, and a separate standalone install with a venv at 04b88a4c0a7fe05ebe3bf053a103a39fe6638f11. This corrects the historical inventory.

* The reviewed [AIAgent constructor](https://github.com/NousResearch/hermes-agent/blob/ae2a81ccc00e9b7c06301523e5bb09608397149c/run_agent.py#L240-L280) supports toolset selection, progress callbacks, bounded iterations, context and memory flags. [Startup](https://github.com/NousResearch/hermes-agent/blob/ae2a81ccc00e9b7c06301523e5bb09608397149c/agent/agent_init.py#L993-L1020) discovers plugins before selecting tools. Memory flags do not disable an explicitly enabled memory toolset. The registry's register and get_definitions are real entry points. Pre-call hooks can veto and post-call hooks observe. Neither substitutes for an independent authorization kernel.
* The existing gateway feeds strict broker capability schemas. Preserve hermes.py isolated_config, native-tool denylist, separate home, no lazy installs, no fallback, broker validation and global cancellation. Generate an ephemeral per-request list of IDs from an authorized outline for project.read.v1. Bind it to session, scope and state version. Resolve inside the broker and revalidate canonical paths at use time. Reject stale IDs. Verify the authorized content digest and observation independently of the model's completion claim.
* Procedure contracts would be inert proposals with version, provenance, preconditions, preserved resources and explicit effect list. Require authenticated owner approval, fresh per-effect permission and independent postconditions before activation. Keep planning and replanning in Hermes. No mutation capability is added here.
* Standalone feasibility is partial. The installed standalone revision differs from the reviewed gateway. No existing hermetic adapter gives it the identical synthetic tool protocol, episode prefix, model template and approval semantics. Starting the normal CLI would introduce plugin, profile and history effects. A fair experiment needs an isolated allowlist-only synthetic registry, denial probes before inference, fresh sessions and the same example order and token limit. No live standalone score or superiority claim.
