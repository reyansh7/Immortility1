# Phase 5 local baseline

**Gate C GO on matched public tool-free inputs only.** All four identical requests produced identical responses with one call each. Only two were right. The native broker simple-chat route failed the strict format gate. The default production system was not changed to use the experimental transport.

The capture at 938aad080835dd2192cf6f302a9e7fd9b090e9c1 used Ollama 0.40.22, local Qwen3.5 4B Q4_K_M, 4096 context, no thinking, and a private loopback server. The [index](phase5.index.json) pins the raw trace and the [verification record](PHASE5_VERIFICATION.md) separates historical and current revisions. Later changes hardened runtime verification and added stricter accounting. These scores are historical. A failed launcher preflight due to a Windows import-path separator made no model calls.

| Arm | Exact | Calls | Input + output tokens | Median ms | System bytes on first task | Output limit | Same body hash as direct |
|---|---:|---:|---:|---:|---:|---:|---:|
| direct | 2/4 | 4 | 127 | 382.0 | 0 | 64 | 4/4 |
| gateway | 3/4 | 4 | 2659 | 666.5 | 2850 | 2048 | 0/4 |
| broker | 0/4 | 4 | 527 | 509.2 | 383 | 500 | 0/4 |
| minimal | 2/4 | 4 | 127 | 481.6 | 0 | 64 | 4/4 |

## Paired answers

| Expected | Direct | Native gateway | Broker simple chat | Minimal gateway |
|---|---|---|---|---|
| 61 | 59 | 61 | The sum of 27 and 34 is 61. | 59 |
| N17 | 17 | N7 | 17R | 17 |
| Thursday | Thursday | Thursday | The job ends on Thursday. | Thursday |
| 42 | 42 | 42 | The rate is 42. | 42 |

Each question used a fresh session. There were no tools, no learned examples and no prior conversation. The broker used the same pinned local model throughout. Direct used one user message, seed 42 and temperature 0. Native broker and gateway passed their own compiled instructions and output limits through the existing OpenAI-compatible adapter. They did not send seed or temperature. The minimal arm replaced only an admitted tool-free request with the canonical body after checking presence of the original question, available budget and absence of tools. This isolated intervention retains Hermes run management, the broker and their overhead. It must never be applied to a tool or policy-bearing request. All four body hashes and replies matched direct individually. No retry or task filtering.

The observed differences include instruction format and sampling. There is no causal isolation of any one setting. Three broker outputs included the right value surrounded by prose. They receive zero exact credit. The fourth gave the wrong suffix. Native gateway correctly answered the sum where direct failed. Every route missed the suffix. A stronger model is not established by a one-answer difference. The first gateway task took 4598.69 ms and includes cold per-run work. Arm order, process reuse and tiny sample size limit timing conclusions. Provider usage totals agree with the broker charges where a broker was used.

## Comparison boundary

The gateway arm is canonical Hermes 0.23.2 inside the broker. The broker simple-chat path is the existing tool-free optimization. Neither is standalone Hermes. The standalone installation is a different revision and no equivalent independent installation attests the same isolated executable, disabled toolsets, approval relay, session history, memory and per-task model budget. A normal profile could initialize plugins and history. No such profile ran. An equivalent standalone comparison requires a second disposable instance at the same pin with a verified registry and identical instrumented broker bridge, isolated credentials, no inherited providers or learning, the same tasks, permitted tools, fixture states and budget enforcement. Require matching denied calls, explicit cancellation and wire attestations before comparing scores. See [the earlier feasibility review](PHASE4D_HERMES_INTEGRATION.md).
