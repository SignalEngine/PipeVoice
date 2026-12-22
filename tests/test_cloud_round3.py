"""Round 3: one merge in Config.save, one lock, the clip's own route."""

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from uistub import install_platform_stubs

install_platform_stubs()

from test_cloud import (ID_RE, _bare_app, _local_recorder, _locked, isolated, licence,  # noqa: E402,F401
                        notice_app, server, set_trial)
from wisprlite import app as app_mod, cloud, config  # noqa: E402
from wisprlite.engines import cloud_engine  # noqa: E402

ROOT = str(Path(__file__).resolve().parent.parent)
AUDIO = np.full(16_000, 0.1, dtype=np.float32)


@pytest.fixture(autouse=True)
def on_cloud(isolated):
    config.Config(engine="cloud", starter_vocab_seeded=True, paste_default_migrated=True,
                  meeting_hotkey_migrated=True).save()


def _settings_elsewhere(**fields):
    """Another window or process saves these fields."""
    disk = config.Config.load()
    for k, v in fields.items():
        setattr(disk, k, v)
    assert disk.save(*fields)


def _clip_is_refused(server):
    cloud.start_trial()
    with pytest.raises(RuntimeError, match="Cloud is off"):
        cloud_engine.CloudEngine().start_session().finish(AUDIO)
    assert server.requests == []


@pytest.mark.parametrize("change", ["set_mode", "set_output", "toggle_sounds", "plain_save"])
def test_1_an_app_with_old_settings_never_turns_cloud_back_on(server, monkeypatch, change):
    app = _bare_app(app_mod, monkeypatch)       # holds engine=cloud
    _settings_elsewhere(engine="local")         # Settings, in another process
    if change == "plain_save":                  # Read Aloud, MCP toggle, version stamp: all cfg.save()
        app.cfg.read_aloud_last_mode = "summarise"
        assert app.cfg.save()
    else:
        getattr(app, change)({"set_mode": "toggle", "set_output": "clipboard"}.get(change))\
            if change != "toggle_sounds" else app.toggle_sounds()
    assert config.Config.load().engine == "local"
    _clip_is_refused(server)


def test_2_an_older_settings_window_keeps_what_another_window_saved():
    window = config.Config.load()
    _settings_elsewhere(engine="local", voices=[{"name": "V", "engine": "local"}],
                        profiles=[{"name": "p"}], knowledge_dir="/new")
    window.hotkey = "f9"                        # the one unrelated edit
    assert window.save()
    disk = config.Config.load()
    assert (disk.engine, disk.voices, disk.profiles, disk.knowledge_dir) == (
        "local", [{"name": "V", "engine": "local"}], [{"name": "p"}], "/new")
    assert disk.hotkey == "f9"


def test_3_a_failed_save_then_save_again_writes_the_choice(monkeypatch):
    cfg = config.Config.load()
    cfg.engine = "gemini"
    real = os.replace
    monkeypatch.setattr(os, "replace", lambda *a: (_ for _ in ()).throw(PermissionError("x")))
    assert cfg.save("engine") is False
    monkeypatch.setattr(os, "replace", real)
    assert cfg.save() is True                   # even without `always`: it still differs from what was read
    assert config.Config.load().engine == "gemini"


def test_4_a_config_loaded_while_locked_changes_only_the_edited_field(monkeypatch):
    _settings_elsewhere(engine="local", hotkey="f7", voices=[{"name": "V"}])
    with monkeypatch.context() as m:
        _locked(m, config.CONFIG_PATH)
        cfg = config.Config.load()
    assert cfg._read_failed
    cfg.clipboard_hotkey = "f8"
    assert cfg.save()
    disk = config.Config.load()
    assert (disk.engine, disk.hotkey, disk.voices, disk.clipboard_hotkey) == (
        "local", "f7", [{"name": "V"}], "f8")


@pytest.mark.parametrize("raw", [b'\xff\xfe\xff{"engine": "cloud"}', '{"engine": "cloud"}'.encode("utf-16")])
def test_5_a_file_that_is_not_utf8_loads_as_defaults(raw):
    config.CONFIG_PATH.write_bytes(raw)
    assert config.Config.load().engine == config.Config().engine


