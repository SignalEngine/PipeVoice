"""First-run welcome / tutorial splash.

Shown once on first launch, before the app starts. It explains how PipeVoice
works and offers PipeVoice Cloud or the free local mode (plus a link to the full
Settings), then shows a READY summary. Returns True when the caller should open
Settings next (Advanced setup, or the window was closed), False when not.

Nothing is listening yet while this window is open: App() starts after it.

Plain Tk on the app's dark palette; runs its own short-lived root, fully torn
down before anything else starts (same pattern as keyprompt).
"""

from __future__ import annotations

import functools
import gc
import logging
import threading
import time
import webbrowser

from . import cloud, config

log = logging.getLogger("wisprlite")

BG = "#13151d"
CARD = "#1b1e29"
FG = "#e5e7eb"
MUTED = "#94a3b8"
ACCENT = "#e06c75"
GOOD = "#98c379"
WRAP = 480  # px: the width long lines wrap at
# The network timeout is per step, so it caps nothing: unlock the window after this.
ACTIVATION_LIMIT_S = 30
TOO_SLOW = "Activation is taking too long. Check your internet and try again."

CANCEL_LINK = "Cancel or see next charge ↗"
TRIAL_WARNING = ("Using Free mode does not cancel a Cloud trial you started. To cancel: "
                 "Open my Polar account ↗ → your subscription → Cancel, before day 7.")


def _pretty(combo: str) -> str:
    """"ctrl+alt+m" -> "Ctrl + Alt + M"."""
    return " + ".join(k.upper() if len(k) == 1 else k.title() for k in combo.split("+"))


def hotkey_rows(cfg) -> list[tuple[str, str]]:
    """(combo, what it does) for each extra hotkey that is set; blank = off, so skipped."""
    rows = [(cfg.clipboard_hotkey, "dictate to the clipboard instead of typing"),
            (cfg.meeting_hotkey, "start / stop recording a meeting"),
            (cfg.bookmark_hotkey, "bookmark the moment while a meeting records"),
            (cfg.screenrec_hotkey, "record a screen region with narration")]
    return [(_pretty(c), w) for c, w in rows if c]


def apply_choice(cfg, choice: str):
    """What a setup choice changes: "cloud" | "local" | "advanced" (changes nothing)."""
    if choice in ("cloud", "local"):
        cfg.engine = choice
    return cfg


def ready_lines(cfg, choice: str, trial_started: bool = False) -> list[str]:
    """The READY step's text. choice is "cloud" or "local"."""
    key = _pretty(cfg.hotkey)
    how = (f"Press {key}, speak, then press {key} again." if cfg.mode == "toggle"
           else f"Hold {key}, speak, then let go.")
    lines = ["After you press Done, click in any text box (Word, Gmail, anywhere). "
             f"{how} Your words appear where the cursor is."]
    mic = ("check Windows Settings → Privacy & security → Microphone, "
           "and that PipeVoice is allowed.")
    if choice == "local":
        lines += ["Right after you press Done, PipeVoice downloads its speech model "
                  "(about 150 MB) in the background. Your first dictation may wait for it, "
                  "a minute or two.",
                  "After the download, if no words appear: " + mic]
    else:
        lines.append("If no words appear: " + mic)
    lines.append("When PipeVoice is running, it lives in the tray by the clock "
                 "(click ^ if you can't see it). Right-click it for Settings.")
    if choice == "cloud":
        lines += [CANCEL_LINK, "Choose your subscription, then Cancel."]
    elif trial_started:
        lines.append(TRIAL_WARNING)
    return lines


def done_hint(cfg) -> str:
    """The line next to Done."""
    key = _pretty(cfg.hotkey)
    how = (f"press {key}, speak, then press {key} again." if cfg.mode == "toggle"
           else f"and hold {key} while you speak.")
    return "Now open Word (or any app), click where you want to type, " + how


