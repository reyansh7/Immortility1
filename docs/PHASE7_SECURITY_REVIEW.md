# Phase 7 security review

Two independent read-only reviews: one of the codebase at `8f37952` before changes (triage in `PHASE7_EXECPLAN.md`), and one
of the file-question feature after it was built. Neither executed code. Dispositions below; "fixed" means a test covers it.

## Review of the file-question feature

| # | Severity | Finding | Disposition |
|---|---|---|---|
| 1 | high | A finishing cancel could clear the next task's slot | fixed `e48a958` |
| 2 | high | Wrong answers could be labelled Verified: substring thresholds, a field added to itself, an earlier question choosing between files, loose field naming, unchecked operations | fixed `daefe6a`: only a plain named lookup is Verified; calculations and conditions say "check the working" |
| 3 | medium | Silent rounding and loose equality | fixed `daefe6a` |
| 4 | medium | A hostile listener on the model port can report the expected digest | **accepted**: the ordinary local chat trusts the same port; documented |
| 5 | medium | No total deadline or size cap on model replies | fixed `54751c7` |
| 6 | medium | Folder walk bounded only by depth and matches | fixed `daefe6a`, `54751c7` (entries and time) |
| 7 | medium | Folder switched during listing could redirect a ticked file | fixed `54751c7` |
| 8 | medium | Read state could outlive shutdown or a disabled feature | fixed `54751c7` |
| 9 | low | A file-derived answer could be sent to speech | fixed `54751c7` |
| 10 | low | Some secret-bearing file names were offered | fixed `54751c7`; a name list is not a secret scanner |
| S1 | low, suspected | Up to 160 characters of a Hermes failure detail are stored with the error | open |
| S2 | low, suspected | Repeated cancels during gateway start may report cancelled before teardown ends | open; teardown still runs |
| S3 | low, suspected | Earlier questions are not counted against the listing budget | open; three questions of 500 characters fit the window |

Reported sound by the reviewer: exact-path read allowlist, link and hard-link refusal, version pinning; no file values in the
interpretation prompt; local provider only; later turns, recall and memory exclude these tasks; replay and follow-up checks.

## Known limits (not defects the review raised)

- The article "a" can tell apart two sections that differ only by a letter `a`.
- A question that names a field the model leaves out is downgraded only when the field's words appear in the question.
- The webview chooses the files, as it already chooses the project folder.

## Test environment note

The desktop demonstration used a throwaway Python environment whose saved-key store reads as empty, so the owner's cloud keys
were never loaded, and a separate WebView profile. The installed app, its data and the sealed evaluation set were not touched.