CHILD = """
import sys, pathlib
sys.path.insert(0, sys.argv[1])
from wisprlite import config
field = sys.argv[2]
for i in range(50):
    cfg = config.Config.load()
    setattr(cfg, field, "v%d" % i)
    assert cfg.save()
"""


def test_6_two_processes_changing_different_fields_lose_nothing(tmp_path):
    env = {**os.environ, "APPDATA": str(tmp_path)}
    procs = [subprocess.Popen([sys.executable, "-I", "-c", CHILD, ROOT, f], env=env)
             for f in ("hotkey", "clipboard_hotkey")]
    assert [p.wait(timeout=120) for p in procs] == [0, 0]
    data = json.loads((tmp_path / config.APP_NAME / "config.json").read_text(encoding="utf-8"))
    assert (data["hotkey"], data["clipboard_hotkey"]) == ("v49", "v49")


@pytest.mark.parametrize("how", ["hotkey", "app profile"])
def test_7_a_voice_changed_to_local_uploads_nothing_while_another_voice_still_does(server, how):
    _settings_elsewhere(engine="local", voices=[{"name": "Private", "engine": "local"},
                                                {"name": "Public", "engine": "cloud"}],
                        profiles=[{"name": "n", "match": {"exe": "x.exe"}, "voice": "Private"},
                                  {"name": "m", "match": {"exe": "y.exe"}, "voice": "Public"}])
    cloud.start_trial()

    def clip(voice, exe):
        s = cloud_engine.CloudEngine().start_session()
        s.route = app_mod.App._clip_route(voice if how == "hotkey" else None, {"exe": exe})
        return s.finish(AUDIO)

    with pytest.raises(RuntimeError, match="Cloud is off"):
        clip("Private", "x.exe")
    assert server.requests == []
    assert clip("Public", "y.exe") == "hi" and len(server.requests) == 1


STALL = """
import sys, time, pathlib
sys.path.insert(0, sys.argv[1])
from wisprlite import config, cloud
d = pathlib.Path(sys.argv[2])
if sys.argv[3] == "slow":
    real = cloud._save_trial
    def slow(state):
        (d / "paused").write_text("1")
        while not (d / "go").exists():
            time.sleep(0.02)
        real(state)
    cloud._save_trial = slow
print(cloud.start_trial()["id"])
"""


def test_8_a_second_process_waits_for_the_first_to_finish_starting_the_trial(tmp_path):
    (tmp_path / "trial.json").write_text("{damaged", encoding="utf-8")
    env = {**os.environ, "APPDATA": str(tmp_path / "ad")}
    (tmp_path / "ad" / config.APP_NAME).mkdir(parents=True)
    (tmp_path / "ad" / config.APP_NAME / "trial.json").write_text("{damaged", encoding="utf-8")
    run = lambda mode: subprocess.Popen([sys.executable, "-I", "-c", STALL, ROOT, str(tmp_path), mode],
                                        env=env, stdout=subprocess.PIPE, text=True)
    a = run("slow")
    deadline = time.time() + 30
    while not (tmp_path / "paused").exists() and time.time() < deadline:
        time.sleep(0.02)
    b = run("fast")
    time.sleep(0.5)
    (tmp_path / "go").write_text("1")
    ids = [a.communicate(timeout=60)[0].strip(), b.communicate(timeout=60)[0].strip()]
    assert ids[0] == ids[1] and ID_RE.match(ids[0])


def test_9_a_locked_licence_file_changes_nothing_and_uploads_nothing(server, monkeypatch):
    licence()
    set_trial(used=1800, ended=True)
    app = notice_app("cloud")
    _locked(monkeypatch, cloud._path())
    app._trial_notices("cloud")
    assert app.notes == [] and config.Config.load().engine == "cloud"
    cloud.start_trial()
    with pytest.raises(RuntimeError):
        cloud_engine.CloudEngine().start_session().finish(AUDIO)
    assert server.requests == [] and cloud.has_licence() and cloud.credential() == ""


def test_10_a_licence_that_cannot_be_deleted_leaves_cloud_off(monkeypatch):
    licence()
    monkeypatch.setattr(cloud, "clear", lambda: (_ for _ in ()).throw(PermissionError("x")))
    with pytest.raises(cloud.LicenceNotRemoved):
        cloud.remove()
    assert config.Config.load().engine == "local" and cloud.has_licence()


