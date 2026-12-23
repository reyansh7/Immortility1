# Phase 4A validation pre-registration (written before the validation run)

Split hash c0d62ed1b60e3d21d0a9066131ba792d59bf97dd8e25c2eab297dbfa87f0004a (25 selection / 25 validation, category-balanced).
Selection run p4a-selection-1797495742958083600.jsonl was used only to choose the compiler candidate (`nostyle`:
drop the generic style line when the request has a format directive; safety text kept). Minimal-safety was
indistinguishable on selection (16 vs 15 of 25) and is reported as a secondary arm; `conditional` was worse and is dropped.

Validation arms: user_only_pinned (direct control), native_system_pinned (frozen Phase 3 system text),
native_full (frozen native control: default sampling, 500 tokens, 3 repeats), nostyle_pinned (compiler), minimal_safety_pinned (secondary).
Statistic: paired exact-match difference, 95% percentile bootstrap resampling prompts (2000, seed 1).

- P1 cause confirmed: native_system_pinned - user_only_pinned CI entirely below 0.
- P2 improvement: nostyle_pinned - native_system_pinned CI entirely above 0.
- P3 restoration: only called "restored" if nostyle_pinned - user_only_pinned CI includes 0; otherwise "improved, not shown restored".
Failed calls stay in denominators. No thresholds change after seeing validation results.
Limitation: every dev prompt ends with an explicit "Return only the answer" directive, so the compiler's
directive branch is exercised on 100% of prompts; non-directive chat behavior is not measured here.
