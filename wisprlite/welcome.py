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

import datetime
import functools
import gc
import logging
import threading
import time
import webbrowser

from . import cloud, config, theme

log = logging.getLogger("wisprlite")

BG = "#1b1e24"
CARD = "#282c34"
FG = "#e6e8eb"
MUTED = "#9aa1ad"
BODY = "#c3c8d0"
ACCENT = "#e06c75"
ACCENT_HI = "#e8838b"
GOOD = "#98c379"
BORDER = "#3a3f4b"
ON_ACCENT = "#1a0c0d"
# The window in effective pixels (theme.px scales them). It grows taller when needed.
WIDTH, HEIGHT = 720, 600
SIDE, TOP, BOTTOM, GAP = 48, 40, 32, 28
KEY_BOX_TOP = 16  # top padding once the key box is open and the header is hidden
CARD_GAP, CARD_PAD, INNER, BUTTON_H = 16, 24, 12, 44
WRAP = WIDTH - 2 * SIDE
CARD_WRAP = (WRAP - CARD_GAP) // 2 - 2 * (CARD_PAD + 2)  # 2: the card's border
# The network timeout is per step, so it caps nothing: unlock the window after this.
ACTIVATION_LIMIT_S = 30
TOO_SLOW = "Still trying to reach the licence server. Wait here, or use Free mode for now."

CANCEL_LINK = "Cancel or see next charge ↗"
NEW_LABEL = "NEW IN PIPEVOICE"
NEW_TITLE = "Choose how PipeVoice hears you"
NEW_SUB = ("PipeVoice is updated. Your setup has not changed. "
           "Close this window to start dictating.")
INSTALL_LABEL = "WELCOME TO PIPEVOICE"
INSTALL_TITLE = "Talk faster than you type."
INSTALL_SUB = "You can change this any time in Settings."
TRIAL_TITLE = "Try PipeVoice Cloud free for 30 minutes"
KEEP_SETUP = "Keep my current setup"
TRIAL_WARNING = "Free mode does not cancel your Cloud trial. Cancel it here before day 7 ↗"
TRIAL_WARNING_ON_TRIAL = ("The free trial does not cancel your paid Cloud trial. "
                          "Cancel it here before day 7 ↗")
SAVE_FAILED = "Could not save your choice. Try again."
TRIAL_USED = "Your 30 free minutes are used."
TRIAL_START_FAILED = "Could not start the free trial. Use Free mode for now."
LAST_LINE = "Press Done, then use your hotkey. Dictation starts when this window closes."
UNFINISHED_TOAST = ("To finish Cloud: right-click PipeVoice → Get PipeVoice Cloud… "
                    "and paste your key.")

# True after show_welcome() when Keep/X/Advanced closed a window with a trial started
# and no licence yet: App.run then shows UNFINISHED_TOAST.
unfinished_signup = False


def due(cfg) -> bool:
    """Show the window to someone who updated? Once for the Cloud-era window, and once
    more for the free trial, unless they already have Cloud or a trial (saved, so
    removing the licence later does not bring the window up)."""
    if cfg._read_failed:  # defaults, not what they chose: ask at the next launch
        return False
    if not cfg.welcome_v2_seen:
        return True
    if cfg.cloud_trial_seen:
        return False
    licence, locked = cloud._read_licence()
    try:
        trial, _exists = cloud._read_trial_file()
    except OSError:
        locked = True
    if locked:  # not known: ask at the next launch
        return False
    if licence.get("key") or trial:
        cfg.cloud_trial_seen = True
        cfg.save()
        return False
    return True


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