def test_11_a_tray_pick_that_cannot_be_saved_goes_back(monkeypatch):
    app = notice_app("cloud")
    app.cfg = config.Config.load()
    app._prewarm, failed = lambda: None, []
    app._fail = failed.append
    monkeypatch.setattr(config.Config, "save", lambda self, *a: False)
    app.set_engine("local")
    assert app.cfg.engine == "cloud" and failed == ["Could not save your choice. Try again."]


def test_13_two_clips_ending_together_give_one_message_and_one_warm_up(isolated):
    set_trial(used=1500)
    app = notice_app()
    sent = []

    def slow_notify(msg):
        time.sleep(0.2)
        sent.append(msg)
        return True

    app._notify, app._local_warming = slow_notify, False
    threads = [threading.Thread(target=app._trial_notices, args=("cloud",)) for _ in range(2)]
    [t.start() for t in threads]
    [t.join(10) for t in threads]
    time.sleep(0.3)
    assert len(sent) == 1 and app.warm == ["local"]


def test_14_the_windows_lock_locks_and_unlocks_the_same_byte(monkeypatch):
    calls = []

    def locking(fd, mode, nbytes):
        calls.append((mode, nbytes, os.lseek(fd, 0, os.SEEK_CUR)))

    stub = SimpleNamespace(LK_NBLCK=2, LK_UNLCK=0, locking=locking)
    monkeypatch.setitem(sys.modules, "msvcrt", stub)
    monkeypatch.setattr(sys, "platform", "win32")
    with config.file_lock():
        pass
    assert calls == [(2, 1, 0), (0, 1, 0)]


def test_15_a_clip_that_uses_the_last_minutes_during_another_notice_still_gets_its_message(isolated):
    set_trial(used=1500)
    tid = cloud.load_trial()["id"]
    app = notice_app()
    sent, inside = [], threading.Event()

    def slow_notify(msg):
        sent.append(msg)
        inside.set()
        time.sleep(0.2)
        return True

    app._notify, app._local_warming = slow_notify, False
    first = threading.Thread(target=app._trial_notices, args=("cloud",))
    first.start()
    assert inside.wait(5)
    cloud.update_trial(tid, used=1800, ended=True)
    app._trial_notices("cloud")
    first.join(10)
    assert len(sent) == 2 and "are used" in sent[1]


def test_16_a_tray_choice_equal_to_the_old_copy_is_still_written():
    app = notice_app("local")
    app.cfg = config.Config.load()
    old = app.cfg.mode
    other = config.Config.load()
    other.mode = "toggle" if old != "toggle" else "hold"
    assert other.save()
    app.set_mode(old)
    assert config.Config.load().mode == old


def test_17_an_ended_trial_tries_the_switch_again_when_the_save_fails(monkeypatch):
    set_trial(used=1800, ended=True)
    app = notice_app("cloud")
    real = config.Config.save
    monkeypatch.setattr(config.Config, "save", lambda self, *a: False)
    app._trial_notices("cloud")
    assert app.cfg.engine == "cloud" and not any("now on Free mode" in n for n in app.notes)
    monkeypatch.setattr(config.Config, "save", real)
    app._trial_notices("cloud")
    assert app.cfg.engine == "local" and config.Config.load().engine == "local"


@pytest.mark.parametrize("act, field", [(lambda a: a.set_mode("toggle"), "mode"),
                                        (lambda a: a.set_output("clipboard"), "output_mode"),
                                        (lambda a: a.toggle_overlay(), "overlay"),
                                        (lambda a: a.toggle_sounds(), "sounds"),
                                        (lambda a: a.toggle_mcp(), "mcp_enabled")])
def test_18_a_tray_choice_that_cannot_be_saved_goes_back_and_says_so(monkeypatch, act, field):
    app = notice_app("local")
    app.cfg, failed = config.Config.load(), []
    app._fail = failed.append
    app.start_mcp_bridge = app.stop_mcp_bridge = lambda: failed.append("bridge")
    before = getattr(app.cfg, field)
    monkeypatch.setattr(config.Config, "save", lambda self, *a: False)
    act(app)
    assert getattr(app.cfg, field) == before and failed == ["Could not save your choice. Try again."]


