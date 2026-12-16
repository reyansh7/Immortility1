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
