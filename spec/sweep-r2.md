# Sweep r2 (welcome redesign)
## Process-wide state changed from inside the app process (DPI awareness)
wisprlite/__main__.py:3:from .theme import enable_dpi_awareness
wisprlite/__main__.py:8:    enable_dpi_awareness()
wisprlite/__main__.py:11:    enable_dpi_awareness()
wisprlite/__main__.py:19:    enable_dpi_awareness()
wisprlite/__main__.py:22:    enable_dpi_awareness()
wisprlite/__main__.py:25:    enable_dpi_awareness()
wisprlite/__main__.py:28:    enable_dpi_awareness()
wisprlite/__main__.py:31:    enable_dpi_awareness()
wisprlite/__main__.py:34:    enable_dpi_awareness()
wisprlite/__main__.py:39:    enable_dpi_awareness()
wisprlite/theme.py:3:Call ``enable_dpi_awareness()`` before the first ``tk.Tk()`` and ``init(root)`` right
wisprlite/theme.py:33:def enable_dpi_awareness() -> None:
wisprlite/theme.py:42:        ctypes.windll.shcore.SetProcessDpiAwareness(1)
wisprlite/theme.py:45:        log.debug("SetProcessDpiAwareness failed: %s", e)
wisprlite/theme.py:49:        ctypes.windll.user32.SetProcessDPIAware()
wisprlite/theme.py:51:        log.debug("SetProcessDPIAware failed: %s", e)

Decision: only __main__ (settings/history processes) and theme.py call it; welcome.py no longer does.
## A path that should not require a side effect (paste an existing key) only reachable through one (checkout + trial flag)
wisprlite/cloud.py:28:CHECKOUT_URL = "https://buy.polar.sh/polar_cl_Nnzu2K90SyW4oORnlZydgfwt4y29fLgjIyGSZ1HIRYK"
wisprlite/welcome.py:301:        for line in ready_lines(cfg, choice, trial_started=trial["started"]):
wisprlite/welcome.py:332:    def start_trial():
wisprlite/welcome.py:333:        trial["started"] = True
wisprlite/welcome.py:338:        webbrowser.open(cloud.CHECKOUT_URL)
wisprlite/welcome.py:339:        open_key_box()
wisprlite/welcome.py:341:    def open_key_box():
wisprlite/welcome.py:348:    key_box = tk.Frame(bottom, bg=CARD)  # packed by open_key_box
wisprlite/welcome.py:356:        button(bottom, "Start free week", start_trial, primary=True).holder.pack(fill="x")
wisprlite/welcome.py:359:        have_key = link(bottom, "I already have a licence key", lambda: open_key_box(),
wisprlite/welcome.py:446:        unfinished_signup = trial["started"] and not cloud.has_licence()
wisprlite/settings.py:728:        webbrowser.open(cloud.CHECKOUT_URL)
wisprlite/settings.py:1620:                               command=lambda: webbrowser.open(cloud.CHECKOUT_URL))

Decision: open_key_box is reachable from 'I already have a licence key' with no checkout and no trial flag; Settings key box is always visible; tray item opens Settings, not checkout.
