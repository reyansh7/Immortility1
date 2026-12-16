# Phase 3 intelligence

## Live local development panel

Use the virtual environment and pinned local model on 127.0.0.1:11434 with no other loaded models or gateway listener. Run separately in sequence.

~~~powershell
python -m benchmarks.experiment long
python -m benchmarks.experiment panel
python -m benchmarks.panel_report benchmarks/results/p3-panel-0wqj8ij5
python -m benchmarks.experiment sandbox
~~~

Use the new printed folder name to analyze a fresh panel. The historical 50-prompt results remain 31 direct, 21 Hermes and 14 broker. Here the first probe per category is repeated three times. Route order rotates and protocol order alternates. There are ten distinct prompts. The model digest was 184fc284a6fa026b6e6f5e4aafe4311036b86a776b4a6baa70d4a79670a696f6, Q4_K_M, 4096 context and 3140495604 model VRAM bytes. Both panels used the same template. Placement hashes raw template bytes and the experiment hashes its JSON representation.

Protocol A replaces eligible tool-free requests after admission in an isolated process. It sends a single user message, no system message, temperature zero, seed 42, thinking off, max 64 and identical default stops. All 30 post-fix groups had identical wire hashes and matching reply hashes across the three routes. Protocol B retains native prompts, sampling, polling and budgets. Direct /api/chat allows 128 output tokens, broker chat 500, Hermes up to 2048 subject to remaining context. Fresh sessions, no tool grants or personal memories. Hermes ran through the broker gateway, so standalone upstream Hermes remains unmeasured.

|protocol and route|exact /30|median ms|paired mean ms vs direct, 95% bootstrap|paired exact change, percentage points|
|---|---:|---:|---|---|
|A direct|12|130|reference|reference|
|A broker|12|465|328 [292,357]|0 [0,0]|
|A Hermes|12|518|554 [389,828]|0 [0,0]|
|B direct|12|151|reference|reference|
|B broker|3|602|496 [416,578]|−30 [−57,−7]|
|B Hermes|14|727|575 [530,619]|+7 [−20,+30]|

Differences average the three repeats per probe and resample ten probes 2000 times. These descriptive intervals do not support a population ranking. The first panel p3-panel-pw1q0bjw had six Hermes usage overruns and native exact counts 12/5/15 (direct/broker/Hermes). The repeat p3-panel-0wqj8ij5 had zero adapter errors. Failed requests stay in the denominator. One native broker miss met the secondary punctuation rule. Other misses remain unclassified unless supported by independent evidence. Prompt component counts are bytes, with total tokens where provided. Adapter timing includes polling and usage collection. Host activity outside this project was uncontrolled.

## Context and accounting

The five original long probes were replayed before (p3-long-fa6sdr4q) and after (p3-long-g9g769xt). Four Hermes responses reached HTTP 200 and normal stops before settlement failed. For long.head, 3254 prompt tokens exceeded 2570 reserved. Direct chat reserved 1200 regardless of input and swallowed settlement errors. The local estimator now assumes three tokens per eight bytes plus template and schema allowances. Settlement still enforces the reservation. Direct chat plans the fitted messages before reservation and propagates errors. The estimator is heuristic.

The oversized middle case previously sent only the final 240 characters through broker chat. The broker and Hermes now report context_limit before sending. The direct 4K provider still rejects that case. On the other four cases Hermes completed without overruns. Direct and Hermes each got only the tail probe exact. Broker got none. This fixes accounting and silent input loss. Reasoning over long inputs remains unreliable.

## Style and capacity experiment

With an idle pinned server run `python -m benchmarks.style`. In p3-style-1797449708798122400.jsonl, all 126 requests finished. Fourteen synthetic prompts were repeated three times per arm at 8192 context with fixed direct /api/chat, temperature 0, seed 42, thinking off, 128 output tokens and rotated order. The original chat instructions scored 3/42, giving explicit format requests precedence over the short-sentence instruction scored 9/42, and user-only scored 15/42. The conditional gain came from context.update and file.basename only. Repetition adds no new task coverage. No production prompt was changed.

The middle case used 5211–5313 input tokens. All nine 8K attempts missed despite a normal stop. Raising capacity fixes the transport limit on this diagnostic path but does not establish faithful retrieval. The production 4K limit remains in place. Other instructions and template effects remain open questions. No sealed tasks, cloud accounts or adapter weights were used.
