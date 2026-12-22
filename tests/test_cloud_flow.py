"""Cloud flow: setup choices, the one-time welcome for updaters, checkout links."""

import json
import os
import time

import pytest
from uistub import install_platform_stubs

install_platform_stubs()  # app.py imports the audio libraries at the top

from wisprlite import app, cloud, config, star_prompt, welcome  # noqa: E402


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "config_dir", lambda: tmp_path)
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "config.json")


@pytest.mark.parametrize("choice, engine", [
    ("cloud", "cloud"), ("local", "local"), ("advanced", "gemini")])
def test_apply_choice(choice, engine):
    assert welcome.apply_choice(config.Config(), choice).engine == engine


def test_star_prompt_reports_whether_it_showed(monkeypatch):
    monkeypatch.setattr(star_prompt, "_dialog", lambda: None)
    cfg = config.Config()
    assert [star_prompt.maybe_show(cfg) for _ in range(4)] == [False, False, True, False]


def test_star_prompt_that_failed_to_open_did_not_show(monkeypatch):
    def no_tk():
        raise RuntimeError("no display")

    monkeypatch.setattr(star_prompt, "_dialog", no_tk)
    assert star_prompt.maybe_show(config.Config(launches=10)) is False


def test_checkout_and_portal_links():
    assert cloud.CHECKOUT_URL.startswith("https://buy.polar.sh/")
    assert cloud.PORTAL_URL.startswith("https://polar.sh/")


def test_a_new_install_that_saw_the_welcome_never_sees_it_again(monkeypatch):
    import tkinter as tk

    from uistub import install_platform_stubs

    install_platform_stubs()
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("no display")
    # on open, so the flag is already on disk while the window is up
    seen = []
    monkeypatch.setattr(tk.Misc, "mainloop",
                        lambda self, n=0: (seen.append(config.Config.load().welcome_v2_seen),
                                           self.destroy()))
    welcome.show_welcome()
    assert seen == [True]


# --- READY step text -------------------------------------------------------

def ready(choice, trial=False, **fields):
    return " ".join(welcome.ready_lines(config.Config(**fields), choice, checkout_opened=trial))


def test_ready_shows_the_real_hotkey():
    for choice in ("cloud", "local"):
        assert "Hold F9, speak, then let go." in ready(choice, hotkey="f9", mode="ptt")


def test_ready_toggle_wording():
    text = ready("local", hotkey="f9", mode="toggle")
    assert "Press F9, speak, then press F9 again." in text
    assert "Hold" not in text and "let go" not in text


def test_ready_first_line_names_the_mode_and_last_line_says_press_done():
    for choice, first in (("cloud", "You're on PipeVoice Cloud."),
                          ("local", "You're on Free mode.")):
        lines = welcome.ready_lines(config.Config(), choice)
        assert lines[0] == first
        assert lines[-1] == ("Press Done, then use your hotkey. "
                             "Dictation starts when this window closes.")


def test_ready_model_line_by_choice_and_mic_line():
    local, cld = ready("local"), ready("cloud")
    model = "The first time, PipeVoice downloads its speech model (150 MB, a minute or two)."
    assert model in local and model not in cld
    for text in (local, cld):
        assert "No words? Allow the microphone in Windows Settings → Privacy & security." in text


MODEL_LINE = "The first time, PipeVoice downloads its speech model (150 MB, a minute or two)."


def test_ready_skips_the_model_line_for_someone_already_on_free_mode():
    assert MODEL_LINE not in welcome.ready_lines(config.Config(), "local", was_local=True)
    assert MODEL_LINE in welcome.ready_lines(config.Config(), "local", was_local=False)


@pytest.mark.parametrize("engine, button, shown", [
    ("local", "Keep Free mode", False), ("gemini", "Use free mode", True)])
def test_the_window_knows_who_was_already_on_free_mode(monkeypatch, engine, button, shown):
    config.Config(engine=engine).save()

    def script(ui):
        ui.click(button)
        assert (MODEL_LINE in ui.texts()) is shown, ui.texts()

    drive(monkeypatch, script, existing=True)


def test_ready_cancel_link_is_cloud_only():
    assert "Cancel or see next charge ↗" in ready("cloud")
    assert "Cancel or see next charge" not in ready("local")


def test_ready_trial_end_date_comes_before_the_cancel_link(monkeypatch):
    import datetime

    class Day(datetime.date):
        @classmethod
        def today(cls):
            return cls(2026, 11, 29)

    monkeypatch.setattr(welcome.datetime, "date", Day)
    lines = welcome.ready_lines(config.Config(), "cloud", checkout_opened=True)
    end = "If you just started your free week, it ends on 6 December."
    assert lines.index(end) < lines.index(welcome.CANCEL_LINK)
    assert not any("it ends on" in line for line in
                   welcome.ready_lines(config.Config(), "cloud"))
    assert "it ends on" not in ready("local", trial=True)
    assert not any("Nothing is charged before then" in line for line in lines)


def test_ready_trial_warning_only_for_free_mode_after_checkout():
    warning = "Free mode does not cancel your Cloud trial. Cancel it here before day 7 ↗"
    assert warning in ready("local", trial=True)
    assert warning not in ready("local")
    assert warning not in ready("cloud", trial=True)


def test_done_hint_matches_the_mode():
    assert welcome.done_hint(config.Config(hotkey="f9", mode="ptt")) == (
        "Try it in any app: hold F9 and speak.")
    assert welcome.done_hint(config.Config(hotkey="f9", mode="toggle")) == (
        "Try it in any app: press F9, speak, press F9 again.")


# --- the real window -------------------------------------------------------

def drive(monkeypatch, script, existing=False):
    """Run show_welcome() on a real Tk window; script(ui) plays the user."""
    import time
    import tkinter as tk

    from uistub import install_platform_stubs

    install_platform_stubs()
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("no display")
    real = tk.Misc.mainloop
    opened, failures = [], []
    monkeypatch.setattr("webbrowser.open", lambda url, *a, **k: opened.append(url))

    class UI:
        def __init__(self, root):
            self.root, self.opened = root, opened

        def widgets(self, parent=None):
            for child in (parent or self.root).winfo_children():
                yield child
                yield from self.widgets(child)

        def shown(self):
            self.root.update()
            return [(w, str(w.cget("text"))) for w in self.widgets()
                    if w.winfo_ismapped() and "text" in w.keys()]

        def texts(self):
            return [t for _w, t in self.shown()]

        def find(self, text):
            return next(w for w, t in self.shown() if t == text)

        def click(self, text):
            widget = self.find(text)
            if isinstance(widget, tk.Button):
                widget.invoke()
            else:
                widget.event_generate("<Button-1>")

        def entries(self):
            self.root.update()
            return [w for w in self.widgets() if isinstance(w, tk.Entry) and w.winfo_ismapped()]

        def activate(self, key):
            if not self.entries():
                self.click(START)
            entry = next(w for w in self.widgets() if isinstance(w, tk.Entry))
            entry.delete(0, "end")
            entry.insert(0, key)
            self.click("Activate")

        def wait_for(self, text):
            # the activation thread posts back with after(), which needs mainloop
            deadline = time.time() + 5

            def poll():
                if text in self.texts() or time.time() > deadline:
                    self.root.quit()
                else:
                    self.root.after(20, poll)

            self.root.after(20, poll)
            real(self.root)
            assert text in self.texts(), self.texts()

    def mainloop(root, n=0):
        # an error in a button or timer callback is only printed by Tk: fail on it
        root.report_callback_exception = lambda kind, exc, tb: failures.append(exc)
        try:
            script(UI(root))
        except BaseException as exc:  # Tk swallows nothing here, but destroy first
            failures.append(exc)
        try:
            root.destroy()
        except tk.TclError:
            pass

    monkeypatch.setattr(tk.Misc, "mainloop", mainloop)
    result = welcome.show_welcome(existing=existing)
    if failures:
        raise failures[0]
    return result


FREE_LINK = "Or use Free mode for now"
START = "Subscribe"
OLD_START = "Start free week"  # the ended-trial card's button, as before the trial
HAVE_KEY = "I already have a licence key"
KEY_LINK = "Can't find your key? ↗"


def test_cards_view(monkeypatch):
    def script(ui):
        texts = ui.texts()
        for want in ("WELCOME TO PIPEVOICE", "Talk faster than you type.",
                     "You can change this any time in Settings.",
                     "PipeVoice Cloud", "30 MINUTES FREE",
                     "Best accuracy. Nothing to set up.",
                     "Your audio is turned into text on our server.",
                     "Try Cloud free",
                     "No card, no sign-up. After 30 minutes you move to Free mode.",
                     "Subscribe", HAVE_KEY,
                     "Free mode", "FREE", "Free forever. Your voice never leaves this PC.",
                     "Less accurate on fast speech.", "Use free mode",
                     "Advanced setup", "I'll set up later"):
            assert want in texts, (want, texts)
        assert FREE_LINK not in texts and KEY_LINK not in texts and "Activate" not in texts
        assert ui.entries() == []
        ui.click(START)
        assert len(ui.entries()) == 1
        texts = ui.texts()
        for want in ("After checkout, press 'Get my licence key' on the page you land on. "
                     "Copy the key, come back here, paste it and press Activate.",
                     "The licence key is the code that turns Cloud on.", "Activate", KEY_LINK):
            assert want in texts, (want, texts)
        ui.click(KEY_LINK)
        assert ui.opened == [cloud.CHECKOUT_URL, cloud.PORTAL_URL]

    drive(monkeypatch, script)
    assert config.Config.load().engine == "gemini"


def test_updater_header_and_buttons(monkeypatch):
    def script(ui):
        texts = ui.texts()
        for want in ("NEW IN PIPEVOICE", "Try PipeVoice Cloud free for 30 minutes",
                     "PipeVoice is updated. Your setup has not changed. "
                     "Close this window to start dictating.",
                     "Keep my current setup", "Use free mode"):
            assert want in texts, (want, texts)

    drive(monkeypatch, script, existing=True)