def ready_lines(cfg, choice: str, checkout_opened: bool = False,
                was_local: bool = False, on_trial: bool = False,
                cloud_voices: bool = False) -> list[str]:
    """The READY step's text. choice is "cloud" or "local"."""
    key = _pretty(cfg.hotkey)
    how = (f"Press {key}, speak, then press {key} again." if cfg.mode == "toggle"
           else f"Hold {key}, speak, then let go.")
    mode = "PipeVoice Cloud" if choice == "cloud" else "Free mode"
    lines = [f"You're on {mode}.", f"Click in any text box. {how}"]
    if choice == "cloud" and on_trial:
        left = cloud.trial_minutes(cloud.load_trial())[1] if cloud.load_trial() else 30
        lines[0] = f"You're on PipeVoice Cloud. {left} free minutes, no card."
    if choice == "local" and not was_local:  # Free mode users already have the model
        lines.append("The first time, PipeVoice downloads its speech model (150 MB, "
                     "a minute or two).")
    lines += ["No words? Allow the microphone in Windows Settings → Privacy & security.",
              "PipeVoice lives in the tray by the clock. Right-click it for Settings."]
    if choice == "cloud" and on_trial:
        lines.append("Your audio goes to our server only while Cloud is on. "
                     "When the minutes end, Free mode takes over on this PC.")
        if checkout_opened:
            lines.append(TRIAL_WARNING_ON_TRIAL)
    elif choice == "cloud":
        if checkout_opened:
            end = datetime.date.today() + datetime.timedelta(days=7)
            lines.append(f"If you just started your free week, it ends on {end.day} {end:%B}.")
        lines.append(CANCEL_LINK)
    elif checkout_opened:
        lines.append(TRIAL_WARNING)
    if choice == "local" and cloud_voices:
        lines.append("The Voices or apps you set to Cloud still send audio to our server.")
    return lines + [LAST_LINE]


def done_hint(cfg) -> str:
    """The line next to Done."""
    key = _pretty(cfg.hotkey)
    how = (f"press {key}, speak, press {key} again." if cfg.mode == "toggle"
           else f"hold {key} and speak.")
    return "Try it in any app: " + how


def _activate_in_background(key: str, answers: list) -> None:
    """Worker thread. It must hold no Tk object: if this thread drops the last
    reference to a closed window, Tcl aborts the whole process. It never changes the
    engine: a late success after the user left or chose Free only saves the licence
    (cloud.activate), so audio never goes to Cloud without the user seeing it."""
    try:
        ok, message = cloud.activate(key)
    except Exception as exc:  # always answer: the window's exits wait for this
        log.warning("cloud activation crashed: %s", type(exc).__name__)
        ok, message = False, "Activation failed. Try again later"
    answers.append((ok, message))


def _free_tk_here(show):
    """Collect the closed window's Tk objects on this thread. Left as garbage, a
    later background thread could collect them, and Tcl then aborts the process."""
    @functools.wraps(show)
    def wrapper(*args, **kwargs) -> bool:
        try:
            return show(*args, **kwargs)
        finally:
            gc.collect()
    return wrapper


