# Sweep before review round 2 (app half, 2026-12-20)

| Class | Every instance checked | Result |
|---|---|---|
| Live config read again in the middle of a clip | `_fallback` (both callers: `_finish`, `_agent_listen_hands_free`), `_trial_notices` | both callers record `_clip_engine` at start; `_fallback` and the notices use it. Two log lines in `_finish` still name `cfg.engine`: log only, left |
| A new control left out of a "busy" lock | `welcome.py` trial button (both states), `settings.py` three card buttons | welcome: disabled with the others. Settings: `_cloud_choose` ignores clicks while Activate is disabled |
| A trial side effect not tied to Cloud use | 5-minute message, model warm-up, engine switch at the end, end message | first two need a Cloud clip; the switch needs `cloud` on disk and no licence; the end message only claims Free mode when that is the engine |
| A "once" marker that lives only on disk | `warned`, `end_notified`, `end_shown` | first two also in memory. `end_shown` runs once per app start by design, so a failed write repeats the card once per start, left |
| Bar text longer than 43 characters | all `_fallback_text` results | all fit, asserted against `Overlay._fit` |
| "Cloud is off" while something uses Cloud | Settings block | names Voices and app profiles set to Cloud |
| A test that claims more than it checks | the Remove/Activate test | now presses both buttons |

Round 1 findings not fixed: none.