def test_19_a_key_that_cannot_be_saved_gives_its_pc_slot_back(monkeypatch):
    calls = []
    monkeypatch.setattr(cloud, "_polar", lambda action, body: calls.append((action, body)) or {"id": "A1"})
    monkeypatch.setattr(cloud, "save", lambda state: (_ for _ in ()).throw(PermissionError("x")))
    ok, message = cloud.activate("PV-KEY")
    assert not ok and message == "Could not save the key on this PC. Try again"
    assert [c[0] for c in calls] == ["activate", "deactivate"] and calls[1][1]["activation_id"] == "A1"


def test_20_synced_words_that_cannot_be_saved_are_not_counted_as_synced(monkeypatch):
    cfg = config.Config.load()
    monkeypatch.setattr(config.Config, "save", lambda self, *a: False)
    with pytest.raises(OSError):
        cloud._apply(cfg, {"vocabulary": "new", "replacements": {}})
    assert cfg.vocabulary != "new"


def test_21_a_first_start_never_overwrites_a_file_another_process_just_made(monkeypatch):
    config.CONFIG_PATH.unlink()
    real = config.Config.apply_starter_vocab

    def other_process_first(self):
        if not config.CONFIG_PATH.exists():
            config.CONFIG_PATH.write_text(json.dumps({"hotkey": "f9", "engine": "cloud"}))
        return real(self)

    monkeypatch.setattr(config.Config, "apply_starter_vocab", other_process_first)
    cfg = config.Config.load()
    assert (cfg.hotkey, cfg.engine) == ("f9", "cloud")
    disk = json.loads(config.CONFIG_PATH.read_text())
    assert (disk["hotkey"], disk["engine"]) == ("f9", "cloud")


def test_22_the_refusal_text_stays_on_the_bar_and_fits(monkeypatch):
    app = notice_app("cloud")
    shown = []
    app._clip_engine, app._active = "cloud", {}
    app.overlay = SimpleNamespace(set_state=lambda s, t="": shown.append(t), set_text=shown.append)
    monkeypatch.setattr("wisprlite.engines.local_engine.model_on_disk", lambda *a: True)

    class Local:
        def start_session(self, on_partial=None):
            def finish(audio):
                if on_partial:
                    on_partial("Transcribing (local)\u2026")
                return "words"
            return SimpleNamespace(finish=finish)

    app._get_engine = lambda name=None: Local()
    assert app._fallback(AUDIO, RuntimeError("Cloud is off")) == "words"
    assert shown == ["Cloud off for this clip. Using Free mode."]
    assert all(len(t) <= 43 for t in app_mod.App._TRIAL_REFUSALS.values())


def test_23_a_locked_licence_file_stops_remove_and_activate_before_they_change_anything(monkeypatch):
    licence()
    before, calls = cloud._path().read_text(encoding="utf-8"), []
    monkeypatch.setattr(cloud, "_polar", lambda *a: calls.append(a) or {"id": "A2"})
    monkeypatch.setattr(cloud, "_read_licence", lambda: ({}, True))
    with pytest.raises(OSError):
        cloud.remove()
    ok, message = cloud.activate("PV-KEY")
    assert not ok and message == "Could not read the saved key. Try again" and calls == []
    assert cloud._path().read_text(encoding="utf-8") == before
    assert config.Config.load().engine == "cloud"


# --- round 7 ---------------------------------------------------------------

def _drive_editor(monkeypatch, module, script):
    import importlib
    import tkinter as tk

    from uistub import install_platform_stubs

    install_platform_stubs()
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("no display")

    def mainloop(root, n=0):
        def walk(w):
            for c in w.winfo_children():
                yield c
                yield from walk(c)

        root.update()
        script(list(walk(root)))
        next(w for w in walk(root) if w.winfo_class() == "TButton" and str(w.cget("text")) == "Save").invoke()
        try:   # a refused save keeps the window open; later tests need it gone
            root.destroy()
        except tk.TclError:
            pass

    monkeypatch.setattr(tk.Misc, "mainloop", mainloop)
    importlib.import_module("wisprlite." + module).main()