@_free_tk_here
def show_welcome(existing: bool = False) -> bool:
    """Display the welcome/tutorial. Returns True to continue to Settings.
    existing: shown once to someone who updated (announces Cloud; Keep and X both
    keep their setup)."""
    global unfinished_signup
    unfinished_signup = False
    try:
        import tkinter as tk
    except Exception:
        return True  # no Tk (headless) -> just go straight to settings

    result = {"go": False}
    cfg = config.Config.load()
    was_local = cfg.engine == "local"  # before any choice changes it
    # Whoever sees this window is never shown it again as an updater.
    cfg.welcome_v2_seen = cfg.cloud_trial_seen = True
    try:
        cfg.save()
    except Exception:
        pass  # an unwritable config must not hide the welcome window

    root = tk.Tk()
    theme.init(root)
    px, font = theme.px, theme.font
    small_bold = (*font("caption"), "bold")  # the small caps label and the badges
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
    wrap = tk.Frame(canvas, bg=BG)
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

    # Column 0 is a strut that keeps the window HEIGHT tall, so the footer sits at
    # the bottom; it still grows when the content needs more.
    tk.Frame(wrap, bg=BG, width=1, height=px(HEIGHT)).grid(row=0, column=0, rowspan=3)
    wrap.grid_columnconfigure(1, minsize=px(WIDTH) - 1)  # every view is WIDTH wide
    wrap.grid_rowconfigure(1, weight=1)

    def region(row, **grid):
        frame = tk.Frame(wrap, bg=BG)
        frame.grid(row=row, column=1, padx=(px(SIDE) - 1, px(WIDTH - SIDE - WRAP)), **grid)
        return frame

    def text(parent, value, fg=MUTED, role="body", wrap_at=WRAP, **pack):
        label = tk.Label(parent, text=value, bg=parent.cget("bg"), fg=fg, justify="left",
                         wraplength=px(wrap_at), font=font(role), bd=0, padx=0, pady=0)
        label.pack(anchor="w", **pack)
        return label

    def link(parent, value, command, fg=ACCENT, role="body", wrap_at=WRAP, **pack):
        label = text(parent, value, fg=fg, role=role, wrap_at=wrap_at, **pack)
        label.config(cursor="hand2", font=font(role, underline=True))
        label.bind("<Button-1>", lambda e: command())
        return label

    def button(parent, value, command, primary=False):
        """A BUTTON_H tall button in its own holder (the outline one's 1 px border is
        the holder's highlight: Windows draws none around a tk.Button). The caller
        places the holder, returned as .holder."""
        bg = ACCENT if primary else parent.cget("bg")
        line = 0 if primary else 1
        holder = tk.Frame(parent, bg=bg, height=px(BUTTON_H), highlightthickness=line,
                          highlightbackground=BORDER, highlightcolor=BORDER)
        widget = tk.Button(holder, text=value, command=command, bg=bg,
                           fg=ON_ACCENT if primary else FG,
                           activebackground=ACCENT_HI if primary else BORDER,
                           activeforeground=ON_ACCENT if primary else FG,
                           relief="flat", bd=0, highlightthickness=0, cursor="hand2",
                           font=font("body_strong"))
        widget.place(relwidth=1, relheight=1)
        # place() gives the holder no width of its own
        holder.config(width=widget.winfo_reqwidth() + px(32))
        widget.holder = holder
        return widget

    def portal():
        webbrowser.open(cloud.PORTAL_URL)

    # --- header ---
    header = region(0, sticky="new", pady=(px(TOP), 0))
    label, title, sub = ((NEW_LABEL, NEW_TITLE, NEW_SUB) if existing else
                         (INSTALL_LABEL, INSTALL_TITLE, INSTALL_SUB))
    if existing and not cloud.has_licence() and not cloud.load_trial():
        title = TRIAL_TITLE
    text(header, label, fg=ACCENT, role="caption").config(font=small_bold)
    text(header, title, fg=FG, role="title", pady=px((4, 0)))
    text(header, sub, pady=px((4, 0)))

    # Everything below here is swapped for the READY step after a choice.
    cards = region(1, sticky="new", pady=(px(GAP), 0))
    for column in (0, 1):  # equal halves of WRAP, CARD_GAP between them
        cards.grid_columnconfigure(column, weight=1, uniform="card", minsize=px(WRAP // 2))
    checkout = {"opened": False}
    activating = {"now": False}  # "later" and X wait: a later save would undo Cloud

    def card(column, badge, badge_color, name, accent=False):
        """Returns (top, bottom): text goes in top, buttons sit at the card's bottom."""
        edge = ACCENT if accent else CARD  # same border width keeps the cards equal
        box = tk.Frame(cards, bg=CARD, highlightthickness=px(2),
                       highlightbackground=edge, highlightcolor=edge)
        box.grid(row=0, column=column, sticky="nsew",
                 padx=px((0, CARD_GAP // 2) if column == 0 else (CARD_GAP // 2, 0)))
        inner = tk.Frame(box, bg=CARD)
        inner.pack(fill="both", expand=True, padx=px(CARD_PAD), pady=px(CARD_PAD))
        bottom = tk.Frame(inner, bg=CARD)
        bottom.pack(side="bottom", fill="x", pady=px((INNER, 0)))
        top = tk.Frame(inner, bg=CARD)
        top.pack(side="top", fill="x")
        tk.Label(top, text=badge, bg=badge_color, fg=ON_ACCENT, padx=px(8), pady=px(2),
                 bd=0, font=small_bold).pack(anchor="w")
        text(top, name, fg=FG, role="subtitle", wrap_at=CARD_WRAP, pady=px((INNER, 0)))
        return top, bottom

    def say(parent, value, fg=BODY, role="body", gap=INNER):
        return text(parent, value, fg=fg, role=role, wrap_at=CARD_WRAP, pady=px((gap, 0)))

    ready = {"view": None, "cloud_voices": False}

    def show_ready(choice):
        header.destroy()
        cards.destroy()
        footer.destroy()
        if ready["view"] is not None:  # defensive: READY is built once
            ready["view"].destroy()
        view = ready["view"] = region(1, sticky="new", pady=(px(TOP), 0))
        canvas.yview_moveto(0)
        text(view, "You're ready.", fg=GOOD, role="title")
        for line in ready_lines(cfg, choice, checkout_opened=checkout["opened"],
                                was_local=was_local, on_trial=on_trial, cloud_voices=ready["cloud_voices"]):
            if line in (CANCEL_LINK, TRIAL_WARNING, TRIAL_WARNING_ON_TRIAL):
                link(view, line, portal, pady=px((12, 0)))
            else:
                text(view, line, fg=FG, pady=px((12, 0)))
        bottom = region(2, sticky="sew", pady=px((GAP, BOTTOM)))

        def done():
            result["go"] = False  # set up: no need to open Settings
            root.destroy()

        done_btn = button(bottom, "Done", done, primary=True)
        done_btn.holder.config(width=px(140))
        done_btn.holder.pack(side="right")
        tk.Label(bottom, text=done_hint(cfg), bg=BG, fg=MUTED, justify="left",
                 wraplength=px(WRAP - 160), font=font("body")).pack(side="left")
        fit()

    on_trial = False  # READY text: Cloud chosen on the free minutes

    def choose(choice, trial=False):
        nonlocal on_trial, cfg
        cfg = config.Config.load()  # another window may have saved since this one opened
        cfg.welcome_v2_seen = cfg.cloud_trial_seen = True
        if cfg._read_failed or not apply_choice(cfg, choice).save("engine"):  # READY says where the audio goes: only when it is true
            save_error.pack(side="left", padx=px((12, 0)))
            fit()
            return
        on_trial = trial
        try:  # Free mode leaves a Voice or app that names Cloud sending audio (from what was just saved)
            ready["cloud_voices"] = (choice == "local" and cloud.names_cloud(cfg.voices, cfg.profiles)
                                     and cloud.has_access())
        except Exception:
            ready["cloud_voices"] = False
        show_ready(choice)

    # --- PipeVoice Cloud ---
    licensed = cloud.has_licence()  # already a subscriber: nothing to buy or paste
    free = {} if licensed else cloud.load_trial()
    state = "licence" if licensed else ("none" if not free else "ended" if free["ended"] else "active")
    badge, badge_color = (("ACTIVE", GOOD) if licensed else
                          ("7 DAYS FREE", ACCENT) if state == "ended" else
                          ("30 MINUTES FREE", ACCENT))
    top, bottom = card(0, badge, badge_color, "PipeVoice Cloud", accent=True)
    price = "" if licensed or state != "ended" else " Then £3 a month or £25 a year."
    say(top, "Best accuracy. Nothing to set up." + price)
    if state == "ended":
        say(top, "Card needed. Nothing is charged for 7 days. Cancel any time.",
            fg=MUTED, role="caption", gap=4)
    say(top, "Your audio is turned into text on our server.", fg=MUTED, role="caption")

    def open_checkout():
        checkout["opened"] = True
        try:
            root.attributes("-topmost", False)  # let the checkout page come forward
        except Exception:
            pass
        webbrowser.open(cloud.CHECKOUT_URL_WELCOME)
        open_key_box()

    def open_key_box():
        have_key.pack_forget()  # done its job, and the open box must fit a 720 px screen
        header.grid_remove()
        cards.grid_configure(pady=(px(KEY_BOX_TOP), 0))
        key_box.pack(fill="x", pady=px((INNER, 0)))
        fit()

    key_box = tk.Frame(bottom, bg=CARD)  # packed by open_key_box
    have_key = tk.Label(bottom)  # replaced by the link when there is no licence
    trial_btn = None  # the free-trial button, when this card has one
    if licensed:
        say(bottom, "Cloud is already active on this PC.", fg=GOOD, gap=0)
        button(bottom, "Keep using Cloud" if cfg.engine == "cloud" else "Use Cloud",
               lambda: choose("cloud"),
               primary=True).holder.pack(fill="x", pady=px((INNER, 0)))
    elif state == "ended":  # as before the trial existed
        button(bottom, "Start free week", open_checkout, primary=True).holder.pack(fill="x")
        say(bottom, "Opens checkout in your browser. Keep this window open.",
            fg=MUTED, role="caption", gap=4)
        have_key = link(bottom, "I already have a licence key", lambda: open_key_box(),
                        role="caption", wrap_at=CARD_WRAP, pady=px((4, 0)))
    else:
        def try_free():   # both buttons: things may have changed since they were drawn
            if cloud.has_licence():   # activated here, but the choice could not be saved
                choose("cloud")
                return
            try:
                trial = cloud.start_trial()
                if trial["ended"]:  # an old trial: never say "You're on Cloud"
                    start_error.config(text=TRIAL_USED)
                    start_error.pack(anchor="w", pady=px((4, 0)))
                    fit()
                    return
            except Exception as exc:
                log.warning("could not start the free trial: %s", type(exc).__name__)
                start_error.config(text=TRIAL_START_FAILED)
                start_error.pack(anchor="w", pady=px((4, 0)))
                fit()
                return
            choose("cloud", trial=True)

        if state == "none":
            trial_btn = button(bottom, "Try Cloud free", try_free, primary=True)
            trial_btn.holder.pack(fill="x")
            say(bottom, "No card, no sign-up. After 30 minutes you move to Free mode.",
                fg=MUTED, role="caption", gap=4)
        else:
            trial_btn = button(bottom, "Use Cloud", try_free, primary=True)
            trial_btn.holder.pack(fill="x")
            say(bottom, f"{cloud.trial_minutes(free)[1]} free minutes left.",
                fg=MUTED, role="caption", gap=4)
        start_error = tk.Label(bottom, text="", bg=CARD, fg=FG, justify="left",
                               wraplength=px(CARD_WRAP), font=font("caption"))
        link(bottom, "Subscribe", open_checkout, role="caption",
             wrap_at=CARD_WRAP, pady=px((4, 0)))
        have_key = link(bottom, "I already have a licence key", lambda: open_key_box(),
                        role="caption", wrap_at=CARD_WRAP, pady=px((4, 0)))
    say(key_box, "After checkout, press 'Get my licence key' on the page you land on. "
                 "Copy the key, come back here, paste it and press Activate.",
        fg=FG, role="caption", gap=0)
    key_entry = tk.Entry(key_box, show="•", width=1, bg=BG, fg=FG, insertbackground=FG,
                         font=font("body"), relief="flat", highlightthickness=1,
                         highlightbackground=BORDER, highlightcolor=ACCENT)
    key_entry.pack(fill="x", pady=px((8, 0)), ipady=px(4))
    say(key_box, "The licence key is the code that turns Cloud on.",
        fg=MUTED, role="caption", gap=4)
    activate_row = tk.Frame(key_box, bg=CARD)
    activate_row.pack(fill="x", pady=px((8, 0)))
    activate_btn = button(activate_row, "Activate", lambda: activate())
    activate_btn.holder.pack(side="left")
    help_link = tk.Label(activate_row, text="Can't find your key? ↗", bg=CARD, fg=ACCENT,
                         cursor="hand2", font=font("caption", underline=True))
    help_link.bind("<Button-1>", lambda e: portal())
    help_link.pack(side="right")
    status = tk.Label(key_box, text="", bg=CARD, fg=FG, justify="left",
                      wraplength=px(CARD_WRAP), font=font("caption"))
    free_instead = tk.Label(key_box, text="Or use Free mode for now", bg=CARD, fg=ACCENT,
                            cursor="hand2", font=font("caption", underline=True))
    free_instead.bind("<Button-1>", lambda e: choose("local"))

    def activated(ok, message):
        activating["now"] = False
        if not cards.winfo_exists():
            return  # a late answer after Free mode was chosen: keep their choice
        later_btn.config(state="normal")
        activate_btn.config(state="normal")
        free_btn.config(state="normal")
        if trial_btn is not None:
            trial_btn.config(state="normal")
        status.config(text=message)
        if ok:
            choose("cloud")
            return
        free_instead.pack(anchor="w", pady=px((4, 0)))
        fit()

    def activate():
        key = key_entry.get()
        activating["now"] = True
        later_btn.config(state="disabled")
        activate_btn.config(state="disabled")
        free_btn.config(state="disabled")  # one choice at a time
        if trial_btn is not None:
            trial_btn.config(state="disabled")
        free_instead.pack_forget()
        status.config(text="Activating…")
        status.pack(anchor="w", pady=px((8, 0)))
        fit()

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

    # --- Free mode ---
    top, bottom = card(1, "FREE", GOOD, "Free mode")
    say(top, "Free forever. Your voice never leaves this PC.")
    say(top, "Less accurate on fast speech.", fg=MUTED, role="caption")
    free_btn = button(bottom, "Keep Free mode" if existing and cfg.engine == "local"
                      else "Use free mode", lambda: choose("local"))
    free_btn.holder.pack(fill="x")

    # --- footer ---
    def go():
        if activating["now"]:
            status.config(text="Activating… please wait")
            return
        leave(True)

    def leave(go_to_settings):
        global unfinished_signup
        unfinished_signup = checkout["opened"] and not cloud.has_licence()
        result["go"] = go_to_settings
        root.destroy()

    def later():
        leave(False)  # an explicit choice to skip: honour it

    def dismissed():
        if activating["now"]:
            status.config(text="Activating… please wait")
            return
        if ready["view"] is not None:  # on READY they are set up: X is the same as Done
            result["go"] = False
            root.destroy()
            return
        # For a new install, closing is NOT a choice to skip setup: that dropped them
        # straight to the tray with nothing on screen. An updater's X keeps their setup.
        leave(not existing)

    root.protocol("WM_DELETE_WINDOW", dismissed)

    footer = region(2, sticky="sew", pady=px((GAP, BOTTOM)))
    link(footer, "Advanced setup", go, fg=MUTED).pack_configure(side="left", anchor="center")
    later_btn = button(footer, KEEP_SETUP if existing else "I'll set up later", later)
    later_btn.holder.pack(side="right")
    save_error = tk.Label(footer, text=SAVE_FAILED, bg=BG, fg=FG, font=font("caption"))  # packed by choose

    root.update_idletasks()
    fit()
    root.update_idletasks()
    w, h = root.winfo_width(), root.winfo_height()
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    root.geometry(f"+{(sw - w) // 2}+{max(0, (sh - h) // 5)}")
    from . import winui
    winui.dark_titlebar(root)
    # In front with focus: it opens while the installer's windows are still around.
    try:
        root.lift()
        root.focus_force()
        root.attributes("-topmost", True)
        root.after(2000, lambda: root.attributes("-topmost", False))
    except Exception:
        pass
    root.mainloop()
    return result["go"]
