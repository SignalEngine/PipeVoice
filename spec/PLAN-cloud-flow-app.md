# Plan: Cloud flow in the desktop app (2026-11-29)

Brain-reviewed: 2026-11-29 brain-written (Fable off); Polar trial + founder link verified live by the brain.

## Header (/be-ambitious)
- **Top pro would also:** make the first screen drive ONE action (a working dictation), design every state of the key box (empty, wrong key, no network, 3-PC cap, success), and never lose a free-path user (local mode must work with zero keys).
- **Rawest material:** `wisprlite/welcome.py`, `wisprlite/settings.py:1598-1655` (Cloud card), `wisprlite/cloud.py` (`activate`, `has_licence`), `wisprlite/star_prompt.py` (one-time popup pattern), `app.py:2323,2421` (call sites), `tests/test_cloud.py`.
- **Methods:** reuse existing Tk patterns + theme constants; pure helper functions for every decision (testable without Tk); Xvfb render screenshots (ARCHITECTURE.md "Developing in this repo").
- **External check:** `python -m pytest tests -q` green incl. new tests; Xvfb screenshots of the first-run screen + popup + Settings card read by the brain; James's real-PC run of a fresh profile (manual gate).

## Decisions already made (James, 29 Nov) — do not change
- Trial: 7 days, card up front. It is already set in Polar. The app only shows the text.
- Founder offer for existing users: yearly £25 → £18 first year, through a dedicated link. The link is already made.
- Checkout links (put both in `cloud.py` as constants):
  - `CHECKOUT_URL = "https://buy.polar.sh/polar_cl_Nnzu2K90SyW4oORnlZydgfwt4y29fLgjIyGSZ1HIRYK"` (monthly £3 + yearly £25, 7 days free)
  - `FOUNDER_URL = "https://buy.polar.sh/polar_cl_N5xVbXQzIohcE72iA9ADOPPKYXHRL7T4jRKXE3nAMDg"` (yearly £18 first year, 7 days free)

