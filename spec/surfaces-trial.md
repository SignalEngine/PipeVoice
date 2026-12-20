# Surface sweep

Terms: `has_licence`, `CHECKOUT_URL`, `unfinished_signup`, `trial_started`, `cloud.remove`, `cloud.clear`, `cloud.load`

## Flags

- **NO WRITER** — `has_licence` is read/defined but nothing ever writes it. Either it is dead, or the writer is the thing you forgot.
- **NO WRITER** — `cloud.remove` is read/defined but nothing ever writes it. Either it is dead, or the writer is the thing you forgot.
- **NO WRITER** — `cloud.clear` is read/defined but nothing ever writes it. Either it is dead, or the writer is the thing you forgot.
- **LONE READ** — `spec/PLAN-cloud-flow-app.md:33` reads `CHECKOUT_URL` with no `has_licence` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `spec/PLAN-welcome-redesign.md:28` reads `has_licence` with no `CHECKOUT_URL` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud.py:535` reads `cloud.clear` with no `has_licence`, `cloud.remove`, `cloud.load` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud.py:205` reads `cloud.load` with no `has_licence`, `cloud.remove`, `cloud.clear` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud.py:215` reads `cloud.load` with no `has_licence`, `cloud.remove`, `cloud.clear` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud.py:317` reads `cloud.load` with no `has_licence`, `cloud.remove`, `cloud.clear` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud.py:343` reads `cloud.load` with no `has_licence`, `cloud.remove`, `cloud.clear` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud.py:366` reads `cloud.load` with no `has_licence`, `cloud.remove`, `cloud.clear` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud.py:424` reads `cloud.load` with no `has_licence`, `cloud.remove`, `cloud.clear` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud.py:471` reads `cloud.load` with no `has_licence`, `cloud.remove`, `cloud.clear` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud.py:474` reads `cloud.load` with no `has_licence`, `cloud.remove`, `cloud.clear` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud.py:556` reads `cloud.load` with no `has_licence`, `cloud.remove`, `cloud.clear` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud.py:562` reads `cloud.load` with no `has_licence`, `cloud.remove`, `cloud.clear` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud.py:571` reads `cloud.load` with no `has_licence`, `cloud.remove`, `cloud.clear` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud_flow.py:325` reads `has_licence` with no `CHECKOUT_URL`, `unfinished_signup`, `trial_started` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud_flow.py:1147` reads `has_licence` with no `CHECKOUT_URL`, `unfinished_signup`, `trial_started` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud_flow.py:1176` reads `has_licence` with no `CHECKOUT_URL`, `unfinished_signup`, `trial_started` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud_flow.py:1244` reads `has_licence` with no `CHECKOUT_URL`, `unfinished_signup`, `trial_started` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud_flow.py:38` reads `CHECKOUT_URL` with no `has_licence`, `unfinished_signup`, `trial_started` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud_flow.py:272` reads `CHECKOUT_URL` with no `has_licence`, `unfinished_signup`, `trial_started` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud_flow.py:551` reads `CHECKOUT_URL` with no `has_licence`, `unfinished_signup`, `trial_started` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud_flow.py:1210` reads `CHECKOUT_URL` with no `has_licence`, `unfinished_signup`, `trial_started` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud_flow.py:349` reads `unfinished_signup` with no `has_licence`, `CHECKOUT_URL`, `trial_started` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud_flow.py:362` reads `unfinished_signup` with no `has_licence`, `CHECKOUT_URL`, `trial_started` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud_flow.py:377` reads `unfinished_signup` with no `has_licence`, `CHECKOUT_URL`, `trial_started` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `tests/test_cloud_flow.py:408` reads `unfinished_signup` with no `has_licence`, `CHECKOUT_URL`, `trial_started` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/app.py:232` reads `has_licence` with no `unfinished_signup` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/app.py:271` reads `has_licence` with no `unfinished_signup` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/app.py:299` reads `has_licence` with no `unfinished_signup` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/cloud.py:64` reads `has_licence` with no `CHECKOUT_URL` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/settings.py:1648` reads `has_licence` with no `CHECKOUT_URL`, `cloud.remove` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/settings.py:728` reads `CHECKOUT_URL` with no `has_licence`, `cloud.remove` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/settings.py:1690` reads `cloud.remove` with no `has_licence`, `CHECKOUT_URL` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/welcome.py:326` reads `has_licence` with no `CHECKOUT_URL`, `unfinished_signup`, `trial_started` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/welcome.py:342` reads `CHECKOUT_URL` with no `has_licence`, `unfinished_signup`, `trial_started` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/welcome.py:150` reads `unfinished_signup` with no `has_licence`, `CHECKOUT_URL`, `trial_started` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/welcome.py:89` reads `trial_started` with no `has_licence`, `CHECKOUT_URL`, `unfinished_signup` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/welcome.py:103` reads `trial_started` with no `has_licence`, `CHECKOUT_URL`, `unfinished_signup` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **LONE READ** — `wisprlite/welcome.py:107` reads `trial_started` with no `has_licence`, `CHECKOUT_URL`, `unfinished_signup` within 15 lines. If this read needs the sibling's value (a default, an override, a writer), this is the omission.
- **ONE-SIDED FILE** — `wisprlite/engines/cloud_engine.py` reads `cloud.load` and never mentions `has_licence`, `CHECKOUT_URL`, `unfinished_signup`, `trial_started`, `cloud.remove`, `cloud.clear`.
- **ONE-SIDED FILE** — `wisprlite/tray.py` reads `has_licence` and never mentions `CHECKOUT_URL`, `unfinished_signup`, `trial_started`, `cloud.remove`, `cloud.clear`, `cloud.load`.

## Surfaces — every hit needs a DECISION before this plan is approved

Write `change` (and what) or `no — <reason>`. Empty cells fail `--check`.

| file | surface | term | line | kind | DECISION |
|---|---|---|---|---|---|
| `vault/Plans/cloud-build-app.md` | docs | `cloud.clear` | 22 | R | no — history or reference; the vault page is updated with the app PR |
| `vault/Plans/cloud-build-app.md` | docs | `has_licence` | 16 | R | no — history or reference; the vault page is updated with the app PR |
| `vault/Plans/cloud-build-app.md` | docs | `has_licence` | 21 | R | no — history or reference; the vault page is updated with the app PR |
| `spec/PLAN-cloud-flow-app.md` | other | `CHECKOUT_URL` | 15 | W | no — history or reference; the vault page is updated with the app PR |
| `spec/PLAN-cloud-flow-app.md` | other | `CHECKOUT_URL` | 33 | R | no — history or reference; the vault page is updated with the app PR |
| `spec/PLAN-cloud-flow-app.md` | other | `CHECKOUT_URL` | 57 | R | no — history or reference; the vault page is updated with the app PR |
| `spec/PLAN-cloud-flow-app.md` | other | `CHECKOUT_URL` | 74 | R | no — history or reference; the vault page is updated with the app PR |
| `spec/PLAN-cloud-flow-app.md` | other | `has_licence` | 7 | R | no — history or reference; the vault page is updated with the app PR |
| `spec/PLAN-cloud-flow-app.md` | other | `has_licence` | 57 | R | no — history or reference; the vault page is updated with the app PR |
| `spec/PLAN-cloud-flow-app.md` | other | `has_licence` | 59 | R | no — history or reference; the vault page is updated with the app PR |
| `spec/PLAN-cloud-flow-app.md` | other | `has_licence` | 65 | R | no — history or reference; the vault page is updated with the app PR |
| `spec/PLAN-cloud-flow-app.md` | other | `has_licence` | 71 | R | no — history or reference; the vault page is updated with the app PR |
| `spec/PLAN-welcome-redesign.md` | other | `CHECKOUT_URL` | 58 | R | no — history or reference; the vault page is updated with the app PR |
| `spec/PLAN-welcome-redesign.md` | other | `has_licence` | 28 | R | no — history or reference; the vault page is updated with the app PR |
| `spec/PLAN-welcome-redesign.md` | other | `has_licence` | 58 | R | no — history or reference; the vault page is updated with the app PR |
| `spec/PLAN-welcome-redesign.md` | other | `has_licence` | 59 | R | no — history or reference; the vault page is updated with the app PR |
| `spec/PLAN-welcome-redesign.md` | other | `has_licence` | 60 | R | no — history or reference; the vault page is updated with the app PR |
| `spec/PLAN-welcome-redesign.md` | other | `has_licence` | 65 | R | no — history or reference; the vault page is updated with the app PR |
| `spec/sweep-r2.md` | other | `CHECKOUT_URL` | 22 | W | no — history or reference; the vault page is updated with the app PR |
| `spec/sweep-r2.md` | other | `CHECKOUT_URL` | 26 | R | no — history or reference; the vault page is updated with the app PR |
| `spec/sweep-r2.md` | other | `CHECKOUT_URL` | 33 | R | no — history or reference; the vault page is updated with the app PR |
| `spec/sweep-r2.md` | other | `CHECKOUT_URL` | 34 | R | no — history or reference; the vault page is updated with the app PR |
| `spec/sweep-r2.md` | other | `has_licence` | 32 | R | no — history or reference; the vault page is updated with the app PR |
| `spec/sweep-r2.md` | other | `trial_started` | 23 | W | no — history or reference; the vault page is updated with the app PR |
| `spec/sweep-r2.md` | other | `unfinished_signup` | 32 | W | no — history or reference; the vault page is updated with the app PR |
| `wisprlite/app.py` | other | `has_licence` | 232 | R | change: has_access() |
| `wisprlite/app.py` | other | `has_licence` | 271 | R | change: has_access() |
| `wisprlite/app.py` | other | `has_licence` | 299 | R | no — sync is for paid keys only |
| `wisprlite/app.py` | other | `has_licence` | 2313 | R | no — reminder is for an unfinished checkout |
| `wisprlite/app.py` | other | `unfinished_signup` | 2313 | R | no — reminder is for an unfinished checkout |
| `wisprlite/cloud.py` | other | `CHECKOUT_URL` | 28 | W | change: add the app-welcome and app-settings links; keep this one until they exist |
| `wisprlite/cloud.py` | other | `has_licence` | 64 | R | no — keeps its meaning: a paid key |
| `wisprlite/engines/cloud_engine.py` | other | `cloud.load` | 61 | R | change: credential() |
| `wisprlite/settings.py` | other | `CHECKOUT_URL` | 728 | R | change: app-settings link |
| `wisprlite/settings.py` | other | `CHECKOUT_URL` | 1631 | R | change: app-settings link |
| `wisprlite/settings.py` | other | `cloud.remove` | 1690 | R | no — trial.json is not touched by remove() |
| `wisprlite/settings.py` | other | `has_licence` | 1642 | R | change: status also shows trial minutes |
| `wisprlite/settings.py` | other | `has_licence` | 1648 | R | no — buy links stay visible during a trial |
| `wisprlite/tray.py` | other | `has_licence` | 105 | R | no — the buy item stays visible during a trial |
| `wisprlite/welcome.py` | other | `CHECKOUT_URL` | 342 | R | change: app-welcome link behind "Subscribe" |
| `wisprlite/welcome.py` | other | `has_licence` | 326 | R | no — meaning unchanged |
| `wisprlite/welcome.py` | other | `has_licence` | 450 | R | change: reads the renamed flag |
| `wisprlite/welcome.py` | other | `trial_started` | 89 | R | change: rename to checkout_opened |
| `wisprlite/welcome.py` | other | `trial_started` | 103 | R | change: rename to checkout_opened |
| `wisprlite/welcome.py` | other | `trial_started` | 107 | R | change: rename to checkout_opened |
| `wisprlite/welcome.py` | other | `trial_started` | 302 | W | change: rename to checkout_opened |
| `wisprlite/welcome.py` | other | `unfinished_signup` | 65 | W | no — meaning unchanged |
| `wisprlite/welcome.py` | other | `unfinished_signup` | 150 | R | no — meaning unchanged |
| `wisprlite/welcome.py` | other | `unfinished_signup` | 151 | W | no — meaning unchanged |
| `wisprlite/welcome.py` | other | `unfinished_signup` | 449 | R | no — meaning unchanged |
| `wisprlite/welcome.py` | other | `unfinished_signup` | 450 | W | change: reads the renamed flag |
| `tests/test_cloud.py` | test | `cloud.clear` | 168 | R | no — keeps its meaning: a paid key |
| `tests/test_cloud.py` | test | `cloud.clear` | 251 | R | no — keeps its meaning: a paid key |
| `tests/test_cloud.py` | test | `cloud.clear` | 535 | R | no — keeps its meaning: a paid key |
| `tests/test_cloud.py` | test | `cloud.load` | 191 | R | no — keeps its meaning: a paid key |
| `tests/test_cloud.py` | test | `cloud.load` | 205 | R | no — keeps its meaning: a paid key |
| `tests/test_cloud.py` | test | `cloud.load` | 215 | R | no — keeps its meaning: a paid key |
| `tests/test_cloud.py` | test | `cloud.load` | 238 | R | no — keeps its meaning: a paid key |
| `tests/test_cloud.py` | test | `cloud.load` | 317 | R | no — keeps its meaning: a paid key |
| `tests/test_cloud.py` | test | `cloud.load` | 343 | R | no — keeps its meaning: a paid key |
| `tests/test_cloud.py` | test | `cloud.load` | 366 | R | no — keeps its meaning: a paid key |
| `tests/test_cloud.py` | test | `cloud.load` | 424 | R | no — keeps its meaning: a paid key |
| `tests/test_cloud.py` | test | `cloud.load` | 459 | W | no — keeps its meaning: a paid key |
| `tests/test_cloud.py` | test | `cloud.load` | 471 | R | no — keeps its meaning: a paid key |
| `tests/test_cloud.py` | test | `cloud.load` | 474 | R | no — keeps its meaning: a paid key |
| `tests/test_cloud.py` | test | `cloud.load` | 556 | R | no — keeps its meaning: a paid key |
| `tests/test_cloud.py` | test | `cloud.load` | 562 | R | no — keeps its meaning: a paid key |
| `tests/test_cloud.py` | test | `cloud.load` | 571 | R | no — keeps its meaning: a paid key |
| `tests/test_cloud.py` | test | `cloud.remove` | 283 | R | no — keeps its meaning: a paid key |
| `tests/test_cloud.py` | test | `cloud.remove` | 297 | R | no — keeps its meaning: a paid key |
| `tests/test_cloud.py` | test | `has_licence` | 160 | R | no — keeps its meaning: a paid key |
| `tests/test_cloud.py` | test | `has_licence` | 169 | R | no — keeps its meaning: a paid key |
| `tests/test_cloud.py` | test | `has_licence` | 179 | R | no — keeps its meaning: a paid key |
| `tests/test_cloud.py` | test | `has_licence` | 256 | R | no — keeps its meaning: a paid key |
| `tests/test_cloud.py` | test | `has_licence` | 285 | R | no — keeps its meaning: a paid key |
| `tests/test_cloud_flow.py` | test | `CHECKOUT_URL` | 38 | R | change: expect the new link names |
| `tests/test_cloud_flow.py` | test | `CHECKOUT_URL` | 272 | R | change: expect the new link names |
| `tests/test_cloud_flow.py` | test | `CHECKOUT_URL` | 551 | R | change: expect the new link names |
| `tests/test_cloud_flow.py` | test | `CHECKOUT_URL` | 1210 | R | change: expect the new link names |
| `tests/test_cloud_flow.py` | test | `has_licence` | 325 | R | no — must pass unchanged |
| `tests/test_cloud_flow.py` | test | `has_licence` | 1068 | R | no — must pass unchanged |
| `tests/test_cloud_flow.py` | test | `has_licence` | 1147 | R | no — must pass unchanged |
| `tests/test_cloud_flow.py` | test | `has_licence` | 1176 | R | no — must pass unchanged |
| `tests/test_cloud_flow.py` | test | `has_licence` | 1244 | R | no — must pass unchanged |
| `tests/test_cloud_flow.py` | test | `trial_started` | 64 | W | change: renamed argument |
| `tests/test_cloud_flow.py` | test | `trial_started` | 129 | W | change: renamed argument |
| `tests/test_cloud_flow.py` | test | `unfinished_signup` | 349 | R | no — must pass unchanged |
| `tests/test_cloud_flow.py` | test | `unfinished_signup` | 362 | R | no — must pass unchanged |
| `tests/test_cloud_flow.py` | test | `unfinished_signup` | 367 | W | no — must pass unchanged |
| `tests/test_cloud_flow.py` | test | `unfinished_signup` | 377 | R | no — must pass unchanged |
| `tests/test_cloud_flow.py` | test | `unfinished_signup` | 408 | R | no — must pass unchanged |
| `tests/test_cloud_flow.py` | test | `unfinished_signup` | 1067 | R | no — must pass unchanged |

_92 hits across 12 files. kind: DEF=definition, W=write, R=read (regex heuristic)._
