# App build: PipeVoice Cloud, 30 free minutes, no card (2.54.0)

Parent plan: in the private site repo. Build its **App** section and screens 1-8. Its "Settled choices" 2, 3, 7, 8, 9 hold. Where this file differs, this file wins.
Brain-reviewed: 2026-12-20 brain-written (Fable off)
Readiness: 2026-12-20 12 choices settled
Journey-walk: PASS 2026-12-20 (parent plan, two personas)

**Not in this build:** anything in `pipevoice-site`, Polar links, release notes text (screen 9: the brain writes it at release), screenshots for the site, any push, merge, tag or release. Never call pipevoice.app, Polar or Groq: tests use a local fake server through `WISPRLITE_CLOUD_URL`.

Any choice not written here or in the parent plan: stop and report.

## Settled after the readiness check (these win over the text below)

1. **Message markers.** Use two booleans: `warned` (5-minute message sent) and a new field `end_notified` (end message sent), both false in `start_trial()`. Ignore every `warned = "end"` below. `load_trial()` turns `ended`, `warned`, `end_notified` and `end_shown` into `bool()`.
2. **Ended, in `_trial_notices`:** if the engine is `cloud`, change it to `local`, every time. Separately, if `end_notified` is false, set it and send the end message. The message does not depend on the engine change.
3. **Ended beats the rest.** An ended trial never gets the 5-minute message. With a small cap, steps 2 and 3 may both run on one clip; only step 2 notifies.
4. **The 5-minute test uses seconds:** `cap - used <= 300`. The message says the rounded-up minutes ("5 free Cloud minutes left", "1 free Cloud minute left").
5. **A 200 with `trial: true` but `used_seconds` or `cap_seconds` missing, or not a number above or equal to 0:** return the text, save nothing.
6. **Parts:** any part that raises makes the whole clip fail, and local does all of it from the start. Text from earlier parts is thrown away, as today. The server's count of the earlier parts stays.
7. **Who writes:** `_send` calls `cloud.update_trial()` itself, right after each reply, on 200 and on 402, before it returns or raises. The 403 timer is set there too.
8. **Credential per part:** read again for each part, as today. A trial that ends after part 1 with no paid key makes part 2 raise without a request, which is "Free Cloud minutes used" if a trial exists and has ended, else "Cloud licence not valid".
9. **`start_trial()` raising in welcome:** show the message in a new caption label under the button, created the same way as `status`. Nothing is chosen, the engine does not change, and all buttons keep working.
10. **`TRIAL_WARNING_ON_TRIAL`** is a new constant next to `TRIAL_WARNING`, and it uses the same `portal()` link.
11. **Settings block:** ended wins over the engine on disk. With a licence the block is never drawn.
12. **Screen 8:** use the `action` value already in `_announce_update`; "opened About" means `action == "about"`. With Settings opened, skip the sign-up reminder for this launch. The update toast may still show.

## Server contract (built, do not change)

`POST /api/stt` with `Authorization: Bearer pvt_<32 hex>`:

| Reply | Body | App |
|---|---|---|
| 200 | `{text, used_seconds, cap_seconds, trial: true}` | save used and cap; `used >= cap` ends the trial |
| 402 | `{error: "trial_used", used_seconds, cap_seconds}` | ends the trial; clip goes to Free mode |
| 403 | `{error: "trial_unavailable"}` | not ended; send no trial clips for 1 hour (memory only) |
| 503 | `{error: "trial_busy"}` | not ended; clip goes to Free mode |
| other | as today | as today |

## cloud.py

- `trial.json` in `config_dir()`: `{id, used, cap, ended, warned, end_shown}`. Same temp-file-and-`os.replace` write as `save()`. Own path, own lock (`_trial_lock`), never `cloud.json`.
- `load_trial()`: `{}` when the file is missing, unreadable, or its `id` does not match `^pvt_[0-9a-f]{32}$`. Non-number `used`/`cap` count as 0 and 1800.
- `start_trial()`: returns the existing valid trial, else writes `{"id": "pvt_" + secrets.token_hex(16), "used": 0, "cap": 1800, "ended": false, "warned": false, "end_shown": false}` and returns it. No network call. If the write fails, the error goes up to the caller.
- `credential()`: paid key, else the trial ID if not ended, else `""`. `has_access()`: `bool(credential())`. `has_licence()` unchanged.
- `update_trial(trial_id, **fields)`: under the lock, loads fresh, does nothing if the ID on disk differs, merges, saves. `ended` never goes back to false. A write error is logged at debug and not raised: a disk error must not cost the user their text.
- `trial_minutes(trial)` returns `(used, left)`: used rounded down, left rounded up, never below 0.
- `CHECKOUT_URL_WELCOME = CHECKOUT_URL_SETTINGS = CHECKOUT_URL`, with the comment that the brain puts the two new links in before the release. Welcome uses the first; `settings.py:728` and the Cloud card use the second.
- `activate()`, `deactivate()`, `remove()`, `clear()`, `sync_now()`: unchanged. None of them touches `trial.json`.

