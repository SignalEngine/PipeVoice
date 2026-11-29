# Surface sweep

## Asynchronous completion changes a newer, explicit user choice
Checked every async writer of the engine choice (table below). welcome.py worker now saves only the licence; Settings applies via root.after while its window is open. No other thread writes config.

Terms: `engine = "cloud"`, `apply_choice`, `cloud.activate`, `threading.Thread`

## Flags

- **NO WRITER** — `engine = "cloud"` is read/defined but nothing ever writes it. Either it is dead, or the writer is the thing you forgot.
- **LONE READ** — `spec/PLAN-cloud-flow-app.md:54` reads `apply_choice` with no `engine = "cloud"`, `cloud.activate` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `spec/PLAN-cloud-flow-app.md:74` reads `apply_choice` with no `engine = "cloud"`, `cloud.activate` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud_flow.py:16` reads `apply_choice` with no `cloud.activate`, `threading.Thread` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud_flow.py:17` reads `apply_choice` with no `cloud.activate`, `threading.Thread` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud_flow.py:553` reads `cloud.activate` with no `apply_choice`, `threading.Thread` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud_flow.py:446` reads `threading.Thread` with no `apply_choice`, `cloud.activate` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud_flow.py:574` reads `threading.Thread` with no `apply_choice`, `cloud.activate` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/settings.py:976` reads `threading.Thread` with no `engine = "cloud"`, `cloud.activate` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/settings.py:1125` reads `threading.Thread` with no `engine = "cloud"`, `cloud.activate` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/settings.py:1238` reads `threading.Thread` with no `engine = "cloud"`, `cloud.activate` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/settings.py:1264` reads `threading.Thread` with no `engine = "cloud"`, `cloud.activate` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/settings.py:2113` reads `threading.Thread` with no `engine = "cloud"`, `cloud.activate` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/settings.py:2143` reads `threading.Thread` with no `engine = "cloud"`, `cloud.activate` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/settings.py:2163` reads `threading.Thread` with no `engine = "cloud"`, `cloud.activate` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/welcome.py:57` reads `apply_choice` with no `cloud.activate`, `threading.Thread` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/welcome.py:101` reads `cloud.activate` with no `apply_choice`, `threading.Thread` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/welcome.py:103` reads `cloud.activate` with no `apply_choice`, `threading.Thread` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/welcome.py:319` reads `threading.Thread` with no `apply_choice`, `cloud.activate` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **ONE-SIDED FILE** — `tests/test_cloud.py` reads `cloud.activate` and never mentions `engine = "cloud"`, `apply_choice`, `threading.Thread`.
- **ONE-SIDED FILE** — `tests/test_live_answers.py` reads `threading.Thread` and never mentions `engine = "cloud"`, `apply_choice`, `cloud.activate`.
- **ONE-SIDED FILE** — `tests/test_meeting.py` reads `threading.Thread` and never mentions `engine = "cloud"`, `apply_choice`, `cloud.activate`.
- **ONE-SIDED FILE** — `tests/test_prep_popup.py` reads `threading.Thread` and never mentions `engine = "cloud"`, `apply_choice`, `cloud.activate`.
- **ONE-SIDED FILE** — `tests/test_screenrec.py` reads `threading.Thread` and never mentions `engine = "cloud"`, `apply_choice`, `cloud.activate`.
- **ONE-SIDED FILE** — `tests/test_transcribe_deepgram_e2e.py` reads `threading.Thread` and never mentions `engine = "cloud"`, `apply_choice`, `cloud.activate`.
- **ONE-SIDED FILE** — `tests/test_ui_smoke.py` reads `threading.Thread` and never mentions `engine = "cloud"`, `apply_choice`, `cloud.activate`.
- **ONE-SIDED FILE** — `tools/loopback_spike.py` reads `threading.Thread` and never mentions `engine = "cloud"`, `apply_choice`, `cloud.activate`.
- **ONE-SIDED FILE** — `wisprlite/about.py` reads `threading.Thread` and never mentions `engine = "cloud"`, `apply_choice`, `cloud.activate`.
- **ONE-SIDED FILE** — `wisprlite/agent_bridge.py` reads `threading.Thread` and never mentions `engine = "cloud"`, `apply_choice`, `cloud.activate`.
- **ONE-SIDED FILE** — `wisprlite/app.py` reads `threading.Thread` and never mentions `engine = "cloud"`, `apply_choice`, `cloud.activate`.
- **ONE-SIDED FILE** — `wisprlite/engines/deepgram_engine.py` reads `threading.Thread` and never mentions `engine = "cloud"`, `apply_choice`, `cloud.activate`.
- **ONE-SIDED FILE** — `wisprlite/feedback.py` reads `threading.Thread` and never mentions `engine = "cloud"`, `apply_choice`, `cloud.activate`.
- **ONE-SIDED FILE** — `wisprlite/focus.py` reads `threading.Thread` and never mentions `engine = "cloud"`, `apply_choice`, `cloud.activate`.
- **ONE-SIDED FILE** — `wisprlite/hotkey.py` reads `threading.Thread` and never mentions `engine = "cloud"`, `apply_choice`, `cloud.activate`.
- **ONE-SIDED FILE** — `wisprlite/live_answers.py` reads `threading.Thread` and never mentions `engine = "cloud"`, `apply_choice`, `cloud.activate`.
- **ONE-SIDED FILE** — `wisprlite/meeting.py` reads `threading.Thread` and never mentions `engine = "cloud"`, `apply_choice`, `cloud.activate`.
- **ONE-SIDED FILE** — `wisprlite/meetings_tab.py` reads `threading.Thread` and never mentions `engine = "cloud"`, `apply_choice`, `cloud.activate`.
- **ONE-SIDED FILE** — `wisprlite/overlay.py` reads `threading.Thread` and never mentions `engine = "cloud"`, `apply_choice`, `cloud.activate`.
- **ONE-SIDED FILE** — `wisprlite/screenrec.py` reads `threading.Thread` and never mentions `engine = "cloud"`, `apply_choice`, `cloud.activate`.
- **ONE-SIDED FILE** — `wisprlite/screenrec_tab.py` reads `threading.Thread` and never mentions `engine = "cloud"`, `apply_choice`, `cloud.activate`.
- **ONE-SIDED FILE** — `wisprlite/transcribe_window.py` reads `threading.Thread` and never mentions `engine = "cloud"`, `apply_choice`, `cloud.activate`.
- **ONE-SIDED FILE** — `wisprlite/tray.py` reads `threading.Thread` and never mentions `engine = "cloud"`, `apply_choice`, `cloud.activate`.