@pytest.mark.parametrize("existing, opens_settings", [(True, False), (False, True)])
def test_x_on_the_cards(monkeypatch, existing, opens_settings):
    assert drive(monkeypatch, close_window, existing=existing) is opens_settings


def test_a_local_updater_keeps_free_mode_and_only_the_engine_can_change(monkeypatch):
    from dataclasses import asdict

    config.Config(engine="local", hotkey="f9", mode="toggle", welcome_v2_seen=True, cloud_trial_seen=True).save()
    before = asdict(config.Config.load())

    def script(ui):
        assert "Use free mode" not in ui.texts()
        ui.click("Keep Free mode")
        ui.click("Done")

    assert drive(monkeypatch, script, existing=True) is False
    after = asdict(config.Config.load())
    assert {k for k in before if before[k] != after[k]} <= {"engine"}
    assert after["engine"] == "local"


def test_a_new_install_never_says_keep_free_mode(monkeypatch):
    config.Config(engine="local").save()

    def script(ui):
        assert "Use free mode" in ui.texts() and "Keep Free mode" not in ui.texts()

    drive(monkeypatch, script)


@pytest.mark.parametrize("existing", [True, False])
@pytest.mark.parametrize("engine, label", [("cloud", "Keep using Cloud"), ("local", "Use Cloud"),
                                           ("gemini", "Use Cloud")])
def test_an_active_subscriber_keeps_cloud_and_gets_no_key_box(monkeypatch, existing, engine, label):
    monkeypatch.setattr(cloud, "has_licence", lambda: True)
    config.Config(engine=engine).save()

    def script(ui):
        texts = ui.texts()
        assert "Cloud is already active on this PC." in texts
        assert "ACTIVE" in texts and "7 DAYS FREE" not in texts
        assert "Best accuracy. Nothing to set up." in texts
        assert not any("£" in t for t in texts), texts
        from wisprlite import welcome as w

        assert str(ui.find("ACTIVE").cget("bg")) == w.GOOD
        assert ui.entries() == [] and START not in texts and "Activate" not in texts
        assert HAVE_KEY not in texts
        assert not any("Card needed" in t or "Opens checkout" in t for t in texts)
        assert {"Keep using Cloud", "Use Cloud"} & set(texts) == {label}
        ui.click(label)
        texts = ui.texts()
        assert "You're on PipeVoice Cloud." in texts
        assert not any("it ends on" in t for t in texts)
        ui.click("Done")

    assert drive(monkeypatch, script, existing=existing) is False
    assert config.Config.load().engine == "cloud"
    assert welcome.unfinished_signup is False


@pytest.mark.parametrize("leave", ["keep", "close", "advanced"])
def test_closing_mid_signup_is_flagged_for_the_reminder(monkeypatch, leave):
    def script(ui):
        ui.click(START)
        if leave == "close":
            close_window(ui)
        else:
            ui.click("Keep my current setup" if leave == "keep" else "Advanced setup")

    drive(monkeypatch, script, existing=True)
    assert welcome.unfinished_signup is True


@pytest.mark.parametrize("path", ["no trial", "free"])
def test_no_reminder_flag_otherwise(monkeypatch, path):
    welcome.unfinished_signup = True  # each window starts clean

    def script(ui):
        if path == "no trial":
            close_window(ui)
            return
        ui.click(START)
        ui.click("Use free mode")

    drive(monkeypatch, script)
    assert welcome.unfinished_signup is False


def test_the_welcome_never_makes_the_app_process_dpi_aware(monkeypatch):
    # it runs in the tray app's process: the overlay and region pickers must stay unaware
    from wisprlite import theme

    calls = []
    monkeypatch.setattr(theme, "enable_dpi_awareness", lambda: calls.append(1))
    drive(monkeypatch, lambda ui: None)
    drive(monkeypatch, lambda ui: None, existing=True)
    assert calls == []


@pytest.mark.parametrize("way_out", ["free", "keep", "close", "advanced"])
def test_an_existing_key_opens_the_box_without_checkout_or_a_trial(monkeypatch, way_out):
    def script(ui):
        assert HAVE_KEY in ui.texts() and ui.entries() == []
        ui.click(HAVE_KEY)
        assert len(ui.entries()) == 1 and HAVE_KEY not in ui.texts()
        assert welcome.TRIAL_TITLE not in ui.texts() and welcome.NEW_TITLE not in ui.texts()
        assert ui.opened == []
        if way_out == "free":
            ui.click("Use free mode")
            assert not any("it ends on" in t or "does not cancel" in t for t in ui.texts())
        elif way_out == "close":
            close_window(ui)
        else:
            ui.click("Keep my current setup" if way_out == "keep" else "Advanced setup")

    drive(monkeypatch, script, existing=True)
    assert welcome.unfinished_signup is False


def test_an_existing_key_activates_with_no_trial_end_line(monkeypatch):
    monkeypatch.setattr(cloud, "activate", lambda key: (True, "Active on this PC"))

    def script(ui):
        ui.click(HAVE_KEY)
        ui.activate("PV-MINE")
        ui.wait_for("You're ready.")
        assert "You're on PipeVoice Cloud." in ui.texts()
        assert not any("it ends on" in t for t in ui.texts())
        assert ui.opened == []

    drive(monkeypatch, script)


def test_an_existing_key_wrong_key_view_fits_720px(monkeypatch):
    monkeypatch.setattr(cloud, "activate", lambda key: (False, "Key not found"))
    screen(monkeypatch, 720)

    def script(ui):
        ui.click(HAVE_KEY)
        ui.activate("PV-BAD")
        ui.wait_for("Key not found")
        ui.root.update()
        for text in ("Activate", FREE_LINK, "Advanced setup", "I'll set up later"):
            fit = fully_visible(ui, text)
            assert fit, f"{text}: {fit!r}"

    drive(monkeypatch, script)


def test_the_window_comes_to_the_front_then_drops_topmost_after_2s(monkeypatch):
    import tkinter as tk

    events, later = [], []
    monkeypatch.setattr(tk.Misc, "lift", lambda self, *a: events.append("lift"))
    monkeypatch.setattr(tk.Misc, "focus_force", lambda self: events.append("focus"))
    monkeypatch.setattr(tk.Wm, "attributes",
                        lambda self, *a: events.append(a) if a[:1] == ("-topmost",) else None)
    real_after = tk.Misc.after

    def after(self, ms, func=None, *args):
        if ms == 2000:
            later.append(func)
        return real_after(self, ms, func, *args)

    monkeypatch.setattr(tk.Misc, "after", after)

    def script(ui):
        assert events == ["lift", "focus", ("-topmost", True)]
        assert len(later) == 1
        later[0]()
        assert events[-1] == ("-topmost", False)

    drive(monkeypatch, script)


def test_free_mode_then_done_does_not_open_settings(monkeypatch):
    def script(ui):
        ui.click("Use free mode")
        texts = ui.texts()
        assert "You're ready." in texts and "I'll set up later" not in texts
        assert not any("does not cancel" in t for t in texts)
        ui.click("Done")

    assert drive(monkeypatch, script) is False
    assert config.Config.load().engine == "local"


def test_advanced_opens_settings_and_changes_nothing(monkeypatch):
    assert drive(monkeypatch,
                 lambda ui: ui.click("Advanced setup")) is True
    assert config.Config.load().engine == "gemini"


def test_failed_activation_shows_the_reason_and_a_free_way_out(monkeypatch):
    monkeypatch.setattr(cloud, "activate", lambda key: (False, "Key not found"))

    def script(ui):
        ui.click(START)
        ui.activate("PV-BAD")
        ui.wait_for("Key not found")
        assert str(ui.find("Activate").cget("state")) == "normal"
        assert str(ui.find("Use free mode").cget("state")) == "normal"
        assert config.Config.load().engine == "gemini"
        ui.click(FREE_LINK)
        warning = next(t for t in ui.texts() if "does not cancel" in t)
        ui.opened.clear()
        ui.click(warning)
        assert ui.opened == [cloud.PORTAL_URL]

    drive(monkeypatch, script)
    assert config.Config.load().engine == "local"


def test_successful_activation_reaches_ready_on_cloud(monkeypatch):
    import threading

    release = threading.Event()

    def slow(key):
        release.wait(5)
        return True, "Active on this PC"

    monkeypatch.setattr(cloud, "activate", slow)

    def script(ui):
        ui.activate("PV-GOOD")
        assert "Activating…" in ui.texts()
        # a second choice must not race the activation
        assert str(ui.find("Use free mode").cget("state")) == "disabled"
        release.set()
        ui.wait_for("You're ready.")
        ui.opened.clear()  # activate() pressed Subscribe first
        ui.click("Cancel or see next charge ↗")
        assert ui.opened == [cloud.PORTAL_URL]
        ui.click("Done")

    assert drive(monkeypatch, script) is False
    assert config.Config.load().engine == "cloud"


def test_start_free_week_lets_the_browser_come_to_the_front(monkeypatch):
    # Xvfb has no window manager to report -topmost back, so watch the calls
    import tkinter as tk

    events = []
    real = tk.Wm.wm_attributes

    def spy(self, *args, **kwargs):
        if args[:1] == ("-topmost",) and len(args) == 2:
            events.append(("topmost", args[1]))
        return real(self, *args, **kwargs)

    monkeypatch.setattr(tk.Wm, "attributes", spy)

    def script(ui):
        monkeypatch.setattr("webbrowser.open", lambda url: events.append(("open", url)))
        ui.click(START)

    drive(monkeypatch, script)
    assert events == [("topmost", True), ("topmost", False), ("open", cloud.CHECKOUT_URL)]


def test_a_success_after_the_window_closed_never_switches_the_engine(monkeypatch):
    # the user left without seeing Cloud turn on: their audio must not start going to it
    import threading
    import time

    release, finished = threading.Event(), threading.Event()

    def slow(key):
        release.wait(5)
        finished.set()
        return True, "Active on this PC"

    monkeypatch.setattr(cloud, "activate", slow)

    def script(ui):
        ui.activate("PV-GOOD")
        ui.root.destroy()

    drive(monkeypatch, script)
    release.set()
    assert finished.wait(5)
    time.sleep(0.2)
    assert config.Config.load().engine == "gemini"