## cloud_engine.py

- `_send` uses `credential()` read per part. Empty → `RuntimeError("Cloud licence not valid")` as today.
- It is a trial request when the credential starts with `pvt_`. Only then use the table above. A paid key keeps every message and status exactly as today, also when the body says `trial_used`.
- Trial 402 raises `RuntimeError("Free Cloud minutes used")`. 403 raises `RuntimeError("The free trial is not available right now")` and sets a module variable to `time.monotonic() + 3600`. While that is in the future, a trial `_send` raises the same error without a request. 503 `trial_busy` raises `RuntimeError("The free trial is busy")`. An error body that is not JSON counts as no error name: today's message.
- Do not add retries. The server must not get the same part twice.

## app.py

- Lines 232 and 271: `has_access()`. Lines 299 and 2313 keep `has_licence()`.
- `_fallback` overlay text. For any engine other than `cloud`: unchanged. For `cloud`:
  - Local model not on this PC: "Getting Free mode ready: one 150 MB download, a minute or two. Your words will appear after it."
  - 403 or busy error, first time in this app run for each: "The free trial is not available right now. Using Free mode." / "The free trial is busy. Using Free mode."
  - Otherwise: "Cloud failed. Using Free mode on this PC…"
  - Order: the download text wins.
- Local model on this PC: `faster_whisper.utils.download_model(size, local_files_only=True)` returns without raising, or `size` is an existing folder. Put it in `engines/local_engine.py` as `model_on_disk(size) -> bool`. Any exception → False. It must not download.
- New `_trial_notices()`, called once at the very end of `_finish` (in `finally`, after `_release()`) and after the result of `_agent_listen_hands_free`. It returns at once if `has_licence()` or there is no trial. It never raises. It does, in this order:
  1. Ended and `cfg.engine == "cloud"`: load a fresh `Config`, set `engine = "local"`, save; set `self.cfg.engine` too; `tray.update()`. Then the end message from screen 7, once. Use the engine change as the "once" marker, so also send the message when a Voice or profile used Cloud: mark it with `warned = "end"` in `trial.json`.
  2. Not ended, `left <= 5` minutes, `warned` false: set `warned = true`, send the screen 6 message with the real minutes left.
  3. Not ended, `used >= cap - 600`, once per app run: daemon thread, `_get_engine("local")`, errors logged at debug.
- The end message and the 5-minute message use `_notify`. Never two in one call.
- Screen 8: in `_announce_update`, after the update notices. If the trial has ended, `end_shown` is false, there is no licence, and this launch did not open About: set `end_shown = true`, then `open_settings(tab="Settings", select="cloud")`. If About opened, wait for the next start. If the sign-up reminder also applies, show only Settings.

## welcome.py

- Rename: `trial["started"]` → `checkout["opened"]`, `start_trial()` → `open_checkout()`, `ready_lines(trial_started=)` → `checkout_opened=`. Add `on_trial=False` to `ready_lines`.
- `unfinished_signup` = checkout opened and no licence, as today. "Try Cloud free" does not set it, and choosing it after opening checkout leaves it as it would be today for READY (Done does not set it).
- Cloud card by state, first match wins:
  1. Licence: as today.
  2. Trial not started: screen 1 text. "Try Cloud free" calls `cloud.start_trial()` then `choose("cloud")`, READY with `on_trial=True`. "Subscribe" does exactly what "Start free week" does today. "I already have a licence key" as today.
  3. Trial active: same card, badge "30 MINUTES FREE", button "Use Cloud", under it "N free minutes left.", same two links.
  4. Trial ended: the card exactly as it is today for someone without a licence ("7 DAYS FREE", "Start free week").
- `start_trial()` raising: show "Could not start the free trial. Use Free mode for now." in the card's status style and stay on the screen.
- READY on a trial: the screen 2 lines in that order, with the real minutes left in the first line ("30 free minutes" on a new trial). No 7-day line, no `CANCEL_LINK`. If checkout was opened in this window too, add `TRIAL_WARNING` with "Free mode" replaced by "The free trial": "The free trial does not cancel your paid Cloud trial. Cancel it here before day 7 ↗", same link.
- Both cards must still fit a 720 px high screen without a scroll, also with the key box open, at 100% scaling.

## settings.py, Cloud card

