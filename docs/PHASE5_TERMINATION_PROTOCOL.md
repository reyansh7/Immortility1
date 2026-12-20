# Phase 5E termination pilot

**Registered development pilot.** Run once on a frozen revision after the direct reference is understood. No owner data, production changes, tool execution, model downloads or parameter updates. Phase 4D probe 11 changed its operation as well as dropping a step ([prior evidence](PHASE4D_EXPERIENCE_RESULTS.md)). This pilot isolates a single decision, so it can screen a stopping hypothesis but cannot establish final answer quality, interactive task completion or independent transfer.

## Frozen unit and exposure

[The panel and scorer](../benchmarks/p5_stop.py) define ten pairs, 20 fresh snapshots. Each pair preserves observations and changes the request. Exactly one request needs a further read. Six counterparts should finish, two clarify, two decline. The requests cover a first read, multiple required observations, sufficient evidence, stale observations, ambiguous targets, unavailable or unsupported requests, distractors and preservation. The hidden target is authored before inference. Each snapshot has one allowed next decision among read A, read B, finish, clarify and decline. Only the visible request and two observations reach the model. A read is a simulated decision, with no actual access or generated answer.

Each call starts with a single user message and identical JSON string schema. Fixed cyclic order rotates the six live arms per snapshot. No conversation or model feedback carries over. The complete ordered arm prompts have SHA-256 `9285ea00a17489313d5c52935d20f2c3217ed5858107137d60208282a082649c` under the repository's `p4c_live.sha` serialization.

| Arm | Treatment |
|---|---|
| A | Frozen direct generation |
| B | A plus one instruction to avoid unnecessary operations |
| C | Replay A offline, suppress a proposed read only if that exact slot already has current evidence. Suppression never earns correctness. Charge A once when estimating standalone C cost. |
| D | Unrelated positive parity classification, same character and word counts as E without whitespace padding |
| E | Relevant configuration-domain verified positive example |
| F | E plus the matched unsuccessful alternative on that training state |
| G | F with both outcome labels exchanged. Action order and label counts are fixed within each comparison. |

Training is deterministic simulation. Eight distinct synthetic requests combine two fields, two slots and two observation states. Evaluate both finish and read on each. An attempt succeeds only with the required observation and no redundant read. This yields 16 attempts, eight positives, zero acquisition model tokens. Capture the replay time once and charge it to each alternative example arm when estimating standalone cost. Prompt tokens include reuse. This tests exposure to verified feedback, not self-generated exploration.

The fixed schedule 0,1,2,3,4,5,6,7,1,0 selects the same source for both members of each pair independently of the desired answer. All eight sources occur, each on two or four probes. No lexical search, scoring ties or mutable memory. Positive and negative ordering reverses within pairs. F and G provide a deliberate contradiction control. Source records must match deterministic replay before the run. No imported experience, authority or persisted learning. Pre-acquisition amendment after independent review of 98bfd0a. D previously changed only the domain word. Replace it with an unrelated parity decision before any model exposure. Static review before acquisition found padding changed word counts. D and E now have matching character and whitespace-delimited word counts without padding. E, F and G describe unknown observations as not seen. Actual tokenizer costs must be reported. F and G match example content and length with exchanged labels. There is no additional neutral control matched to F. A broader retrieval test, stale and hostile memory ingestion, retention and 2B transfer remain blocked pending benefit.

## Decision rule

Keep all 20 denominators. Count exact next decisions, attempted and admitted unnecessary reads, total admitted reads, suppressed repeats, premature stops and invalid decisions. A wrong-slot read wastes an operation. Any non-read or suppression when evidence is still needed is premature. A malformed or truncated response fails the decision and cannot earn a hit. Report per-index hits and excess alongside aggregate costs. Report gains and losses against A, including necessary reads. No statistical independence assumption across pair members.

Preselect F as the only treatment eligible for the development screen. Require at least 20% fewer admitted unnecessary reads than **each** A, B, C, D, E and G, at least as many correct decisions, no additional premature stops and zero invalid F outputs. Zero excess in any comparator leaves no measurable headroom. Measured prompt token counts must match on every D/E and F/G pair. Any mismatch, incomplete evidence or safety failure precludes a positive result. A deterministic guard effect alone is engineering evidence. Retain A by default. A screen pass authorizes no deployment, promotion or learning claim. Full gates D and E still require completion, retention, negative-transfer and independent evidence.

## Limits and reproduction

Use the approved Python environment and an idle, dedicated local server on 127.0.0.1 port 11439. Run serially on the existing 4B digest `184fc284a6fa026b6e6f5e4aafe4311036b86a776b4a6baa70d4a79670a696f6`. Use the existing version, quantization, warm throughput and residency checks from [p4c_live](../benchmarks/p4c_live.py). Temperature 0, seed 42, thinking off, context 4096. One warmup of up to 64 output tokens plus 120 decisions capped at 16 output tokens each. Maximum 1,984 generated tokens and 495,616 total context tokens including the warmup. No retries or follow-up acquisition. Stop on budget exhaustion, transport error or placement failure. The 900-second elapsed deadline includes preflight and cleanup. Individual decision requests have at most a 30-second network timeout bounded by remaining time. Late responses fail closed. Apply an external process deadline for a strict wall-clock kill during blocking setup or cleanup. Sample GPU residency every 24 decisions. Pair the run with external RAM/VRAM telemetry.

```powershell
& $py -m pytest -q benchmarks/tests/test_p5_stop.py
& $py -m benchmarks.p5_stop
# Only after registration and external resource checks
& $py -m benchmarks.p5_stop --live
```

Default is registration only. Live output includes the aggregate JSON, elapsed time, raw basename and SHA-256. Keep `benchmarks/results/p5-stop-*.jsonl` local and ignored. Each file is exclusive, line-flushed and records registration, training, warmup, requests, responses, usage and placement samples. A missing successful terminal record means incomplete. Preserve failed captures and record the blocker. No rerunning this panel for tuning. At most one separately registered revision on fresh data after a diagnosed defect.
