## Cloud routing can be authorized by stale settings or by settings for a different route

Round 3 (2026-12-20). Classes found by the reviewers, fixed at the shared cause:

1. **Whole stale snapshots written to config.json.** Any `cfg.save()` from an old copy (the app's, an open Settings window's, the editors') could undo another window's choice, including turning Cloud back on. Fixed once in `Config.save`: under `file_lock()` it writes only fields that differ from what `load()` read, or that the caller names (explicit picks: `"engine"`, and each tray choice); the rest keep the disk value. Places checked: every `.save()` call in app.py, settings.py, welcome.py, voices_editor.py, profiles.py, cloud.py (`_apply`, `remove`); `load()` migrations.
2. **Upload check used the wrong route.** `override` (a bool) lost which Voice the clip used. Now `route(cfg) -> engine name`, built in `App._on_start` from the clip's own Voice or app profile; `cloud.allowed_now(route)` reads `config.json` read-only. Places checked: `_CloudSession`, `_on_start`, hands-free listen (default route), Settings card (`routing()` stays read-only).
3. **Trial and licence files raced or looked empty when locked.** `start_trial`/`update_trial` run under `file_lock()`; a locked `cloud.json` is "has licence", never "no licence", and `credential()` is `""`, never the trial. Places checked: `has_licence`, `credential`, `load`, `_trial_notices`, `_send`, `remove`.
4. **Failures shown as success.** Tray pick not saved goes back; editors stay open on a failed save; Settings Save puts `cfg.engine` back so a retry writes it; Remove says what still uploads when only the delete fails; the card says it could not read the settings, with no buttons; Welcome takes the Cloud-Voice line from what it saved.
5. **Two clips ending together.** `_trial_notices` runs one at a time; a second clip waits, then reads what the first one recorded.

Not changed (decided): a part already being sent when Cloud is turned off cannot be recalled; after Remove a Voice or app set to Cloud may use an unfinished trial; a Settings window opened on a locked file keeps the disk value for any field the user leaves at its default.

## Reporting all audio routes as off after disabling only the default route

Round 4. Every text that says where audio goes was listed (`rg -i "cloud is off|free mode"`) and checked against a Voice or app profile that names Cloud:
- Remove with a licence that cannot be deleted (`settings.py`, `cloud.LicenceNotRemoved`): no longer says Cloud is off; says a Voice or app set to Cloud still sends audio.
- Overlay text for one refused clip (`app.py`): "Cloud is off for this clip".
- Settings card: already says "except in the Voices or apps you set to Cloud". Activation text only says Cloud is on.
- End-of-trial message (`app.py`): true for every route, an ended trial without a licence has no credential.

## Building a UI confirmation from the input snapshot after a merge saved different values

- Welcome `choose`: loads the settings again before it applies the choice, so READY, the Cloud Voice line and the hotkey text match the file.
- Settings `_set_engine`: already loads just before it saves.
- Settings Save: writes Mode, overlay and sounds as the form shows them (the tray can change them meanwhile); the engine follows the disk when untouched; word fixes added from the Meetings tab update the form's base.

## Treating a failed settings write as a completed transition

- Tray: one helper `_save_choice` for engine, mode, output, overlay, sounds, MCP. It goes back and says so.
- End of trial: the engine changes in memory only when it is saved; the next clip tries again.
- Activate: a key that cannot be saved gives its PC slot back. Word sync: not recorded as synced when the save failed. Meetings: word fix and docs folder.
- Left as they are: Read Aloud's remembered mode, the one-time markers, and the offline and skip choices in `keyprompt.py` (asked again at the next start). Trial counters on this PC are for display; the server's reply corrects them.
