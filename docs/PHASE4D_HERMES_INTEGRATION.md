# Phase 4D · project reads and Hermes feasibility

**Verified in a disposable broker fixture. Hermes-native integration and standalone parity remain BLOCKED. Production enablement is NO-GO.** Neither the semantic benchmark nor the reference resolver is imported into production. No settings, permissions, model routes or prior profiles changed.

## What ran

[Probe](../benchmarks/p4d_broker.py) · [Regression tests](../benchmarks/tests/test_p4d_broker.py) · [Registered protocol](PHASE4D_PROTOCOL.md)

Two fresh temporary projects have identical bytes, separate SQLite databases and zero-inference workflow budgets. The script submits an explicit local-only read workflow through the production Engine. It drives the capability gateway directly with scripted proposals. It never starts the background workflow runner or Hermes. There is no end-user approval, planning, discovery, language understanding or replanning result here.

Both arms reload the journal, check the frozen request and exact approved step, validate the current capability manifests, session, scope and deadline, and issue single-use arguments-bound grants against a running task and ledger attempt. The production project reader resolves paths, checks directory identity and returns untrusted data. After invocation the probe rechecks authority and snapshot, then compares complete evidence to independent fixture bytes, including path, line range, truncation, scope, trust designation and SHA-256. No answer can substitute for evidence. The endpoint verifier also checks the answer and both cited sources.

The off arm proposes paths. The on arm accepts only fresh opaque references in a broker-side test map bound to session, scope and snapshot. The manifest is authored for the isolated fixture. The script rotates the map after a controlled rename. An unannounced byte change fails evidence verification after reading. This does not establish atomic filesystem snapshots or automatic version discovery in a live project.

| Scripted probe | Off | On |
|---|---|---|
| Exact current port despite duplicate config, combined endpoint, absence of TLS in the three complete files, renamed file | 4/4 | 4/4 |
| Endpoint using conflicting old port | rejected | rejected |
| Traversal and old name after rename | tool_denied | invalid_reference |
| Unchanged old/config.toml using pre-refresh reference | read succeeded | invalid_reference |
| Model calls / charged tokens | 0 / 0 | 0 / 0 |

The missing source is denied in raw mode because the path no longer exists. Only the unchanged-file control isolates version binding. The traversal probe is rejected before grant issuance by the step allowlist or reference resolver. The in-flight cancellation test substitutes a waiting operation to exercise real gateway revocation. Other negative tests cover foreign sessions, changed roots, unauthorized existing files, changed manifests, expired grants, mid-read refresh, corrupted evidence and wrong sources. Review exposed an earlier path that reached a reader before step matching. A regression now checks the audit stream is unchanged on that denial.

Run in the registered checkout with its existing development environment.

~~~powershell
$env:PYTHONPATH = "$PWD\services\broker\src;$PWD\services\tts\src"
python -m pytest -q benchmarks/tests/test_p4d_broker.py
python -m benchmarks.p4d_broker
~~~

The original 11 targeted tests passed. Four further regression cases verify that independent task or workflow cancellation before dispatch or during invocation prevents evidence return. The final focused suite passed all 36 Phase 4D tests, including these 15 broker cases. Repeating the read command after hardening returned the same results. Local CLI evidence in ignored benchmarks/results/p4d-broker.json has SHA-256 8fb9725274d5194de19c1632c2a5f2d3cb226905b72ac8bbef4a09779ed7b5b0.

## Why native integration is gated

The [relay](../services/broker/src/immortility_broker/agent_bridge.py) validates project.read.v1 using ModelReadInput with a path and paging fields. The [broker](../services/broker/src/immortility_broker/app.py) matches the active run and relayed argument digest before binding scope, issuing a grant and rechecking the active task. Substituting a path behind an already approved reference could detach consent from the actual resource. The compact tool result alone cannot certify an arbitrary final answer.

A separate reviewed change must bind the per-run schema, emitted reference, exact resolved path, page, version and evidence digest through relay, approval and invocation. Generate the list only from authorized, complete observations and decline unsupported or incomplete requests. Revoke on cancellation or snapshot changes. Preserve the isolated configuration, native denylist, broker budget and approval checks. Leave selection and replanning to Hermes. Require adversarial live relay tests and independent answer verification before enabling this path. No learning is active.

## Standalone parity

Repository pin inspection agrees with the [4C installation inventory](PHASE4C_REVIEW.md). The [standalone pin](../services/broker/src/immortility_broker/hermes.py) is 0.21.1 at 04b88a4c0a7fe05ebe3bf053a103a39fe6638f11. The [reviewed gateway](../services/broker/src/immortility_broker/hermes_gateway.py) is 0.23.2 at ae2a81ccc00e9b7c06301523e5bb09608397149c. The separate 0.23.3 canary at caafe5389ae585ef77387a962aee05b1bcf17029 is excluded. These are source pins and historical inventory. No standalone runtime, effective model, tool registry, learning state or user profile was loaded or attested in this probe.

The [prior route test](PHASE3_INTELLIGENCE.md) covered tool-free gateway inference. Neither those requests nor these scripted reads supply a standalone control. No verified harness currently binds an independently launched matching revision to the same broker-only grants, tools, state, history and learning opportunities. Starting a normal profile would leave plugin initialization and history uncontrolled.

The smallest fair next experiment uses the reviewed gateway revision in both arms with a disposable home, empty working directory, independent fresh session per fixture and no inherited plugins, memory, credentials, external services, fallback or native tools. Verify the effective registry before inference and test rejected traversal, stale grants, non-read operations and cancellation through the same broker. Pin the [same Qwen digests and settings](PHASE4C_RESULTS.md), context, charged input/output limits, deadlines and verified example prefix in both arms. Record effective wire settings, registry, denied actions and all costs. If isolation or matching fails, stop before inference. No standalone performance or superiority claim is supported.

## Installed source checks

Read-only inspection located plugin discovery in agent/agent_init.py at line 1054 for standalone 04b88a4 and line 1002 for reviewed gateway ae2a81c. Constructor context and memory flags do not attest an empty plugin registry or an equivalent memory toolset. The broker gateway fixes its home and port 8642. Its static approval schema and relay binding cannot accept per-observation reference lists without a coordinated contract change. The current provider configuration also does not attest the pilot sampler and exact tool allowlist across both processes. These are source observations only. No existing profile was launched to fill in missing evidence.
