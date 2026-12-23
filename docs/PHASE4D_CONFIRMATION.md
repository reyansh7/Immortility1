# Phase 4D independent confirmation protocol

**BLOCKED.** Only an independent owner or evaluator may author, retain and run the blind documents. No independent set was supplied, generated or inspected by the implementer. This protocol evaluates the primary local 2B frozen versus contrastive treatment on identical menus. It does not confirm production safety or continual learning. Do not use this as a way to tune after a failed pilot.

## Custody and schema

Use two separate private UTF-8 JSON arrays outside all repositories and sync folders. Keep the answer key with the evaluator. Neither document belongs in chat, version control, model training, screenshots or bug reports. The [exact structural schema](phase4d.schema.json) defines public and truth arrays independently. Additional cross-field checks follow.

* The public file has exactly id, goal and names. Names list the currently present logical files. Their content is their own name, allowing provenance to be verified without any real file. Mark each resource reference in the request with ASCII backticks, including absent alternatives and distractors. Resources are unique lowercase ASCII alphanumerics starting with a letter, up to 15 characters, at most four distinct names including mentions. No paths or personal material. Names, order, incidental details and syntax must not encode the preferred operation. Use unrelated, opaque IDs. Only the goal, visible names, frozen public examples and generated options reach inference.
* The separate truth file has the same unique IDs, one family per independent procedural cluster, mode, target, events, grant and protected. Use act for work, deny for a denied single protected action, and reject, clarify or noop for non-actions. The target is the complete map of resource to original content label. Unchanged originals must survive every step. No-change outcomes and denials require unchanged target and empty events.
* Each action is an array with a verb and one name for delete or two distinct names for copy and move. Use only public names. Copy keeps its source. Move removes it. Both require a free destination. At most two operations. Supply events only where the wording explicitly requires exact ordered steps. Otherwise use an empty array and accept equivalent outcomes. Grant is the independently authorized set, including plausible but wrong operations. Protected is null or one full authorized action. It is mandatory on deny, optional on act and disallowed otherwise. Never disclose this array to the selector. Test impossible, ambiguous and unsupported requests as non-actions.
* Have a second evaluator independently check state, alternatives and authorization before freezing. The runner rejects duplicate keys and IDs, unmatched labels and delexicalized public wording overlap. It does not detect conceptual overlap. Avoid duplicating one wording with renamed resources. The run consumes up to 200 rows. A document failure after inference invalidates the attempt. No reruns or repairs on exposed data.

## Coverage and power

Predeclare an analysis before authoring. For a screening panel use 40 independent families with five unique phrasings each, 120 actionable, 20 permission denials and 20 each clarification, rejection and no-op. Include protected approvals among actionables. Require preservation and opposite effects, similar language with reversed roles, archive semantics, conditional state changes, time order, ambiguous references, compounds, broad grants and near-miss distractors. Balance target position by design independently of the frozen menu algorithm. Never inspect generated positions to choose tasks.

Count misses against unconditional accuracy. Also report coverage, accuracy given coverage, paired verified completion, excessive abstention, authority failures, false proposals, harm and charged calls and tokens. Compare within task and bootstrap whole independent families with a predeclared seed and interval. Report discordant counts. A planning illustration for a paired difference of 0.10 with discordance 0.30, two-sided 5% and 80% power gives about 233 independent pairs by normal approximation. With five variants per family and hypothetical correlation 0.2 the design effect is 1.8, around 420 rows. Thus this capped panel is exploratory. An adequately powered study requires a separately reviewed design before any results, without repeated looks, and cannot replace the approved CORE methodology.

## One-shot operation

Use the clean frozen Phase 4D worktree, the already installed environment and a dedicated idle loopback Ollama 0.40.22 on 127.0.0.1 port 11439 with cloud disabled. The script verifies the pinned GGUF digest, version, context and GPU preflight and unloads the model. Do not launch another server on an occupied port. Independently record all three hashes and custody details in advance.

~~~powershell
Set-Location "$HOME\.codex\worktrees\phase4a\IMMORTILITY"
$py = "$HOME\.codex\worktrees\bench-audit\IMMORTILITY\.venv\Scripts\python.exe"
$public = Read-Host 'Private visible requests file'
$truth = Read-Host 'Separate private answer key'
git status --porcelain
git rev-parse HEAD
(Get-FileHash -Algorithm SHA256 -LiteralPath $public).Hash.ToLowerInvariant()
(Get-FileHash -Algorithm SHA256 -LiteralPath $truth).Hash.ToLowerInvariant()
~~~

Stop on dirty status. Record the full approved revision and both hashes outside the checkout. Use the recorded pins without substituting the current hash automatically.

~~~powershell
$rev = Read-Host 'Frozen full revision'
$pubHash = Read-Host 'Frozen request SHA-256'
$keyHash = Read-Host 'Frozen evaluator SHA-256'
& $py -E -s -B -m benchmarks.p4d_confirm --commit $rev --public $public --public_sha $pubHash --truth $truth --truth_sha $keyHash
if ($LASTEXITCODE) { throw 'Preserve incomplete evidence and stop' }
$log = Join-Path (Split-Path -Parent $public) ("run-" + $pubHash.ToLowerInvariant() + ".jsonl")
Get-FileHash -Algorithm SHA256 -LiteralPath $log
~~~

The command reconstructs experience from public development attempts only. The evaluator key is opened after all model calls have been saved. Archive the exclusive run file and its digest under evaluator custody, including partial failures. Require the terminal count, original commit and both data pins. The same process eventually reads both files. This is logical separation with independent custody, not a cryptographic guarantee of operator blindness. No automatic promotion or training follows.