# --- small screens ---------------------------------------------------------

@pytest.mark.parametrize("choose_free", [False, True])
def test_the_window_keeps_the_mock_size(monkeypatch, choose_free):
    from wisprlite import theme

    screen(monkeypatch, 1080)

    def script(ui):
        if choose_free:
            ui.click("Use free mode")
        ui.root.update()
        assert (ui.root.winfo_width(), ui.root.winfo_height()) == (theme.px(720), theme.px(600))

    drive(monkeypatch, script)

def screen(monkeypatch, height):
    import tkinter as tk

    monkeypatch.setattr(tk.Misc, "winfo_screenheight", lambda self: height)


class Fit:  # truthy when the widget's bottom is inside the window; prints both on failure
    def __init__(self, bottom, height):
        self.bottom, self.height = bottom, height

    def __bool__(self):
        return self.bottom <= self.height

    def __repr__(self):
        return f"bottom={self.bottom} window={self.height}"


def fully_visible(ui, text):
    widget = ui.find(text)
    bottom = widget.winfo_rooty() - ui.root.winfo_rooty() + widget.winfo_height()
    return Fit(bottom, ui.root.winfo_height())


def test_main_controls_are_visible_on_a_720px_screen(monkeypatch):
    screen(monkeypatch, 720)

    def script(ui):
        ui.root.update()
        assert ui.root.winfo_height() <= 640
        footer = ("Advanced setup", "I'll set up later")
        for text in (START, HAVE_KEY, "Use free mode", *footer):
            fit = fully_visible(ui, text)
            assert fit, f"{text}: {fit!r}"
        ui.click(START)
        ui.root.update()
        assert ui.root.winfo_height() <= 640
        for text in (START, "Activate", KEY_LINK, "Use free mode", *footer):
            fit = fully_visible(ui, text)
            assert fit, f"key box open, {text}: {fit!r}"
        ui.click("Use free mode")
        ui.root.update()
        assert ui.root.winfo_height() <= 640
        fit = fully_visible(ui, "Done")
        assert fit, f"Done: {fit!r}"

    drive(monkeypatch, script)


@pytest.mark.parametrize("existing", [True, False])
def test_the_wrong_key_view_fits_720px_and_the_header_stays_hidden(monkeypatch, existing):
    monkeypatch.setattr(cloud, "activate", lambda key: (False, "Key not found"))
    screen(monkeypatch, 720)
    label, title = ((welcome.NEW_LABEL, welcome.TRIAL_TITLE) if existing else
                    (welcome.INSTALL_LABEL, welcome.INSTALL_TITLE))
    sub = welcome.NEW_SUB if existing else welcome.INSTALL_SUB
    later = "Keep my current setup" if existing else "I'll set up later"

    def gone(ui):
        return not {label, title, sub} & set(ui.texts())

    def script(ui):
        assert not gone(ui)
        ui.click(START)
        assert gone(ui)
        ui.activate("PV-BAD")
        assert gone(ui)  # while activating
        ui.wait_for("Key not found")
        assert gone(ui)
        ui.root.update()
        assert ui.root.winfo_height() <= 640
        for text in (START, "Activate", KEY_LINK, "Key not found", FREE_LINK,
                     "Use free mode", "Advanced setup", later):
            fit = fully_visible(ui, text)
            assert fit, f"wrong key, {text}: {fit!r}"

    drive(monkeypatch, script, existing=existing)


def test_mouse_wheel_scrolls_when_the_window_is_too_short(monkeypatch):
    import tkinter as tk

    screen(monkeypatch, 480)

    def script(ui):
        ui.root.update()
        canvas = next(w for w in ui.widgets() if isinstance(w, tk.Canvas))
        assert ui.root.winfo_height() == 400
        assert canvas.yview()[0] == 0
        target = ui.find("PipeVoice Cloud")
        target.event_generate("<MouseWheel>", delta=-120, when="now")  # Windows
        ui.root.update()
        down = canvas.yview()[0]
        assert down > 0
        target.event_generate("<MouseWheel>", delta=120, when="now")
        ui.root.update()
        assert canvas.yview()[0] < down

    drive(monkeypatch, script)


CLOSE_THEN_THREADS = """
import gc, sys, threading, time
sys.path[:0] = [sys.argv[1], sys.argv[1] + "/tests"]
from uistub import install_platform_stubs
install_platform_stubs()
import tkinter as tk
from wisprlite import cloud, welcome

release = threading.Event()
cloud.activate = lambda key: (release.wait(10), (False, "Key not found"))[1]

def walk(widget):
    for child in widget.winfo_children():
        yield child
        yield from walk(child)

def user(root, n=0):
    root.update()
    buttons = {w.cget("text"): w for w in walk(root) if isinstance(w, tk.Button)}
    buttons["Activate"].invoke()
    root.destroy()

tk.Misc.mainloop = user
welcome.show_welcome()
release.set()                      # the activation thread finishes after the window
time.sleep(0.5)
later = threading.Thread(target=gc.collect)   # any later thread may collect garbage
later.start()
later.join()
print("survived")
"""


def test_closing_the_welcome_mid_activation_does_not_abort_the_app(tmp_path):
    # In a child process: the failure is Tcl aborting the whole interpreter.
    import os
    import subprocess
    import sys
    from pathlib import Path

    if not os.environ.get("DISPLAY") and sys.platform != "win32":
        pytest.skip("no display")
    done = subprocess.run(
        [sys.executable, "-c", CLOSE_THEN_THREADS, str(Path(__file__).resolve().parents[1])],
        capture_output=True, text=True, timeout=60,
        env={**os.environ, "APPDATA": str(tmp_path)})
    assert (done.returncode, done.stdout.strip()) == (0, "survived"), done.stderr[-800:]


# --- no leaving while the licence server is answering -----------------------

def close_window(ui):
    ui.root.tk.call(ui.root.protocol("WM_DELETE_WINDOW"))


@pytest.mark.parametrize("leave, opens_settings", [("later", False), ("close", True)])
@pytest.mark.parametrize("works", [True, False])
def test_later_and_x_wait_for_the_activation(monkeypatch, works, leave, opens_settings):
    import threading

    release = threading.Event()
    answer = (True, "Active on this PC") if works else (False, "Key not found")
    monkeypatch.setattr(cloud, "activate", lambda key: (release.wait(5), answer)[1])

    def script(ui):
        ui.activate("PV-KEY")
        later = ui.find("I'll set up later")
        assert str(later.cget("state")) == "disabled"
        later.invoke()
        assert ui.root.winfo_exists() and "I'll set up later" in ui.texts()
        close_window(ui)
        assert ui.root.winfo_exists() and "Activating… please wait" in ui.texts()
        release.set()
        ui.wait_for("You're ready." if works else "Key not found")
        if works:
            # the READY view has no "later"; Done and X are its exits
            if leave == "later":
                ui.click("Done")
            else:
                close_window(ui)
        else:
            assert str(ui.find("I'll set up later").cget("state")) == "normal"
            if leave == "later":
                ui.click("I'll set up later")
            else:
                close_window(ui)
        with pytest.raises(Exception):  # the window really went
            ui.root.winfo_children()[0].winfo_ismapped()

    # X on READY (after success) is the same as Done; X before a choice opens Settings
    assert drive(monkeypatch, script) is (opens_settings and not works)


def test_a_crashing_activation_never_traps_the_user(monkeypatch):
    def crash(key):
        raise OSError("disk full")  # e.g. cloud.json could not be written

    monkeypatch.setattr(cloud, "activate", crash)

    def script(ui):
        ui.activate("PV-KEY")
        ui.wait_for("Activation failed. Try again later")
        assert str(ui.find("I'll set up later").cget("state")) == "normal"
        ui.click("I'll set up later")

    assert drive(monkeypatch, script) is False


ADVANCED = "Advanced setup"
TOO_SLOW = "Still trying to reach the licence server. Wait here, or use Free mode for now."


def test_advanced_waits_for_the_activation(monkeypatch):
    import threading

    release = threading.Event()
    monkeypatch.setattr(cloud, "activate",
                        lambda key: (release.wait(5), (False, "Key not found"))[1])

    def script(ui):
        ui.activate("PV-KEY")
        ui.click(ADVANCED)
        assert ui.root.winfo_exists() and "Activating… please wait" in ui.texts()
        release.set()
        ui.wait_for("Key not found")
        ui.click(ADVANCED)

    assert drive(monkeypatch, script) is True


# --- the 30 s limit, against a fake slow licence server ---------------------

@pytest.fixture
def slow_server(monkeypatch):
    """The real cloud.activate talks to this; it answers when release is set."""
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    release, reply = threading.Event(), {"code": 200}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            release.wait(10)
            body = json.dumps({"id": "act-1"}).encode()
            self.send_response(reply["code"])
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("WISPRLITE_POLAR_API", f"http://127.0.0.1:{server.server_port}")
    yield release, reply
    release.set()
    server.shutdown()


def test_the_limit_is_30_seconds():
    assert welcome.ACTIVATION_LIMIT_S == 30


def unlocked(ui):
    return [str(ui.find(t).cget("state"))
            for t in ("Activate", "Use free mode", "I'll set up later")] == ["normal"] * 3


def test_a_slow_server_unlocks_the_window_then_a_late_success_still_lands(
        monkeypatch, slow_server):
    release, _reply = slow_server
    monkeypatch.setattr(welcome, "ACTIVATION_LIMIT_S", 0.4)

    def script(ui):
        ui.activate("PV-KEY")
        assert not unlocked(ui)
        ui.wait_for(TOO_SLOW)
        assert FREE_LINK in ui.texts()
        # leaving is unlocked, a second Activate is not (the first worker still runs)
        assert [str(ui.find(t).cget("state")) for t in ("Activate", "Use free mode", "I'll set up later")] \
            == ["disabled", "normal", "normal"]
        release.set()
        ui.wait_for("You're ready.")
        assert "Cancel or see next charge ↗" in ui.texts()
        ui.click("Done")

    assert drive(monkeypatch, script) is False
    assert config.Config.load().engine == "cloud"


