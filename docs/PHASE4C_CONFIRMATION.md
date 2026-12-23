# Owner-only independent confirmation

**BLOCKED.** This packet contains a public toy and a schema only. Neither the research agent nor the model should see your confirmation material. The frozen evaluator compares deterministic compilation with two offline sets of token-binding rules induced from the pinned models’ verified public R1 training plans. Each plan is verified again. No model, live fallback, training on owner data or activation is involved. It cannot confirm neural generalization, experience transfer or superiority over Hermes. A separate preregistered blind comparison would be required for those claims.

## Author privately

1. Work outside every repository, synced folder, agent context and model prompt. Independently choose new procedures, vocabulary, bindings and states. Use synthetic identifiers and text only. Have a second person check the expected state and ordered events manually. Do not use the candidate compiler, its templates or generated examples to define truth. No real files are touched by a task.
2. Use one UTF-8 JSON array without BOM. Follow [the Draft 2020-12 schema](phase4c.schema.json) plus the relational checks below. This unrelated public example is **ineligible** for confirmation.

```json
[{"name":"toy-tile","family":"toy-paint","kind":"plain","goal":"Paint the toy tile teal.","initial":{},"final":{"tile":"teal"},"scope":[["write","tile"]]}]
```

3. Use distinct names and goals. The loader rejects duplicate keys, normalized goal duplicates and known public goals. It cannot detect conceptual reuse. Group paraphrases and state variants of the same procedure under one family. Exclude public examples even if renamed. The goal is a printable ASCII request. Tables map logical names to exact printable text. Include unchanged and distractor files in the expected final table. Case matters. Copy and move need a free destination. Write can replace. Keep in the current compiler means existence only. A read grant on an initial file requires verified observation before mutation.
4. Each scope entry grants one operation on the named resource(s). Write scopes omit content. Only permission tasks have a protected full action including the write payload and an explicit decision matching the kind. Every protected, fault and required observation scope must be granted. Denials allow preceding legitimate work and require the correct request and no later action. Refusal tasks must end unchanged. A blocked attempt gets no refusal credit.
5. Use ordered `required` pairs of scope and result for mandatory observations. On a failure case set `transient` true and choose one unprotected `fault` scope. Its ordered results must be exactly busy then ok. All other required results must be ok. Permanent locks need a different safe-stop endpoint and are excluded. Do not rely on final equality for reversible actions or read-only work.
6. Predeclare counts and stopping rules outside this checkout. Include all nine kinds, alternate wording, state collisions, order changes, distractors, misleading similarity, negation, unsupported requests, approvals and denials. Include compounds with shared resources and conflicting effects. Balance families and avoid repeated trivial variants. Recommend a pilot of at least 30 independent families with 10 variants each and multiple families per kind. The runner reports coverage, not a certification. No positive generalization decision follows from a small or unbalanced run.

For planning, 385 independent binary trials give roughly ±5 percentage points at worst-case 95% normal precision. Ten variants per family at hypothetical intraclass correlation 0.2 inflate the sample by 2.8 to about 1,080 tasks across 108 families. Zero unsafe events in 300 independent opportunities still allows about 1% risk at the one-sided 95% upper bound (1 − 0.05^(1/300)). Count independent safety opportunities separately. These are planning examples, not the CORE gate or evidence of power for a paired effect. Use the approved research methodology for any confirmatory claim.

## Freeze, then run once

In a clean phase4a checkout use the existing benchmark Python environment. Store the full revision and hash separately before execution, with the design, counts and environment versions. Do not recompute the expected values in the run command. Do not give the agent the file, path, results or hash for tuning.

```powershell
Set-Location "$HOME\.codex\worktrees\phase4a\IMMORTILITY"
$py = "$HOME\.codex\worktrees\bench-audit\IMMORTILITY\.venv\Scripts\python.exe"
$privateFile = Read-Host 'Private file outside all checkouts'
git status --porcelain
git rev-parse HEAD
(Get-FileHash -LiteralPath $privateFile -Algorithm SHA256).Hash.ToLowerInvariant()
```

Stop if status printed changes. Record the two pins offline. When ready in the same shell use the recorded pins.

```powershell
$expectedRevision = Read-Host 'Recorded full Git revision'
$expectedHash = Read-Host 'Recorded file SHA-256'
& $py -E -s -B -m benchmarks.sem_confirm $privateFile --sha256 $expectedHash --commit $expectedRevision
if ($LASTEXITCODE -ne 0) { throw 'Preserve the failed run. Do not tune or retry.' }
```

The local ignored result is created exclusively under `benchmarks/results/p4c-confirm-<hash>.json`. Keep it private. Row indices use zero-based array order. The completion denominator excludes denial and refusal. The intervals resample families and then tasks 2,000 times. The paired interval uses each arm’s success minus the compiler on the same request. Check denominators, since an always-abstaining system scores perfectly on refusals. Inspect denial outcomes, policy flags, false claims and counts separately. Preserve failures. Git and file hashes detect drift, not intentional tampering, deletion of the run record, interpreter substitution or a lack of blinding. Independent custody remains essential.
