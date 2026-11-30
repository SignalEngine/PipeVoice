# Plan: first screen redesign (direction A) + show it once to updating users (2026-11-29)

Brain-reviewed: 2026-11-29 brain-written (Fable off). James picked direction A on the canvas https://claude.ai/artifact/USPLcvJeMRS7Jov8jS3be8 (artboard "A · Two calm cards").

## Header (/be-ambitious)
- **Top pro would also:** match the approved mock's type scale and spacing exactly at real DPI (not 9 pt Segoe), design every state (no licence, Cloud active, activating, wrong key, READY cloud/local), and make the update path impossible to loop or to skip by accident.
- **Rawest material:** the mock HTML below, `wisprlite/welcome.py`, `wisprlite/theme.py` (DPI + type ramp, used by Settings), `wisprlite/app.py` `App.run` (~2318-2360) and `main()` (~2410), `tests/test_cloud_flow.py`.
- **Methods:** `theme.enable_dpi_awareness()` + `theme.init(root)` + `theme.font(role)` + `theme.px(n)` like `settings.py`; rounded cards via a Tk `Canvas` only if cheap, else flat; Xvfb render loop from ARCHITECTURE.md.
- **External check:** full pytest suite (baseline: 9 known failures in test_env_precedence + test_knowledge, no new ones); Windows CI `gh workflow run build.yml --ref update-welcome` green; Xvfb PNGs judged by the brain against the mock; James approves screenshots (manual gate).

## Decisions (James, 29 Nov) — do not change
- Existing users who update see this screen ONCE, instead of the About page. Never again after.
- Cloud subscribers see it too; their Cloud card says Cloud is already active.
- The founder-price popup (`cloud_offer`) is dropped entirely.
- Short copy: 1-2 lines per card (already in the WIP commit 8299734; keep it, adjust only to the mock below).

## T1. Look: build the mock in Tk (`welcome.py`)
Mock (720×600 window, colours from the site):
- Window bg `#1b1e24`; cards `#282c34`; text `#e6e8eb`; muted `#9aa1ad`; body text in cards `#c3c8d0`; accent `#e06c75`; good `#98c379`; outline/border `#3a3f4b`.
- Padding 40 top / 48 sides / 32 bottom. Gap 28 between header and cards.
- Header: small caps label (theme `caption`, semibold, accent colour) — "NEW IN PIPEVOICE" for updaters, "WELCOME TO PIPEVOICE" for new installs. Title (theme `title`, 28 epx): updaters "Choose how PipeVoice hears you"; new installs "Talk faster than you type." Subline (theme `body`, muted): "You can change this any time in Settings." Drop the branding lockup only if it does not fit; keep it if it does.
- Two cards SIDE BY SIDE (grid, equal width, 16 px gap). Card padding 24, inner gap 12.
  - Cloud card: 2 px accent border; badge "7 DAYS FREE" (accent bg, dark text); title "PipeVoice Cloud" (theme `subtitle`); "Best accuracy. Nothing to set up. Then £3 a month or £25 a year." (body, `#c3c8d0`); "Your audio is turned into text on our server." (caption, muted); button "Start free week" filled accent, full card width, 44 px tall.
  - Free card: no accent border; badge "FREE" (good green bg); title "Free mode"; "Free forever. Your voice never leaves this PC."; "Less accurate on fast speech." (caption, muted); button "Use free mode" outline style (bg = card, 1 px `#3a3f4b` border via highlightthickness), full width, 44 px.
  - Buttons sit at the bottom of their card (cards equal height).
- Footer row: left "Advanced setup" muted link (= old `go()`); right outline button "Keep my current setup" (updaters) / "I'll set up later" (new installs) (= old `later()`).
- Licence key: NOT shown until "Start free week" is pressed. After it is pressed, the Cloud card shows under the button: "After checkout, paste your licence key here." + the key entry (full width) + "Activate" button + small "Can't find your key? ↗" link (portal). Status line and "Or use Free mode for now" behave exactly as today. Make the window grow (re-run `fit()`), don't clip.
- Cloud already active (`cloud.has_licence()`): Cloud card shows "Cloud is already active on this PC." (good green) and button "Keep using Cloud" (filled) → `choose("cloud")`. No key box.
- READY view: same window style. Title "You're ready." (theme `title`, good green), each `ready_lines` line as body text with 12 px gaps, Done = filled accent button bottom-right. Keep `done_hint` text in muted at bottom-left.
- Use `theme.font(role)` and `theme.px()` everywhere; no raw `("Segoe UI", 9)` tuples left in welcome.py. Call `theme.enable_dpi_awareness()` before `tk.Tk()` and `theme.init(root)` right after (check settings.py for the exact order).
- Keep every behaviour test-visible today: `activating` lock, poll + `ACTIVATION_LIMIT_S`, `activated()` early return, `dismissed()`, `result["go"]`. The window must still fit a 720 px tall screen (existing test `test_cloud_flow.py` 720 px test must pass, also with the key box open).

