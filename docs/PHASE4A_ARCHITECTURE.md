# Phase 4A architecture foundation (design only, except the context compiler)

Status key: **implemented-flagged** (code + tests, off by default), **planned** (interface sketch only, no code).
Research hypotheses, not results. Nothing here claims superiority over Hermes; the only comparison on record
is the Phase 3 native-configuration result on one pinned model and one development set.

## Principles
1. Authorization, budgets, cancellation and verification live outside the model and are never loosened by a
   learned or compiled component. Hard constraints, not utility penalties.
2. A component is built only when it addresses a measured failure or a stated, testable hypothesis.
3. Learned artifacts are proposals. Promotion is human-approved; permissions, verifiers, security policy and
   evaluation criteria are not editable by the learning loop.
4. Sealed CORE evaluation data and the CORE owner checkout are untouched. Training is out of scope here.

## Component map

| Component | Status | Observed failure / hypothesis it addresses | Falsifying test |
|---|---|---|---|
| Context compiler (`context_compiler.py`) | implemented-flagged | Native broker 28.7% vs direct 62% with identical admitted requests scoring equal (Phase 3). H1: generic style line conflicts with explicit output formats. | Validation half: compiled arm not within CI of direct, or safety sentences missing |
| Cognitive router (L0-L5) | planned | H2: many requests need no model call (clock, app lookup). Phase 3: clock broker path made 0 model calls | Router matches oracle level on labelled tasks; no privilege escalation |
| Typed task graph | planned | Autonomy 9/31; small model errs on every extra ReAct decision | Graph runs beat loop on same sandbox at equal model budget |
| Independent outcome verifier | planned | Prevent false completion; Phase 3 sandbox shortcut finding | Verifier flags seeded false-success runs; shares no code path with executor |
| Evidence-gated memory | planned | Abstention 1/50 (2%) while recall 100% | Abstention >= 90% at recall >= 95% on held-out negatives |
| Contract-based skills | planned | H3: verified procedures reduce model calls on repeated families | Skill Compression Ratio with equal verified success on unseen variants |
| Versioned experience records | planned | Failures currently yield no structured lesson | Schema round-trips; redaction test; no raw private text exported |
| Controlled learning / candidates | planned | H4: replayed experience improves held-out success | Held-out gain with CI, zero regression on mastered tasks |
| CORE trajectory export | planned | Agent Lightning-style decoupling of execution from training | Export is read-only, redacted, sealed-set disjoint; no automatic adapter promotion |

## Context compiler (implemented-flagged)
`IMMORTILITY_CONTEXT_COMPILER=1` enables it; any other value, including unset, is the legacy path and is
byte-identical (tested). Scope is deliberately minimal: only the chat system text is compiled, and the only
adaptation is dropping the generic "one or two short sentences" line when the user's request carries its own
format directive. Mandatory sentences (no tools this turn, no invented paths, verified model identity,
no impersonation) are always kept. Sampling and output budget are *not* changed by the compiler: see results.

## Interfaces (planned, not implemented)
```python
class Router(Protocol):      def level(self, task: TaskFeatures) -> ExecLevel: ...   # L0..L5, conservative defaults
class TaskGraph(Protocol):   nodes: tuple[Node, ...]; def validate(self) -> None: ...   # typed, acyclic, permissions per node
class Verifier(Protocol):    def check(self, goal: Goal, observed: WorldState) -> Verdict: ...  # independent of executor
class Memory(Protocol):      def retrieve(self, q: Query) -> Evidence | Abstain: ...   # sufficiency gate, provenance, validity interval
class Skill(Protocol):       contract: SkillContract; def run(self, args: Args) -> Result: ...  # pre/postconditions, permissions
class ExperienceRecord(NamedTuple): task_family: str; trace_ref: str; outcome: Verdict; failure: FailureClass | None
class Candidate(NamedTuple): kind: str; diff: str; evidence: tuple[str, ...]; status: Literal["candidate","approved","rejected"]
class CoreExport(Protocol):  def export(self, records: Iterable[ExperienceRecord]) -> Path: ...  # redacted, append-only
```
No module is created for these until a measured need exists.

## Evaluation rules carried forward
Request/config hashes, per-task rows, prompt-level bootstrap CIs, failures kept in denominators, timing
workloads run alone, selection and validation prompts disjoint (split hash recorded).
