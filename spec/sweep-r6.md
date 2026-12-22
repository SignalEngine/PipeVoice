# Round 11 review (2026-12-21): each class, every place

## Checking upload permission separately from starting the upload (P1)
- DECIDED by James 2026-12-21 ("Accept the gap"), asked with the trade-off stated: a save in the milliseconds between the last check (`cloud_engine._send`, right before `urlopen`) and the send is not seen. Closing it needs the settings lock held across the network upload, which makes Settings saves fail during dictation. Documented: `shortcut:` comment in `_send`, vault/Features/cloud.md. A refused part sends zero bytes (F5 fixed, confirmed by round 5). Not a defect to re-report.

## Silently dropping an existing rule when the form cannot serialize its edited row (P1)
- `config.editor_list(cards, row, apply)`: a card read from disk is saved as its stored item with only the written fields changed; it is dropped only when the user cleared the field it is identified by (Voice name; the last match key of a profile). Title-only profile (test 37); blank-named Voice keeps an engine change (test 40). Callers: voices_editor, profiles (the only two).

## Rebuilding an entire saved rule from the displayed form after a write to one field (P1)
- Per-field: `watch_card` records which variable was written; `apply` changes only those fields. Profiles keep title filters and other match keys when the exe is edited, and keep the stored exe text and Voice when only the other is written (test 38). Voices keep the stored name when only the instruction is edited (test 39). New cards still save the form row.