# a late answer never overrides Free: audio must not go to Cloud unseen
@pytest.mark.parametrize("code, engine", [(200, "local"), (404, "local")])
def test_a_late_answer_after_free_mode_was_chosen(monkeypatch, slow_server, code, engine):
    import time

    release, reply = slow_server
    reply["code"] = code
    monkeypatch.setattr(welcome, "ACTIVATION_LIMIT_S", 0.4)

    def script(ui):
        ui.activate("PV-KEY")
        ui.wait_for(TOO_SLOW)
        ui.click("Use free mode")
        assert "You're ready." in ui.texts()
        release.set()
        end = time.time() + 1.5
        while time.time() < end:  # let the late answer reach the window
            ui.root.update()
            time.sleep(0.02)
        assert ui.texts().count("You're ready.") == 1 and ui.texts().count("Done") == 1
        assert "Cancel or see next charge ↗" not in ui.texts()

    drive(monkeypatch, script)
    assert config.Config.load().engine == engine


def test_each_attempt_gets_its_own_limit(monkeypatch):
    import threading
    import time

    release = threading.Event()

    def activate(key):
        if key == "BAD":
            return False, "Key not found"
        release.wait(5)
        return False, "Key not found"

    monkeypatch.setattr(cloud, "activate", activate)
    monkeypatch.setattr(welcome, "ACTIVATION_LIMIT_S", 1.0)

    def script(ui):
        ui.activate("BAD")
        ui.wait_for("Key not found")
        time.sleep(0.7)
        ui.activate("SLOW")
        end = time.time() + 0.6  # past the first attempt's deadline, not this one's
        while time.time() < end:
            ui.root.update()
            time.sleep(0.02)
        assert "Activating…" in ui.texts() and not unlocked(ui)
        release.set()
        ui.wait_for("Key not found")

    drive(monkeypatch, script)


def test_a_late_failure_after_the_limit_unlocks_activate(monkeypatch, slow_server):
    release, reply = slow_server
    reply["code"] = 404
    monkeypatch.setattr(welcome, "ACTIVATION_LIMIT_S", 0.4)

    def script(ui):
        ui.activate("PV-KEY")
        ui.wait_for(TOO_SLOW)
        assert str(ui.find("Activate").cget("state")) == "disabled"
        release.set()
        ui.wait_for("Key not found")
        assert unlocked(ui)
        ui.click("I'll set up later")

    drive(monkeypatch, script)


def test_closing_ready_with_x_does_not_open_settings(monkeypatch):
    def script(ui):
        ui.click("Use free mode")
        ui.wait_for("You're ready.")
        close_window(ui)

    assert drive(monkeypatch, script) is False


# --- show once to updating users -------------------------------------------

def run_main(monkeypatch, go=False):
    """app.main() with nothing real running; returns what it did."""
    from wisprlite import autostart, settings

    did = []

    def show(existing=False):
        did.append(("welcome", existing, config.Config.load().welcome_v2_seen))
        return go

    class FakeApp:
        def run(self):
            did.append("run")

    monkeypatch.setattr(app, "App", FakeApp)
    monkeypatch.setattr(app, "_setup_logging", lambda: None)
    monkeypatch.setattr(app, "_WELCOMED", False)
    monkeypatch.setattr(autostart, "enable", lambda: did.append("autostart"))
    monkeypatch.setattr(welcome, "show_welcome", show)
    monkeypatch.setattr(settings, "main", lambda *a, **k: did.append(("settings", a, k)))
    app.main()
    return did


def test_welcomed_is_set_only_after_the_welcome_returns(monkeypatch):
    config.Config(welcome_v2_seen=False).save()
    during = []
    monkeypatch.setattr(app, "App", lambda: type("A", (), {"run": lambda s: None})())
    monkeypatch.setattr(app, "_setup_logging", lambda: None)
    monkeypatch.setattr(app, "_WELCOMED", False)
    monkeypatch.setattr(welcome, "show_welcome",
                        lambda existing=False: during.append(app._WELCOMED))
    app.main()
    assert during == [False] and app._WELCOMED is True


def test_an_updater_sees_the_welcome_once_with_the_flag_saved_first(monkeypatch):
    config.Config(welcome_v2_seen=False).save()
    assert run_main(monkeypatch) == [("welcome", True, True), "run"]
    assert app._WELCOMED is True
    assert run_main(monkeypatch) == ["run"]
    assert app._WELCOMED is False


def test_someone_who_saw_the_old_welcome_gets_the_trial_window_once(monkeypatch):
    config.Config(welcome_v2_seen=True).save()   # updated through 2.53.x or 2.54.0
    assert run_main(monkeypatch) == [("welcome", True, True), "run"]
    assert config.Config.load().cloud_trial_seen is True
    assert run_main(monkeypatch) == ["run"]


def test_no_trial_window_when_seen_cannot_be_saved(monkeypatch):
    config.Config(welcome_v2_seen=True).save()
    with monkeypatch.context() as m:
        m.setattr(config.Config, "save", lambda self, *a: False)
        assert run_main(monkeypatch) == ["run"]
    assert run_main(monkeypatch) == [("welcome", True, True), "run"]


@pytest.mark.parametrize("have", ["licence", "trial", "ended trial"])
def test_no_trial_window_for_someone_with_cloud_or_a_trial(monkeypatch, have):
    config.Config(welcome_v2_seen=True).save()
    if have == "licence":
        cloud.save({"key": "k"})
    else:
        trial = cloud.start_trial()
        cloud.update_trial(trial["id"], ended=have == "ended trial")
    assert run_main(monkeypatch) == ["run"]
    cloud.clear()   # licence removed weeks later: that is not an update
    cloud._trial_path().unlink(missing_ok=True)
    assert run_main(monkeypatch) == ["run"]


@pytest.mark.parametrize("locked", ["config", "licence", "trial"])
def test_a_locked_file_only_delays_the_trial_window(monkeypatch, locked):
    config.Config(welcome_v2_seen=True).save()
    cloud.save({})
    cloud._trial_path().write_text("{}", encoding="utf-8")
    path = {"config": config.CONFIG_PATH, "licence": cloud._path(), "trial": cloud._trial_path()}[locked]
    real = type(path).read_text

    def read(self, *a, **k):
        if self == path:
            raise PermissionError("locked")
        return real(self, *a, **k)

    with monkeypatch.context() as m:
        m.setattr(type(path), "read_text", read)
        assert welcome.due(config.Config.load()) is False
    assert welcome.due(config.Config.load()) is True


def test_a_choice_saves_that_the_trial_was_seen(monkeypatch):
    config.Config(engine="local", welcome_v2_seen=True).save()

    def script(ui):
        cfg = config.Config.load()
        cfg.cloud_trial_seen = False   # as if the save at open had failed
        cfg.save("cloud_trial_seen")
        ui.click("Keep Free mode")
        assert config.Config.load().cloud_trial_seen is True

    drive(monkeypatch, script, existing=True)


def test_a_new_install_never_gets_the_trial_window(monkeypatch):
    run_main(monkeypatch)
    assert run_main(monkeypatch) == ["run"]


@pytest.mark.parametrize("existing, have, title", [
    (True, None, "TRIAL_TITLE"), (True, "licence", "NEW_TITLE"), (True, "trial", "NEW_TITLE"),
    (False, None, "INSTALL_TITLE")])
def test_the_trial_headline_is_only_for_updaters_who_can_start_one(monkeypatch, existing, have, title):
    config.Config(engine="local").save()
    if have == "licence":
        cloud.save({"key": "k"})
    elif have == "trial":
        cloud.start_trial()

    def script(ui):
        shown = [t for t in ("TRIAL_TITLE", "NEW_TITLE", "INSTALL_TITLE") if getattr(welcome, t) in ui.texts()]
        assert shown == [title]
        assert ("Try Cloud free" in ui.texts()) is (have is None)

    drive(monkeypatch, script, existing=existing)


def test_an_updater_who_picks_advanced_gets_plain_settings(monkeypatch):
    config.Config(welcome_v2_seen=False).save()
    assert run_main(monkeypatch, go=True) == [("welcome", True, True), ("settings", (), {}), "run"]


def test_a_crashing_update_welcome_never_loops_or_blocks_the_app(monkeypatch):
    config.Config(welcome_v2_seen=False).save()
    from wisprlite import autostart  # noqa: F401

    did = []
    monkeypatch.setattr(app, "App", lambda: type("A", (), {"run": lambda s: did.append("run")})())
    monkeypatch.setattr(app, "_setup_logging", lambda: None)
    monkeypatch.setattr(app, "_WELCOMED", False)

    def boom(existing=False):
        raise RuntimeError("boom")

    monkeypatch.setattr(welcome, "show_welcome", boom)
    app.main()
    assert did == ["run"] and config.Config.load().welcome_v2_seen is True
    assert app._WELCOMED is False  # nobody saw it: About and the nudge behave normally


def test_a_first_run_is_not_also_an_update(monkeypatch):
    assert run_main(monkeypatch) == ["autostart", ("welcome", False, True), "run"]
    assert app._WELCOMED is False


@pytest.mark.parametrize("pending, changed, want", [
    (True, True, "about"),     # also after the update welcome: Done opens What's new
    (True, False, "about"),
    (False, True, "toast"),
    (False, False, None),
])
def test_after_update(pending, changed, want):
    assert app._after_update(pending, changed) == want


@pytest.mark.parametrize("unfinished, licence, pending, want", [
    (True, False, True, ["about", "reminder"]),  # Done after the update welcome opens About
    (True, False, False, ["reminder"]),
    (True, True, True, ["about"]),       # the key was pasted in Settings meanwhile
    (False, False, True, ["about"]),
])
def test_one_toast_per_launch(monkeypatch, unfinished, licence, pending, want):
    import types

    from wisprlite import updater

    monkeypatch.setattr(app, "_WELCOMED", True)
    monkeypatch.setattr(welcome, "unfinished_signup", unfinished)
    monkeypatch.setattr(cloud, "has_licence", lambda: licence)
    consumed = []
    monkeypatch.setattr(updater, "take_pending", lambda v: consumed.append(v) or pending)
    toasts = []
    fake = types.SimpleNamespace(cfg=config.Config(last_version="1.0"), _notify=toasts.append,
                                 open_settings=lambda **kw: toasts.append("about"))
    app.App._announce_update(fake, "2.0")
    names = {welcome.UNFINISHED_TOAST: "reminder"}
    assert [names.get(t, "updated" if t.startswith("Updated to") else t) for t in toasts] == want
    assert consumed == ["2.0"]


