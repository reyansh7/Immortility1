# Phase 3 performance

## Placement verified on 2026-12-16

Installed Ollama 0.40.22 had a partial CUDA folder, no ggml-cuda.dll and CPU-only discovery. The same release from [the Windows amd64 archive](https://github.com/ollama/ollama/releases/tag/v0.40.22) verified against the published SHA-256 (8c07d3b7cdc20d8d5a5e129b44f2001e1bd55a06623c448ddcfa91673103f0a8). Temporary loopback service, cloud disabled. No driver or system install changed. The RTX 4060 Laptop (8188 MiB, driver 621.47) loaded 33/33 layers. System GPU utilization peaked at 100% and memory at 4146 MiB. Per-model API VRAM grew from zero to 3140495604 and 3364911840 bytes.

Use the verified local model from benchmarks/live.py, Q4_K_M, template b507b9c2f6ca642bffcd06665ea7c91f235fd32daeefdf875a0f938db05fb315. Start with an empty model server and run `./scripts/phase3-sample.ps1 -Run cpu` on the installed server or `-Run gpu` on the portable server separately. Same synthetic prompt lengths, changing first token, seed 42, temperature zero, thinking off, 64 generated tokens. Time to first content includes loading.

|context / prompt tokens|placement|first request ms|warm n|warm median first ms|warm median decode tokens/s|
|---|---|---:|---:|---:|---:|
|4096 / 1050|installed CPU|20062|3|10897|10.99|
|4096 / 1050|portable GPU|129795|3|417|67.62|
|8192 / 2074|portable GPU|14281|3|750|65.97|

Initial GPU attempt hit a 90 s timeout. Retrying with a 360 s harness timeout yielded 46.2 s load and 83.5 s prefill on the first 4k request. No production timeout changed. CPU 8192 run interrupted after two warm trials (21739 and 22403 ms). These small sequential diagnostics establish working offload. Host CPU load varied and other processes were present. Do not use this as a controlled speedup estimate or assume warm results on a cold start.

Local evidence in benchmarks/results includes p3-cpu-1797408367409039900.jsonl, p3-gpu-1797427209267275200.jsonl (timeout), the subsequent eight-row p3-gpu trace and p3-gpu-639330241175482896.csv. Keep host logs private.

## MOCK gate, 17 December

Run `./scripts/phase3-sample.ps1 -Run mock` on an idle machine with no voice, inference, desktop or training workload. Six repeats each of five fixed cases in fresh processes, then six more with warm imports and fresh broker state. The prior controls are 30 passing samples in 20261215T190429Z-95e0d4ec and 20261215T190459Z-e1c29e12. The guard validates the historical configuration hash. The timing gate compares like fresh-process boundaries, uses a 1.20 ratio threshold on both median and nearest-rank p95, and reports 2000-resample percentile intervals. A warm result cannot substitute for the cold gate.

The first p3-perf-fnbjn0ju run overlapped offline checks during the warm arm. Excluded from performance conclusions. The isolated repeat p3-perf-h43w0bsn passed 60/60 functional checks and **failed both latency gates** (exit 1).

|Metric|Historical ms|Fresh ms|Ratio and descriptive interval|Warm imports ms|
|---|---:|---:|---|---:|
|Median|1926.82|2666.77|1.384 [1.243, 1.448]|517.81|
|p95|2222.60|3179.49|1.431 [1.236, 1.486]|947.38|

Median child execution 710.5 ms includes application initialization 519.08 ms, client startup 42.36 ms, task processing 101.30 ms and trace, usage and event reads 8.31 ms. Serialization took 0.06 ms. The subprocess residual (launch, imports, temporary directory setup/teardown, pipe transfer and exit) was 1791.32 ms. These are separate medians, not additive. The residual dominates but cannot identify the cause of a historical shift without comparable prior instrumentation. Database and memory initialization are included in app initialization. System-wide CPU 14–77%, 1883–2821 MiB RAM available, GPU 0%, VRAM 235 MiB. Local samples p3-mock-639330479722524926.csv.

The interval resamples trials without modeling machine drift or task clustering. Repetition increases precision on these tasks only. Hardware placement diagnostics used the successful trace p3-gpu-1797427319714557400.jsonl.