def test_24_an_open_voices_window_never_undoes_a_voice_changed_elsewhere(monkeypatch):
    config.Config(voices=[{"name": "X", "engine": "cloud"}, {"name": "Y", "cleanup_instruction": "old"}]).save()
    newer = [{"name": "X", "engine": "local"}, {"name": "Y", "cleanup_instruction": "old"}]

    def script(widgets):
        other = config.Config.load()
        other.voices = newer
        assert other.save()
        box = next(w for w in widgets if w.winfo_class() == "TEntry" and w.get() == "old")
        box.delete(0, "end")
        box.insert(0, "mine")

    _drive_editor(monkeypatch, "voices_editor", script)
    assert config.Config.load().voices == newer          # refused, nothing written


def test_25_an_open_app_profiles_window_never_undoes_a_rule_added_elsewhere(monkeypatch):
    def prof(exe, voice):
        return {"name": exe, "match": {"exe": exe}, "voice": voice}

    voices = [{"name": "C", "engine": "cloud"}, {"name": "L", "engine": "local"}]
    config.Config(voices=voices, profiles=[prof("notepad.exe", "C")]).save()
    newer = [{"name": "private", "match": {"title_contains": "Private"}, "voice": "L"}, prof("notepad.exe", "C")]

    def script(widgets):
        other = config.Config.load()
        other.profiles = newer
        assert other.save()
        box = next(w for w in widgets if w.winfo_class() == "TCombobox" and w.get().startswith("notepad.exe"))
        box.set("code.exe")

    _drive_editor(monkeypatch, "profiles", script)
    assert config.Config.load().profiles == newer


def test_26_the_lock_can_be_taken_again_by_its_own_thread_only():
    import threading

    busy = []

    def other():
        try:
            with config.file_lock():
                pass
        except OSError:
            busy.append(1)

    with config.file_lock():
        with config.file_lock():
            pass
        t = threading.Thread(target=other)
        t.start()
        t.join()
    assert busy == [1]
    other()
    assert busy == [1]


def test_27_an_engine_chosen_at_the_last_moment_is_not_overwritten(monkeypatch):
    """The end of the trial, and Remove, read the engine and change it under one lock."""
    import threading

    from test_cloud import notice_app, set_trial

    for act in ("end", "remove"):
        config.Config(engine="cloud").save("engine")
        if act == "end":
            set_trial(used=1800, ended=True)
            app = notice_app()
            run = lambda: app._trial_notices("cloud")
        else:
            licence()
            run = cloud.remove
        real, threads = config.Config.load.__func__, []

        def pick():
            cfg = config.Config()
            cfg._base = None
            cfg = real(config.Config)
            cfg.engine = "groq"
            assert cfg.save("engine")

        def load(cls):
            cfg = real(cls)
            if not threads:
                t = threading.Thread(target=pick)
                threads.append(t)
                t.start()
                t.join(0.3)    # without one lock the pick lands here and is then overwritten
            return cfg

        with monkeypatch.context() as m:
            m.setattr(config.Config, "load", classmethod(load))
            run()
            threads[0].join()
        assert config.Config.load().engine == "groq", act


def test_28_a_moment_without_access_does_not_stick_in_the_engine_cache(monkeypatch):
    from test_cloud import bare_app

    cloud.start_trial()
    app, answers = bare_app(), iter([True, False, False])
    with monkeypatch.context() as m:
        m.setattr(cloud, "has_access", lambda: next(answers))
        app._get_engine("cloud")
    assert app._get_engine("cloud").name == "cloud"


