# Phase 5 security and engineering review

**Decision boundary.** Only the isolated public fixture enables read acceptance. No production configuration selects it. A user-facing deployment would require an independent way to specify or derive acceptable answers. The current exact-answer comparison is a benchmark oracle. It never selects a tool or writes the final response.

## Threat model

Protect the task grant, local session and gateway tokens, authorized file versions, model budget, unverified output and the owner's machine. A mistaken model, prompt-injected fixture or stale request may supply unauthorized arguments, change scope, repeat work or claim an unsupported result. Prior examples and all provider output are untrusted. Trust the local owner and approved software installation. This is not isolation from an administrator or hostile same-user process.

1. The launcher checks the archive, extracted runtime and idle resources. It retains read handles on the verified distribution, checks loopback listener ownership and stops only its owned child handles. The local transport rejects every provider destination except the expected local chat path and constructs the forwarded request to the dedicated loopback server without provider credentials. The synthetic task's legacy required consent field is true. It grants no cloud path in this fixture. No user consent is inferred for arbitrary documents.
2. The gateway runs with a disposable home and broker database. Each scored read task has a fresh broker token, gateway key, project and session. The harness uses a pinned interpreter and checks the source revision plus four installed Python files. This is partial installation attestation, not verification of every package. No active standalone owner profile. The canonical execution path retains the existing run marker, tool name and argument validation, policy check, call digest and single-use grants. Explicit read admission excludes unrelated tools. Assisted-mode authorization is not an interactive user approval test.
3. The read fence has no authority to grant access. It restricts the admitted task by session, request, content, attempt, active state, lifetime, capability manifest, scope and version. Windows file and ancestor locks span dispatch and release. The full result must match expected bytes, path, source trust, digest, scope and complete line coverage before compaction. Denied checks latch. The model proposal remains separate from delivered output. Unsupported answers are withheld from streaming, partial results, voice and success. Stronger semantic interpretation remains unverified.
4. Experience is isolated in a fixed public simulator. No external experience import, deployment or permission-changing interface exists. Negative labels and simulated actions cannot request a broker grant. This limits the applicability of the poisoning checks.

## Review record

The initial architecture, dependencies, security and methodology investigations informed the [audit](PHASE5_ARCHITECTURE_AUDIT.md). Four fresh reviews of 3b3c1fa through 938aad0 followed implementation.

| Severity | Finding and evidence | Disposition |
|---|---|---|
| High | The launch path checked only the ZIP and trusted an existing binary in TEMP | fe9c2e6 verifies all 75 files against the pinned archive. Missing files, extra native payloads and redirected directories fail closed. The local verification command passed. |
| High | A queued read could reopen a replacement file before an after-the-fact check | 8c40abf holds read-only Windows handles for each permitted leaf and ancestors while the contract is active. Version recheck after locking. File rename and same-size rewrite tests passed. |
| Medium | The old metadata test alone could miss a restored modification time | Same handle fix. The test denies the write itself. Validate full returned bytes and provenance independently. |
| Medium | Early response paths, failure followed by success, and missing terminal denial records | 8c40abf rejects unsupported routing under the fence and latches failed reads. Unfenced paths keep prior behavior. ASGI tests cover wrong paths, single-use calls and late return after cancellation. |
| Medium | Terminal cancellation and cost reporting were conflated | 9521471 distinguishes cancelled status, recorded run, request to stop, gateway state, deltas, receipts and pending reservations. Interrupted billing may remain conservatively charged as unknown. |
| Medium | Two tool completions, batch accounting and missing original call arguments | Count gateway successes and verified relay IDs separately. Preserve proposed argument fragments on public traces. Multiple operations may share a model turn. Enforce usage bounds. |
| Medium | Missing results directory, control relevance and whitespace shortcut | Validate ignored directory on launch. Replace the word-swap control with an unrelated demonstration. Pin character and word count, then require actual token agreement for a positive screen. |
| Low | Documentation described constructor-only configuration | The harness sets the in-memory fence and supervised gateway mode explicitly. No persistent preference or runtime default changed. |

