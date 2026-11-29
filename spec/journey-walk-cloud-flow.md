PERSONA: Freelance copywriter, 34, not techy, on a Windows 11 laptop, who says "I just want to talk and have it type in Word, today."
ENTRY: Google "voice typing windows" → pipevoice.app → Download → installer → SmartScreen | RECORDING STARTS AT: first-run welcome window (planned, not built or recorded) | UNWALKED STEPS: 4

Steps 6–11 follow Free mode. Steps 12–19 follow Cloud and restart from step 5's score of 7. Step 15 happens only if the automatic sign-in fails.

| # | Screen / step (on- or off-screen) | Persona says | Next action they'd take | Interest |
|---|---|---|---|---|
| 1 | Off: Google search | "I want voice typing for Windows." | Open pipevoice.app | 6 |
| 2 | Off: landing page and Download (plan gives no content) | "I clicked Download. I wasn't told what setup involves or how long it takes." | Open the downloaded file | 6 |
| 3 | Off: installer (not described) | "I'll go through it." | Run it | 6 |
| 4 | Off: SmartScreen warning (no guidance in plan) | "That warning is a bit worrying. I clicked through it." | Finish installing | 6 |
| 5 | Welcome: Cloud card, Free card, Advanced link. The plan doesn't give the header, How It Works or shortcut text. | "I can pick free with no account, or better accuracy with a card. The prices are clear. I'm not technical, so I'll skip Advanced." | "Use free mode" for today, or "Start free week" for accuracy | 7 |
| 6 | Free: READY step | "'You're ready.' I click a box, hold the key, speak and let go. Easy." | Try it in the box | 7 |
| 7 | Free: first model download. The plan has the size and time still to be checked. | "Am I ready or not? It says to try it, but also that something is downloading. Is it finished? I have to find a tray icon, maybe behind ^. If I speak and get nothing, is it broken?" | **Cannot name it:** wait, try now or check the mic? | 4 |
| 8 | Free: words appear in the try box, if the download finishes and they try again | "It typed what I said." | Press Done | 5 |
| 9 | Off: no words, so check Windows microphone permission | "It tells me where to look. If this shows during the download, I may be fixing the wrong thing." | Open Privacy & security → Microphone | 5 |
| 10 | Done, then off: Word | "Open Word, click in the page, hold the key. Got it." | Dictate in Word | 5 |
| 11 | Off: next day or after a restart | "Is it still running? How do I start it? Nobody said." | Look by the clock, or search the Start menu (my guess) | 5 |
| 12 | Cloud: "Start free week", then Polar checkout. The plan doesn't describe the checkout screen. | "I have to give a card before I've tried it. What's Polar? At least I know the price and that today costs nothing." | Enter details and start the trial | 4 |
| 13 | Off: cloud-welcome web page | "My free week has started. I need to get my key." | "Get my licence key" | 4 |
| 14 | Off: Polar account in a new tab, signed in | "There's the key and a copy button." | Copy it and go back to PipeVoice | 4 |
| 15 | Off, failure branch: Polar sign-in with email and emailed 6-digit code. The plan doesn't say what the welcome page shows here, or how the failure is detected. | "I've given my card, and now it wants me to sign in? I never made a password. Where's my key? Is it in my receipt?" | **Cannot name it.** I quit here. | 2 |
| 16 | Cloud, normal path: paste key and Activate | "Paste, then Activate. It says 'Activating…'." | Activate | 4 |
| 17 | Activation error | "I can retry or use Free for now. If it says '3 PCs, or it was cancelled', I don't know which happened or how to fix it." | "Or use Free mode for now" | 4 |
| 18 | Cloud: READY step, try box, then Word | "I can try it here, then use it in Word. I can see where to cancel. Which date is the deadline?" | Try it, press Done, open Word | 5 |
| 19 | Off: window closed during checkout, so return through the tray and Settings | "The first window told me where to go, but I have to remember it while I'm in the browser. 'Your own API keys' means nothing to me." | Right-click tray icon → Settings → PipeVoice Cloud | 4 |

There is no other person in this flow. The existing-user offer is never shown to this new user, so I didn't walk it. Download instructions for people who buy before installing don't apply either.

QUIT POINTS:
- **Step 15 (only if automatic sign-in fails):** they have given card details but can't get the key. The plan names a fallback but gives no on-page instructions for it. The app's visible wording doesn't clearly mention the email code: the plan's code explanation is a note beside the link, not specified screen text.
- The normal Cloud path has no quit point. The Free path has none on the score, but it stalls at step 7.

STALLS:
- **Step 7:** the plan doesn't say what starts the download, what the try box does meanwhile, or what shows it has finished. It allows for the app being unable to tell when the model is ready. It gives no screen or action for a failed download.
- **Step 15:** there are no specified instructions for getting from a failed automatic sign-in to the key.

MISSING STEPS:
- **Before the app opens (steps 1–4):** the plan has no guidance for the landing page, download, installer or SmartScreen. The site is out of scope. This persona got through, so I took no points off, but these off-screen steps still count under the rubric.
- **Model download:** in-window progress, a clear ready message, and failure and retry instructions.
- **Key fallback:** which email to use, where the 6-digit code arrives, what to do after signing in, and what to do if no code arrives. The persona notes say Polar emails the key, but the plan only promises a receipt there and puts the key in the portal.
- **Polar's pages:** the plan doesn't say what checkout asks for or what the account page looks like. It also doesn't say who Polar is.
- **Later use and trial:** how to start PipeVoice after a restart, the trial's end or first-charge date, and whether any reminder is sent.

FIXES (ranked, concrete: element + change):
1. **Cloud-welcome page, key fallback:** always show "Button didn't work? Open https://polar.sh/pipevoice/portal. Enter the email you used at checkout. Polar emails you a 6-digit code. Enter it, then copy your licence key." Add where on the account page to find the key, and what to do if the code doesn't arrive. Put the same email-code explanation visibly beside the app's portal link.
2. **Free READY step:** show "Downloading speech model…" with progress in the window. Disable the try box until the model is ready, then show "Ready. Try it now." On failure, show "Download failed. Check your internet" and a Retry button. Make readiness detection a requirement, not optional.
3. **Free READY step, mic help:** show "No words?" only after the ready message. This replaces the plan's fallback wording for when readiness is unknown.
4. **Download, installer and SmartScreen:** on the site's download page, list the steps and time needed. Show what the SmartScreen warning looks like, why it appears and what to click. Say that a window opens after installing. This needs to be added to the site work.
5. **Welcome and Cloud text:** introduce Polar before the checkout button: "Payment and your key are handled by Polar, our shop."
6. **Cloud READY step and cloud-welcome page:** show the actual first-charge date and the last time to cancel. Say whether a reminder will be sent.
7. **READY step:** say whether PipeVoice starts with Windows, and how to reopen it if it isn't by the clock.
8. **Cloud-welcome page:** add "Closed PipeVoice? Right-click its icon by the clock → Settings → PipeVoice Cloud." Include the case where the icon is behind ^.
9. **Activation errors:** under "3 PCs, or it was cancelled", add an account link and say how to check the subscription and free up a PC, if that can be done.
10. **Settings Cloud subtitle:** use "Turn speech into text with one licence key. 7 days free (card needed), then £3/month or £25/year."

VERDICT: BLOCK