def test_the_tray_menu_refreshes_when_the_licence_file_changes(monkeypatch):
    import os
    import threading
    import types

    config.Config().save()
    licence = config.config_dir() / "cloud.json"
    refreshed, stop, tick = [], threading.Event(), []

    def sleep(_seconds):  # one step of the Settings process per loop
        tick.append(1)
        step = len(tick)
        if step == 2:
            licence.write_text("{}", encoding="utf-8")            # activate
        elif step == 4:
            os.utime(licence, (1, 1))                             # rewritten
        elif step == 6:
            licence.unlink()                                      # remove
        elif step == 8:
            stop.set()

    monkeypatch.setattr(app.time, "sleep", sleep)
    fake = types.SimpleNamespace(
        cfg=config.Config(),
        _stop=stop, _meeting_active=False, _reload_config=lambda: None,
        tray=types.SimpleNamespace(update=lambda: refreshed.append(len(tick))))
    app.App._watch_config(fake)
    assert refreshed == [2, 4, 6]


def test_an_old_config_with_the_dropped_offer_key_still_loads():
    config.CONFIG_PATH.write_text('{"cloud_offer_shown": true, "engine": "local"}',
                                  encoding="utf-8")
    cfg = config.Config.load()
    assert cfg.engine == "local" and not hasattr(cfg, "cloud_offer_shown")


# --- Get Cloud is always reachable ------------------------------------------

def test_tray_offers_cloud_only_without_a_licence(monkeypatch):
    import sys
    import types

    from wisprlite.tray import Tray

    class Item:
        def __init__(self, text, action=None, **kw):
            self.text, self.action, self.kw = text, action, kw

    class Menu:
        SEPARATOR = Item("-")

        def __init__(self, *items):
            self.items = items

    menus = []
    fake = types.ModuleType("pystray")
    fake.Menu, fake.MenuItem = Menu, Item
    fake.Icon = lambda *a: (menus.append(a[3]), types.SimpleNamespace(run_detached=lambda: None))[1]
    monkeypatch.setitem(sys.modules, "pystray", fake)

    opened = []
    Tray(types.SimpleNamespace(open_settings=lambda **kw: opened.append(kw))).start()
    labels = [i.text for i in menus[0].items]
    at = labels.index("Get PipeVoice Cloud…")
    assert labels[at + 1] == "About / What's new…"
    item = menus[0].items[at]
    licence = []
    monkeypatch.setattr(cloud, "has_licence", lambda: bool(licence))
    assert item.kw["visible"](item) is True
    licence.append(1)
    assert item.kw["visible"](item) is False   # evaluated live, no restart
    monkeypatch.setattr("webbrowser.open", lambda url: opened.append(url))
    item.action(None, item)
    assert opened == [{"tab": "Settings", "select": "cloud"}]     # never straight to checkout


@pytest.mark.parametrize("licensed", [False, True])
def test_settings_top_button_follows_the_licence(monkeypatch, licensed):
    import gc
    import threading
    import tkinter as tk

    from uistub import install_platform_stubs

    install_platform_stubs()
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("no display")
    from wisprlite import settings, updater

    # The window's background threads must end while it is still ours to free: a thread
    # that outlives it can garbage-collect its Tk objects, and Tcl then aborts pytest.
    monkeypatch.setattr(updater, "recent_releases", lambda *a: [])  # About calls GitHub
    before = set(threading.enumerate())
    licence = [1] if licensed else []
    monkeypatch.setattr(cloud, "has_licence", lambda: bool(licence))
    monkeypatch.setattr(cloud, "remove", lambda: (licence.clear(), {})[1])
    monkeypatch.setattr(cloud, "deactivate", lambda state: False)
    monkeypatch.delenv("PV_TAB", raising=False)
    opened, failures = [], []
    monkeypatch.setattr("webbrowser.open", lambda url, *a, **k: opened.append(url))

    def walk(widget):
        for child in widget.winfo_children():
            yield child
            yield from walk(child)

    def user(root, n=0):
        try:
            root.update()
            buttons = {str(w.cget("text")): w for w in walk(root)
                       if w.winfo_class() == "TButton"}
            top = buttons["Get Cloud"]
            labels = [str(w.cget("text")) for w in walk(root) if isinstance(w, tk.Label)]
            hint = "Already signed up? Paste your key here."
            assert hint in labels
            order = [x for x in labels if x in (hint, "Licence key")]
            assert order == [hint, "Licence key"], order   # walked top to bottom
            assert bool(top.winfo_manager()) is not licensed
            if licensed:
                row = next(w.master for w in walk(root) if w.winfo_class() == "TButton"
                           and str(w.cget("text")) == "Activate")
                next(w for w in row.winfo_children() if w.winfo_class() == "TButton"
                     and str(w.cget("text")) == "Remove").invoke()
                root.update()
                assert top.winfo_ismapped()
            else:
                top.invoke()
                root.update()
                assert opened == [cloud.CHECKOUT_URL]
                card = next(w for w in walk(root) if isinstance(w, tk.Label)
                            and w.cget("text") == "PipeVoice Cloud")
                assert card.winfo_ismapped()    # the Settings tab is showing
        except BaseException as exc:
            failures.append(exc)
        for thread in set(threading.enumerate()) - before:
            thread.join(10)
        root.destroy()

    monkeypatch.setattr(tk.Misc, "mainloop", user)
    settings.main()
    gc.collect()  # on this thread, like welcome._free_tk_here
    if failures:
        raise failures[0]


@pytest.mark.parametrize("route", ["tab button", "tray", "plain settings"])
def test_get_cloud_lands_with_the_cloud_card_in_view(monkeypatch, route):
    import gc
    import threading
    import time
    import tkinter as tk

    from uistub import install_platform_stubs

    install_platform_stubs()
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("no display")
    from wisprlite import settings, updater

    monkeypatch.setattr(updater, "recent_releases", lambda *a: [])
    monkeypatch.setattr(cloud, "has_licence", lambda: False)
    monkeypatch.setattr("webbrowser.open", lambda *a, **k: None)
    monkeypatch.delenv("PV_TAB", raising=False)
    monkeypatch.delenv("PV_SELECT", raising=False)
    if route != "tab button":
        monkeypatch.setenv("PV_TAB", "Settings")
    if route == "tray":  # what app.open_settings(select="cloud") passes on
        monkeypatch.setenv("PV_SELECT", "cloud")
    before = set(threading.enumerate())
    failures = []

    def walk(widget):
        for child in widget.winfo_children():
            yield child
            yield from walk(child)

    def user(root, n=0):
        def pump():
            end = time.time() + 0.6
            while time.time() < end:
                root.update()
                time.sleep(0.02)

        try:
            pump()
            if route == "tab button":
                next(w for w in walk(root) if w.winfo_class() == "TButton"
                     and str(w.cget("text")) == "Get Cloud").invoke()
                pump()
            labels = {str(w.cget("text")): w for w in walk(root) if isinstance(w, tk.Label)}
            title, box = labels["PipeVoice Cloud"], labels["Licence key"]
            canvas = title
            while not isinstance(canvas, tk.Canvas):
                canvas = canvas.master
            top, bottom = canvas.winfo_rooty(), canvas.winfo_rooty() + canvas.winfo_height()
            seen = [top <= w.winfo_rooty() and w.winfo_rooty() + w.winfo_height() <= bottom
                    for w in (title, box)]
            if route == "plain settings":  # control: the card really is off screen
                assert canvas.yview()[0] == 0 and not seen[1], seen
            else:
                assert seen == [True, True], (seen, canvas.yview())
                assert title.winfo_rooty() - top < 80  # at the top, not just somewhere
        except BaseException as exc:
            failures.append(exc)
        for thread in set(threading.enumerate()) - before:
            thread.join(10)
        root.destroy()

    monkeypatch.setattr(tk.Misc, "mainloop", user)
    settings.main()
    gc.collect()
    if failures:
        raise failures[0]


# --- Free trial: the first screen, READY and Settings ------------------------

TRY = "Try Cloud free"
NO_CARD = "No card, no sign-up. After 30 minutes you move to Free mode."


def trial_state(**fields):
    t = cloud.start_trial()
    if fields:
        cloud.update_trial(t["id"], **fields)
    return t


@pytest.fixture(autouse=True)
def no_leaked_signup_flag():
    welcome.unfinished_signup = False
    yield
    welcome.unfinished_signup = False


def test_first_screen_without_a_trial_offers_the_free_minutes(monkeypatch):
    def script(ui):
        texts = ui.texts()
        for want in ("30 MINUTES FREE", TRY, NO_CARD, "Subscribe", HAVE_KEY,
                     "Best accuracy. Nothing to set up."):
            assert want in texts, (want, texts)
        assert OLD_START not in texts and "7 DAYS FREE" not in texts

    drive(monkeypatch, script)


def test_try_cloud_free_starts_the_trial_opens_nothing_and_is_not_an_unfinished_signup(monkeypatch):
    def script(ui):
        ui.click(TRY)
        texts = ui.texts()
        assert "You're ready." in texts
        assert "You're on PipeVoice Cloud. 30 free minutes, no card." in texts
        assert ("Your audio goes to our server only while Cloud is on. "
                "When the minutes end, Free mode takes over on this PC.") in texts
        assert welcome.CANCEL_LINK not in texts and not any("7" in t and "free week" in t for t in texts)
        assert not any(t.startswith("The free trial does not cancel") for t in texts)
        assert ui.opened == []  # no checkout, no network
        ui.click("Done")

    assert drive(monkeypatch, script) is False
    assert cloud.load_trial()["id"].startswith("pvt_") and config.Config.load().engine == "cloud"
    assert welcome.unfinished_signup is False


