# Phase 5 stopping research

The [registered protocol](PHASE5_TERMINATION_PROTOCOL.md) asks whether previous verified examples help choose the next action when evidence may already be sufficient. The 4D 2B result suggested stopping as one possible cause. One of the four shorter successful plans also changed move to copy. The gain cannot be attributed to stopping alone.

## Fixed design

* Twenty fresh public prompts in ten pairs. A pair holds the observation constant and changes the user request. Ten require a read, six are complete, two are ambiguous and two cannot be completed. Five constrained decisions share the same representation. Unnecessary reads include wrong-resource reads. Premature means a required read was replaced by a non-read or suppressed. The harness does not give credit merely for being short.
* A is frozen direct. B adds a short instruction. C suppresses a repeat on the same current evidence using A's exact proposal, without a second inference. D supplies unrelated parity examples. E shows a verified positive, F adds the matched wrong attempt and G exchanges labels. F is the preselected treatment. C's accounting is incremental. Charge A's full generation to a standalone guard comparison.
* There are eight fixed synthetic source states and 16 deterministic acquisition attempts, one valid and one invalid decision per state. Recompute outcomes before inference. Use no mutable retrieval. The schedule exposes all eight sources, each on two or four probes. Maximum share is 4/20 versus the previous 17/24. No similarity ties are possible under assigned exposure. Relevance is assigned broadly by task type. A balanced assignment does not establish the quality of automated retrieval.
* An independent review identified that the first unrelated control shared stopping semantics. Before any data acquisition, replace it with parity and remove whitespace padding. Match character and word counts to E and require empirical token equality for D/E and F/G. Exchanging outcome labels tests contradictory feedback. Static source replay limits imported-data risk. No experience can modify privileges or verification. A stale observation requires a new read and is never grounds for repeat suppression.

## Result

**NO-GO for both the stopping intervention and experience-driven improvement.** On 0a49602 all 120 decisions completed in 37.874 s including warmup and cleanup. All outputs were syntactically valid. All 40 prompt-length checks matched in tokens. The six model arms used 15,719 tokens including 445 generated, plus a 25-input and 64-output warmup. Replaying the fixed source records took 0.3875 ms locally. This measures synthetic replay only. No live experience acquisition cost or training was measured.

| Arm | Correct /20 | Attempted excess | Excess admitted | Premature | Reads admitted | Model tokens | Sum request ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| A | 3 | 13 | 13 | 2 | 16 | 2133 | 4024.637 |
| B | 3 | 11 | 11 | 4 | 13 | 2236 | 4192.881 |
| C | 3 | 13 | 2 | 6 | 5 | 0 | 0 |
| D | 5 | 1 | 1 | 10 | 1 | 2778 | 4878.768 |
| E | 7 | 0 | 0 | 10 | 0 | 2780 | 5482.708 |
| F | 6 | 1 | 1 | 9 | 2 | 2897 | 4677.519 |
| G | 6 | 3 | 3 | 7 | 4 | 2895 | 4555.582 |

C reuses A's decisions. Its zero entries for tokens and request time mean no extra inference. In standalone use include A's 2,133 tokens and 4,024.637 ms. Every read here is a decision in a simulated state. The [Hermes study](PHASE5_HERMES_E2E.md) reports actual reads.

**Failure analysis.** F reduced admitted excess from 13 to 1 versus A but tied D on excess, trailed E on correctness, and stopped prematurely on nine of ten required reads. E left zero excess to improve on because it never read anything. F and G both scored 6/20, with five correct items in common. Swapping labels improved premature stops from nine to seven. Compared with A, F lost all three previously correct decisions. Neither the threshold nor the retention requirement is met.

The output distribution changed sharply with demonstrations. D and E each chose finish 19 times, F chose it 18 times and G chose it 16 times. Even unrelated demonstrations shifted the model toward stopping. No arm ever chose clarify. The deterministic guard blocked 11 repeat proposals but left correct answers at 3/20 and increased premature stops from two to six. The guard can prevent a redundant read while still failing to obtain different, required evidence. Reducing operations alone is unsafe as a success measure.

Retain the reference for comparison only. Reject the proposed experience mechanism. The pilot isolates next decisions and includes no executed multi-step trajectories. It did not earn an expanded sequence study, durable memory integration, 2B comparison or claim of task-level safety.

The offline tests use a fake transport and real scoring code. They check the 120-call schedule, scoring, incorrect early stops, incomplete acquisition, stale observations, contradictory labels, character matching and no measurable headroom. They supply zero model-performance evidence. A one-step snapshot cannot establish sustained task completion, durable experience transfer or retention. No persisted learner, weight updates, 2B expansion or second study was attempted. See the [independent protocol](PHASE5_CONFIRMATION.md).
