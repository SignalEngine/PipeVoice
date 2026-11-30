# Handover: PipeVoice Cloud launch + first-run flow (29 Nov)

Plan (Cloud v1, all 9 steps ticked): https://claude.ai/artifact/GhvYHSwmS7bNuASbFUwUhY

## Where Cloud stands

| Part | State |
|---|---|
| Server (`/api/stt`, `/api/sync`, webhook) | Live on **production** Polar since 27 Nov. Groq + Deepgram fallback key set. |
| Polar production | Org "PipeVoice"; £3/month + £25/year; licence key 3 PCs; webhook; checkout https://buy.polar.sh/polar_cl_Nnzu2K90SyW4oORnlZydgfwt4y29fLgjIyGSZ1HIRYK |
| App | **v2.53.1 beta** (pre-release, 29 Nov 21:27): first-run Cloud/Free choice, Get Cloud in Settings, founder popup, long-dictation split. Stable is still 2.50.0. |
| Site | **Live 29 Nov (PR #26):** pricing section `#cloud`, `/cloud-welcome` after checkout, SmartScreen note, Mac waitlist (own Resend audience), refund → revoke. |
| Admin | Cloud panel (PR #23); visitor OS counts from 29 Nov (PR #25). |
| Proven | Sandbox purchase → Windows dictation (27 Nov). |
| Proven 29 Nov | **Real £3 purchase on production** (Polar active: checkout, renewals, payouts on) → key → Windows dictation worked. |
| **Not proven** | A PC with no `.env`. Over-cap test. A real revoke. |

So (evening 29 Nov): **Cloud is sellable from the site and the 2.53.1 beta app.** Stable users get it when 2.53.1 is promoted.

## Done 29 Nov evening

- Site PR #26 merged + deployed (5c1881e). Vercel production env: `POLAR_SERVER_TOKEN`, `RESEND_MAC_AUDIENCE_ID` (audience "PipeVoice Mac waitlist").
- Polar: both checkout links (main + founder £18) have success_url `https://pipevoice.app/cloud-welcome?checkout_id={CHECKOUT_ID}`. Webhook events: `benefit_grant.revoked`, `subscription.revoked`, `order.refunded`.
- Proven live: `/api/cloud-portal` with James's real checkout → 302 to the Polar portal with a customer session (signed in); a bogus id → back to `/cloud-welcome`.
- App: PR #131 (dictation over 2 min is split into chunks, stays on Cloud), #132 (Cloud flow), #133 (welcome fits 720 px on Windows), #134 (CI: retry Tk() once on Windows `init.tcl` read error). Tag v2.53.0 has no release (CI failed); v2.53.1 is the release.
- hello@pipevoice.app: support address on the site, the feedback/link emails send from it, new mail is forwarded to Telegram (`pv-inbox-watch.py`, cron */5).

## Done 29-30 Nov night: first screen redesign (PR #135, 2.53.2)

- James approved design A on the canvas https://claude.ai/artifact/USPLcvJeMRS7Jov8jS3be8 and the built screenshots https://claude.ai/artifact/CDH6DGDMrz4R2gqygrBhMn.
- Updating users see the Cloud/Free screen once instead of About (`welcome_v2_seen`); founder popup (`cloud_offer.py`) removed.
- 'Get Cloud' in the Settings tab bar + 'Get PipeVoice Cloud…' in the tray, both scroll to the Cloud card; hidden once licensed.
- 2.53.1 was turned into a draft (old screen); 2.53.2 replaces it on beta.
- Cloud does NOT polish text: the server only does speech-to-text. Polish still needs the user's own key.
- Known: an intermittent test crash (Tk objects freed on a background thread when Settings runs inside the app process; first run already did this). Not changed.

## Open

1. James tests 2.53.1: fresh first-run screen (rename `config.json`), long Cloud dictation.
2. Promote 2.53.1 to stable after a soak: `gh release edit v2.53.1 --prerelease=false --latest` (RELEASING.md; run `tools\measure_startup.ps1` on Windows first).
3. Refund → revoke is deployed but **not proven on a real refund**. James's refund was before the fix; his subscription is still active, left on by his choice (29 Nov).
4. Founder popup not seen on a real PC (it only shows to existing users who are not on Cloud).
5. Leftovers: `broadcast.js` has no Mac launch-email path; `admin.html` does not show the Mac count; the privacy page still mentions a "future paid Pro tier".
6. Jury (GLM-5.2) returned chain-of-thought only, no verdict, on both PRs (#26, #132). Cross-lineage review-gate passed both.

## Data (29 Nov, from /api/admin; read it with ADMIN_TOKEN from `.env.cloud`, via Python, not shell source)

- ~45 unique visitors/day, mostly Google; US, CN, IN, FR, DE, GB.
- 12–16% of visitors click download. ~85% leave on the page. GitHub route adds ≤1/day (GitHub traffic: 16 referrals in 14 days).
- 14% of views are phones (cannot install).
- Daily count: 86 distinct PCs in 7 days (only 2.50.0+ sends it). 599 downloads of 2.49.29 = updates + installs: most users are on versions that don't report.
- 215 email subscribers.
- Mac share: OS tracking only started 29 Nov. Read it again after a few days.

## Next, in order

1. ✅ **Paid test passed 29 Nov** (James bought £3 monthly; dictation worked).
2. ✅ (shipped 29 Nov, see above) **Build: "Cloud flow"** (one builder plan, ~1 session):
   - First-run screen in the app: 3 choices: *Cloud: ready in 2 min, 7 days free* (opens checkout, then key box) / *Free local mode* (no key, local Whisper) / *Use my own API keys*.
   - "Get Cloud" button next to the licence box in Settings.
   - Existing users: one-time popup (via the update/broadcast path) with a founder price.
   - Check first: does Polar support a free trial on a subscription product, with card up front? (James wants ~1–2 weeks; recommendation: 7 days, card required, reminder email before it ends.)
3. ✅ **Site:** pricing section with the checkout link; a "Windows may warn you, click More info → Run anyway" note by the download button; a Mac waitlist email box for Mac visitors (measures Mac demand cheaply).
4. **Ship 2.52.0+ as stable** after step 1 passes, so all users get Cloud.
5. **Later:** code signing (removes the SmartScreen warning; Azure Trusted Signing ~$10/month, unchecked); Mac version only if the OS numbers justify it.

## Found 29 Nov: refund does not end access (fixed + deployed 29 Nov evening, PR #26)

James refunded his test order: the order shows `refunded` (250 of 300 pence; why not 300 is unchecked), but the subscription stays **active** (renews 29 Dec) and the key stays **granted**. Fix in the flow build: on Polar `order.refunded` (and/or `subscription.canceled` with immediate revoke), revoke the subscription/key and clear the licence cache; add the event to the production webhook.

## Money (estimates)

Net per monthly payer ≈ £2.05–2.40 (Polar ~£0.62, Groq ≤ £0.32 at the full cap). VAT inclusion unchecked. 3% of ~600 users ≈ £40/month; 10% ≈ £130/month.

## Stack notes

- Vercel "sensitive" env vars are write-only. Making a self-held admin token was blocked by the permission check; James's own ADMIN_TOKEN is in `.env.cloud`.
- PostHog does not track pipevoice.app.
- review-gate sweep files: append to the existing `spec/sweep-rN.md` (old ones from earlier PRs are on main) and paste CLASS text word for word.
- `VERCEL_TOKEN` in `.env.cloud` is short-lived.