## Surfaces — every hit needs a DECISION before this plan is approved

Write `change` (and what) or `no — <reason>`. Empty cells fail `--check`.

| file | surface | term | line | kind | DECISION |
|---|---|---|---|---|---|
| `vault/Plans/cloud-build-app.md` | docs | `engine = "cloud"` | 22 | R || doc/plan: no runtime effect |
| `spec/PLAN-cloud-flow-app.md` | other | `apply_choice` | 54 | R || doc/plan: no runtime effect |
| `spec/PLAN-cloud-flow-app.md` | other | `apply_choice` | 74 | R || doc/plan: no runtime effect |
| `spec/PLAN-cloud-flow-app.md` | other | `cloud.activate` | 37 | R || doc/plan: no runtime effect |
| `spec/PLAN-cloud-flow-app.md` | other | `engine = "cloud"` | 37 | R || doc/plan: no runtime effect |
| `tools/loopback_spike.py` | other | `threading.Thread` | 195 | R || not this class: thread does not write config |
| `tools/loopback_spike.py` | other | `threading.Thread` | 196 | R || not this class: thread does not write config |
| `wisprlite/about.py` | other | `threading.Thread` | 216 | R || not this class: thread does not write config |
| `wisprlite/about.py` | other | `threading.Thread` | 252 | R || not this class: thread does not write config |
| `wisprlite/agent_bridge.py` | other | `threading.Thread` | 52 | R || not this class: thread does not write config |
| `wisprlite/agent_bridge.py` | other | `threading.Thread` | 63 | R || not this class: thread does not write config |
| `wisprlite/app.py` | other | `threading.Thread` | 282 | R || not this class: thread does not write config |
| `wisprlite/app.py` | other | `threading.Thread` | 295 | R || not this class: thread does not write config |
| `wisprlite/app.py` | other | `threading.Thread` | 350 | R || not this class: thread does not write config |
| `wisprlite/app.py` | other | `threading.Thread` | 396 | R || not this class: thread does not write config |
| `wisprlite/app.py` | other | `threading.Thread` | 471 | R || not this class: thread does not write config |
| `wisprlite/app.py` | other | `threading.Thread` | 548 | R || not this class: thread does not write config |
| `wisprlite/app.py` | other | `threading.Thread` | 661 | R || not this class: thread does not write config |
| `wisprlite/app.py` | other | `threading.Thread` | 1036 | R || not this class: thread does not write config |
| `wisprlite/app.py` | other | `threading.Thread` | 1046 | R || not this class: thread does not write config |
| `wisprlite/app.py` | other | `threading.Thread` | 1302 | R || not this class: thread does not write config |
| `wisprlite/app.py` | other | `threading.Thread` | 1347 | R || not this class: thread does not write config |
| `wisprlite/app.py` | other | `threading.Thread` | 1724 | R || not this class: thread does not write config |
| `wisprlite/app.py` | other | `threading.Thread` | 1848 | R || not this class: thread does not write config |
| `wisprlite/app.py` | other | `threading.Thread` | 2152 | R || not this class: thread does not write config |
| `wisprlite/app.py` | other | `threading.Thread` | 2342 | R || not this class: thread does not write config |
| `wisprlite/app.py` | other | `threading.Thread` | 2375 | R || not this class: thread does not write config |
| `wisprlite/engines/deepgram_engine.py` | other | `threading.Thread` | 143 | R || not this class: thread does not write config |
| `wisprlite/feedback.py` | other | `threading.Thread` | 111 | R || not this class: thread does not write config |
| `wisprlite/focus.py` | other | `threading.Thread` | 261 | R || not this class: thread does not write config |
| `wisprlite/focus.py` | other | `threading.Thread` | 315 | R || not this class: thread does not write config |
| `wisprlite/focus.py` | other | `threading.Thread` | 388 | R || not this class: thread does not write config |
| `wisprlite/hotkey.py` | other | `threading.Thread` | 41 | R || not this class: thread does not write config |
| `wisprlite/hotkey.py` | other | `threading.Thread` | 45 | R || not this class: thread does not write config |
| `wisprlite/live_answers.py` | other | `threading.Thread` | 92 | R || not this class: thread does not write config |
| `wisprlite/live_answers.py` | other | `threading.Thread` | 93 | R || not this class: thread does not write config |
| `wisprlite/meeting.py` | other | `threading.Thread` | 977 | R || not this class: thread does not write config |
| `wisprlite/meeting.py` | other | `threading.Thread` | 1020 | R || not this class: thread does not write config |
| `wisprlite/meeting.py` | other | `threading.Thread` | 1024 | R || not this class: thread does not write config |
| `wisprlite/meeting.py` | other | `threading.Thread` | 1218 | R || not this class: thread does not write config |
| `wisprlite/meeting.py` | other | `threading.Thread` | 1222 | R || not this class: thread does not write config |
| `wisprlite/meeting.py` | other | `threading.Thread` | 1229 | R || not this class: thread does not write config |
| `wisprlite/meeting.py` | other | `threading.Thread` | 1235 | R || not this class: thread does not write config |
| `wisprlite/meeting.py` | other | `threading.Thread` | 1349 | R || not this class: thread does not write config |
| `wisprlite/meetings_tab.py` | other | `threading.Thread` | 992 | R || not this class: thread does not write config |
| `wisprlite/meetings_tab.py` | other | `threading.Thread` | 1635 | R || not this class: thread does not write config |
| `wisprlite/meetings_tab.py` | other | `threading.Thread` | 1692 | R || not this class: thread does not write config |
| `wisprlite/meetings_tab.py` | other | `threading.Thread` | 2404 | R || not this class: thread does not write config |
| `wisprlite/meetings_tab.py` | other | `threading.Thread` | 2793 | R || not this class: thread does not write config |
| `wisprlite/meetings_tab.py` | other | `threading.Thread` | 2838 | R || not this class: thread does not write config |
| `wisprlite/meetings_tab.py` | other | `threading.Thread` | 3002 | R || not this class: thread does not write config |
| `wisprlite/meetings_tab.py` | other | `threading.Thread` | 3079 | R || not this class: thread does not write config |
| `wisprlite/meetings_tab.py` | other | `threading.Thread` | 3285 | R || not this class: thread does not write config |
| `wisprlite/meetings_tab.py` | other | `threading.Thread` | 3356 | R || not this class: thread does not write config |
| `wisprlite/overlay.py` | other | `threading.Thread` | 133 | R || not this class: thread does not write config |
| `wisprlite/overlay.py` | other | `threading.Thread` | 141 | R || not this class: thread does not write config |
| `wisprlite/overlay.py` | other | `threading.Thread` | 283 | R || not this class: thread does not write config |
| `wisprlite/overlay.py` | other | `threading.Thread` | 306 | R || not this class: thread does not write config |
| `wisprlite/screenrec.py` | other | `threading.Thread` | 80 | R || not this class: thread does not write config |
| `wisprlite/screenrec.py` | other | `threading.Thread` | 126 | R || not this class: thread does not write config |
| `wisprlite/screenrec.py` | other | `threading.Thread` | 134 | R || not this class: thread does not write config |
| `wisprlite/screenrec.py` | other | `threading.Thread` | 135 | R || not this class: thread does not write config |
| `wisprlite/screenrec_tab.py` | other | `threading.Thread` | 412 | R || not this class: thread does not write config |
| `wisprlite/screenrec_tab.py` | other | `threading.Thread` | 474 | R || not this class: thread does not write config |
| `wisprlite/settings.py` | other | `cloud.activate` | 1662 | R || ok: engine set via root.after, only while Settings is open and shows it |
| `wisprlite/settings.py` | other | `engine = "cloud"` | 1647 | R || ok: engine set via root.after, only while Settings is open and shows it |
| `wisprlite/settings.py` | other | `threading.Thread` | 976 | R || not this class: thread does not write config |
| `wisprlite/settings.py` | other | `threading.Thread` | 1125 | R || not this class: thread does not write config |
| `wisprlite/settings.py` | other | `threading.Thread` | 1238 | R || not this class: thread does not write config |
| `wisprlite/settings.py` | other | `threading.Thread` | 1264 | R || not this class: thread does not write config |
| `wisprlite/settings.py` | other | `threading.Thread` | 1664 | R || not this class: thread does not write config |
| `wisprlite/settings.py` | other | `threading.Thread` | 1675 | R || not this class: thread does not write config |
| `wisprlite/settings.py` | other | `threading.Thread` | 2113 | R || not this class: thread does not write config |
| `wisprlite/settings.py` | other | `threading.Thread` | 2143 | R || not this class: thread does not write config |
| `wisprlite/settings.py` | other | `threading.Thread` | 2163 | R || not this class: thread does not write config |
| `wisprlite/transcribe_window.py` | other | `threading.Thread` | 294 | R || not this class: thread does not write config |
| `wisprlite/tray.py` | other | `threading.Thread` | 118 | R || not this class: thread does not write config |
| `wisprlite/welcome.py` | other | `apply_choice` | 57 | R || ok: apply_choice runs only from the open window (user sees READY) |
| `wisprlite/welcome.py` | other | `apply_choice` | 255 | W || ok: apply_choice runs only from the open window (user sees READY) |
| `wisprlite/welcome.py` | other | `cloud.activate` | 101 | R || fixed: worker only saves the licence, never the engine |
| `wisprlite/welcome.py` | other | `cloud.activate` | 103 | R || fixed: worker only saves the licence, never the engine |
| `wisprlite/welcome.py` | other | `threading.Thread` | 319 | R || ok: apply_choice runs only from the open window (user sees READY) |
| `tests/test_cloud.py` | test | `cloud.activate` | 139 | R || test: covers the fixed behaviour |
| `tests/test_cloud.py` | test | `cloud.activate` | 158 | R || test: covers the fixed behaviour |
| `tests/test_cloud.py` | test | `cloud.activate` | 296 | R || test: covers the fixed behaviour |
| `tests/test_cloud.py` | test | `cloud.activate` | 304 | R || test: covers the fixed behaviour |
| `tests/test_cloud.py` | test | `cloud.activate` | 533 | R || test: covers the fixed behaviour |
| `tests/test_cloud.py` | test | `cloud.activate` | 542 | R || test: covers the fixed behaviour |
| `tests/test_cloud.py` | test | `cloud.activate` | 550 | R || test: covers the fixed behaviour |
| `tests/test_cloud_flow.py` | test | `apply_choice` | 16 | R || test: covers the fixed behaviour |
| `tests/test_cloud_flow.py` | test | `apply_choice` | 17 | R || test: covers the fixed behaviour |
| `tests/test_cloud_flow.py` | test | `cloud.activate` | 429 | W || test: covers the fixed behaviour |
| `tests/test_cloud_flow.py` | test | `cloud.activate` | 553 | R || test: covers the fixed behaviour |
| `tests/test_cloud_flow.py` | test | `threading.Thread` | 446 | R || not this class: thread does not write config |
| `tests/test_cloud_flow.py` | test | `threading.Thread` | 574 | R || not this class: thread does not write config |
| `tests/test_live_answers.py` | test | `threading.Thread` | 687 | R || not this class: thread does not write config |
| `tests/test_meeting.py` | test | `threading.Thread` | 830 | R || not this class: thread does not write config |
| `tests/test_meeting.py` | test | `threading.Thread` | 957 | R || not this class: thread does not write config |
| `tests/test_meeting.py` | test | `threading.Thread` | 977 | R || not this class: thread does not write config |
| `tests/test_prep_popup.py` | test | `threading.Thread` | 291 | R || not this class: thread does not write config |
| `tests/test_readaloud.py` | test | `threading.Thread` | 348 | W || not this class: thread does not write config |
| `tests/test_screenrec.py` | test | `threading.Thread` | 156 | R || not this class: thread does not write config |
| `tests/test_transcribe_deepgram_e2e.py` | test | `threading.Thread` | 119 | R || not this class: thread does not write config |
| `tests/test_ui_smoke.py` | test | `threading.Thread` | 1499 | R || not this class: thread does not write config |
| `tests/test_ui_smoke.py` | test | `threading.Thread` | 1550 | W || not this class: thread does not write config |
| `tests/test_ui_smoke.py` | test | `threading.Thread` | 1558 | W || not this class: thread does not write config |
| `tests/test_ui_smoke.py` | test | `threading.Thread` | 2272 | R || not this class: thread does not write config |
| `tests/test_ui_smoke.py` | test | `threading.Thread` | 2273 | W || not this class: thread does not write config |
| `tests/test_ui_smoke.py` | test | `threading.Thread` | 2315 | W || not this class: thread does not write config |
| `tests/test_ui_smoke.py` | test | `threading.Thread` | 2365 | R || not this class: thread does not write config |
| `tests/test_ui_smoke.py` | test | `threading.Thread` | 2366 | W || not this class: thread does not write config |
| `tests/test_ui_smoke.py` | test | `threading.Thread` | 2408 | W || not this class: thread does not write config |

_112 hits across 29 files. kind: DEF=definition, W=write, R=read (regex heuristic)._
