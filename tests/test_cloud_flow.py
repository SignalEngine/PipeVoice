"""Cloud flow: setup choices, the one-time offer for existing users, checkout links."""

import pytest

from wisprlite import cloud, cloud_offer, config, star_prompt, welcome


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "config_dir", lambda: tmp_path)
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "config.json")


@pytest.mark.parametrize("choice, engine", [
    ("cloud", "cloud"), ("local", "local"), ("advanced", "gemini")])
def test_apply_choice(choice, engine):
    assert welcome.apply_choice(config.Config(), choice).engine == engine


@pytest.mark.parametrize("fields, licence, want", [
    ({}, False, True),                              # plain existing user
    ({}, True, False),                              # licence holder
    ({"cloud_offer_shown": True}, False, False),
    ({"welcome_v2_seen": True}, False, False),      # new install
    ({"engine": "cloud"}, False, False),
    ({"engine": "local"}, False, True),
    ({"launches": 50, "star_prompt_shown": True}, False, True),
])
def test_should_show(fields, licence, want):
    assert cloud_offer.should_show(config.Config(**fields), licence) is want


def test_offer_is_saved_as_shown_before_the_dialog(monkeypatch):
    seen = []

    def crash(open_settings):
        seen.append(config.Config.load().cloud_offer_shown)
        raise RuntimeError("boom")

    monkeypatch.setattr(cloud_offer, "_dialog", crash)
    cfg = config.Config()
    cloud_offer.maybe_show(cfg, lambda: None)
    cloud_offer.maybe_show(cfg, lambda: None)
    assert seen == [True]


def test_offer_stays_hidden_if_the_flag_cannot_be_saved(monkeypatch):
    shown = []
    monkeypatch.setattr(cloud_offer, "_dialog", lambda o: shown.append(1))
    cfg = config.Config()

    def full_disk():
        raise OSError("disk full")

    cfg.save = full_disk
    cloud_offer.maybe_show(cfg, lambda: None)
    assert shown == []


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
    assert cloud.FOUNDER_URL.startswith("https://buy.polar.sh/")
    assert cloud.CHECKOUT_URL != cloud.FOUNDER_URL
    assert cloud.PORTAL_URL.startswith("https://polar.sh/")


def test_a_new_install_that_saw_the_welcome_never_gets_the_offer(monkeypatch):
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
    assert cloud_offer.should_show(config.Config.load(), False) is False


# --- READY step text -------------------------------------------------------

def ready(choice, trial=False, **fields):
    return " ".join(welcome.ready_lines(config.Config(**fields), choice, trial_started=trial))


def test_ready_shows_the_real_hotkey():
    for choice in ("cloud", "local"):
        assert "Hold F9, speak, then let go." in ready(choice, hotkey="f9", mode="ptt")


def test_ready_toggle_wording():
    text = ready("local", hotkey="f9", mode="toggle")
    assert "Press F9, speak, then press F9 again." in text
    assert "Hold" not in text and "let go" not in text


def test_ready_model_line_and_mic_line_by_choice():
    local, cld = ready("local"), ready("cloud")
    assert ("Right after you press Done, PipeVoice downloads its speech model (about 150 MB) "
            "in the background. Your first dictation may wait for it, a minute or two.") in local
    assert "about 150 MB" not in cld
    assert "The first time you dictate" not in local
    assert "After the download, if no words appear:" in local
    assert "If no words appear:" in cld and "After the download" not in cld
    assert "tray icon shows progress" not in local


def test_ready_cancel_link_is_cloud_only():
    assert "Cancel or see next charge ↗" in ready("cloud")
    assert "Choose your subscription, then Cancel." in ready("cloud")
    assert "Cancel or see next charge" not in ready("local")


def test_ready_trial_warning_only_for_free_mode_after_checkout():
    warning = "Using Free mode does not cancel a Cloud trial you started."
    assert warning in ready("local", trial=True)
    assert warning not in ready("local")
    assert warning not in ready("cloud", trial=True)


def test_done_hint_matches_the_mode():
    assert welcome.done_hint(config.Config(hotkey="f9", mode="ptt")) == (
        "Now open Word (or any app), click where you want to type, "
        "and hold F9 while you speak.")
    assert welcome.done_hint(config.Config(hotkey="f9", mode="toggle")) == (
        "Now open Word (or any app), click where you want to type, "
        "press F9, speak, then press F9 again.")


# --- the real window -------------------------------------------------------

def drive(monkeypatch, script):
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

        def activate(self, key):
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
    result = welcome.show_welcome()
    if failures:
        raise failures[0]
    return result


FREE_LINK = "Or use Free mode for now"


def test_cards_view(monkeypatch):
    def script(ui):
        texts = ui.texts()
        for want in ("PipeVoice Cloud", " EASIEST · 7 DAYS FREE ", "Free local mode",
                     " FREE · NO ACCOUNT ", "Advanced setup (for technical users) →",
                     "I'll set up later"):
            assert want in texts, (want, texts)
        assert "HOW IT WORKS" not in texts and "MORE SHORTCUTS" not in texts
        assert not any("CHOOSE YOUR ENGINE" in t or "AI POLISH" in t for t in texts)
        assert FREE_LINK not in texts
        ui.click("Start free week ↗")
        ui.click("Can't find your key? Open my Polar account ↗")
        assert ui.opened == [cloud.CHECKOUT_URL, cloud.PORTAL_URL]

    drive(monkeypatch, script)
    assert config.Config.load().engine == "gemini"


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
                 lambda ui: ui.click("Advanced setup (for technical users) →")) is True
    assert config.Config.load().engine == "gemini"


def test_failed_activation_shows_the_reason_and_a_free_way_out(monkeypatch):
    monkeypatch.setattr(cloud, "activate", lambda key: (False, "Key not found"))

    def script(ui):
        ui.click("Start free week ↗")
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
        ui.click("Start free week ↗")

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
        for text in ("Start free week ↗", "Activate", "Use free mode",
                     "Advanced setup (for technical users) →"):
            fit = fully_visible(ui, text)
            assert fit, f"{text}: {fit!r}"
        ui.click("Use free mode")
        ui.root.update()
        assert ui.root.winfo_height() <= 640
        fit = fully_visible(ui, "Done")
        assert fit, f"Done: {fit!r}"

    drive(monkeypatch, script)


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


ADVANCED = "Advanced setup (for technical users) →"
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