def test_ready_on_a_trial_lines_are_in_order(monkeypatch):
    cfg = config.Config(hotkey="f9", mode="ptt")
    trial_state(used=600)
    lines = welcome.ready_lines(cfg, "cloud", on_trial=True)
    assert lines == [
        "You're on PipeVoice Cloud. 20 free minutes, no card.",
        "Click in any text box. Hold F9, speak, then let go.",
        "No words? Allow the microphone in Windows Settings → Privacy & security.",
        "PipeVoice lives in the tray by the clock. Right-click it for Settings.",
        "Your audio goes to our server only while Cloud is on. "
        "When the minutes end, Free mode takes over on this PC.",
        welcome.LAST_LINE]
    both = welcome.ready_lines(cfg, "cloud", checkout_opened=True, on_trial=True)
    assert both[-2] == ("The free trial does not cancel your paid Cloud trial. "
                        "Cancel it here before day 7 ↗")


def test_subscribe_then_try_free_keeps_the_unfinished_signup_rule(monkeypatch):
    def script(ui):
        ui.click("Subscribe")
        assert ui.opened == [cloud.CHECKOUT_URL_WELCOME]
        ui.click(TRY)
        assert "The free trial does not cancel your paid Cloud trial. Cancel it here before day 7 ↗" \
            in ui.texts()
        ui.click("Done")

    drive(monkeypatch, script)
    assert welcome.unfinished_signup is False  # Done does not set it, as today


def test_closing_after_subscribe_still_flags_the_reminder(monkeypatch):
    def script(ui):
        ui.click("Subscribe")
        ui.click("I'll set up later")

    drive(monkeypatch, script)
    assert welcome.unfinished_signup is True and not cloud.load_trial()


def test_an_active_trial_card(monkeypatch):
    trial_state(used=720)

    def script(ui):
        texts = ui.texts()
        for want in ("30 MINUTES FREE", "Use Cloud", "18 free minutes left.", "Subscribe", HAVE_KEY):
            assert want in texts, (want, texts)
        assert TRY not in texts
        ui.click("Use Cloud")
        assert "You're on PipeVoice Cloud. 18 free minutes, no card." in ui.texts()

    drive(monkeypatch, script)
    assert config.Config.load().engine == "cloud"


def test_an_ended_trial_card_is_the_old_card(monkeypatch):
    trial_state(used=1800, ended=True)

    def script(ui):
        texts = ui.texts()
        for want in ("7 DAYS FREE", OLD_START, "Best accuracy. Nothing to set up. Then £3 a month or £25 a year.",
                     "Opens checkout in your browser. Keep this window open.", HAVE_KEY):
            assert want in texts, (want, texts)
        assert TRY not in texts and "Subscribe" not in texts
        ui.click(OLD_START)
        assert ui.opened == [cloud.CHECKOUT_URL_WELCOME]

    drive(monkeypatch, script)


def test_a_trial_that_cannot_start_says_so_and_all_buttons_still_work(monkeypatch):
    def broken():
        raise OSError("disk full")

    monkeypatch.setattr(cloud, "start_trial", broken)

    def script(ui):
        ui.click(TRY)
        texts = ui.texts()
        assert "Could not start the free trial. Use Free mode for now." in texts
        assert "You're ready." not in texts and TRY in texts
        ui.click("Use free mode")
        assert "You're ready." in ui.texts()

    drive(monkeypatch, script)
    assert config.Config.load().engine == "local" and not cloud.load_trial()


@pytest.mark.parametrize("state", ["none", "active", "ended"])
def test_the_cards_fit_a_720px_screen_with_and_without_the_key_box(monkeypatch, state):
    if state == "active":
        trial_state(used=60)
    elif state == "ended":
        trial_state(used=1800, ended=True)
    screen(monkeypatch, 720)
    first = {"none": TRY, "active": "Use Cloud", "ended": OLD_START}[state]
    link = OLD_START if state == "ended" else "Subscribe"

    def script(ui):
        ui.root.update()
        assert ui.root.winfo_height() <= 640
        for text in (first, link, HAVE_KEY, "Use free mode", "Advanced setup", "I'll set up later"):
            fit = fully_visible(ui, text)
            assert fit, f"{state}: {text}: {fit!r}"
        ui.click(link)
        ui.root.update()
        assert ui.root.winfo_height() <= 640
        for text in (first, link, "Activate", KEY_LINK, "Use free mode"):
            fit = fully_visible(ui, text)
            assert fit, f"{state}, key box open, {text}: {fit!r}"
        ui.click(first) if state == "none" else None
        ui.root.update()
        if state == "none":
            assert ui.root.winfo_height() <= 640
            assert fully_visible(ui, "Done")

    drive(monkeypatch, script)


# --- Settings, Cloud card ---------------------------------------------------

def drive_settings(monkeypatch, script, select=None):
    import gc
    import threading
    import tkinter as tk

    from uistub import install_platform_stubs

    install_platform_stubs()
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("no display")
    from wisprlite import settings, updater

    monkeypatch.setattr(updater, "recent_releases", lambda *a: [])
    monkeypatch.delenv("PV_TAB", raising=False)
    monkeypatch.delenv("PV_SELECT", raising=False)
    monkeypatch.setenv("PV_TAB", "Settings")
    if select:
        monkeypatch.setenv("PV_SELECT", select)
    opened, failures = [], []
    monkeypatch.setattr("webbrowser.open", lambda url, *a, **k: opened.append(url))
    before = set(threading.enumerate())

    def walk(widget):
        for child in widget.winfo_children():
            yield child
            yield from walk(child)

    class UI:
        def __init__(self, root):
            self.root, self.opened = root, opened

        def texts(self):
            self.root.update()
            return [str(w.cget("text")) for w in walk(self.root)
                    if "text" in w.keys() and w.winfo_ismapped()]

        def click(self, text):
            self.root.update()
            next(w for w in walk(self.root) if w.winfo_class() == "TButton"
                 and str(w.cget("text")) == text and w.winfo_ismapped()).invoke()
            self.root.update()

    def user(root, n=0):
        try:
            script(UI(root))
        except BaseException as exc:
            failures.append(exc)
        for thread in set(threading.enumerate()) - before:
            thread.join(10)
        root.destroy()

    monkeypatch.setattr(tk.Misc, "mainloop", user)
    settings.main()
    gc.collect()
    if failures:
        raise failures[0]


NONE_TEXT = ("More accurate than Free mode on fast speech. Cloud sends your audio to our server "
             "to turn it into text. Free mode keeps it on this PC.")
NONE_SUB = ("30 minutes of speech, no card. Then you go back to Free mode. "
            "Cloud is £3 a month only if you choose it.")
ENDED_TEXT = ("You used your 30 free minutes. Keep Cloud for £3 a month. "
              "The first 7 days are free (card needed).")


def test_settings_no_trial_then_try_cloud_free(monkeypatch):
    config.Config(engine="local").save()

    def script(ui):
        texts = ui.texts()
        assert NONE_TEXT in texts and NONE_SUB in texts and TRY in texts
        assert "Not set up" not in texts and "Get Cloud ↗" not in texts
        assert texts.index(NONE_TEXT) < texts.index("Already signed up? Paste your key here.")
        ui.click(TRY)
        texts = ui.texts()
        assert "Cloud is on. Your dictation goes to our server. 0 of 30 free minutes used." in texts
        assert "Go back to Free mode" in texts and NONE_TEXT not in texts
        assert ui.opened == []  # no other window

    drive_settings(monkeypatch, script)
    assert config.Config.load().engine == "cloud" and cloud.load_trial()


def test_settings_engine_buttons_change_only_the_engine(monkeypatch):
    trial_state(used=720)
    config.Config(engine="cloud", hotkey="f9").save()

    def script(ui):
        assert "Cloud is on. Your dictation goes to our server. 12 of 30 free minutes used." in ui.texts()
        ui.click("Go back to Free mode")
        assert "Cloud is off. 18 free minutes left." in ui.texts()
        assert config.Config.load().engine == "local"
        ui.click("Use Cloud")
        assert config.Config.load().engine == "cloud"
        ui.click("Get Cloud")
        assert ui.opened == [cloud.CHECKOUT_URL_SETTINGS]

    drive_settings(monkeypatch, script)
    assert config.Config.load().hotkey == "f9"
    assert cloud.load_trial()["used"] == 720  # minutes stay


def test_settings_ended_wins_over_the_engine_on_disk_and_licence_hides_the_block(monkeypatch):
    trial_state(used=1800, ended=True)
    config.Config(engine="cloud").save()

    def script(ui):
        texts = ui.texts()
        assert ENDED_TEXT in texts and TRY not in texts and "Use Cloud" not in texts
        assert texts.count("Get Cloud") >= 1

    drive_settings(monkeypatch, script)
    monkeypatch.setattr(cloud, "has_licence", lambda: True)

    def licensed(ui):
        texts = ui.texts()
        assert ENDED_TEXT not in texts and TRY not in texts and NONE_TEXT not in texts

    drive_settings(monkeypatch, licensed)


def test_settings_start_failure_shows_the_message_and_changes_nothing(monkeypatch):
    def broken():
        raise OSError("read only")

    monkeypatch.setattr(cloud, "start_trial", broken)
    config.Config(engine="local").save()

    def script(ui):
        ui.click(TRY)
        assert "Could not start the free trial. Try again." in ui.texts()
        assert TRY in ui.texts()

    drive_settings(monkeypatch, script)
    assert config.Config.load().engine == "local"


def test_settings_block_redraws_when_the_window_gets_focus(monkeypatch):
    trial_state(used=60)
    config.Config(engine="local").save()

    def script(ui):
        assert "Cloud is off. 29 free minutes left." in ui.texts()
        cloud.update_trial(cloud.load_trial()["id"], used=1800, ended=True)  # the app ended it
        ui.root.event_generate("<FocusIn>")
        assert ENDED_TEXT in ui.texts()

    drive_settings(monkeypatch, script)


