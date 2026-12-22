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

# Round 7 (added 2026-12-20; same text as sweep-r5.md)

# Round 7 review: each class, every place (sweep before round 8)

## Saving stale form state as a new routing choice (P1)
- Settings engine: the list now gains any engine another window saved (`engine_label`), so following the disk always shows it and Save never writes an old label (test: `test_save_keeps_an_engine_that_this_window_has_no_name_for`).
- Voices editor and app profiles editor: save under the file lock, and only items changed in the form; the rest keep what is on disk now, items removed elsewhere stay removed (`config.merge_list`; tests 24, 25).
- Other whole-list writers checked (`rg "\.voices =|\.profiles =|\.replacements ="`): Meetings word fix adds one key to a fresh load; welcome and tray write no lists; `voices.py` migration runs at load. No other editor of these lists.

## Checking permission for a recording separately from starting its upload (P1)
- `cloud_engine._send`: the route check and a fresh credential check are now the last steps before `urlopen`, after the request is built (test 32). A part already being sent when Cloud is turned off finishes; it cannot be called back. This is the smallest gap possible without a server-side check.

## Checking the engine outside the lock (P2)
- `file_lock` can be taken again by the thread that holds it (test 26). End of trial and `cloud.remove` read and change the engine inside one lock (test 27). Activate writes Cloud on user action only. Tray `_save_choice` writes the user's own pick.

## Caching a fallback engine under the requested name (P2)
- `_build_engine("cloud")` no longer swaps in local; only `_get_engine` decides, before the cache (test 28). Engine builds are one at a time (test 29), so a warm-up and a clip never load two Whisper models.

## Using a trial choice drawn before the trial ended (P2)
- Settings `_cloud_choose("cloud")` and Welcome "Use Cloud" and "Try Cloud free" check access at click time; Welcome with a paid key chooses Cloud without starting a trial (tests: old Use Cloud button, Welcome Use Cloud after the end, Welcome with a paid key).
- After the end, a Cloud pick that the next clip undoes now gets the message again (test 30).

## Committing part of an action before a later write fails (P2)
- Meetings word fix: the saved transcript fix is kept in memory before the dictation save, so a later fix cannot drop it. Docs folder: says when the folder could not be saved.
- Left as is, with reason: a trial started by the user's own click stays started when the engine save then fails. The user asked for Cloud; a Voice they set to Cloud using it is what they chose. Activate and API keys: the same.

## Partial match on a whole value (P3)
- `_TRIAL_ID` uses `\Z` (test 31). Other `re` patterns on IDs in the diff: none.

## Test harness
- One full run aborted inside Tk garbage collection while About's update thread from an earlier test was still alive (test_prep_popup). Not product code; the next full run finished: 9 failed (same as base), 1214 passed.

# Round 8 (2026-12-21)

## Merging ordered routing entries by a key that can identify multiple entries (P1)
- `config.merge_list` keys each item by (name, how many earlier items had that name). The only callers are the Voices editor (name) and the app profiles editor (exe). Test 33: a 2nd item changed elsewhere stays changed; a 1st changed here wins; one removed elsewhere stays removed.

## Checking audio upload permission separately from starting the upload (P1, left as a known limit)
- The checks are the last statements before `urlopen` (round 7). A change saved after they pass and before the bytes leave can still see that one part sent. Closing it fully needs the settings lock held for the whole upload (seconds on a slow line), which would make every Settings save during a dictation fail after 2 s. That trade is worse for the user. Documented in vault/Features/cloud.md. Nothing in the repo sends audio by another path: `rg "urlopen|requests\." wisprlite/engines/cloud_engine.py wisprlite/cloud.py` shows the one sender and the JSON calls (no audio).

## Holding a shared lock across slow initialization for independent engines (P2)
- One lock per engine name (`App._engine_locks`); test 34: a Groq lookup returns while Local is still loading.
