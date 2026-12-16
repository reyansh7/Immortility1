# Phase 3 Windows

**Verified on 2026-12-16.** Fresh release SHA-256 C8E2DB799E8CD4196CAF0F53B14156CF835A7B7F91C8537C2A8DC8DE72415350. Embedded frontend, isolated data, simulated inference and a real local Hermes gateway. The guard stopped two attempts (one outside input before case 1, then four during/after case 13, 14/18). Both remain invalid. With a new profile the run from 19:02:38 to 19:05:53 IST returned **18/18 clean_run=true**, unattended, zero outside input or mode drift, no orphan or listener. The owned gateway was terminated and replaced by PID 10564. Gateway startup reached health 200 and runtime ready. Case 17 confirmed visible prior history after relaunch, a new completed turn, the earlier durable approval record and the “Memory retrieved” timeline entry. See %LOCALAPPDATA%/Immortility/canary-p3-1612c/window-suite.json and gateway-steps.log.

Run the guard tests and fresh release [procedure](PHASE2_WINDOWS.md) in an authorized idle window only. In addition to the standard canary flags, create memory-v1.json containing `{"enabled":true}`. Before launching, use the broker virtual environment with services/broker/src on PYTHONPATH, only in an empty disposable profile. Pass its directory as the first argument.

~~~python
from pathlib import Path
import sys
from immortility_broker.store import Store
from immortility_broker.memory_v1 import MemoryStore

s = Store(Path(sys.argv[1]) / "state.sqlite3")
m = MemoryStore(s.db)
m.write("My SIM chat theme is cobalt.", category="profile", source="user")
s.db.commit()
s.db.close()
~~~

For Explain, initialize a separate empty Store without the memory and use its directory as -Source. Specify a fresh -Canary under %LOCALAPPDATA%/Immortility beginning with canary-explain-. The broker checks a revocable PID marker before observation. The pinned observer checks the window owner and UIA root before reading text and skips selection, foreground metadata and OCR. A linked .venv-observer outside the checkout was rejected. This worktree now uses local hash-verified files and retains the original junction under .venv-observer-junction-backup. Re-run scripts/check-pinned-hashes.py and reviewed_observer() before live use.

**Verified separately.** The first attempt confirmed cancellation but failed before preview because of the external junction. With the local runtime, %TEMP%/immortility-audit-c98ad22/explain-p3-d.json reports 12/12, unattended. Read 3886 ms, answer 16214 ms. The live response explained that Enter sends and Shift+Enter makes a new line. Verified preview content, local-only mode, countdown cancellation, no cloud calls, no tools, no memory growth, cloud-mode button disabled. The grant was removed before inference. Revocation denial on a second request was tested at the broker boundary with an offline observer. These checks cover one synthetic prompt, not general visual reasoning.
