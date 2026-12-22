# Phase 6 end-to-end through Hermes

Every row below is a real run: `POST /v1/tasks` on the broker, Hermes 0.23.2 driving local Qwen3.5 4B, broker authorization for
each read, and the answer built from what was read. Rows are from the revision launch on the final code (`b11ddc4`); `gate-*` are
its unscored smoke cases. Full rows are in the local journal.

| Shown | Trial | Delivered |
|---|---|---|
| Single-file answer | `rev-02` | `menu.txt#/Sound = "gong"` |
| Several fields, one file | `rev-03` | `gauge.txt#/violet = "04"`, `gauge.txt#/amber = "61"` |
| Values tied to their own files | `rev-21` | `fore/tank.txt#/volume = "92"`, `aft/tank.txt#/volume = "55"` |
| Nested JSON | `rev-12`, `gate-nested` | `web/pile.json#/lower/stock = 76` |
| Comparison | `rev-29`, `gate-compare` | two values and `difference = -40` |
| Confirmed absence | `rev-04` | `mill/factory.txt#/torque = ABSENT` |
| Useful partial answer | `rev-47` | `fragment.txt#/breadth = "21"`, `halved.json#/peg = UNKNOWN` |
| Ambiguous file name | `rev-41` to `rev-44` | asks to clarify; no model call |
| Unauthorized file | `rev-49`, `gate-denied` | refused before any model call |
| File changed after selection | `rev-53` | stale; nothing released |
| Live cancellation | `gate-cancel`, `rev-56` | cancelled with the model stream cut; nothing released |

In some scored cancel attempts the model call had already finished when the cancel landed (all four in the first campaign).
Nothing was released either way.

## Answers follow the files, not the labels

- `gate-compare` and `gate-changed` ask the same question after `mill/b.json` changes from 215 to 590. The delivered value and
  difference change with it (425 to 50).
- Evaluator labels never enter the request. `test_runner_inputs_do_not_depend_on_evaluator_labels`
  (`benchmarks/tests/test_p6_live.py`) changes them and checks the runtime inputs are identical; this is an offline test, not a
  live one.

## Not demonstrated

No desktop app demonstration: the product has no switch for isolated reads and Phase 6 adds no frontend.
