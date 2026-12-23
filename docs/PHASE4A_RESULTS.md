# Phase 4A results: restoring native chat accuracy (development slice)

Model: immortility-qwen3.5-4b (digest verified in code), num_ctx 4096, think off, fresh single-turn requests, local server started and stopped for this run. 50 development prompts split 25/25 (hash c0d62ed1…, pre-registration in PHASE4A_PREREGISTRATION.md written before the validation run). Failed calls stay in denominators (selection: one error on long.middle, which cannot fit 4096 tokens). Intervals: 95% percentile bootstrap, prompts resampled, 2000 draws.

## Validation half (never used to choose a configuration)
|Arm|Exact|95% CI|Contains answer|
|---|---:|---|---:|
|user only, pinned (direct control)|13/25|[0.32,0.72]|15/25|
|native system text, pinned (frozen Phase 3 text)|6/25|[0.08,0.40]|15/25|
|native full (default sampling, 500 tokens, 3 repeats)|17/75|[0.11,0.37]|46/75|
|compiler (style line dropped), pinned|15/25|[0.40,0.80]|17/25|
|minimal safety text, pinned (secondary)|15/25|[0.40,0.80]|17/25|

Paired exact differences (prompt-level bootstrap):
- P1 native system − direct: [−0.48, −0.08] → pre-registered cause confirmed.
- P2 compiler − native system: [+0.16, +0.60] → improvement confirmed.
- P3 compiler − direct: [+0.00, +0.20] → interval includes 0, so by the pre-registered rule "restored" holds on this slice. The lower bound sits exactly on 0 with 25 prompts: this is weak evidence, not proof of parity.

Selection half (used to pick the candidate): direct 18/25, native system 7/25, no-style 15/25, minimal 16/25, conditional ("follow the requested format") 13/25.

## What this does and does not show
- Sampling and output budget are not the cause here: direct with default sampling and 500 tokens scored 50/75 (selection), close to pinned. The system text is the main cause; the generic "one or two short sentences" line is the dominant part (native contains-answer 15/25 vs exact 6/25 in validation shows the answer is often right but wrapped in a sentence).
- This is largely a format-compliance effect on an exact-match scorer, not evidence the model reasons worse. "Intelligence" loss is therefore partly a prompt/scorer conflict.
- Residual flips (e.g. context.expiry, desktop.switch) occur under any added system text and look like prompt sensitivity; at n=25 they cannot be separated from noise.
- Every dev prompt carries an explicit format directive, so behaviour on free-form chat is unmeasured. The compiler keeps the style line there.
- Not tested: history, tool schemas, chat template, context ordering (not present on this tool-free fresh-session path); per-component tokenizer counts; Hermes standalone; model sizes other than the pinned 4B.
- Validation direct score (13/25) differs from selection (18/25): halves differ in difficulty; do not read either as the 62% headline.
- No safety/authorization behaviour was evaluated; mandatory text is preserved by unit test only.

## Status (AGENTS.md rule 1)
Context compiler: integrated behind IMMORTILITY_CONTEXT_COMPILER=1, off by default, **not wired to production settings**, offline-tested; live effect measured only through the ablation harness's equivalent system text (a test asserts the compiler output equals that arm's text for all 50 prompts). Everything else in PHASE4A_ARCHITECTURE.md: planned.

## Evidence (local, uncommitted raw outputs)
```text
540a3f645efb3065d2a709139e2e56f8965aba93233241bce2ab9e325f3d90c9 *p4a-selection-1797495742958083600.jsonl
f0f1a48896f603407bc696678a3b81a08754feb1392f88e7c4c13a946f19fad6 *p4a-validation-1797496467608438100.jsonl
```
Reproduce: `python -m benchmarks.ablation selection` / `validation user_only_pinned native_system_pinned native_full nostyle_pinned minimal_safety_pinned`, then `summarize` and `compare <file> <armA> <armB>`. Idle local server required; run alone.

## Checks run
ruff check/format, mypy (99 files) clean. Full suite first run: 751 passed, 12 failed, all in test_standard_mcp.py and test_workflows.py (mcp_unavailable: the new worktree lacked .venv-mcp). After linking the sibling venvs those two files were rerun alone and passed 22/22; the whole suite was not rerun as one invocation. Benchmarks 177 passed. Pinned hash check: 0 untracked mismatches. Frontend, Rust, CORE and desktop checks were not rerun: no files in those areas changed.
