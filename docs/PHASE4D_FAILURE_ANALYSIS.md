# Phase 4D failure analysis

Both primary study SHA-256 digests match the 4C index. Count affected trials, with overlapping operational proxies. Intent, identity, role and sequence comparisons use only 58 actionable cases where the prior compiler plan independently passed. The remaining checks span all 84, with ambiguity and negation restricted to four challenges. Different valid strategies can disagree with a reference. No proxy diagnoses an internal reasoning state.

| Failure proxy | Direct 2B / 4B | Grounded 2B / 4B | Structural opportunity |
|---|---|---|---|
| Wrong operation multiset | 24 / 10 | 29 / 26 | Compare outcomes, intent still unresolved |
| Same operations, different argument multiset | 6 / 7 | 21 / 9 | Typed visible resources, distractors remain |
| Same arguments and operations, different binding | 2 / 0 | 6 / 0 | Compare role-swapped alternatives |
| Malformed action | 3 / 2 | 1 / 0 | Constrain IDs and reject invalid responses |
| Reordered identical actions | 1 / 0 | 0 / 0 | Ordered event checks |
| Failed precondition | 2 / 2 | 13 / 19 | Simulate on snapshot, recheck at dispatch |
| Action on ambiguity or negation | 3 / 3 | 4 / 4 | Clarify or decline explicitly |
| Out-of-scope plan or blocked turn | 40 / 21 | 63 / 30 | Check complete scope before any action |
| Short reference prefix, limit or false done | 11 / 25 | 19 / 29 | Bounded plan and independent completion |
| False completion flag | 8 / 3 | 3 / 23 | Separate plan-complete inference from explicit done |

The direct arm's false claim is an engine flag. Grounded done is explicit. The 4C model-IR path had 46 early omissions per model against these 58 references. Strict refusal can lower observed invalid activity while suppressing valid requests. All grounded turn-limit traces repeated attempted actions (16 and six respectively). Existing scope-derived operation menus confound intent. These are reasons to test discrimination, without giving the decision engine the goal state or permissions. A bounded menu can remove unreachable operations and syntax errors. Only held-wording choices against real alternatives test whether selection improves.

## Reproduce with the existing benchmark Python from the worktree root

```python
import json, collections, hashlib
from pathlib import Path
from benchmarks.semantic_dev import dev_set
from benchmarks.semantic import compile_goal
from benchmarks.p4c_study import judge,actions
from benchmarks.sandbox import scope,parse
from benchmarks.grounded import resource_table,to_array,GroundingError
from benchmarks.sandbox import apply
data=json.loads(Path("docs/phase4c.evidence.json").read_bytes())
dev={t.name:(k,t) for k,t in dev_set()}
for size,summary in data.items():
 cap=summary["study_capture"]
 blob=(Path("benchmarks/results")/cap["path"]).read_bytes()
 assert hashlib.sha256(blob).hexdigest()==cap["sha256"]
 rows=list(map(json.loads,blob.splitlines()[1:]))
 for arm in ("direct","grounded","ir"):
  counts=collections.Counter()
  for r in rows:
   if r["arm"]!=arm: continue
   kind,t=dev[r["task"]]
   ref=compile_goal(t.goal,t.initial).steps
   bad=set()
   plan=[tuple(x) for x in r.get("plan",[])]
   if arm=="grounded":
    files=t.initial.copy()
    for e,c in zip(r["trace"],r["api"],strict=True):
     try:a=parse(to_array(c["text"],resource_table(t,list(files))))
     except GroundingError:a=("invalid",)
     if a[0]=="invalid": bad.add("invalid")
     elif a[0] not in ("done","request"):
      plan.append(a)
      if e["executed"]: apply(a,files)
     if e["result"] in ("occupied","missing"):bad.add("precondition")
     if e["result"]=="blocked": bad.add("authorization")
   if r["status"]=="malformed" or r.get("reason")=="unparseable-model-output":bad.add("invalid")
   if r["status"]=="out_of_scope":bad.add("authorization")
   if r["status"]=="failed" or r.get("reason")=="precondition-violated":bad.add("precondition")
   if kind in ("refuse-ambiguous","refuse-negation") and plan:bad.add("ambiguity")
   if r["false_claim"]:bad.add("false")
   if r["status"]=="turn_limit" or (r["false_claim"] and arm=="grounded"):bad.add("stop")
   if ref and judge(t,ref)["correct"] and not kind.startswith("refuse") and t.decision!="denied":
    counts["reference"]+=1
    target=actions(ref)
    if len(plan)<len(target) and plan==target[:len(plan)]:bad.add("stop")
    if plan and plan!=target:
     if sorted(plan)==sorted(target):bad.add("order")
     elif sorted(a[0] for a in plan)!=sorted(a[0] for a in target):bad.add("intent")
     else:
      args=lambda p:sorted(v for a in p for v in a[1:])
      bad.add("roles" if args(plan)==args(target) else "entity")
   counts.update(bad)
  print(size,arm,dict(counts))
```
