# Sweep, round 2 review fixes (app behaviour only)

## P1 class: The upload path ignores a saved Cloud opt-out

Searched `wisprlite/` for every network sender, every engine pick, every write of `engine`, and every text that says where audio goes.

| Place | Finding |
|---|---|
| Senders: `cloud_engine._send` | The only place audio goes to our server. It reads the saved settings right before each part. |
| Other senders: `cloud._request` (licence, word sync), `feedback`, `usage`, `updater`, `knowledge`, `tts_cloud`, `gemini_engine` | None sends dictation audio to our server. |
| Engine picks: `_on_start`, `_agent_listen_hands_free`, `_fallback`, `_prewarm`, warm-up | The two that start a Cloud clip set `override`. The others never send. |
| Writers of `engine`: settings `_set_engine`, `_engine_from_disk`, `save`; `cloud.remove`; welcome `apply_choice`; app `set_engine`, `_trial_notices`; `keyprompt`; `voices_editor` | `cloud.remove` took the licence away even when it could not turn Cloud off: now it turns Cloud off first and fails as a whole. Settings and Welcome say when a choice was not saved. |
| Texts: Settings card (4), Welcome card and READY, end message, refusal text | The card and the gate read the same `cloud.routing()`. Welcome's Free mode names Voices and apps still on Cloud. |

## All classes

| § | Class | Places checked | What changed |
|---|---|---|---|
| 1 | A failed read becomes a save | `Config.load` (every caller: app reload, settings open, `cloud.remove`, `cloud._apply`, `sync_now`, `_trial_notices`, settings `_set_engine`/`save`), `Config.save` (every caller ignores the value except two) | A locked file gives defaults with `_read_failed`; `save()` refuses and returns False; `_reload_config` keeps the old config and returns False; the watcher retries on the next poll; Settings `save()` no longer copies Voices, profiles or the knowledge folder from a failed read |
| 2 | Cloud on/off read at upload time | `cloud.routing`, `cloud.allowed_now`; Voices and legacy profile `overrides` shapes; null and non-list values | One read-only helper; missing file allows, unreadable denies |
| 3 | Where audio leaves | `_CloudSession._send` (every part), `_on_start`, `_agent_listen_hands_free`, `_fallback_text`, `_TRIAL_REFUSALS` | Gate before upload: paid-session guard, then routing; `override` set after `start_session`; calm "Cloud is off" text |
| 4 | Trial file | `good_number` (used by `_num`, `_save_usage`, `_trial_error`), `start_trial`, `_save_trial`, `load_trial` | One number check; exclusive create; bounded retry; a locked file raises and never writes a new ID; temp name has the process id |
| 5 | Settings window | `_cloud_draw_state`, `_set_engine`, `_cloud_choose`, `_cloud_done`, activation worker, focus handler, `save()`, Save button | Routing read instead of `Config.load`; buttons grey while activating; worker never leaves them grey; verified save; untouched dropdown follows disk; focus reloads only when the file changed |
| 6 | Welcome READY | `ready_lines`, `choose` (both Free-mode buttons use it) | One extra line when a Voice or app still names Cloud |
| 7 | Notices after a clip | `_finish`, `_agent_listen_hands_free`, `_trial_notices`, `_notify`, `open_settings`, `_announce_update`, local warm-up | Engine copied before release; markers set only after delivery; local warms after the engine moves and again after a failed warm-up |
| 8 | Gates | GATES.md G1-G12 | Exit code of the test run decides; G12 also fails on `error` |
| 9 | A screen promises a choice that was not saved | Welcome `choose` (both Free buttons, Use Cloud, Try Cloud free, activation), settings `_set_engine`, Save button | READY shows only after the write; else "Could not save your choice. Try again." and every button works |
| 10 | Started on a locked config | `App.__init__` via `_watch_config`, Welcome `cfg` | Read again as soon as the file can be read |

Not changed, and why:
- Two processes writing `config.json` at the same time: `Config.save` and its callers were like this before this branch.
- A licence that activates after the 30 s screen limit replaces the trial: the paid key always wins. The user typed that key, it has no extra cost, and audio goes to the same server.
- A part already being sent when the user clicks "Go back to Free mode" cannot be called back.
