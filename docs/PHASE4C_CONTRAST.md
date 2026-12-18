# R2 matched contrast diagnostic

Registered after R0 and R1, before new calls. R0 had no successful repaired pairs. Its contrast arm received the positive example alone and therefore did not test a negative example. Keep that null manipulation in the raw results. Use the same twelve pilot tasks per model, counterbalance order, hold the nearest positive fixed, add only the nearest failed nonempty first proposal and label it failed. Verify the training label again and assert all paired requests differ. Do not expose evaluation outcomes or expected plans. Same GO criterion as the main protocol. This is an exploratory follow-up on reused development tasks.

Run once per study file from the worktree root in the same isolated environment. Pass the original study path as the first argument to Python on stdin.

```powershell
$study = Read-Host 'Primary study JSONL path'
@'
import json,sys
from pathlib import Path
from benchmarks.p4c_live import record,run
from benchmarks.p4c_report import read_capture,experiences,stats
from benchmarks.p4c_study import stream,rank,example,predict,decode,judge,actions
from benchmarks.semantic_dev import dev_set

meta,raw=read_capture(Path(sys.argv[1]),False)
train=[r for r in raw if r["kind"]=="train"]
verified=experiences(train)
pool={t.name:t for t in stream()}
failed=[(pool[r["task"]],decode(json.dumps(r["plan"]))) for r in train
        if r["arm"]=="first" and not r["correct"] and r["plan"]]
assert failed and all(not judge(t,p)["correct"] for t,p in failed)
cases=[(k,t) for i,(k,t) in enumerate(dev_set()) if i<66 and i%11 in (0,6)]
assert len(cases)==12
arms={"positive":[],"contrast":[]}

def experiment(s):
    for i,(kind,t) in enumerate(cases):
        positive=example(rank(t,verified)[0])
        neg,bad=rank(t,failed)[0]
        assert t.goal!=neg.goal
        negative="Failed example (do not imitate): "+neg.goal+"\n"+json.dumps(actions(bad))+"\n"
        for label in list(arms)[::1 if i%2 else -1]:
            prefix=positive+(negative if label=="contrast" else "")
            row=record(s,lambda:predict(s,t,prefix))
            row.update(arm=label,task=t.name,kind=kind,source=meta["sha256"])
            arms[label].append(row)
            yield row

run("contrast",meta["model"],experiment)
for label,rows in arms.items():
    assert len(rows)==12
    print(label,json.dumps(stats(rows)))
assert all(a["api"][0]["request_sha"]!=b["api"][0]["request_sha"] for a,b in zip(*arms.values()))
'@ | & $py - $study
```