def _activate_in_background(key: str, answers: list) -> None:
    """Worker thread. It must hold no Tk object: if this thread drops the last
    reference to a closed window, Tcl aborts the whole process."""
    try:
        ok, message = cloud.activate(key)
    except Exception as exc:  # always answer: the window's exits wait for this
        log.warning("cloud activation crashed: %s", type(exc).__name__)
        ok, message = False, "Activation failed. Try again later"
    if ok:
        # Saved here, not by the window, which can be closed by now (the time limit
        # unlocks it). A fresh load keeps whatever was saved while we waited.
        try:
            disk = apply_choice(config.Config.load(), "cloud")
            disk.welcome_v2_seen = True
            disk.save()
        except Exception:
            log.exception("could not save the Cloud choice")
    answers.append((ok, message))


def _free_tk_here(show):
    """Collect the closed window's Tk objects on this thread. Left as garbage, a
    later background thread could collect them, and Tcl then aborts the process."""
    @functools.wraps(show)
    def wrapper() -> bool:
        try:
            return show()
        finally:
            gc.collect()
    return wrapper


@_free_tk_here
def show_welcome() -> bool:
    """Display the welcome/tutorial. Returns True to continue to Settings."""
    try:
        import tkinter as tk
    except Exception:
        return True  # no Tk (headless) -> just go straight to settings

    result = {"go": False}
    cfg = config.Config.load()
    # A new install: the one-time Cloud offer is only for people from before this.
    cfg.welcome_v2_seen = True
    try:
        cfg.save()
    except Exception:
        pass  # an unwritable config must not hide the welcome window

    root = tk.Tk()
    root.title("Welcome to Pipevoice")
    root.configure(bg=BG)
    root.resizable(False, False)
    ico = config.asset_path("wisprlite.ico")
    if ico:
        try:
            root.iconbitmap(ico)
        except Exception:
            pass

    # The body scrolls only when the screen is too short for it.
    canvas = tk.Canvas(root, bg=BG, highlightthickness=0)
    bar = tk.Scrollbar(root, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=bar.set)
    canvas.pack(side="left")
    wrap = tk.Frame(canvas, bg=BG, padx=34, pady=14)
    canvas.create_window((0, 0), window=wrap, anchor="nw")

    def fit(_event=None):
        width, height = wrap.winfo_reqwidth(), wrap.winfo_reqheight()
        view = min(height, root.winfo_screenheight() - 80)
        canvas.config(width=width, height=view, scrollregion=(0, 0, width, height))
        if height > view:
            bar.pack(side="right", fill="y")
        else:
            bar.pack_forget()
            canvas.yview_moveto(0)

    wrap.bind("<Configure>", fit)

    def wheel(event):
        if wrap.winfo_reqheight() > canvas.winfo_height():
            up = event.num == 4 or (event.num != 5 and event.delta > 0)
            canvas.yview_scroll(-1 if up else 1, "units")

    for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):  # 4/5: X11
        root.bind_all(sequence, wheel)

    # --- header ---
    from . import branding
    branding.lockup_label(wrap, BG).pack(anchor="w", pady=(0, 6))
    tk.Label(wrap, text="Talk faster than you type.", bg=BG, fg=FG,
             font=("Segoe UI", 13)).pack(anchor="w", pady=(2, 0))
    tk.Label(wrap, text="Push-to-talk voice typing for Windows — your words land in any app.",
             bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(3, 6))

    # Everything below here is swapped for the READY step after a choice.
    cards = tk.Frame(wrap, bg=BG)
    cards.pack(fill="x")
    trial = {"started": False}
    activating = {"now": False}  # "later" and X wait: a later save would undo Cloud

    def text(parent, value, fg=MUTED, size=9, **pack):
        label = tk.Label(parent, text=value, bg=parent.cget("bg"), fg=fg, justify="left",
                         wraplength=WRAP, font=("Segoe UI", size))
        label.pack(anchor="w", **pack)
        return label

    def link(parent, value, command, fg=ACCENT):
        label = text(parent, value, fg=fg, pady=(3, 0))
        label.config(cursor="hand2", font=("Segoe UI", 9, "underline"))
        label.bind("<Button-1>", lambda e: command())
        return label

    def button(parent, value, command, primary=False):
        return tk.Button(parent, text=value, command=command,
                         bg=ACCENT if primary else "#262a3a",
                         fg="#1a0c0d" if primary else FG,
                         activebackground="#e8838b" if primary else "#303548",
                         relief="flat", padx=16, pady=6,
                         font=("Segoe UI", 9, "bold"))

    def portal():
        webbrowser.open(cloud.PORTAL_URL)

    def card(title, badge, badge_color, desc):
        box = tk.Frame(cards, bg=CARD, padx=14, pady=10)
        box.pack(anchor="w", fill="x", pady=4)
        top = tk.Frame(box, bg=CARD)
        top.pack(anchor="w", fill="x")
        tk.Label(top, text=title, bg=CARD, fg=FG,
                 font=("Segoe UI", 11, "bold")).pack(side="left")
        tk.Label(top, text=f" {badge} ", bg=badge_color, fg="#10131a",
                 font=("Segoe UI", 7, "bold")).pack(side="left", padx=(8, 0))
        text(box, desc, pady=(3, 0))
        return box

    ready = {"view": None}

    def show_ready(choice):
        cards.destroy()
        btns.destroy()
        if ready["view"] is not None:  # a late activation replaces the Free summary
            ready["view"].destroy()
        view = ready["view"] = tk.Frame(wrap, bg=BG)
        view.pack(fill="x", pady=(18, 0))
        canvas.yview_moveto(0)
        text(view, "You're ready.", fg=GOOD, size=16)
        for line in ready_lines(cfg, choice, trial_started=trial["started"]):
            if line in (CANCEL_LINK, TRIAL_WARNING):
                link(view, line, portal)
            else:
                text(view, line, fg=FG, size=10, pady=(8, 0))
        bottom = tk.Frame(view, bg=BG)
        bottom.pack(fill="x", pady=(20, 0))

        def done():
            result["go"] = False  # set up: no need to open Settings
            root.destroy()

        button(bottom, "Done", done, primary=True).pack(side="right")
        tk.Label(bottom, text=done_hint(cfg), bg=BG, fg=MUTED, justify="left",
                 wraplength=WRAP - 110, font=("Segoe UI", 9)).pack(side="left")

    def choose(choice):
        apply_choice(cfg, choice).save()
        show_ready(choice)

    # --- PipeVoice Cloud ---
    box = card("PipeVoice Cloud", "EASIEST · 7 DAYS FREE", GOOD,
               "Best accuracy, nothing to set up. Card needed; nothing is charged for "
               "7 days. Then £3/month or £25/year. Cancel any time before day 7 and you "
               "pay nothing. Your audio goes to our server to be turned into text.")

    def start_trial():
        trial["started"] = True
        try:
            root.attributes("-topmost", False)  # let the checkout page come forward
        except Exception:
            pass
        webbrowser.open(cloud.CHECKOUT_URL)

    button(box, "Start free week ↗", start_trial, primary=True).pack(anchor="w", pady=(8, 4))
    text(box, "Keep this window open. After checkout, the page you land on has a "
              "'Get my licence key' button: it opens your Polar account with the key. "
              "Copy it, paste it below and press Activate.", fg=FG)
    link(box, "Can't find your key? Open my Polar account ↗", portal)
    text(box, "Closed this window? Right-click the PipeVoice icon by the clock → "
              "Settings → PipeVoice Cloud.", pady=(3, 0))
    key_row = tk.Frame(box, bg=CARD)
    key_row.pack(anchor="w", fill="x", pady=(8, 0))
    tk.Label(key_row, text="Licence key", bg=CARD, fg=FG,
             font=("Segoe UI", 9)).pack(side="left")
    key_entry = tk.Entry(key_row, show="•", width=32, bg=BG, fg=FG, insertbackground=FG,
                         relief="flat", highlightthickness=1,
                         highlightbackground="#3a3f52", highlightcolor=ACCENT)
    key_entry.pack(side="left", padx=(8, 8), ipady=4)
    activate_btn = button(key_row, "Activate", lambda: activate())
    activate_btn.pack(side="left")
    status = tk.Label(box, text="", bg=CARD, fg=FG, justify="left", wraplength=WRAP,
                      font=("Segoe UI", 9))
    free_instead = tk.Label(box, text="Or use Free mode for now", bg=CARD, fg=ACCENT,
                            cursor="hand2", font=("Segoe UI", 9, "underline"))
    free_instead.bind("<Button-1>", lambda e: choose("local"))

    def activated(ok, message):
        activating["now"] = False
        if ok:
            choose("cloud")
            return
        if not cards.winfo_exists():
            return  # a late failure, after Free mode was chosen
        later_btn.config(state="normal")
        activate_btn.config(state="normal")
        free_btn.config(state="normal")
        status.config(text=message)
        free_instead.pack(anchor="w", pady=(3, 0))

    def activate():
        key = key_entry.get()
        activating["now"] = True
        later_btn.config(state="disabled")
        activate_btn.config(state="disabled")
        free_btn.config(state="disabled")  # one choice at a time
        free_instead.pack_forget()
        status.config(text="Activating…")
        status.pack(anchor="w", pady=(6, 0))

        answers: list = []
        threading.Thread(target=_activate_in_background, args=(key, answers),
                         daemon=True).start()

        deadline = time.monotonic() + ACTIVATION_LIMIT_S

        def poll():
            nonlocal deadline
            if answers:
                activated(*answers[0])
                return
            if deadline is not None and time.monotonic() >= deadline:
                deadline = None  # unlock once; a late answer is still handled
                activated(False, TOO_SLOW)
                # no retry while the first worker still runs: two activations could race
                activate_btn.config(state="disabled")
            root.after(100, poll)

        root.after(100, poll)

    # --- Free local mode ---
    box = card("Free local mode", "FREE · NO ACCOUNT", MUTED,
               "Free forever. Your voice is turned into text on this PC and never leaves "
               "it. Less accurate than Cloud on fast speech.")
    free_btn = button(box, "Use free mode", lambda: choose("local"))
    free_btn.pack(anchor="w", pady=(8, 0))

    def go():
        if activating["now"]:
            status.config(text="Activating… please wait")
            return
        result["go"] = True
        root.destroy()

    link(cards, "Advanced setup (for technical users) →", go, fg=MUTED)
    tk.Label(cards, text="You can change any of this anytime in Settings → the Guide tab "
                         "walks you through it.",
             bg=BG, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=(8, 0))

    # --- buttons ---
    btns = tk.Frame(wrap, bg=BG)
    btns.pack(fill="x", pady=(12, 0))

    def later():
        # An explicit choice to skip — honour it.
        result["go"] = False
        root.destroy()

    def dismissed():
        if activating["now"]:
            status.config(text="Activating… please wait")
            return
        # Closing the window is NOT a choice to skip setup. Treating it as one
        # dropped a brand-new user straight to the tray with nothing on screen.
        result["go"] = True
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", dismissed)

    later_btn = tk.Button(btns, text="I'll set up later", command=later, bg=CARD, fg=FG,
                          activebackground="#262a3a", activeforeground=FG, relief="flat",
                          padx=16, pady=8, font=("Segoe UI", 9))
    later_btn.pack(side="left")

    root.update_idletasks()
    fit()
    root.update_idletasks()
    w, h = root.winfo_width(), root.winfo_height()
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    root.geometry(f"+{(sw - w) // 2}+{max(0, (sh - h) // 5)}")
    from . import winui
    winui.dark_titlebar(root)
    try:
        root.attributes("-topmost", True)
    except Exception:
        pass
    root.mainloop()
    return result["go"]
