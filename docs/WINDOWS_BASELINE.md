# Windows baseline and engineering checklist

16 December 2026 · follow-up to [the audit](STATE_AUDIT.md). Status describes local evidence only.

| Work | Status | Evidence and limits |
|---|---|---|
| MCP startup | verified | All 1,787 available hashes match. The SDK client Git blob is LF and its approved working bytes are CRLF. The lockfile requires LF. Explicit attributes reproduce both without changing a pin. The broker creates the scratch parent before starting a worker. |
| Gateway ownership | verified | 12 supervision cases passed. The executable reported by Windows is the physical path even when the interpreter launches through a junction. Compare the resolved executable exactly, reject stale records and retain the PID, creation time and live image checks. This suite uses a fixture child process. |
| Desktop and model validation | integrated | No unattended desktop result or provider qualification follows from these tests. Use the separate canary procedures in the audit. |

Run from a separate checkout with the dependency environments listed in the audit.

```powershell
git ls-files --eol -- integrations/mcp-standard/sdk_client.py config/mcp-requirements.lock
.\.venv\Scripts\python.exe scripts/check-pinned-hashes.py
.\.venv\Scripts\python.exe -m pytest -q services/broker/tests/test_standard_mcp.py services/broker/tests/test_sdk_diagnostics.py services/broker/tests/test_workflows.py services/broker/tests/test_m17_supervision.py services/broker/tests/test_hermes_gateway.py
```

The checker skips missing files. The explicit bridge test also exercises the worker interpreter and script pins. Prepare reviewed worker environments first. Never regenerate manifests to make a mismatch disappear.

## Branch boundaries

| Checkout | Role | Disposition |
|---|---|---|
| main c98ad22 → feat/benchmarks e2f62eb | Windows broker, pinned Hermes and M2 | Repair and measure this path |
| v1/desktop-actions ff16e7a and codex/v1-completion 90c6349 | Divergent desktop work including foreground typing, provider evidence and separate consent logic | Preserve separately. No claim that its controls or capabilities are present on main |
| core/autonomous-session d1707d7 plus local work | CORE policy sandbox, verifier, split guards, research notes and training | Leave unchanged. Its ten-week roadmap governs model experiments. The local Week 1 note records a laptop round trip and leaves the 4B Kaggle checkpoint open |

The benchmark work here exercises the production broker boundary. CORE's sandbox evaluates policies on research tasks. Neither runtime smoke tests nor scripted fixture passes are training, gate, confirmation or sealed evidence. No research data is imported into the broker checkout.
## Static checks and host regression

**verified** on this checkout with the linked dependencies. The clean Git index export matched both MCP pins. The complete broker run passed 736 tests after the typing repairs, including the new malformed pointer receipt case. There was one Starlette/AnyIO deprecation warning. Strict mypy passed 62 source files. Ruff lint, TypeScript, ESLint, Prettier, 100 Vitest tests and 13 Rust tests passed. The offline release build embedded 4/4 assets, with a Vite large-chunk warning. No change to compiler strictness, runtime eligibility or tool policy was required.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m mypy services/broker/src
.\.venv\Scripts\python.exe -m ruff check services/broker services/tts
.\.venv\Scripts\python.exe -m ruff format --check services/broker services/tts
pnpm test
pnpm check
cargo test --offline --locked --manifest-path apps/desktop/src-tauri/Cargo.toml
```

## Trace attribution and native checks

**verified** broker cancellation replay. The initial cancellation benchmark surfaced an execution-trace validation error for a partial answer with no provider binding. A trace now reports an unbound route instead of inferring a model from answer metadata or the provisional OpenRouter default. Bound local and simulated routes are schema-valid. Hermes attribution requires run evidence. Run `python -m pytest -q services/broker/tests/test_broker.py::test_cancel_and_backpressure services/broker/tests/test_voice.py::test_trace_has_stable_attempt_and_no_content`.

**integrated**, Windows acceptance open. The 16 December release canary `7A6DC454` started Hermes 0.23.2 (health 200) with simulated inference. The guarded suite scored 16/18 and marked the run ATTENDED-INVALID with 81 outside-input events and three mode changes. Both plain chat and restart persistence had successful broker states but failed display assertions. The test reported zero orphan processes and a free gateway port at exit. The separate Explain test saw an input age of 11.2 seconds after the wait, below the required 90 seconds, and refused to move the pointer. No live-model score. Reproduce only on a reserved desktop using the audit procedures. No guard was relaxed.
