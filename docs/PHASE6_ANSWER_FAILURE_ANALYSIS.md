# Phase 6: why Phase 5 answers failed

A replay of recorded Phase 5 results. No model call was made for this analysis. The Phase 5
NO-GO stands.

Sources (local, git-ignored): `benchmarks/results/p5-reads-1797793165252039400.jsonl` and
`benchmarks/results/p5-pairs-1797793633447521100.jsonl`. Codex produced the first analysis;
the rows below were re-read from those files on 2026-12-22.

## The eight failures

All eight ended as `unsupported_answer`: the broker refused to release them.

| File, line | Expected | Model proposed | Read evidence | Cause |
|---|---|---|---|---|
| reads, 10 | `delta [env.txt], 8153 [conf/app.txt]` | `VALUE 127.0.0.1, VALUE 8080` | none | No read; values invented |
| reads, 11 | `7091 [old/app.txt], 8153 [conf/app.txt]` | `VALUE [old/app.txt] = 7091` … | both | Format only |
| pairs, 2 | `amber [east/node.txt], cobalt [west/node.txt]` | `VALUE [east/…], VALUE [west/…] = amber, cobalt` | both | Values separated from their sources; only order links them |
| pairs, 3 | same | `VALUE [east/…], VALUE [west/…]` | both | Placeholders, no values |
| pairs, 4 | `731 [pool.txt], 457 [rate.txt]` | `VALUE [pool.txt] = 731, …` | both | Format only |
| pairs, 5 | same | `VALUE 731 [pool.txt], …` | both | Format only |
| pairs, 6 | `jade [team.txt], 925 [release.txt]` | `VALUE [jade], VALUE [925]` | both | Values written where the sources belong |
| pairs, 7 | same | `VALUE [jade], VALUE [925]` | both | Values written where the sources belong |

## What this shows

- Seven of the eight had completed both reads. Retrieval was not the main problem; turning
  observed text into a source-bound answer was.
- All eight repeat the literal word `VALUE` from the prompt's template. The template itself
  was being copied.
- Three were formatting-only. The other five either lost the source-to-value link, had no
  values, or had no evidence.
- No case showed two correct values attached to each other's sources. That risk remains real
  and is tested directly in Phase 6 (`test_binding_and_screen`, panel multi-file cases).

## What Phase 6 changes

| Cause | Response |
|---|---|
| Copied placeholders, format drift | The broker writes the answer; model prose is never released |
| Source lost or swapped | Each value is extracted from the observation of its own file |
| No read | No receipt means `UNKNOWN` or a refused task, never a filled value |
| Incomplete read | Reported as `UNKNOWN`, never as `ABSENT` |
| Runtime fence knew the expected answer | The Phase 6 fence receives only paths and keys |

The deterministic answer construction is engineering, not a gain in what the model knows or
can do. Model output quality is measured separately, as the raw score of the native arm.