def test_settings_focus_keeps_the_same_buttons_when_nothing_changed(monkeypatch):
    """A rebuild on focus would swallow the click that gave the window the focus."""
    cloud.start_trial()
    config.Config(engine="cloud").save()

    def script(ui):
        ui.root.update()

        def find(text):
            stack = [ui.root]
            while stack:
                w = stack.pop()
                if w.winfo_class() == "TButton" and str(w.cget("text")) == text and w.winfo_ismapped():
                    return w
                stack.extend(w.winfo_children())

        back = find("Go back to Free mode")
        ui.root.event_generate("<FocusIn>")
        ui.root.update()
        assert back.winfo_exists()
        assert str(back.cget("style")) == "TButton"  # Get Cloud is the highlighted one

    drive_settings(monkeypatch, script)


def test_settings_remove_and_activate_redraw_the_block(monkeypatch):
    import threading
    import tkinter as tk

    go, calls = threading.Event(), []

    def activate(key):
        go.wait(5)
        cloud.save({"key": "PV-KEY"})
        return True, "Active on this PC"

    monkeypatch.setattr(cloud, "activate", activate)
    monkeypatch.setattr(cloud, "deactivate", lambda state: None)
    real_after = tk.Misc.after

    def after(self, ms, func=None, *args):
        # Tk refuses a worker's after() while the test, not mainloop, runs the window
        if threading.current_thread() is not threading.main_thread():
            return calls.append(func)
        return real_after(self, ms, func, *args)

    monkeypatch.setattr(tk.Misc, "after", after)

    def script(ui):
        assert TRY in ui.texts()
        ui.click("Activate")
        ui.click(TRY)  # ignored while the key activates
        assert cloud.load_trial() == {}
        go.set()
        for _ in range(250):  # other workers (the update check) post here too
            while calls:
                calls.pop(0)()
            if TRY not in ui.texts():
                break
            threading.Event().wait(0.02)
        assert TRY not in ui.texts()
        ui.click("Remove")
        assert TRY in ui.texts()

    drive_settings(monkeypatch, script)


def test_settings_says_when_a_voice_still_uses_cloud(monkeypatch):
    trial_state(used=720)
    config.Config(engine="local", voices=[{"name": "Email", "engine": "cloud"}]).save()

    def script(ui):
        assert ("Cloud is off, except in the Voices or apps you set to Cloud. Those still send "
                "audio to our server. 18 free minutes left.") in ui.texts()

    drive_settings(monkeypatch, script)


def test_the_trial_button_waits_for_the_activation(monkeypatch):
    import threading

    release = threading.Event()
    monkeypatch.setattr(cloud, "activate", lambda key: (release.wait(5), (False, "Key not found"))[1])

    def script(ui):
        ui.activate("PV-KEY")
        assert str(ui.find(TRY).cget("state")) == "disabled"
        ui.find(TRY).invoke()
        assert cloud.load_trial() == {}
        release.set()
        ui.wait_for("Key not found")
        assert str(ui.find(TRY).cget("state")) == "normal"
        close_window(ui)

    drive(monkeypatch, script)


# --- round 2: Settings and Welcome --------------------------------------------

def _combo(ui):
    from tkinter import ttk
    ui.root.update()
    from wisprlite.settings import ENGINES
    labels = [label for _, label in ENGINES]
    return next(w for w in _walk_all(ui.root) if isinstance(w, ttk.Combobox)
                and list(w.cget("values")) == labels)


def _walk_all(widget):
    for child in widget.winfo_children():
        yield child
        yield from _walk_all(child)


def test_settings_opens_with_null_voices_and_profiles(monkeypatch, tmp_path):
    trial_state(used=720)
    (tmp_path / "config.json").write_text(
        '{"engine": "local", "voices": null, "profiles": null}', encoding="utf-8")

    def script(ui):
        assert "Cloud is off. 18 free minutes left." in ui.texts()

    drive_settings(monkeypatch, script)


def test_settings_focus_does_not_load_the_config_when_the_file_did_not_change(monkeypatch):
    trial_state()
    config.Config(engine="local").save()

    def script(ui):
        ui.root.update()
        loads = []
        real = config.Config.load.__func__
        monkeypatch.setattr(config.Config, "load", classmethod(lambda cls: (loads.append(1), real(cls))[1]))
        for _ in range(3):
            ui.root.event_generate("<FocusIn>")
            ui.root.update()
        assert loads == []

    drive_settings(monkeypatch, script)


def test_settings_a_crashing_activation_gives_the_buttons_back(monkeypatch):
    import threading
    import tkinter as tk

    calls = []

    def boom(key):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(cloud, "activate", boom)
    real_after = tk.Misc.after

    def after(self, ms, func=None, *args):
        if threading.current_thread() is not threading.main_thread():
            return calls.append(func)
        return real_after(self, ms, func, *args)

    monkeypatch.setattr(tk.Misc, "after", after)

    def script(ui):
        ui.click("Activate")
        assert str(next(w for w in _walk_all(ui.root) if w.winfo_class() == "TButton"
                        and str(w.cget("text")) == TRY).cget("state")) == "disabled"
        for _ in range(250):
            while calls:
                calls.pop(0)()
            if "Activation failed. Try again later" in ui.texts():
                break
            threading.Event().wait(0.02)
        assert "Activation failed. Try again later" in ui.texts()
        assert all(str(w.cget("state")) == "normal" for w in _walk_all(ui.root)
                   if w.winfo_class() == "TButton" and str(w.cget("text")) == TRY)

    drive_settings(monkeypatch, script)


def test_an_older_window_with_an_untouched_dropdown_keeps_the_engine_from_disk(monkeypatch):
    trial_state()
    config.Config(engine="local").save()

    def script(ui):
        config.Config(engine="groq").save()  # another window chose it
        ui.click("Save")
        assert config.Config.load().engine == "groq"

    drive_settings(monkeypatch, script)


def test_a_dropdown_changed_in_this_window_wins_and_save_redraws_the_card(monkeypatch):
    trial_state()
    config.Config(engine="local").save()

    def script(ui):
        assert "Cloud is off. 30 free minutes left." in ui.texts()
        box = _combo(ui)
        box.set(dict(__import__("wisprlite.settings", fromlist=["ENGINES"]).ENGINES)["cloud"])
        ui.click("Save")
        assert config.Config.load().engine == "cloud"
        assert any(t.startswith("Cloud is on.") for t in ui.texts())

    drive_settings(monkeypatch, script)


def test_a_save_that_cannot_write_says_so_and_the_card_stays_true(monkeypatch):
    trial_state()
    config.Config(engine="local").save()

    def script(ui):
        monkeypatch.setattr(config.Config, "save", lambda self, *a: False)
        ui.click("Use Cloud")
        texts = ui.texts()
        assert "Could not save your choice. Try again." in texts
        assert "Cloud is off. 30 free minutes left." in texts
        ui.click("Save")
        assert "Not saved. Try again" in ui.texts() and "Saved \u2713" not in ui.texts()

    drive_settings(monkeypatch, script)


def test_free_mode_with_a_cloud_voice_adds_one_line_and_without_one_it_does_not(monkeypatch):
    LINE = "The Voices or apps you set to Cloud still send audio to our server."
    assert LINE in welcome.ready_lines(config.Config(), "local", cloud_voices=True)
    assert LINE not in welcome.ready_lines(config.Config(), "local")
    assert LINE not in welcome.ready_lines(config.Config(), "cloud", cloud_voices=True)
    trial_state()
    config.Config(engine="gemini", voices=[{"name": "V", "engine": "cloud"}]).save()

    def with_voice(ui):
        ui.click("Use free mode")
        assert LINE in ui.texts(), ui.texts()

    drive(monkeypatch, with_voice, existing=True)
    config.Config(engine="gemini").save()

    def without(ui):
        ui.click("Use free mode")
        assert LINE not in ui.texts() and "You're ready." in ui.texts()

    drive(monkeypatch, without, existing=True)


@pytest.mark.parametrize("how", ["button", "licence"])
def test_a_choice_that_cannot_be_saved_says_so_and_can_be_tried_again(monkeypatch, how):
    """READY promises where the audio goes, so it must not show before the choice is on disk."""
    real, broken = config.Config.save, {"on": False}
    monkeypatch.setattr(config.Config, "save",
                        lambda self, *a: False if broken["on"] else real(self, *a))
    monkeypatch.setattr(cloud, "activate", lambda key: (True, "Active on this PC"))

    def script(ui):
        broken["on"] = True
        if how == "button":
            ui.click("Use free mode")
        else:
            ui.click("I already have a licence key")
            ui.activate("PV-KEY")
            ui.wait_for(welcome.SAVE_FAILED)
        assert welcome.SAVE_FAILED in ui.texts() and "You're ready." not in ui.texts()
        broken["on"] = False
        ui.click("Use free mode")
        assert "You're ready." in ui.texts()

    drive(monkeypatch, script)
    assert config.Config.load().engine == "local"


def test_welcome_opened_on_a_locked_config_still_saves_the_choice(monkeypatch):
    config.Config(engine="cloud", hotkey="f9").save()
    real, calls = config.Config.load.__func__, []

    def load(cls):
        calls.append(1)
        cfg = real(cls)
        cfg._read_failed = len(calls) == 1
        return cfg

    monkeypatch.setattr(config.Config, "load", classmethod(load))

    def script(ui):
        ui.click("Use free mode")
        assert "You're ready." in ui.texts()

    drive(monkeypatch, script)
    disk = config.Config.load()
    assert (disk.engine, disk.hotkey) == ("local", "f9")


# --- round 3 ---------------------------------------------------------------

def test_settings_card_says_so_when_the_routing_read_fails_and_redraws_next_focus(monkeypatch):
    trial_state()
    config.Config(engine="local").save()
    real = cloud.routing
    MSG = "Could not read your settings. Click this window again."

    def script(ui):
        assert "Cloud is off. 30 free minutes left." in ui.texts()
        monkeypatch.setattr(cloud, "routing", lambda: (_ for _ in ()).throw(OSError("locked")))
        ui.root.event_generate("<FocusIn>")
        texts = ui.texts()
        assert MSG in texts and TRY not in texts and "Use Cloud" not in texts
        monkeypatch.setattr(cloud, "routing", real)
        ui.root.event_generate("<FocusIn>")
        assert MSG not in ui.texts() and "Cloud is off. 30 free minutes left." in ui.texts()

    drive_settings(monkeypatch, script)


