"""One-time PipeVoice Cloud offer for people who used PipeVoice before Cloud setup.

Same pattern as star_prompt: a tiny Tk root on the main thread, torn down before
anything else starts. Any failure is swallowed so it can never block startup.
"""

from __future__ import annotations

import webbrowser

from . import cloud, config

TITLE = "PipeVoice Cloud is here"
TEXT = ("Better accuracy with nothing to set up: no API keys. Thank you for being an early "
        "user: your first year is £18 (normally £25), then £25/year. 7 days free first; "
        "card needed, cancel any time before day 7 and you pay nothing.")

BG = "#13151d"
CARD = "#1b1e29"
FG = "#e5e7eb"
MUTED = "#94a3b8"
ACCENT = "#e06c75"


def should_show(cfg, has_licence: bool) -> bool:
    """Existing users only: the Cloud-era welcome sets welcome_v2_seen for new ones."""
    return not (cfg.cloud_offer_shown or cfg.welcome_v2_seen or has_licence
                or cfg.engine == "cloud")


def maybe_show(cfg, open_settings) -> None:
    """Show the offer at most once. open_settings() opens the tab with the Cloud card."""
    try:
        if not should_show(cfg, cloud.has_licence()):
            return
        cfg.cloud_offer_shown = True
        cfg.save()  # before the dialog, so a crash cannot loop it
        _dialog(open_settings)
    except Exception:
        pass  # headless / no Tk / unwritable config -> never block startup


def _dialog(open_settings) -> None:
    import tkinter as tk

    root = tk.Tk()
    root.title(TITLE)
    root.configure(bg=BG)
    root.resizable(False, False)
    ico = config.asset_path("wisprlite.ico")
    if ico:
        try:
            root.iconbitmap(ico)
        except Exception:
            pass

    wrap = tk.Frame(root, bg=BG, padx=28, pady=24)
    wrap.pack()
    tk.Label(wrap, text=TITLE, bg=BG, fg=ACCENT,
             font=("Segoe UI", 16, "bold")).pack(anchor="w")
    tk.Label(wrap, text=TEXT, bg=BG, fg=FG, font=("Segoe UI", 10), justify="left",
             wraplength=460).pack(anchor="w", pady=(6, 16))

    btns = tk.Frame(wrap, bg=BG)
    btns.pack(fill="x")

    def founder():
        try:
            webbrowser.open(cloud.FOUNDER_URL)
        except Exception:
            pass
        root.destroy()
        open_settings()

    def have_key():
        root.destroy()
        open_settings()

    tk.Button(btns, text="No thanks", command=root.destroy, bg=CARD, fg=FG,
              activebackground="#262a3a", activeforeground=FG, relief="flat",
              padx=12, pady=7, font=("Segoe UI", 9)).pack(side="left")
    tk.Button(btns, text="Get founder price ↗", command=founder, bg=ACCENT, fg="#1a0c0d",
              activebackground="#e8838b", relief="flat", padx=16, pady=7,
              font=("Segoe UI", 9, "bold")).pack(side="right")
    tk.Button(btns, text="I already have a key", command=have_key, bg=CARD, fg=FG,
              activebackground="#262a3a", activeforeground=FG, relief="flat",
              padx=12, pady=7, font=("Segoe UI", 9)).pack(side="right", padx=(0, 8))
    root.protocol("WM_DELETE_WINDOW", root.destroy)

    root.update_idletasks()
    w, h = root.winfo_width(), root.winfo_height()
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    root.geometry(f"+{(sw - w) // 2}+{(sh - h) // 3}")
    try:
        from . import winui
        winui.dark_titlebar(root)
    except Exception:
        pass
    try:
        root.attributes("-topmost", True)
    except Exception:
        pass
    root.mainloop()
