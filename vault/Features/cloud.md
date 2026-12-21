# PipeVoice Cloud: the 30 free minutes (app half, 2.54.0)

No card, no sign-up. Build spec: `spec/BUILD-app-trial.md`.

## How it works
- "Try Cloud free" (first screen, or Settings) calls `cloud.start_trial()`. That writes `trial.json` (id `pvt_` + 32 hex) and makes no network request. Starting and updating the trial run under one cross-process lock (`pipevoice.lock`), so two processes never write two IDs.
- `Config.save` writes only the fields that changed since the file was read, under the same lock. An old copy of the settings (the running app, an open Settings window) cannot turn Cloud back on or undo another window's Voices, profiles or folder.
- Each Cloud clip sends `Authorization: Bearer <credential>`. A paid key always wins over the trial. Before every part uploads, the app reads `config.json` again: the clip's own route (its Voice or app profile, else the main engine) must still say Cloud. If Cloud was switched off after the clip began, or the file is missing, locked or damaged, nothing is sent and local does the whole clip.
- Server replies: 200 gives `used_seconds` and `cap_seconds`; 402 `trial_used` ends the trial; 403 `trial_unavailable` blocks trial clips for 1 hour; 503 `trial_busy` falls back for that clip only.
- A clip that fails for any reason is redone whole by local Whisper.
- A message counts as sent only after the tray took it; otherwise it is tried again after the next clip. 5 minutes left: one message. Trial over: the engine on disk becomes `local`, one message, and Settings opens once on the next update screen.

## Where the code lives
`config.py` (`file_lock`, merge in `save`), `cloud.py` (trial file), `engines/cloud_engine.py` (credential, replies), `app.py` (`_trial_notices`, `_fallback_text`, `_announce_update`), `welcome.py` (four Cloud card states), `settings.py` (`_cloud_draw_state`).

## Not verified
No Windows run. The Settings window stealing focus on screen 8 is untested on a real desktop.

**Known limit (2026-12-21):** turning Cloud off (main engine, a Voice or an app profile) stops every part that has not started uploading. A part whose upload starts in the same instant as the save can still be sent. Closing that fully would lock Settings for the whole upload.
