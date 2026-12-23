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

**Turning Cloud off mid-dictation (2026-12-21):** each upload checks the route and the key again as the last step before anything (headers included) leaves the PC. Known limit: a save in the few milliseconds between that check and the send is not seen, so that one part is sent. Closing it fully needs the settings lock held for the whole upload.

**Voices and App profiles windows:** only the fields written in the window are saved (even a write that only removes a space); every other stored field of that rule stays as read, including title filters. An untouched window saves nothing. If another window saved the same list since this one opened, Save refuses ("Close and reopen"); no merge. A card left as it was is saved exactly as read, so rules the form cannot show (title rules, title filters) stay.

## The one-time trial pop-up (2.54.1)

People who updated through 2.54.0 or earlier get the update window once more (also those who saw the trial card in 2.54.0: nothing recorded that), titled "Try PipeVoice Cloud free for 30 minutes". `welcome.due(cfg)` decides at launch: not shown with a licence, with any trial (live or ended), after a new install of 2.54.1, or once `cloud_trial_seen` is saved. With a licence or trial the flag is saved too, so removing the licence later does not open it; a locked file only delays it to the next launch. The flag is saved before the window opens, so a crash cannot loop it. X and "Keep my current setup" change nothing. Dictation starts when the window closes, as with the first update welcome.

## One more try after a dropped connection (2.54.2)

James's log (18 to 23 Dec) had repeated "Cloud unavailable" errors; the 23 Dec clip never reached Vercel, whose firewall had blocked nothing. `_send` now sends a part once more, 0.3 s later, when the connection drops (any `OSError` except an HTTP reply or a timeout). The route and the key are checked again before the second send. The reason is logged. Known limit: if the server had already done the clip and only its reply was lost, those seconds count twice. Why the connection drops on his PC is not known.
