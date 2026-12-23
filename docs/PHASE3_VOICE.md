# Phase 3 voice

Run `$env:IMMORTILITY_CANARY_SPEAKER='1'; ./scripts/phase3-sample.ps1 -Run voice` only for an announced speaker check. Without that environment variable the audible check is off. Requires the existing local voice environments and models and the pinned loopback Qwen service. Synthetic question audio only. No system volume changes.

## Initial isolated run on 17 December

%LOCALAPPDATA%/Immortility/canary-m2-voice-9pu_52i1/voice-e2e.json and benchmarks/results/p3-voice-639330469358410802.csv. The application submitted all four questions, got four accepted answers, and made zero model calls on the clock request. The accuracy gate failed. Whisper changed “What” to “Life” in the six-word France question. Peak level across replies was −11.2 dBFS. Re-transcribing synthesized answers gave WER 0, 0, .467, .545, a rough intelligibility proxy affected by number and time normalization. This does not establish listener quality.

|Synthetic turn|STT ms|resident STT replay ms|broker ms|first PCM ms|render ms|total to WAV ms|
|---|---:|---:|---:|---:|---:|---:|
|France|5808|1278|10716|53375|56309|72862|
|Ringed planet|3266|1071|1380|25062|29943|34621|
|Week|2923|965|1305|23171|28172|32411|
|Clock|2894|893|95|25391|26682|29683|

No TTS process reuse. First PCM inside the worker excludes startup and transport. DSP accounted for just 12–22 ms per reply. Worker cleanup after each normal transcription and fixture render called global stop, including the prewarmed speech process. The fix reaps only the one-shot process after a successful record, transcribe or render. Failure, cancellation and explicit stop retain full cleanup. Resident Whisper is a separate CPU replay after 829 ms setup. Production still starts one-shot transcription.

The standalone speaker check opened the output stream at 1444 ms with 93 ms reported buffering and completed at 4755 ms. Silent playback interruption completed in 5 ms and a missing output device was rejected. These measurements cannot establish time to physically audible speech. System-wide CPU 8–63%, GPU 0–94%, VRAM 228–4239 MiB, available RAM 1614–4833 MiB of about 15655 MiB. No overlapping project benchmark was scheduled.

## Repeat after cleanup fix

%LOCALAPPDATA%/Immortility/canary-m2-voice-5flogqus/voice-e2e.json and p3-voice-639330477924346624.csv. The same TTS process served all three subsequent turns. Four accepted answers, zero calls for the clock, no microphone capture. **Failed the zero word error gate** again with 0.333 WER on the first question and zero on the remaining three. Both the normal and resident recognizers made errors on the same clip.

|Synthetic turn|STT ms|resident STT replay ms|broker ms|first PCM ms|chunks|render ms|total to WAV ms|
|---|---:|---:|---:|---:|---:|---:|---:|
|France|5280|1274|12176|54235|1|57270|74742|
|Ringed planet|3370|978|1554|2468|2|6545|11493|
|Week|3526|996|1481|1829|2|5749|10773|
|Clock|2801|999|110|4969|1|4970|7888|

Median rendering over the last three turns fell from 28172 to 5749 ms. Median first PCM fell from 25062 to 2468 ms. Nearest-rank p50 to WAV was 10773 ms, p95 74742 ms. Variations in generated speech length and resource pressure prevent a causal speedup estimate. The resident replay passed 1.5 s, clock passed 250 ms and cancellation passed 200 ms. Production transcription, first buffer and complete latency remain too slow. First PCM is timed inside the synthesizer. No acoustic onset measurement. Speech delivery yielded multiple chunks on two turns. No claim of complete model-to-audio streaming.

Output stream readiness was 2514 ms with 93 ms reported buffering, total 5923 ms. Silent playback cancellation completed in 9 ms. Invalid device rejected. Roundtrip WER was .125, 0, .412 and .727. Peak −11.3 dBFS. CPU 19–99%, GPU 0–90%, VRAM 235–3987 MiB, available RAM 538–3500 MiB. The first test and the repeat both exited 1. WER and prewarming require further work.

For a separate participant test, use the local canary's Voice controls. An operator must explicitly allow the microphone and hold the push-to-talk control. Release to stop and use Stop speaking to interrupt playback. Keep continuous listening off. No live participant test ran.
