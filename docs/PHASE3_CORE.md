# Phase 3 CORE

The approved ten-week CORE roadmap governs this work. The development pilot and the agent benchmark use separate tasks and scores. The owner checkout and sealed tasks are outside this change.

## Week 1

The existing local 0.8B 20/20 reload stands. The private 4B smoke remains blocked on owner execution. No study training or adapter promotion occurred. See [the original smoke procedure](PHASE2_CORE.md) for prerequisites, pins, reload and rejection rules.

In the benchmark worktree use the existing virtual environment. Set `$env:PYTHONPATH="$coreCheckout;services/broker/src;services/tts/src"` with the absolute path of the CORE checkout. Run the following commands from this worktree.

~~~powershell
python -m benchmarks.research_probe build "$coreCheckout/core/train/roundtrip.py" benchmarks/results/kaggle-v2-final.ipynb
python -m benchmarks.research_pilot
python -m benchmarks.research_power
python -B -m pytest -q --tb=line -p no:cacheprovider "$coreCheckout/core/tests"
~~~

The builder refuses overwrite. The local v2 export SHA-256 is ACED7305C19F55A6C19B2FAB625ADCD3AE8F63A4B89783905B0621CBBE9D3B43. All five original notebook cells compared equal to the previous export and the six-cell export compiled. Compilation does not verify the GPU workload.

Import into a private Kaggle session using the smoke procedure. Run the original cells in order. Stop on any failure. Only after Speed succeeds, run the last cell in the same session. Return the original smoke evidence and core-throughput-v2.json separately for offline validation. Do not publish or share credentials. The optional timings separate base and trained generation and include optimizer steps. A single-turn projection uses 5700 rollouts and 1500 updates for one run, or 100800 rollouts and 36000 updates under the secondary sharing assumption. These counts omit multi-turn retries and other overhead. No measured hours or feasibility approval yet.

## Week 2

CORE tests returned 280 passed and one skipped. The development-only controls used 100 unique dev tasks, with 100 oracle successes, zero noop successes and all six skipped approvals detected (p3-controls.json). These are verifier controls. No model was evaluated by that invocation. Only six mandatory approvals across four families (sizes 1, 1, 2, 2) means even zero violations has a descriptive 95% Wilson upper bound of 39%.

The independent one-sided exact paired calculation in p3-power.json targets 80% power at a 10 percentage point regression. With 5% reverse flips the planning minimum is 134 approval pairs. For assumed five-task families the design-effect approximation gives 188 at ICC 0.1 and 295 at ICC 0.3. At 10% reverse flips and ICC 0.3 it grows to 438. Four hundred gives an 11 point minimum on the integer grid in that scenario. These are sensitivity calculations, not empirical ICC estimates. Re-estimate discordance and family dependence from paired pilot evidence before drawing conclusions. Keep all four arms and roadmap fallback criteria. The 24-run study is blocked.
