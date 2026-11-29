# Handover: PipeVoice Cloud launch + first-run flow (29 Nov)

Plan (Cloud v1, all 9 steps ticked): https://claude.ai/artifact/GhvYHSwmS7bNuASbFUwUhY

## Where Cloud stands

| Part | State |
|---|---|
| Server (`/api/stt`, `/api/sync`, webhook) | Live on **production** Polar since 27 Nov. Groq + Deepgram fallback key set. |
| Polar production | Org "PipeVoice"; £3/month + £25/year; licence key 3 PCs; webhook; checkout https://buy.polar.sh/polar_cl_Nnzu2K90SyW4oORnlZydgfwt4y29fLgjIyGSZ1HIRYK |
| App | v2.52.0 **beta** (pre-release) points at production. Stable users (2.50.0, 2.49.29) cannot see Cloud yet. |
| Site | Privacy page covers Cloud (PR #24). **No pricing section, no buy button anywhere.** |
| Admin | Cloud panel (PR #23); visitor OS counts from 29 Nov (PR #25). |
| Proven | Sandbox purchase → Windows dictation (27 Nov). |
| Proven 29 Nov | **Real £3 purchase on production** (Polar active: checkout, renewals, payouts on) → key → Windows dictation worked. |
| **Not proven** | A PC with no `.env`. Over-cap test. A real revoke. |

So: **Cloud works but is not sellable yet.** Nobody can find it or buy it from the app or site.

## Data (29 Nov, from /api/admin; read it with ADMIN_TOKEN from `.env.cloud`, via Python, not shell source)

- ~45 unique visitors/day, mostly Google; US, CN, IN, FR, DE, GB.
- 12–16% of visitors click download. ~85% leave on the page. GitHub route adds ≤1/day (GitHub traffic: 16 referrals in 14 days).
- 14% of views are phones (cannot install).
- Daily count: 86 distinct PCs in 7 days (only 2.50.0+ sends it). 599 downloads of 2.49.29 = updates + installs: most users are on versions that don't report.
- 215 email subscribers.
- Mac share: OS tracking only started 29 Nov. Read it again after a few days.

## Next, in order

1. ✅ **Paid test passed 29 Nov** (James bought £3 monthly; dictation worked).
2. **Build: "Cloud flow"** (one builder plan, ~1 session):
   - First-run screen in the app: 3 choices: *Cloud: ready in 2 min, 7 days free* (opens checkout, then key box) / *Free local mode* (no key, local Whisper) / *Use my own API keys*.
   - "Get Cloud" button next to the licence box in Settings.
   - Existing users: one-time popup (via the update/broadcast path) with a founder price.
   - Check first: does Polar support a free trial on a subscription product, with card up front? (James wants ~1–2 weeks; recommendation: 7 days, card required, reminder email before it ends.)
3. **Site:** pricing section with the checkout link; a "Windows may warn you, click More info → Run anyway" note by the download button; a Mac waitlist email box for Mac visitors (measures Mac demand cheaply).
4. **Ship 2.52.0+ as stable** after step 1 passes, so all users get Cloud.
5. **Later:** code signing (removes the SmartScreen warning; Azure Trusted Signing ~$10/month, unchecked); Mac version only if the OS numbers justify it.

## Found 29 Nov: refund does not end access

James refunded his test order: the order shows `refunded` (250 of 300 pence; why not 300 is unchecked), but the subscription stays **active** (renews 29 Dec) and the key stays **granted**. Fix in the flow build: on Polar `order.refunded` (and/or `subscription.canceled` with immediate revoke), revoke the subscription/key and clear the licence cache; add the event to the production webhook.

## Money (estimates)

Net per monthly payer ≈ £2.05–2.40 (Polar ~£0.62, Groq ≤ £0.32 at the full cap). VAT inclusion unchecked. 3% of ~600 users ≈ £40/month; 10% ≈ £130/month.

## Stack notes

- Vercel "sensitive" env vars are write-only. Making a self-held admin token was blocked by the permission check; James's own ADMIN_TOKEN is in `.env.cloud`.
- PostHog does not track pipevoice.app.
- review-gate sweep files: append to the existing `spec/sweep-rN.md` (old ones from earlier PRs are on main) and paste CLASS text word for word.
- `VERCEL_TOKEN` in `.env.cloud` is short-lived.
