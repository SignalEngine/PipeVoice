## Cloud routing can be authorized by stale settings or by settings for a different route

Round 3 (2026-12-20). Classes found by the reviewers, fixed at the shared cause:

1. **Whole stale snapshots written to config.json.** Any `cfg.save()` from an old copy (the app's, an open Settings window's, the editors') could undo another window's choice, including turning Cloud back on. Fixed once in `Config.save`: under `file_lock()` it writes only fields that differ from what `load()` read, or that the caller names (explicit picks: `"engine"`, and each tray choice); the rest keep the disk value. Places checked: every `.save()` call in app.py, settings.py, welcome.py, voices_editor.py, profiles.py, cloud.py (`_apply`, `remove`); `load()` migrations.
2. **Upload check used the wrong route.** `override` (a bool) lost which Voice the clip used. Now `route(cfg) -> engine name`, built in `App._on_start` from the clip's own Voice or app profile; `cloud.allowed_now(route)` reads `config.json` read-only. Places checked: `_CloudSession`, `_on_start`, hands-free listen (default route), Settings card (`routing()` stays read-only).
3. **Trial and licence files raced or looked empty when locked.** `start_trial`/`update_trial` run under `file_lock()`; a locked `cloud.json` is "has licence", never "no licence", and `credential()` is `""`, never the trial. Places checked: `has_licence`, `credential`, `load`, `_trial_notices`, `_send`, `remove`.
4. **Failures shown as success.** Tray pick not saved goes back; editors stay open on a failed save; Settings Save puts `cfg.engine` back so a retry writes it; Remove says what still uploads when only the delete fails; the card says it could not read the settings, with no buttons; Welcome takes the Cloud-Voice line from what it saved.
5. **Two clips ending together.** `_trial_notices` runs one at a time; a second clip waits, then reads what the first one recorded.

Not changed (decided): a part already being sent when Cloud is turned off cannot be recalled; after Remove a Voice or app set to Cloud may use an unfinished trial; a Settings window opened on a locked file keeps the disk value for any field the user leaves at its default.
