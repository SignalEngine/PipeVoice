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
    assert "about 150 MB" in local and "about 150 MB" not in cld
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


def test_done_hint_is_never_wrong_for_toggle_mode():
    assert welcome.done_hint(config.Config(hotkey="f9", mode="ptt")) == (
        "Now open Word (or any app), click where you want to type, "
        "and hold F9 while you speak.")
    assert welcome.done_hint(config.Config(mode="toggle")) == ""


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
                     "I'll set up later", "HOW IT WORKS", "MORE SHORTCUTS"):
            assert want in texts, (want, texts)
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
