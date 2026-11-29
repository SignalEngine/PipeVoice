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
