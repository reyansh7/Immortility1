# Phase 3 memory

**Verified on synthetic development fixtures.** The 120 queries include 70 answerable and 50 negative cases across ten projects. With the pinned local Nomic model, run `python -m benchmarks.memory --nomic --details` in the worktree virtual environment. Use `python -m benchmarks.memory_faults` for the mocked overlap, breaker and recovery path. Real input is never used.

|mode|precision@3|recall@3|MRR@3|correct abstentions /50|median / p95 ms|estimated added tokens|task success top 1 / top 3 out of 120|
|---|---:|---:|---:|---:|---|---:|---|
|none|0|0|0|50|<0.01 / <0.01|0|50 / 50|
|lexical|.333|.857|.857|10|.23 / .37|41.6|60 / 20|
|vector|.381|1|1|1|18.93 / 22.43|52.0|61 / 3|
|hybrid|.381|1|1|1|18.36 / 22.89|51.5|61 / 3|

The warm result p3-memory-recheck.json used all 110 active records, 4 indexing requests and 240 query requests without failures. No eligibility violations were observed. The deterministic scheduling consumer sums durations from supplied records or abstains. Irrelevant but permitted records can still spoil the sum. Full recall on positives coexists with poor abstention and severe top-three degradation. This consumer measures context contamination, not model performance. No change to production fusion weights or default activation is justified by these results.

Both initial runs failed to index a single item with the production two-second request timeout. An explicit single preloading call and separate batches of four or one also failed. The 90-second diagnostic p3-memory-diagnostic.json found a 5.49 s first batch and 15.94 s outlier for a single request. Repeating immediately in that process with a fresh store and the original two-second timeout reduced first batch to 296 ms and total indexing to 989 ms. This demonstrates warm success only. No attribution to a specific driver kernel has been established. To reproduce the diagnostic, call benchmarks.memory.measure twice with fresh LoopbackEmbedder instances, timeout=90 then timeout=2, after verifying the local digest. Keep the diagnostic out of the production gate.

The correction path now skips similarity merging when writing a replacement, retaining exact deduplication and the supersession chain. The 42 → 55 → final revision case exercises the previous defect. Mock transport demonstrated overlapping requests, one injected failure, 60 s breaker with no HTTP request and recovery. Real concurrent inference is outside this sequential assessment.
