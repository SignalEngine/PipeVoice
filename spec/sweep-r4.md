## Reporting all audio routes as off after disabling only the default route

Round 4. Every text that says where audio goes was listed (`rg -i "cloud is off|free mode"`) and checked against a Voice or app profile that names Cloud:
- Remove with a licence that cannot be deleted (`settings.py`, `cloud.LicenceNotRemoved`): no longer says Cloud is off; says a Voice or app set to Cloud still sends audio.
- Overlay text for one refused clip (`app.py`): "Cloud off for this clip".
- Settings card: already says "except in the Voices or apps you set to Cloud". Activation text only says Cloud is on.
- End-of-trial message (`app.py`): true for every route, an ended trial without a licence has no credential.

## Building a UI confirmation from the input snapshot after a merge saved different values

- Welcome `choose`: loads the settings again before it applies the choice, so READY, the Cloud Voice line and the hotkey text match the file.
- Settings `_set_engine`: already loads just before it saves.
- Settings: engine, Mode, overlay and sounds follow the disk on focus and on Save when untouched here; a change made here wins, also on a retry after a failed save (`_follow_disk`). Word fixes added from the Meetings tab update the form's base.

## Treating a failed settings write as a completed transition

- Tray: one helper `_save_choice` for engine, mode, output, overlay, sounds, MCP. It goes back and says so.
- End of trial: the engine changes in memory only when it is saved; the next clip tries again.
- Activate: a key that cannot be saved gives its PC slot back. Word sync: not recorded as synced when the save failed. Meetings: word fix and docs folder.
- Left as they are: Read Aloud's remembered mode, the one-time markers, and the offline and skip choices in `keyprompt.py` (asked again at the next start). Trial counters on this PC are for display; the server's reply corrects them.

# Round 9 (2026-12-21)

## Checking upload permission separately from starting the upload (P1)
- `cloud_engine._CheckedBody`: the WAV is a bytes object whose first `read()` (called by http.client when the body starts to go out) takes `config.file_lock`, re-checks `cloud.allowed_now(route)` and that the credential is unchanged, and raises `_Refused` otherwise. Settings, tray, editors and trial changes all save under that lock, so a save either finishes before the check (nothing sent; the request ends after the headers with no audio) or comes after the upload began. The lock is never held across network I/O. One sender for every path (`_send`): hotkey, clipboard, Voices, app profiles, agent PTT, hands-free. Test 33d: a save landing after every earlier check, just before the upload, sends no audio.

## Rebuilding first-match routes from an unchanged form instead of preserving the saved order and values (P1)
- `merge_list` deleted. `config.editor_list`: a card left as it was saves its item exactly as read (trailing-space names, title-only rules, title filters). `config.save_editor_list`: untouched → no write; disk list changed since this window opened → refuse, nothing written; else write. Callers: voices_editor and profiles only (`rg merge_list|editor_list`). Tests 24, 25 (title-only prepend), 33 (untouched save, "Private " and title filters), 33c (an edit keeps the other rules).

## Using a duplicate's changing position as its identity across concurrent edits (P1)
- No identity is used any more: any change by another window refuses the save (test 33b: removing one duplicate after another window saved).

## Holding a shared lock across slow initialization (P2, round 8)
- `_build_engine` has one caller, inside the per-engine lock (app.py:281): warm-up, fallback and clips all go through `_get_engine`.

# Round 10 (2026-12-21)

## Sending user data before checking whether the Cloud route permits the request (P1)
- `_CheckedBody` removed: the route and key checks are again the last statements before `urlopen`, so a refused part sends nothing at all (no headers, vocabulary, language or length). The fake server records header-only requests again, so test 32's `requests == []` catches a header leak.

## Releasing the settings lock between permission validation and the first audio write (P1)
- DECIDED by James 2026-12-21 ("Accept the gap"): known limit, not a defect to re-report. A millisecond gap between the last check and the send remains; closing it means holding the settings lock across the upload. Documented as a known limit in vault/Features/cloud.md and a `shortcut:` comment in `_send`.

## Treating equal values after normalization as proof that the user left a field untouched (P1)
- `config.watch_card`: any write to a card's Tk variable marks it touched; `editor_list` keeps the item as read only for untouched cards. Covers trailing-space names, exe text normalised to the same value, re-picking the shown Voice, stripped instructions and substituted dropdown values (all are variable writes). Tests 35, 36.
