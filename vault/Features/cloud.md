# PipeVoice Cloud: the 30 free minutes (app half, 2.54.0)

No card, no sign-up. Build spec: `spec/BUILD-app-trial.md`.

## How it works
- "Try Cloud free" (first screen, or Settings) calls `cloud.start_trial()`. That writes `trial.json` (id `pvt_` + 32 hex) and makes no network request.
- Each Cloud clip sends `Authorization: Bearer <credential>`. A paid key always wins over the trial. Before every part uploads, the app reads `config.json` again: if Cloud was switched off after the clip began (or the file cannot be read), nothing is sent and local does the whole clip.
- Server replies: 200 gives `used_seconds` and `cap_seconds`; 402 `trial_used` ends the trial; 403 `trial_unavailable` blocks trial clips for 1 hour; 503 `trial_busy` falls back for that clip only.
- A clip that fails for any reason is redone whole by local Whisper.
- A message counts as sent only after the tray took it; otherwise it is tried again after the next clip. 5 minutes left: one message. Trial over: the engine on disk becomes `local`, one message, and Settings opens once on the next update screen.

## Where the code lives
`cloud.py` (trial file), `engines/cloud_engine.py` (credential, replies), `app.py` (`_trial_notices`, `_fallback_text`, `_announce_update`), `welcome.py` (four Cloud card states), `settings.py` (`_cloud_draw_state`).

## Not verified
No Windows run. The Settings window stealing focus on screen 8 is untested on a real desktop.