## Journey-walk fixes (29 Nov, round 1 BLOCK: both paths quit — after paying, and after the window closes)
- Every checkout leads to `https://pipevoice.app/cloud-welcome?checkout_id=...` (the brain sets Polar's success URL; the parallel site build makes the page, and it ships BEFORE this app release). What the buyer sees there:
  - 'Your free week has started. Nothing is charged for 7 days.'
  - Button **Get my licence key**: opens their Polar account in a new tab, ALREADY SIGNED IN (Polar customer session, no email code). The key is shown there with a copy button. Fallback if that fails: Polar's sign-in page (checkout email + a 6-digit code Polar emails).
  - Then: 'Come back to the PipeVoice window, paste the key, press Activate', plus download steps for people who bought before installing.
  - 'To cancel: same button, then your subscription, then Cancel.'
- Where the key lives: Polar emails a receipt, and the key is in the Polar customer portal `https://polar.sh/pipevoice/portal` (sign in with the checkout email).
- Both setup paths end on a READY step inside the welcome window (T1b). The window does not just vanish.

## Tasks

### T1. First-run screen (`welcome.py`)
Replace the section "CHOOSE YOUR ENGINE" (the four `engine_card` calls) with three choice cards. Keep the header, HOW IT WORKS, MORE SHORTCUTS.
1. **PipeVoice Cloud** with badge `EASIEST · 7 DAYS FREE`. Text, exactly:
   "Best accuracy, nothing to set up. Card needed; nothing is charged for 7 days. Then £3/month or £25/year. Cancel any time before day 7 and you pay nothing. Your audio goes to our server to be turned into text."
   Button "Start free week ↗" opens `cloud.CHECKOUT_URL`. Then, always visible under it:
   "Keep this window open. After checkout, the page you land on has a 'Get my licence key' button: it opens your Polar account with the key. Copy it, paste it below and press Activate."
   + a small link "Can't find your key? Open my Polar account ↗" (`cloud.PORTAL_URL = "https://polar.sh/pipevoice/portal"`; sign-in is the checkout email + a 6-digit code)
   + "Closed this window? Right-click the PipeVoice icon by the clock → Settings → PipeVoice Cloud."
   Then a key box (masked entry) labelled "Licence key" + "Activate". Activate calls `cloud.activate(key)` on a thread, like Settings does, with the status line "Activating…" while it runs. The status line shows the exact message `activate` returns. These already exist in `cloud.py` and stay unchanged: "Paste your licence key first", "This key is already on 3 PCs, or it was cancelled", "Key not found", "Activation failed (error N). Try again later", "Could not reach the licence server. Check your internet and try again". Under the status line on any failure, show "Or use Free mode for now" (same action as card 2). If the user pressed "Start free week" in this window, the Free-mode READY step adds: "Using Free mode does not cancel a Cloud trial you started. To cancel: Open my Polar account ↗ → your subscription → Cancel, before day 7." On success: `engine = "cloud"`, save, go to READY (T1b).
2. **Free local mode** with badge `FREE · NO ACCOUNT`. Text, exactly: "Free forever. Your voice is turned into text on this PC and never leaves it. Less accurate than Cloud on fast speech." Button "Use free mode": sets `engine = "local"`, saves, go to READY (T1b).
3. **Advanced** is not a card: one muted text link under the two cards, "Advanced setup (for technical users) →" = the old `go()` (opens Settings).

### T1b. READY step (same window, replaces the cards)
- Heading "You're ready." Then: "Click in any text box (Word, Gmail, anywhere). Hold <hotkey>, speak, then let go. Your words appear where the cursor is." Use the user's real hotkey with `_pretty(cfg.hotkey)` (the same helper HOW IT WORKS uses; read the right config field from `hotkey_rows`).
- Local mode only: also "The first time, PipeVoice downloads its speech model (about 150 MB). It takes a minute or two; the tray icon shows progress." First check in `modelcache.py` / the local engine that the model really downloads on first use, and what the real size of the default model is. Use the real number. If the model is bundled and no download happens, leave this line out.
- A text box with the placeholder "Try it here: click, hold <hotkey>, speak". It is a plain Tk Text widget, so the injected typing works into it.
- Under the try box: "No words? Check Windows Settings → Privacy & security → Microphone, and that PipeVoice is allowed."
- Line: "PipeVoice lives in the tray by the clock (click ^ if you can't see it). Right-click it for Settings."
- Cloud only: link "Cancel or see next charge ↗" (`cloud.PORTAL_URL`) + "Choose your subscription, then Cancel."
- Next to Done: "Now open Word (or any app), click where you want to type, and hold <hotkey> while you speak."
- Local mode: show the "No words?" line only after the model is ready (if the app cannot tell, word it "After the download, if no words appear: ...").
- Button "Done" closes with go=False (Settings is NOT opened; they're set up). The old "I'll set up later" button stays on the cards view only.
- Pure helper `ready_lines(cfg, choice) -> list[str]` holds this text so tests can check it (hotkey shown, the model line only for local).
- Remove the "OPTIONAL: AI POLISH" block. It is about own-keys only; the Guide tab still covers it.
- Keep `later()` / `dismissed()` behaviour exactly (the closing-the-window comment explains why).
- Put the decision of what config change each choice makes in a pure function, e.g. `apply_choice(cfg, choice) -> cfg`, and unit-test it.

### T2. "Get Cloud" button in Settings (`settings.py` Cloud card)
- In the licence row, add a button "Get Cloud ↗" that opens `cloud.CHECKOUT_URL`. Hide it when `cloud.has_licence()` is true, and re-check after activate/remove.
- Under the row, add a link "Where's my key? Open my Polar account ↗" (`cloud.PORTAL_URL`).
- Second link: "Cancel or see next charge ↗" (`cloud.PORTAL_URL`), shown only when `cloud.has_licence()`.
- On activate success (in `_cloud_done`, which already sets engine = cloud and saves) the status line reads: "Cloud is on. Click in any text box, hold <hotkey>, speak, then let go." (real hotkey via the same `_pretty` helper; move `_pretty` to a shared place if needed, don't copy it).
- Change the card subtitle to: "Dictation with one licence key instead of your own API keys. 7 days free (card needed), then £3/month or £25/year."

### T3. One-time Cloud offer for existing users (new `cloud_offer.py`, copy the `star_prompt.py` pattern)
- It is for EXISTING users only (people who had PipeVoice before this release). New users see the new welcome screen and never get this popup. Add `welcome_v2_seen: bool = False` to Config. The new welcome screen sets it True when it opens.
- `maybe_show(cfg)` shows the dialog once when all of these are true: not `cfg.cloud_offer_shown`, not `cfg.welcome_v2_seen`, not `cloud.has_licence()`, `cfg.engine != "cloud"`.
- Dialog: title "PipeVoice Cloud is here". Text, exactly: "Better accuracy with nothing to set up: no API keys. Thank you for being an early user: your first year is £18 (normally £25), then £25/year. 7 days free first; card needed, cancel any time before day 7 and you pay nothing."
- Buttons: "Get founder price ↗" (opens `cloud.FOUNDER_URL`, then opens Settings on the tab that holds the Cloud card), "I already have a key" (opens Settings on that tab), "No thanks".
- Set `cloud_offer_shown = True` and save BEFORE the dialog shows, so a crash can't loop it.
- Add the field `cloud_offer_shown: bool = False` to the Config dataclass.
- Call it in `app.py` right AFTER `star_prompt.maybe_show(self.cfg)` (which counts `launches`; do not count again). Show at most one nudge per launch: make `star_prompt.maybe_show` return True when it showed its dialog, and call `cloud_offer.maybe_show` only when it returned False.
- Put the show/no-show decision in a pure function `should_show(cfg, has_licence) -> bool`, and test every rule.

### T4. Tests
- `tests/test_cloud_flow.py`: `apply_choice` for all 3 choices; `should_show` truth table (6+ cases incl. licence holder → False, already shown → False, welcome_v2_seen → False, engine cloud → False, plain existing user → True); `ready_lines` (hotkey present; model line only for local); `CHECKOUT_URL`/`FOUNDER_URL` start with `https://buy.polar.sh/`, `PORTAL_URL` with `https://polar.sh/`.
- Full suite `python -m pytest tests -q` must stay green.

### T5. Render check
Use the Xvfb loop from ARCHITECTURE.md to render PNGs to `/tmp/cloud-flow-*.png`: the welcome cards, the READY step (local and cloud), the offer dialog, and the Settings Cloud card with and without a licence. List the paths in your report. Do not judge them yourself.

## Out of scope
Version bump, release, the site, the server, email broadcast. Do not touch `deepgram_engine.py`.

## STOP RULE
Any choice this plan does not spell out → stop and report. The brain decides.
