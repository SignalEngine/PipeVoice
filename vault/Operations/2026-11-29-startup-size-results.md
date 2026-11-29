# PipeVoice start-up and size: results (2026-11-29)

Answers the brief `vault/Plans/2026-11-29-startup-size-behaviour-tests-brief.md` (its be-ambitious header applies: the external check is Windows-measured numbers).

Source: `tools/measure_startup.ps1 -Imports` on James's PC (Snapdragon X X1P64100, 16 GB, Windows 11 Home), installed build from 2026-11-27 20:04 (v2.52.0). Installer size from the GitHub release asset.

## Numbers (KNOW, measured)
- Start-up, launch to ready port: first run 564 ms, median 517 ms, fastest 506 ms (5 runs). The first run is closest to a cold start. A true cold start needs a reboot.
- Installer: 93.06 MB (v2.52.0 Pipevoice-Setup.exe).
- Install: 322.6 MB in 2189 files.
- Biggest items: av.libs 62.6 MB, ctranslate2 59.3, onnxruntime 35.1, numpy.libs 20.0, PIL 14.0, cryptography 9.5, hf_xet 9.1, tokenizers 7.5.
- `import wisprlite.app` from source: 297 ms, which is about 57% of start-up. Slowest: wisprlite.audio 174 ms (sounddevice 105, numpy 65), wisprlite.autostart 55 ms.

## Reading (INFER)
- The exe is x64 (CI builds on windows-latest), so on this ARM PC it runs under emulation. It still starts in about 0.5 s.
- Ready port = after imports and App() set-up, before the hotkey threads start (a few ms more, not measured).
- Lazy-loading sounddevice/numpy only moves ~170 ms from start-up to the first key press. That is a poor trade.
- Local Whisper (ctranslate2 + onnxruntime + tokenizers) is ~102 MB of the 323 MB. It is the only big size lever. av.libs is used by screen recording and meeting video, so it stays.
- Small cuts (not tested): hf_xet 9.1 MB, mfc140u.dll 5.3 MB, and cryptography if nothing needs it. Together about 15-25 MB installed, probably under 10 MB of installer.

## Rust / Tauri verdict
Not worth a trial for start-up: it is already about 0.5 s. For size, a Rust app keeping local Whisper and screen recording would still ship native ML and video libraries. Most of the size gain would come from swapping the Whisper runtime, and Python can do that too.

## Proposed targets
- Start-up: keep under 1 s to the ready port (met now). Add a check so it does not regress.
- Size: make local Whisper an optional download (est. installer ~55-60 MB) OR stay at ~93 MB and only take the small cuts.

## James's decisions (2026-11-29)
- Size: small cuts only, keep offline Whisper built in.
- Start-up: no Rust/Tauri trial; add a regression check.
- Tests: run the suite in CI.

## What shipped (branch perf/startup-size-ci-tests)
- CI runs `pytest tests/` + the Deepgram e2e script on Windows before the build, and fails the build on a failure. Positive control: a planted `== 801` made run 46261982804 fail at "Run tests" (2 failed, 863 passed); the installer was not built.
- Fixed the 8 Windows test failures: 7 in test_transcribe_window (stub missed when the real `wisprlite.engines.transcribe` was already imported — also failed on Linux, Linux failures 16 -> 9), 1 in test_meeting (open WAV blocks temp-dir cleanup on Windows). Windows: 865 passed, 0 failed.
- CI prints install size, the 15 biggest `_internal` items and the installer size on every build.
- `--exclude-module win32ui` (drags in mfc140u.dll; nothing imports it at runtime). CI measured: install 306.3 -> 299.8 MB, installer 89.55 -> 87.49 MB. MCP and WinRT smoke tests still PASS.
- Kept: cryptography (pypdf needs it for AES-encrypted PDFs; without it pypdf falls back and cannot open them), hf_xet (huggingface_hub lists it as required).
- `tools/measure_startup.ps1 -MaxMs 1000` exits 1 over the limit; RELEASING.md runs it before promoting a prerelease. The `-MaxMs` branch has not been run (no PowerShell on the server).