## T1b. Journey-walk fixes (round 1 BLOCK, 29 Nov)
- Updater subline: "PipeVoice is updated. Your setup has not changed. Close this window to start dictating." (the hotkey only starts after this window closes: `main()` runs before `App.run`). New installs keep "You can change this any time in Settings."
- Cloud card, no licence: add one caption line under the price: "Card needed. Nothing is charged for 7 days. Cancel any time."
- Key box text after "Start free week": "After checkout, press 'Get my licence key' on the page you land on. Copy the key, come back here, paste it and press Activate." (this matches the live https://pipevoice.app/cloud-welcome page). Under the entry: "The licence key is the code that turns Cloud on." in caption.
- Updater whose `cfg.engine` is already `local`: the Free card's button reads "Keep Free mode" (same action `choose("local")`; it changes no other setting — assert in a test that only `engine` can change).
- Updater whose engine is cloud-with-licence: see the Cloud-active card in T1.
- READY first line names the mode: "You're on PipeVoice Cloud." / "You're on Free mode." (add to `ready_lines` as line 1, before the hotkey line). Done closes to the tray; Settings opens ONLY from "Advanced setup".
- The welcome window opens in front with focus and a taskbar entry: `root.lift()`, `root.focus_force()`, topmost for the first 2 s then off (`root.after(2000, ...)`). Check `-toolwindow` is not set.
- Under "Start free week" (no licence): caption "Opens checkout in your browser. Keep this window open."
- READY for Cloud, when the trial was started in this window: add "Your free week ends on <date, e.g. 6 December>. Nothing is charged before then." (date = today + 7 days, `f"{d.day} {d:%B}"`), before the cancel link.
- Returning later after sign-up: the Settings top button (T3b) and the tray item open the Settings tab with the Cloud card; next to the licence box add the line "Already signed up? Paste your key here." The TRAY item "Get PipeVoice Cloud…" opens Settings on that tab (it does NOT open checkout directly); the Settings top button opens checkout AND switches to that tab.
- READY, both modes: the last line above Done is "Press Done, then use your hotkey. Dictation starts when this window closes." X on READY = Done (already: `go` False, no Settings).
- Closed mid-signup (trial started in this window, no licence yet, window closed by Keep/X): after the window closes, the app shows a tray toast "To finish Cloud: right-click PipeVoice → Get PipeVoice Cloud… and paste your key." (return a flag from `show_welcome`, or store it in the module, and toast from `App.run` via `self._notify`). Polar emails a trial-ending reminder 3 days before the first charge (Polar setting, already on).
- Activation status lines stay exactly as today (they are already specific: "Activating…", the server's message, TOO_SLOW, "Or use Free mode for now").

## T2. Show once to updating users (`app.py`)
- In `main()`, after the `if not config.CONFIG_PATH.exists():` block, add `elif not config.Config.load().welcome_v2_seen:` → set `welcome_v2_seen = True`, save FIRST (a crash must not loop it), then `go = welcome.show_welcome(existing=True)`; if `go`: `settings.main()` (NOT first_run). Wrap in try/except + `log.exception` like the first-run block. Set a module flag (e.g. `_WELCOMED = True`) when this path ran.
- For `existing=True`, closing the window with X means "keep my setup": `dismissed()` sets `result["go"] = False` on the cards view (new installs keep today's behaviour: X opens Settings).
- In `App.run`, the post-update block: still call `_upd.take_pending(_ver)` (so the marker is consumed), but do NOT open About when `_WELCOMED`. KEEP the "Updated to …" tray toast on that launch, so the person sees the update finished.
- The Cloud card in `App.run` / star prompt: remove the `cloud_offer` call; keep `star_prompt.maybe_show(self.cfg)`, but do not show it in the same launch when `_WELCOMED` (one window per launch).

## T3. Remove the founder popup
- Delete `wisprlite/cloud_offer.py` and its tests. Remove `cloud_offer_shown` from Config only if nothing else reads it (old config.json files with the key must still load — check `Config.load` ignores unknown keys; if not, keep the field). Remove `cloud.FOUNDER_URL` and its test lines if nothing else uses it.

## T3b. "Get Cloud" always reachable (James, 29 Nov: "Top of Settings + tray")
- Settings window (`settings.py` ~655, the custom `tabbar`): a small filled-accent button "Get Cloud · 7 days free" packed `side="right"` in the tab bar. Opens `cloud.CHECKOUT_URL`, then shows the Settings tab (where the licence box is). Not shown when `cloud.has_licence()`; after activate/remove in the Cloud card, show/hide it again (reuse the place the existing "Get Cloud ↗" button re-checks).
- Tray menu (`tray.py` ~68-102): an item "Get PipeVoice Cloud…" just above "About / What's new…". Opens Settings on the tab with the Cloud card (see T1b). Hidden when `cloud.has_licence()` (pystray `visible=` callable, so it updates without restart).
- Tests: the visibility rule as a pure function or via monkeypatched `has_licence`, both surfaces.

## T4. Tests (`tests/test_cloud_flow.py`)
- Update copy assertions to the new text.
- New: `existing=True` → X on cards returns False; new install → X returns True (today's test).
- New: Cloud-active card shows "Keep using Cloud" and no key entry (monkeypatch `cloud.has_licence`).
- New: key entry not present before "Start free week", present after (monkeypatch `webbrowser.open`).
- New: `main()` update path: config exists with `welcome_v2_seen=False` → `show_welcome(existing=True)` called once and flag saved True before it; second `main()` → not called. Monkeypatch `App` so nothing really runs.
- New: `_WELCOMED` suppresses About (monkeypatch `updater.take_pending` True, assert `open_settings` not called with About) — if `App.run` is too heavy to drive, test a small extracted helper instead (e.g. `_after_update(welcomed, pending) -> "about"|"toast"|None`).
- Full suite: `xvfb-run -a python3 -m pytest tests -q --ignore=tests/test_transcribe_deepgram_e2e.py -p no:cacheprovider`. Baseline 9 failures (8 test_env_precedence, 1 test_knowledge); no new failures.

## T5. Render check
Xvfb PNGs (`xvfb-run -s "-screen 0 1920x1080x24"`, `import -window <winfo_id>`) to `/tmp/pv-welcome-*.png`: updater cards, new-install cards, Cloud-active cards, key box open, wrong key, READY cloud, READY local. List paths in the report. Do not judge them.

## Out of scope
Version bump, tag, release, Settings window, site. Do not touch `deepgram_engine.py`.

## STOP RULE
Any choice this plan does not spell out → stop and report. The brain decides.
