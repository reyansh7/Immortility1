# Memory retrieval and provenance

The broker packs at most eight eligible memory records into the existing prompt budget. Its authenticated event stream adds a memory.recalled audit notice for nonempty context. References contain the item ID, category, source and score. Resolve them through the existing memory inspector. The audit event contains no recalled body, full query, URL or raw provenance. Deleting an item does not resurrect its contents through this event. Command Center distinguishes retrieval from model routing.

Repeated corrections now link to the immediate predecessor. FTS and vector queries restrict project and working-session scope before their candidate limits. Lexical retrieval also removes expired working records before ranking. The final eligibility checks remain in force. The 70-decoy project test returned no hits before the change and the sole in-scope item afterward. The correction-chain test previously pointed at the first record and now points at the second.

Reproduce on Windows from the branch root.

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q services/broker/tests/test_m2_memory_v1.py services/broker/tests/test_m2_memory_embed.py
pnpm --filter @immortility/desktop test src/command/timeline.test.ts
~~~

Verified in broker tests and Vitest. The earlier packaged desktop run predates this timeline change. Legacy session history and free-form notes have separate storage and are outside this provenance event.