- With a licence: as today, nothing new shown.
- Without one: a state block at the top of the card, above "Already signed up?", with the four states and exact text from screen 5. The key row, Activate, Remove and account link stay below it. The old "Get Cloud ↗" button next to the key row goes away in favour of the state block's "Get Cloud". `cloud_status` shows "" instead of "Not set up" while the state block is visible.
- Card subtitle: "Dictation with nothing to set up. 30 free minutes, no card. Then £3 a month or £25 a year, first 7 days free (card needed)."
- "Try Cloud free", "Use Cloud" and "Go back to Free mode" use one helper, `_set_engine(name)`, taken from the save in `_cloud_done` (only the engine goes to disk, `engine_var` follows). "Try Cloud free" calls `start_trial()` first; if it raises, `cloud_status` shows "Could not start the free trial. Try again."
- "Engine is Cloud" means the engine on disk. Redraw the block after each click, after Activate and Remove, and when the Settings window gets focus (bind `<FocusIn>` on the root, only when the widget is the root).
- Settings writes `trial.json` only through `start_trial()`.

## tray.py and the rest

- `tray.py:105` unchanged. `keyprompt.py`, `voices_editor.py`, `transcribe_window.py`: no change.
- `__version__ = "2.54.0"`. Update `ARCHITECTURE.md` (Cloud part) and create or extend the vault feature page for Cloud in `vault/Features/`.

## Tests

In `tests/test_cloud.py` and `tests/test_cloud_flow.py`, with a local fake HTTP server and the real Tk window, in the style already there:

1. `start_trial` twice gives one ID; ID format; no request made. A broken `trial.json` counts as no trial.
2. `remove()`, `clear()`, `activate()` and a word sync leave `trial.json` byte for byte the same. `has_licence()` is false on a trial, and `sync_now` sends nothing.
3. Paid key and trial together: the header has the paid key. A bad paid key never uses the trial.
4. 200 saves used and cap. 200 at the cap returns the text and ends the trial. 402 ends it and the same audio goes to local. A trial 402 never says "monthly limit"; a paid 402 still does.
5. 403: no second request within the hour, a request again after it, not ended. Busy: not ended, next clip is sent.
6. Two parts with the limit between them: local gets the whole clip.
7. `_trial_notices`: the order text first, message after; each message once across restarts; the engine on disk becomes `local` and other unsaved settings stay; nothing happens with a licence.
8. `_fallback` texts, and unchanged text for Deepgram.
9. Screen 8 opens once, not together with About, not with a licence.
10. Welcome and Settings: each state, each button, 720 px fit, `unfinished_signup` false after "Try Cloud free".
11. An end-to-end test: fake server with a 20-second cap, real `App` methods, three 10-second clips: cloud, cloud, local.

Existing tests that check the old words change with the words, and nothing else in them changes. Report each one.

## Gates

Replace `GATES.md` (the old one stays in git history) with one gate per test group above, plus the full suite under `xvfb-run` with a failure count not above the base commit's. Measure the base in a separate worktree. Leave the boxes unticked; the brain ticks them. Render the first screen, READY, and the four Settings states to PNG files outside the repo and give their paths.

Commit on `feat/cloud-trial`.

## Ambition header

- **What a top professional would also do:** keep the trial in its own file so a key can never be lost; plan the moment the minutes end; never lose the user's words when Cloud refuses a clip.
- **Rawest material:** the app code read at `045e2e7`, the built server contract, Polar's checkout records.
- **Methods and tools:** local fake HTTP server, real Tk under Xvfb, PNG renders.
- **External check:** a fresh Windows PC, recorded, with a short trial; then real users against "Pass or stop" in the parent plan.

## Prior-art

1. [Voicy](https://usevoicy.com/blog/voicy-pricing): Windows dictation. 30 minutes of recording, all features, no card. **Copy:** the same one-time limit.
2. [Aqua Voice](https://aquavoice.com/pricing): 1,000 free words, no card. Reviews say it is one time only. **Copy:** one time. **Avoid:** about 8 minutes is too short to form a habit.
3. [Superwhisper](https://superwhisper.com/docs/billing/plans): 3,000 words of Pro, then its free plan with small local models; nothing is deleted. **Copy:** move to the free local mode at the end.
4. [Wispr Flow](https://docs.wisprflow.ai/articles/7140488640-trial-end-value-summary-in-wispr-flow): the trial ends on a free plan with a weekly limit, and shows a summary. Third-party reviews say 14 days, no card. **Avoid:** slowing or blocking dictation.
5. [Willow Voice](https://willowvoice.com/pricing): 2,000 free words a week, no card. **Avoid:** a weekly refill, because our free local mode already does that job.

Benchmarks: [Crazy Egg on free-to-paid rates](https://www.crazyegg.com/blog/free-to-paid-conversion-rate/), [AWS Builder Center on why the card figure misleads](https://builder.aws.com/content/3MH0HtMQRgvh39SRjktjrfdnNd6/stop-reading-the-card-required-trial-as-a-better-funnel-it-is-a-selection-filter). These details come from search results; check each page before we quote it in public.