Local Codex Security diff scan 51d6d560-fb51-4cdb-bca0-5ebbdd08e0f0 covers 3b3c1fa to f2f1fa3. Two medium findings on the earlier revision concerned extracted software and snapshot validity. The final local risk judgment incorporates the stricter high ratings of independent review. The two fixes above postdate the scan. The sealed scan must not be presented as a scan of the later revision. No paid cloud scan. Usage metering was still in progress at scan completion.

## Negative checks and limitations

* The [read tests](../services/broker/tests/test_read_fence.py) exercise expiry, manifest drift, wrong attempt or session, revoked roots, wrong or partial pages, stale snapshots, unsupported exact answers, malformed inventories and forged provenance. [ASGI tests](../services/broker/tests/test_read_fence_relay.py) use synthetic model streams and real broker dispatch. [Run binding](../services/broker/tests/test_m2_run_binding.py) covers grant reuse. Wrong actions that happen to be allowed still require independent evidence.
* The [benchmark checks](../benchmarks/tests/test_p5_live.py) exercise isolation, eligibility, terminal state, excessive usage and independent receipt accounting. The [stopping tests](../benchmarks/tests/test_p5_stop.py) cover stale evidence, malformed output, replay, premature stopping, label exchange and incomplete acquisition. A forged training record is outside the accepted input surface. Neither historical private dialogs nor memory can participate.
* Existing broker suites cover path traversal, hard links and junctions, tool denial, cancellation, deadlines, simulated failure, partial work and restart. A live operating-system restart during inference was not attempted. The canary deliberately has no resume or automatic replay.

## Patch risk

Reviewed the immutable Git diff from 3b3c1faaa37f5f320320c824028d62eaab8329c0 to 85940405628d63164510ff661454418eb2d397d9. The 14-file binary full-index patch is 97,619 bytes with SHA-256 `4f9aa5a2a2cdd80da32735f6a5a2d7df20561e096263df3fcf88992f9b7ac84e`. This includes the read controls, harness, tests, launcher and planning documents. The later launcher and diagnostic changes are covered separately below.

Shared broker changes have high consequence if wrong. Likelihood is moderate given the new optional branch and Windows locks. Protection includes focused tests and the combined regression run. Recovery is straightforward by omitting the isolated activation. The high-confidence findings concern specific failures and tests. There is no evidence of general production safety. Hold any merge or deployment for independent validation.

## Launcher preflight follow-up

After the reviewed Python revision, the launcher gained an optional bounded wait. It samples available RAM, GPU memory and utilization after archive verification, records those three counters locally and rechecks the listener PID before the child starts. Missing or malformed telemetry fails closed. The default is still a single attempt. Script tests cover boundary values, invalid readings, timeout and recovery. This small PowerShell change was checked separately from the plugin scan above.

## Final follow-up review

Three reviewers examined the changes from 8594040 through 213a791. No new critical or high finding. The paired fixture mode keeps a new home for each opportunity and supplies only the two selected paths to the fence. No broker changes followed the original review fixes.

* Medium, scripts/phase5-capacity.ps1 lines 9–18 and scripts/phase5-local.ps1 lines 102–110. Two reviewers independently identified that a slow query could authorize a late start. Reproduced with a delayed successful sample. The last launcher revision caps the NVIDIA process wait and CIM operation at five seconds each, checks elapsed time after sampling and again before child launch, and rejects impossible occupancy values. Tests cover a delayed sample, insufficient resources, recovery and malformed readings. Real local telemetry and archive verification also passed. The timeout branch for a hung NVIDIA executable was not induced. The changes do not retroactively test the launcher on a model panel.
* Low, benchmarks/p5_live.py lines 518–554 and benchmarks/tests/test_p5_live.py lines 110–128. The acquisition writes individual trials. The offline replay now checks completion, scope, receipt hashes, safety and the paired screen, including missing entries and ties. Paired outcomes are shown individually.
* Medium, benchmarks/p5_stop.py lines 246–255 and 278–304. Separate the token balance, zero headroom, correctness and premature-stop findings in the [report](PHASE5_RESEARCH_RESULTS.md). The negative screen does not establish a causal effect of experience.