def test_welcome_takes_the_cloud_voice_line_from_what_it_saved_not_from_a_new_read(monkeypatch):
    LINE = "The Voices or apps you set to Cloud still send audio to our server."
    trial_state()
    config.Config(engine="gemini", voices=[{"name": "V", "engine": "cloud"}]).save()
    monkeypatch.setattr(cloud, "routing", lambda: (_ for _ in ()).throw(OSError("locked")))

    def script(ui):
        ui.click("Use free mode")
        assert LINE in ui.texts(), ui.texts()

    drive(monkeypatch, script, existing=True)


def test_settings_remove_with_a_licence_that_cannot_be_deleted_says_what_still_uploads(monkeypatch):
    cloud.save({"key": "PV-KEY"})
    config.Config(engine="cloud").save()
    monkeypatch.setattr(cloud, "clear", lambda: (_ for _ in ()).throw(PermissionError("x")))

    def script(ui):
        ui.click("Remove")
        assert ("Could not remove the key. Try again. Until then, a Voice or app set to Cloud "
                "still sends audio to our server.") in ui.texts()
        assert config.Config.load().engine == "local"

    drive_settings(monkeypatch, script)


@pytest.mark.parametrize("module, button", [("voices_editor", "Save"), ("profiles", "Save")])
def test_the_voices_and_profiles_editors_stay_open_when_the_save_fails(monkeypatch, module, button):
    import importlib
    import tkinter as tk

    install_platform_stubs()
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("no display")
    mod = importlib.import_module("wisprlite." + module)
    monkeypatch.setattr(config.Config, "save", lambda self, *a: False)
    seen = {}

    def mainloop(root, n=0):
        def walk(w):
            for c in w.winfo_children():
                yield c
                yield from walk(c)

        root.update()
        # an untouched window saves nothing: add a card so there is something to save
        next(w for w in walk(root) if w.winfo_class() == "TButton" and str(w.cget("text")).startswith("+ Add")).invoke()
        for w in walk(root):
            if w.winfo_class() in ("TEntry", "TCombobox") and not w.get():
                w.insert(0, "added.exe")
                break
        next(w for w in walk(root) if w.winfo_class() == "TButton" and str(w.cget("text")) == button).invoke()
        root.update()
        seen["open"] = bool(root.winfo_exists())
        seen["texts"] = [str(w.cget("text")) for w in walk(root) if "text" in w.keys()]
        root.destroy()

    monkeypatch.setattr(tk.Misc, "mainloop", mainloop)
    mod.main()
    assert seen["open"] and "Could not save. Try again." in seen["texts"]


# --- round 4 ---------------------------------------------------------------

def test_welcome_warns_about_a_cloud_voice_added_in_another_window(monkeypatch):
    trial_state()
    config.Config(engine="cloud").save()

    def script(ui):
        other = config.Config.load()
        other.voices = [{"name": "V", "engine": "cloud"}]
        other.hotkey = "f7"
        assert other.save()
        ui.click("Use free mode")
        texts = ui.texts()
        assert "The Voices or apps you set to Cloud still send audio to our server." in texts
        assert any("F7" in t for t in texts), texts

    drive(monkeypatch, script)
    assert config.Config.load().welcome_v2_seen


def _tray_saves(**fields):
    tray = config.Config.load()
    for k, v in fields.items():
        setattr(tray, k, v)
    assert tray.save(*fields)
    os.utime(config.CONFIG_PATH, (time.time() + 5, time.time() + 5))


def test_settings_shows_and_keeps_what_the_tray_changed(monkeypatch):
    from wisprlite import settings

    config.Config(engine="local", mode="ptt", sounds=True, overlay=True).save()
    toggle, ptt = dict(settings.MODES)["toggle"], dict(settings.MODES)["ptt"]

    def script(ui):
        def mode_box():
            return next(w for w in _walk_all(ui.root) if w.winfo_class() == "TCombobox"
                        and w.get() in (toggle, ptt))

        _tray_saves(mode="toggle", sounds=False, overlay=False)
        ui.root.event_generate("<FocusIn>")
        ui.root.update()
        assert mode_box().get() == toggle
        save = next(w for w in _walk_all(ui.root) if w.winfo_class() == "TButton"
                    and str(w.cget("text")) == "Save")   # its text changes after each press
        save.invoke()
        disk = config.Config.load()
        assert (disk.mode, disk.sounds, disk.overlay) == ("toggle", False, False)
        mode_box().set(ptt)          # a change made here wins, also after a failed save
        real = config.Config.save
        monkeypatch.setattr(config.Config, "save", lambda self, *a: False)
        save.invoke()
        assert str(save.cget("text")) == "Not saved. Try again"
        monkeypatch.setattr(config.Config, "save", real)
        save.invoke()
        assert config.Config.load().mode == "ptt"

    drive_settings(monkeypatch, script)


def test_minutes_used_meanwhile_update_the_text_and_keep_the_button(monkeypatch):
    """A rebuilt button would swallow the click that gave the window the focus."""
    tid = cloud.start_trial()["id"]
    config.Config(engine="cloud").save()

    def script(ui):
        ui.root.update()
        back = next(w for w in _walk_all(ui.root) if w.winfo_class() == "TButton"
                    and str(w.cget("text")) == "Go back to Free mode")
        cloud.update_trial(tid, used=190)
        ui.root.event_generate("<FocusIn>")
        ui.root.update()
        assert back.winfo_exists() and any("3 of 30 free minutes used." in t for t in ui.texts())

    drive_settings(monkeypatch, script)


def test_a_word_fix_added_in_meetings_then_deleted_stays_deleted(monkeypatch):
    import tkinter as tk

    from wisprlite import meetings_tab

    config.Config(engine="local", replacements={"a": "b"}, starter_vocab_seeded=True).save()
    real, got = meetings_tab.build, {}

    def build(*a, **k):
        got.update(k)
        return real(*a, **k)

    monkeypatch.setattr(meetings_tab, "build", build)

    def script(ui):
        fixes = {"a": "b", "x": "y"}
        disk = config.Config.load()
        disk.replacements = fixes
        assert disk.save()
        got["on_replacements_changed"](fixes)
        box = next(w for w in _walk_all(ui.root) if isinstance(w, tk.Listbox)
                   and "x \u2192 y" in w.get(0, "end"))
        box.delete(1)
        ui.click("Save")
        assert config.Config.load().replacements == {"a": "b"}

    drive_settings(monkeypatch, script)


# --- round 6 ---------------------------------------------------------------

def test_settings_opened_on_a_locked_file_never_says_saved(monkeypatch):
    """Its form shows defaults, so "Saved" could hide that Cloud is still on."""
    config.Config(engine="cloud").save()
    real, calls = config.Config.load.__func__, []

    def load(cls):
        calls.append(1)
        cfg = real(cls)
        if len(calls) == 1:
            cfg = config.Config()
            cfg._read_failed = True
        return cfg

    monkeypatch.setattr(config.Config, "load", classmethod(load))

    def script(ui):
        save = next(w for w in _walk_all(ui.root) if w.winfo_class() == "TButton"
                    and str(w.cget("text")) == "Save")
        save.invoke()
        assert str(save.cget("text")) == "Not saved. Close and reopen Settings"
        assert config.Config.load().engine == "cloud"

    drive_settings(monkeypatch, script)


def test_try_cloud_free_on_a_trial_that_already_ended_does_not_choose_cloud(monkeypatch):
    config.Config(engine="local").save()

    def script(ui):
        tid = cloud.start_trial()["id"]      # it ended while this window was open
        cloud.update_trial(tid, used=1800, ended=True)
        ui.click("Try Cloud free")
        assert "You're ready." not in ui.texts()
        assert "Your 30 free minutes are used." in ui.texts()

    drive(monkeypatch, script)
    assert config.Config.load().engine == "local"


# --- round 7 ---------------------------------------------------------------

def test_save_keeps_an_engine_that_this_window_has_no_name_for(monkeypatch):
    config.Config(engine="cloud").save()

    def script(ui):
        other = config.Config.load()
        other.engine = "openai"      # an old engine, picked in another window
        assert other.save("engine")
        ui.click("Save")
        assert config.Config.load().engine == "openai"

    drive_settings(monkeypatch, script)


def test_an_old_use_cloud_button_does_nothing_after_the_trial_ended(monkeypatch):
    tid = cloud.start_trial()["id"]
    config.Config(engine="groq").save()

    def script(ui):
        ui.root.update()
        old = next(w for w in _walk_all(ui.root) if w.winfo_class() == "TButton"
                   and str(w.cget("text")) == "Use Cloud")
        cloud.update_trial(tid, used=1800, ended=True)
        old.invoke()
        assert config.Config.load().engine == "groq"
        assert "Use Cloud" not in ui.texts()

    drive_settings(monkeypatch, script)


def test_welcome_use_cloud_after_the_trial_ended_does_not_choose_cloud(monkeypatch):
    tid = cloud.start_trial()["id"]
    config.Config(engine="local").save()

    def script(ui):
        cloud.update_trial(tid, used=1800, ended=True)
        ui.click("Use Cloud")
        assert "Your 30 free minutes are used." in ui.texts()

    drive(monkeypatch, script)
    assert config.Config.load().engine == "local"


def test_welcome_free_button_with_a_paid_key_never_starts_a_trial(monkeypatch):
    """The key was activated but the settings could not be saved, so the card is still there."""
    config.Config(engine="local").save()

    def script(ui):
        cloud._path().write_text(json.dumps({"key": "PV-K", "activation_id": "A"}), encoding="utf-8")
        ui.click("Try Cloud free")
        assert not any("free minutes" in t for t in ui.texts()), ui.texts()

    drive(monkeypatch, script)
    assert cloud.load_trial() == {} and config.Config.load().engine == "cloud"
