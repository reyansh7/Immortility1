# Windows and voice evidence

## Packaged canary

**BLOCKED for release.** The existing executable had SHA-256 7A6DC454CB95A03A50BB9672C2FFCF1785972880D4B650717AC0136B02DDA43F. The UI Automation run exercised the actual Tauri window with simulated model replies. Windows recorded 78 changes in last input outside the original automation grace periods, including 44 during the approval wait. The cause of those changes is unknown. No mode drift was recorded. The clean-run requirement failed.

The earlier invalid run passed 16 of 18 checks and failed plain reply and persistence. The new invalid run passed 16 of 18 including plain reply, clock, multistep, bad arguments, four denied actions, duplicate stream, concurrency, cancellation, approval, denial, expiry, continuation and production isolation. The observed initial window launch took 21,337 ms and relaunch took 52,512 ms. No final orphan or gateway listener was recorded.

Gateway crash recovery spawned a replacement but timed out after 91,650 ms. Restart failed the visible history check. UI Automation found the composer and 48 labels but zero simulated labels on the recorded timeout. A missing history assertion originally overwrote the first failure reason. The harness now preserves both. There is insufficient evidence to identify a production UI root cause. Explain-this preflight reported 7.4 s idle against the required 90 s and blocked before moving the pointer.

Subsequent hardening binds window discovery to the launched PID, removes global keystrokes and clipboard fallback, blocks further actions after outside input, restores the approval window in a finally block, and requires exactly 18 passes, uninterrupted input and complete cleanup. Failure to read the Windows input tick now blocks the test. The screen guard compares unrounded idle time and disallows a lower threshold. The script parser and six release-verdict checks passed. Rerun on a reserved unlocked desktop to verify live behavior. The recorded binary predates the memory timeline change.

Run the offline test at any time. Use a new, disposable canary directory for each actual desktop test. The following commands require the existing toolchain, pinned gateway and local Qwen. Reserve the machine first. Leave the microphone off. Never run alongside other UI automation or a live desktop instance.

~~~powershell
powershell.exe -NoProfile -File scripts/test-canary-guards.ps1
$target = "$env:TEMP\immortility-phase2-build"
.\scripts\build-canary.ps1 -TargetDir $target
$exe = "$target\release\immortility-desktop.exe"
$id = [guid]::NewGuid().ToString('N')
$c = "$env:LOCALAPPDATA\Immortility\canary-$id"
New-Item -ItemType Directory -Path $c -ErrorAction Stop
'{"enabled":true,"version":"0.23.2"}' | Set-Content "$c\hermes-gateway.json" -Encoding ascii
'{"enabled":true,"category":"simulated_model"}' | Set-Content "$c\simulated-inference.json" -Encoding ascii
'{"enabled":true}' | Set-Content "$c\local-tools.json" -Encoding ascii
@{enabled=$false;root=$PWD.Path;project_read_enabled=$true} | ConvertTo-Json | Set-Content "$c\workspace.json" -Encoding utf8NoBOM
powershell.exe -NoProfile -File scripts/desktop-window-suite.ps1 -Exe $exe -Canary $c
Start-Sleep -Seconds 95
powershell.exe -NoProfile -File scripts/explain-window-test.ps1 -Exe $exe -Source $c -Canary "$env:LOCALAPPDATA\Immortility\canary-explain-$id" -Out "$c\screen.json"
~~~

Local run evidence remains under %LOCALAPPDATA%\Immortility\canary-phase2-p21\window-suite.json. Check the clean_run field separately from the pass count.

## Voice

**VERIFIED with synthetic input only.** Piper speech went through Whisper CPU transcription, three live local Qwen tasks and a deterministic clock task, then INFERNAL rendered non-silent WAVs. Zero word errors on these four utterances. The local clock used zero model calls. Silent playback cancellation was confirmed in 10 ms. An unavailable output was rejected. No live microphone, audible speaker or first-spoken-sample measurement was performed.

| Synthetic request | STT ms | Broker ms | Render ms | Observed turn ms |
|---|---:|---:|---:|---:|
| Capital of France | 4619 | 2248 | 41467 | 48373 |
| Ringed planet | 3009 | 3569 | 61717 | 68307 |
| Days per week | 4362 | 3295 | 27234 | 34936 |
| Local clock | 2864 | 120 | 23948 | 26971 |

The monotonic timer starts before transcription and ends at WAV readiness. Nearest-rank p50 was 34,936 ms and p95 was 68,307 ms. With four observations p95 is the maximum. Speech rendering dominated. The run overlapped other checks. Repeat in isolation before comparing optimizations. The old sum of separate timers is not a valid baseline. An earlier attempt correctly refused an explicit voice tool grant with HTTP 403. The corrected test requests no capabilities and validates the deterministic clock route.

~~~powershell
$env:PYTHONPATH="$PWD\services\broker\src;$PWD\services\tts\src"
.\.venv\Scripts\python.exe scripts/voice-e2e-local.py
~~~

Local evidence remains under %LOCALAPPDATA%\Immortility\canary-m2-voice-l2zv_49c\voice-e2e.json.