def test_29_two_callers_build_one_engine():
    import threading
    import time

    from test_cloud import bare_app

    app, built = bare_app("local"), []

    def build(name):
        built.append(name)
        time.sleep(0.1)
        return object()

    app._build_engine = build
    threads = [threading.Thread(target=app._get_engine, args=("local",)) for _ in range(3)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert built == ["local"]


def test_30_cloud_picked_again_after_the_end_says_why_it_went_back():
    from test_cloud import notice_app, set_trial

    set_trial(used=1800, ended=True, end_notified=True)
    config.Config(engine="cloud").save()
    app = notice_app()
    app._trial_notices("cloud")
    app._trial_notices("local")
    assert config.Config.load().engine == "local"
    assert len(app.notes) == 1 and "now on Free mode" in app.notes[0]


def test_31_a_trial_id_with_a_newline_is_not_valid():
    good = '{"id": "pvt_%s"}' % ("a" * 32)
    assert cloud._parse_trial(good)
    assert cloud._parse_trial(good.replace('"}', '\\n"}')) == {}


def test_32_a_route_turned_off_while_the_request_is_built_uploads_nothing(server, monkeypatch):
    licence()
    config.Config(engine="cloud").save()
    real = cloud.stt_url

    def url():
        cfg = config.Config.load()
        cfg.engine = "local"
        assert cfg.save("engine")
        return real()

    monkeypatch.setattr(cloud, "stt_url", url)
    from wisprlite.engines.cloud_engine import CloudEngine
    with pytest.raises(RuntimeError, match="Cloud is off"):
        CloudEngine().start_session().finish(AUDIO)
    assert server.requests == []


# --- round 8 ---------------------------------------------------------------

def test_33_an_untouched_save_writes_nothing_and_keeps_what_the_form_cannot_show(monkeypatch):
    voices = [{"name": "Private ", "engine": "cloud"}, {"name": "Private", "engine": "local"}]
    title = {"name": "t", "match": {"title_contains": "Private"}, "voice": "Private"}
    exe = {"name": "n", "match": {"exe": "notepad.exe", "title_contains": "x"}, "voice": "Private"}
    config.Config(voices=voices, profiles=[title, exe]).save()
    _drive_editor(monkeypatch, "voices_editor", lambda w: None)
    _drive_editor(monkeypatch, "profiles", lambda w: None)
    disk = json.loads(config.CONFIG_PATH.read_text())   # (load itself may add starter words)
    assert disk["voices"] == voices and disk["profiles"] == [title, exe]


def test_33b_removing_one_duplicate_after_another_window_saved_is_refused(monkeypatch):
    two = [{"name": "P", "engine": "cloud", "output_mode": "paste"},
           {"name": "P", "engine": "cloud", "output_mode": "clipboard"}]
    config.Config(voices=two).save()
    newer = [dict(v, engine="local") for v in two]

    def script(widgets):
        other = config.Config.load()
        other.voices = newer
        assert other.save()
        next(w for w in widgets if w.winfo_class() == "TButton" and "Remove" in str(w.cget("text"))).invoke()

    _drive_editor(monkeypatch, "voices_editor", script)
    assert config.Config.load().voices == newer


def test_33c_an_edit_keeps_the_rules_the_form_cannot_show(monkeypatch):
    title = {"name": "t", "match": {"title_contains": "Private"}, "voice": "L"}
    voices = [{"name": "C", "engine": "cloud"}, {"name": "L", "engine": "local"}]
    config.Config(voices=voices, profiles=[title, {"name": "a.exe", "match": {"exe": "a.exe"}, "voice": "C"}]).save()

    def script(widgets):
        next(w for w in widgets if w.winfo_class() == "TCombobox" and w.get().startswith("a.exe")).set("b.exe")

    _drive_editor(monkeypatch, "profiles", script)
    assert config.Config.load().profiles == [title, {"name": "b.exe", "match": {"exe": "b.exe"}, "voice": "C"}]


def test_34_a_slow_engine_build_does_not_hold_up_another_engine():
    import threading
    import time

    from test_cloud import bare_app

    app, started = bare_app("local"), threading.Event()

    def build(name):
        if name == "local":
            started.set()
            time.sleep(1.0)
        return name

    app._build_engine = build
    t = threading.Thread(target=app._get_engine, args=("local",))
    t.start()
    started.wait()
    t0 = time.monotonic()
    assert app._get_engine("groq") == "groq"
    assert time.monotonic() - t0 < 0.5
    t.join()


# --- round 10 --------------------------------------------------------------

def test_35_removing_a_trailing_space_is_an_edit(monkeypatch):
    config.Config(voices=[{"name": "Private ", "engine": "local"}]).save()

    def script(widgets):
        box = next(w for w in widgets if w.winfo_class() == "TEntry" and w.get() == "Private ")
        box.delete(0, "end")
        box.insert(0, "Private")

    _drive_editor(monkeypatch, "voices_editor", script)
    assert [v["name"] for v in config.Config.load().voices] == ["Private"]


def test_36_picking_the_shown_app_again_is_an_edit(monkeypatch):
    voices = [{"name": "L", "engine": "local"}]
    old = {"name": "a", "match": {"exe": "a.exe—backup.exe"}, "voice": "L"}
    config.Config(voices=voices, profiles=[old]).save()

    def script(widgets):
        next(w for w in widgets if w.winfo_class() == "TCombobox" and w.get().startswith("a.exe")).set("a.exe")

    _drive_editor(monkeypatch, "profiles", script)
    assert config.Config.load().profiles == [{"name": "a.exe", "match": {"exe": "a.exe"}, "voice": "L"}]


# --- round 11 --------------------------------------------------------------

def _voices():
    return [{"name": "C", "engine": "cloud"}, {"name": "L", "engine": "local"}]


def test_37_a_title_only_rule_keeps_a_new_voice(monkeypatch):
    rule = {"name": "t", "match": {"title_contains": "Private"}, "voice": "C"}
    config.Config(voices=_voices(), profiles=[rule]).save()

    def script(widgets):
        next(w for w in widgets if w.winfo_class() == "TCombobox" and w.get() == "C").set("L")

    _drive_editor(monkeypatch, "profiles", script)
    assert config.Config.load().profiles == [dict(rule, voice="L")]


def test_38_touching_one_field_keeps_the_others_as_read(monkeypatch):
    first = {"name": "a", "match": {"exe": "a.exe", "title_contains": "Public"}, "voice": "C"}
    config.Config(voices=_voices(), profiles=[first]).save()

    def script(widgets):
        box = next(w for w in widgets if w.winfo_class() == "TCombobox" and w.get() == "C")
        box.set("C")   # the same Voice picked again

    _drive_editor(monkeypatch, "profiles", script)
    assert config.Config.load().profiles == [first]


def test_39_an_instruction_edit_leaves_the_name_alone(monkeypatch):
    config.Config(voices=[{"name": "L ", "engine": "local", "cleanup_instruction": "x "}]).save()

    def script(widgets):
        box = next(w for w in widgets if w.winfo_class() == "TEntry" and w.get() == "x ")
        box.delete(0, "end")
        box.insert(0, "x")

    _drive_editor(monkeypatch, "voices_editor", script)
    assert config.Config.load().voices == [{"name": "L ", "engine": "local", "cleanup_instruction": "x"}]


def test_40_a_blank_named_voice_keeps_an_engine_change(monkeypatch):
    config.Config(voices=[{"name": " ", "engine": "cloud"}]).save()
    from wisprlite import voices_editor

    def script(widgets):
        box = next(w for w in widgets if w.winfo_class() == "TCombobox"
                   and w.get() == dict(voices_editor.ENGINES)["cloud"])
        box.set(dict(voices_editor.ENGINES)["local"])

    _drive_editor(monkeypatch, "voices_editor", script)
    assert config.Config.load().voices == [{"name": " ", "engine": "local"}]


def test_41_clearing_the_app_removes_the_profile_even_with_a_title_filter(monkeypatch):
    rule = {"name": "chrome.exe", "match": {"exe": "chrome.exe", "title_contains": "gmail"}, "voice": "C"}
    config.Config(voices=_voices(), profiles=[rule]).save()

    def script(widgets):
        next(w for w in widgets if w.winfo_class() == "TCombobox" and w.get().startswith("chrome.exe")).set("")

    _drive_editor(monkeypatch, "profiles", script)
    assert config.Config.load().profiles == []


def test_42_a_new_app_drops_the_hidden_title_filter(monkeypatch):
    rule = {"name": "chrome.exe", "match": {"exe": "chrome.exe", "title_contains": "Gmail"}, "voice": "C"}
    config.Config(voices=_voices(), profiles=[rule]).save()

    def script(widgets):
        next(w for w in widgets if w.winfo_class() == "TCombobox" and w.get().startswith("chrome.exe")).set("outlook.exe")

    _drive_editor(monkeypatch, "profiles", script)
    assert config.Config.load().profiles == [{"name": "outlook.exe", "match": {"exe": "outlook.exe"}, "voice": "C"}]
