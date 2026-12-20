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
