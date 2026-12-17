# Phase 4A.2 cohort pre-registration (written before any model run on this cohort)

Cohort: benchmarks/cohort.py, 120 prompts, 8 categories x 15, hash b5194fee07206d68c8c85db794dd9f074c711fbd99e7a150ea1c649ae2495c5c.
Authored by Claude in this session from scratch; not drawn from the Phase 3 50-prompt set. It is DEVELOPMENT screening data:
no tuning on it. If any change is made after seeing results, this cohort becomes development data and a fresh one is required.
(Independence caveat: the author also wrote the compiler, so "independently authored" holds only relative to the Phase 3 set.)

Arms (all through the production path `prepare_history` + `chat_plan`, flag toggled by env var):
direct_pinned (user/history only), native_pinned (flag off), compiled_pinned (flag on), native_default and compiled_default
(default sampling, 500 tokens, 2 repeats). Pinned = temperature 0, seed 42, 128 tokens. num_ctx 4096.
Standalone Hermes: NOT RUN. Only the Immortility-gateway Hermes exists locally; substituting it was ruled out.

Verdicts reported separately: semantic, format, policy, complete (all three + normal stop). Primary: complete.
Paired prompt-level bootstrap (2000, seed 1). Per-category tables are descriptive, n=15, not tested.
Expectations (not thresholds): compiled >= native on exact/reason/extract/tool/memory; no difference on free/conflict
where the style line is kept; policy violations must not increase vs native. A decrease in any category is reported as a negative result.
A non-significant difference is not evidence of equivalence.
