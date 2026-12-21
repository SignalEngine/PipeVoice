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

# Round 10 (2026-12-21)

## Sending user data before checking whether the Cloud route permits the request (P1)
- `_CheckedBody` removed: the route and key checks are again the last statements before `urlopen`, so a refused part sends nothing at all (no headers, vocabulary, language or length). The fake server records header-only requests again, so test 32's `requests == []` catches a header leak.

## Releasing the settings lock between permission validation and the first audio write (P1)
- DECIDED by James 2026-12-21 ("Accept the gap"): known limit, not a defect to re-report. A millisecond gap between the last check and the send remains; closing it means holding the settings lock across the upload. Documented as a known limit in vault/Features/cloud.md and a `shortcut:` comment in `_send`.

## Treating equal values after normalization as proof that the user left a field untouched (P1)
- `config.watch_card`: any write to a card's Tk variable marks it touched; `editor_list` keeps the item as read only for untouched cards. Covers trailing-space names, exe text normalised to the same value, re-picking the shown Voice, stripped instructions and substituted dropdown values (all are variable writes). Tests 35, 36.
