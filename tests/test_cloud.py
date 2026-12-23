import io
import json
import urllib.error
import urllib.request

from types import SimpleNamespace

import numpy as np
import pytest

from uistub import install_platform_stubs
from wisprlite import cloud, config
from wisprlite.engines import cloud_engine

install_platform_stubs()

KEY = "PV-TEST-KEY-1234"


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "config_dir", lambda: tmp_path)
    monkeypatch.setattr(config, "CONFIG_PATH", tmp_path / "config.json")
    for name in ("WISPRLITE_CLOUD_URL", "WISPRLITE_POLAR_API"):
        monkeypatch.delenv(name, raising=False)
    config.Config(engine="cloud", starter_vocab_seeded=True, paste_default_migrated=True,
                  meeting_hotkey_migrated=True).save()   # a missing config.json uploads nothing
    return tmp_path


@pytest.fixture
def no_config(isolated):
    """These tests sync from an in-memory Config, with no config.json."""
    config.CONFIG_PATH.unlink()


class _Resp(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


def stub(monkeypatch, *replies):
    """Each reply is (code, body) or an exception. Returns the sent requests."""
    sent, queue = [], list(replies)

    def urlopen(req, timeout=None):
        sent.append(req)
        reply = queue.pop(0)
        if isinstance(reply, Exception):
            raise reply
        code, body = reply
        raw = json.dumps(body).encode()
        if code != 200:
            raise urllib.error.HTTPError(req.full_url, code, "x", {}, io.BytesIO(raw))
        return _Resp(raw)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    return sent


def licence(**extra):
    cloud.save({"key": KEY, "activation_id": "a1", "label": "pc", **extra})


def synced(cfg, at):
    """A PC whose words have not changed since its last successful sync at `at`."""
    licence(synced_at=at, synced_digest=cloud._digest(cfg))


def transcribe(audio=None, **kw):
    audio = np.zeros(1600, dtype=np.float32) if audio is None else audio
    return cloud_engine.CloudEngine(**kw).start_session().finish(audio)


def test_200_returns_text_and_sends_the_contract_request(monkeypatch):
    licence()
    sent = stub(monkeypatch, (200, {"text": " hello ", "used_seconds": 1, "cap_seconds": 2}))
    assert transcribe(language="en", prompt="Convex, " + "é" * 900) == "hello"
    req = sent[0]
    assert req.full_url == "https://pipevoice.app/api/stt?lang=en"
    assert req.get_header("Authorization") == "Bearer " + KEY
    assert req.get_header("Content-type") == "audio/wav"
    assert req.get_header("User-agent")
    assert req.data[:4] == b"RIFF"
    from urllib.parse import unquote
    decoded = unquote(req.get_header("X-prompt"))
    assert len(decoded) == 800 and decoded.startswith("Convex, ")


@pytest.mark.parametrize("code,message", [
    (401, "Cloud licence not valid"), (402, "Cloud monthly limit reached"),
    (413, "Clip too long for Cloud"), (503, "Cloud unavailable"),
    (400, "Cloud unavailable")])
def test_http_errors_raise_plain_messages(monkeypatch, code, message):
    licence()
    stub(monkeypatch, (code, {"error": "x"}))
    with pytest.raises(RuntimeError, match=message):
        transcribe()


@pytest.mark.parametrize("failure", [urllib.error.URLError("offline"), TimeoutError()])
def test_network_error_raises(monkeypatch, failure):
    licence()
    stub(monkeypatch, failure)
    with pytest.raises(RuntimeError, match="Cloud unavailable"):
        transcribe()


def test_dropped_connection_is_tried_once_more(monkeypatch):
    """A real server that hangs up without a reply (James's log, 23 Dec), then answers."""
    import socket
    import threading
    licence()
    monkeypatch.setattr(cloud_engine, "RETRY_WAIT", 0)
    clips = []
    srv = socket.create_server(("127.0.0.1", 0))
    srv.settimeout(5)

    def serve():
        for answer in (False, True):
            conn, _ = srv.accept()
            with conn, conn.makefile("rb") as f:
                size = 0
                while (line := f.readline()) not in (b"\r\n", b""):
                    if line.lower().startswith(b"content-length:"):
                        size = int(line.split(b":")[1])
                clips.append(f.read(size))
                if answer:
                    conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 14\r\n\r\n" + b'{"text": "hi"}')

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    monkeypatch.setenv("WISPRLITE_CLOUD_URL", f"http://127.0.0.1:{srv.getsockname()[1]}/api/stt")
    try:
        assert transcribe() == "hi"
    finally:
        srv.close()
    thread.join(5)
    assert len(clips) == 2 and clips[0] == clips[1] and clips[0][:4] == b"RIFF"


@pytest.mark.parametrize("failure,sends", [
    (ConnectionResetError(), 2), (urllib.error.URLError(OSError("ssl eof")), 2),
    (TimeoutError(), 1), (urllib.error.URLError(TimeoutError()), 1), ((503, {}), 1)])
def test_only_a_dropped_connection_is_sent_again_and_only_once(monkeypatch, failure, sends):
    licence()
    monkeypatch.setattr(cloud_engine, "RETRY_WAIT", 0)
    sent = stub(monkeypatch, failure, failure, (200, {"text": "too late"}))
    with pytest.raises(RuntimeError, match="Cloud unavailable"):
        transcribe()
    assert len(sent) == sends and len({id(r) for r in sent}) == sends  # urllib changes a sent Request


def test_cloud_turned_off_before_the_second_try_sends_nothing_more(monkeypatch):
    licence()
    sent = stub(monkeypatch, ConnectionResetError(), (200, {"text": "leaked"}))
    allowed = iter([True, False])
    monkeypatch.setattr(cloud, "allowed_now", lambda route: next(allowed))
    monkeypatch.setattr(cloud_engine, "RETRY_WAIT", 0)
    with pytest.raises(RuntimeError, match=cloud_engine.CLOUD_OFF):
        transcribe()
    assert len(sent) == 1


def test_long_dictation_is_split_into_chunks_and_joined(monkeypatch):
    # 137.5 s used to raise "Clip too long" and drop to slow local Whisper
    licence()
    sent = stub(monkeypatch, (200, {"text": "first half."}), (200, {"text": "second half."}))
    assert transcribe(np.full(2_200_000, 0.1, dtype=np.float32)) == "first half. second half."
    assert len(sent) == 2
    assert all(len(r.data) <= cloud_engine.MAX_WAV_BYTES for r in sent)


def test_split_cuts_at_the_pause_and_keeps_every_sample():
    sr = cloud_engine.SAMPLE_RATE
    audio = np.full(250 * sr, 0.5, dtype=np.float32)
    audio[115 * sr:116 * sr] = 0.0  # a 1 s pause inside the first search window
    chunks = cloud_engine.split_audio(audio)
    assert len(chunks) == 3
    assert sum(len(c) for c in chunks) == len(audio)
    assert all(len(c) <= cloud_engine.CHUNK_SAMPLES for c in chunks)
    assert 115 * sr <= len(chunks[0]) <= 116 * sr
    assert len(cloud_engine.split_audio(np.zeros(1600, dtype=np.float32))) == 1


def test_a_failed_chunk_raises_so_the_whole_clip_falls_back(monkeypatch):
    licence()
    stub(monkeypatch, (200, {"text": "ok"}), (503, {}))
    with pytest.raises(RuntimeError, match="Cloud unavailable"):
        transcribe(np.full(2_200_000, 0.1, dtype=np.float32))


@pytest.mark.parametrize("failure", [(402, {}), (413, {}), (401, {}), (503, {}),
                                     urllib.error.URLError("offline")])
def test_cloud_failure_falls_back_to_local_whisper(monkeypatch, failure):
    from wisprlite.app import App

    licence()
    stub(monkeypatch, failure)

    class Local:
        def start_session(self, on_partial=None):
            return type("S", (), {"finish": lambda s, audio: "local text"})()

    app = App.__new__(App)
    app.cfg, app._active = config.Config(engine="cloud"), {}
    app.overlay = type("O", (), {"set_state": lambda *a: None, "set_text": None})()
    app._get_engine = lambda name=None: Local()
    try:
        transcribe()
    except Exception as exc:
        assert app._fallback(np.zeros(10), exc) == "local text"
    else:
        pytest.fail("cloud did not raise")


def test_activate_saves_licence_outside_config_json(monkeypatch, isolated):
    config.Config().save()
    sent = stub(monkeypatch, (200, {"id": "act-9"}))
    ok, _ = cloud.activate("  " + KEY + " ")
    assert ok and cloud.has_licence()
    assert sent[0].full_url == "https://api.polar.sh/v1/customer-portal/license-keys/activate"
    body = json.loads(sent[0].data)
    assert body["key"] == KEY and body["organization_id"] == cloud.ORG_ID and "label" in body
    assert sent[0].get_header("User-agent")
    assert json.loads((isolated / "cloud.json").read_text())["activation_id"] == "act-9"
    config.Config.load().save()
    assert KEY not in (isolated / "config.json").read_text()
    cloud.clear()
    assert not cloud.has_licence()


@pytest.mark.parametrize("reply,message", [
    ((403, {}), "This key is already on 3 PCs, or it was cancelled"),
    ((404, {}), "Key not found"),
    (urllib.error.URLError("offline"), "Could not reach")])
def test_activate_failures_save_nothing(monkeypatch, reply, message):
    stub(monkeypatch, reply)
    ok, msg = cloud.activate(KEY)
    assert not ok and message in msg and not cloud.has_licence()


def test_sync_applies_newer_remote_and_saves_config(monkeypatch, no_config):
    cfg = config.Config(vocabulary="old")
    synced(cfg, 100)
    sent = stub(monkeypatch, (200, {"data": {"vocabulary": "new", "replacements": {"a": "b"}},
                                    "updated_at": 200}))
    cloud.sync_now(cfg)
    assert [r.get_method() for r in sent] == ["GET"]
    assert (cfg.vocabulary, cfg.replacements) == ("new", {"a": "b"})
    assert config.Config.load().vocabulary == "new"
    assert cloud.load()["synced_at"] == 200


def test_sync_pushes_local_when_remote_is_not_newer(monkeypatch, no_config):
    licence(synced_at=200)
    cfg = config.Config(vocabulary="mine", replacements={"x": "y"})
    sent = stub(monkeypatch, (200, {"data": {"vocabulary": "theirs"}, "updated_at": 200}),
                (200, {"ok": True}))
    cloud.sync_now(cfg)
    put = sent[1]
    assert put.get_method() == "PUT" and put.full_url == "https://pipevoice.app/api/sync"
    body = json.loads(put.data)
    assert body["data"] == {"vocabulary": "mine", "replacements": {"x": "y"}}
    assert cfg.vocabulary == "mine"
    assert cloud.load()["synced_at"] == body["updated_at"] > 200


def test_sync_409_keeps_local_words_and_merges_next_time(monkeypatch, no_config):
    cfg = config.Config(vocabulary="old")
    synced(cfg, 200)
    cfg.vocabulary = "mine"
    theirs = {"data": {"vocabulary": "theirs", "replacements": {}}, "updated_at": 10 ** 15}
    stub(monkeypatch, (200, {"data": None, "updated_at": 0}), (409, {"error": "stale", **theirs}))
    cloud.sync_now(cfg)
    assert cfg.vocabulary == "mine" and cloud.load()["synced_at"] == 200
    sent = stub(monkeypatch, (200, theirs), (200, {"ok": True}))
    cloud.sync_now(cfg)
    assert json.loads(sent[1].data)["data"]["vocabulary"] == "mine, theirs"


def test_sync_apply_keeps_settings_saved_while_the_request_was_in_flight(monkeypatch):
    synced(config.Config(), 1)
    stale = config.Config(hotkey="f8")
    newer = config.Config(hotkey="f9")
    newer.save()
    stub(monkeypatch, (200, {"data": {"vocabulary": "v", "replacements": {}}, "updated_at": 5}))
    cloud.sync_now(stale)
    assert config.Config.load().hotkey == "f9"


@pytest.mark.parametrize("reply", [(401, {}), (503, {}), urllib.error.URLError("offline"),
                                   (200, ["junk"])])
def test_sync_failures_are_swallowed(monkeypatch, reply):
    licence(synced_at=1)
    cfg = config.Config(vocabulary="mine")
    stub(monkeypatch, reply)
    cloud.sync_now(cfg)
    assert cfg.vocabulary == "mine" and cloud.load()["synced_at"] == 1


def test_sync_does_nothing_without_a_licence(monkeypatch):
    sent = stub(monkeypatch)
    cloud.sync_now(config.Config())
    assert sent == []


def test_remove_during_sync_is_not_undone(monkeypatch):
    licence()

    def urlopen(req, timeout=None):
        cloud.clear()
        return _Resp(json.dumps({"data": None, "updated_at": 0}).encode())

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    cloud.sync_now(config.Config())
    assert not cloud.has_licence()


# --- brain rulings 2026-11-27 -------------------------------------------------

@pytest.mark.parametrize("env,stt,sync", [
    (None, "https://pipevoice.app/api/stt", "https://pipevoice.app/api/sync"),
    ("https://preview.example/api/stt", "https://preview.example/api/stt",
     "https://preview.example/api/sync"),
    ("https://stt.example/stt/api/stt", "https://stt.example/stt/api/stt",
     "https://stt.example/stt/api/sync")])
def test_one_override_variable_moves_stt_and_sync(monkeypatch, env, stt, sync):
    if env:
        monkeypatch.setenv("WISPRLITE_CLOUD_URL", env)
    assert (cloud.stt_url(), cloud.sync_url()) == (stt, sync)


def test_remove_resets_the_engine_and_frees_the_slot(monkeypatch):
    licence()
    config.Config(engine="cloud", hotkey="f9").save()
    sent = []

    def urlopen(req, timeout=None):
        sent.append(req)
        return _Resp(b"")  # 204: no body

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    state = cloud.remove()
    saved = config.Config.load()
    assert not cloud.has_licence()
    assert (saved.engine, saved.hotkey) == ("local", "f9")
    assert cloud.deactivate(state) is True
    assert sent[0].full_url == "https://api.polar.sh/v1/customer-portal/license-keys/deactivate"
    assert json.loads(sent[0].data) == {"key": KEY, "organization_id": cloud.ORG_ID,
                                        "activation_id": "a1"}
    assert sent[0].get_header("User-agent")


def test_remove_leaves_another_engine_alone():
    licence()
    config.Config(engine="local").save()
    cloud.remove()
    assert config.Config.load().engine == "local"


@pytest.mark.parametrize("reply", [(404, {}), urllib.error.URLError("offline")])
def test_deactivate_failure_is_swallowed(monkeypatch, reply):
    stub(monkeypatch, reply)
    assert cloud.deactivate({"key": KEY, "activation_id": "a1"}) is False


def test_deactivate_without_an_activation_makes_no_call(monkeypatch):
    sent = stub(monkeypatch)
    cloud.deactivate({})
    assert sent == []


def test_reactivating_the_same_key_uses_no_new_slot(monkeypatch):
    licence(synced_at=7)
    sent = stub(monkeypatch)
    assert cloud.activate(" " + KEY) == (True, "Active on this PC")
    assert sent == [] and cloud.load()["synced_at"] == 7


@pytest.mark.parametrize("state", [{"key": KEY}, {"key": "OTHER"}])
def test_activate_still_calls_polar_for_an_incomplete_or_different_licence(monkeypatch, state):
    cloud.save(state)
    sent = stub(monkeypatch, (200, {"id": "a2"}))
    assert cloud.activate(KEY)[0] and len(sent) == 1


def test_first_sync_merges_then_pushes_the_merge(monkeypatch):
    licence()
    config.Config(vocabulary="Convex, Polar", replacements={"teh": "the", "Gh": "GitHub"},
                  starter_vocab_seeded=True).save()
    cfg = config.Config.load()
    remote = {"vocabulary": "polar, Groq,, groq, Tailscale",
              "replacements": {"teh": "TEH", "gh": "remote", "k8": "k8s"}}
    sent = stub(monkeypatch, (200, {"data": remote, "updated_at": 500}), (200, {"ok": True}))
    cloud.sync_now(cfg)
    words = "Convex, Polar, Groq, Tailscale"
    # "gh" clashes with the local "Gh": word fixes ignore case, so only local stays.
    fixes = {"teh": "the", "Gh": "GitHub", "k8": "k8s"}
    body = json.loads(sent[1].data)
    assert body["data"] == {"vocabulary": words, "replacements": fixes}
    saved = config.Config.load()
    assert (saved.vocabulary, saved.replacements) == (words, fixes)
    assert cloud.load()["synced_at"] == body["updated_at"] > 500


def test_first_sync_push_is_newer_than_a_server_clock_that_runs_ahead(monkeypatch):
    licence()
    ahead = 10 ** 14
    sent = stub(monkeypatch, (200, {"data": {"vocabulary": "a", "replacements": {}},
                                    "updated_at": ahead}), (200, {"ok": True}))
    cloud.sync_now(config.Config())
    assert json.loads(sent[1].data)["updated_at"] == ahead + 1


@pytest.mark.parametrize("failure", [
    (409, {"error": "stale", "data": {"vocabulary": "theirs", "replacements": {}},
           "updated_at": 10 ** 15}),
    urllib.error.URLError("offline")])
def test_failed_first_push_keeps_local_words_and_merges_again_later(monkeypatch, failure):
    licence()
    config.Config(vocabulary="mine", starter_vocab_seeded=True).save()
    stub(monkeypatch, (200, {"data": {"vocabulary": "server", "replacements": {}},
                             "updated_at": 5}), failure)
    cloud.sync_now(config.Config.load())
    assert config.Config.load().vocabulary == "mine, server"
    assert "synced_at" not in cloud.load()


def test_later_syncs_stay_newer_wins(monkeypatch):
    cfg = config.Config(vocabulary="mine")
    synced(cfg, 100)
    stub(monkeypatch, (200, {"data": {"vocabulary": "server", "replacements": {}},
                             "updated_at": 200}))
    cloud.sync_now(cfg)
    assert cfg.vocabulary == "server"


def test_voices_editor_offers_cloud():
    from wisprlite import voices_editor

    assert ("cloud", "PipeVoice Cloud") in voices_editor.ENGINES


def test_tray_offers_cloud(monkeypatch):
    import sys
    import types

    from wisprlite.tray import Tray

    labels = []

    class Item:
        def __init__(self, label, *a, **k):
            labels.append(label)

    class Menu:
        SEPARATOR = None

        def __init__(self, *items):
            pass

    fake = types.ModuleType("pystray")
    fake.Menu, fake.MenuItem = Menu, Item
    fake.Icon = lambda *a: type("I", (), {"run_detached": lambda s: None})()
    monkeypatch.setitem(sys.modules, "pystray", fake)
    monkeypatch.setattr(Tray, "_state_image", lambda self, state: None)
    tray = Tray(types.SimpleNamespace())
    tray.start()
    assert tray.ok and "PipeVoice Cloud" in labels


# --- review round 1 -----------------------------------------------------------

def words(vocabulary, fixes=None):
    return {"vocabulary": vocabulary, "replacements": fixes or {}}


def first_push(monkeypatch, **cfg_fields):
    """A real first sync of this PC's words, saved to disk like the app's."""
    licence()
    config.Config(starter_vocab_seeded=True, **cfg_fields).save()
    stub(monkeypatch, (200, {"data": None, "updated_at": 0}), (200, {"ok": True}))
    cloud.sync_now(config.Config.load())
    return cloud.load()["synced_at"]


def edit_words(vocabulary, fixes=None):
    cfg = config.Config.load()
    cfg.vocabulary, cfg.replacements = vocabulary, fixes or {}
    cfg.save()


def test_offline_edit_survives_a_newer_remote(monkeypatch):
    at = first_push(monkeypatch, vocabulary="a", replacements={"x": "1"})
    edit_words("a, offline", {"x": "mine"})
    sent = stub(monkeypatch, (200, {"data": words("a, other", {"x": "theirs", "y": "2"}),
                                    "updated_at": at + 10}), (200, {"ok": True}))
    cloud.sync_now(config.Config.load())
    merged = words("a, offline, other", {"x": "mine", "y": "2"})
    assert json.loads(sent[1].data)["data"] == merged
    assert config.Config.load().vocabulary == merged["vocabulary"]
    assert config.Config.load().replacements == merged["replacements"]


def test_only_remote_changed_applies_it_including_deletions(monkeypatch):
    at = first_push(monkeypatch, vocabulary="a, b")
    sent = stub(monkeypatch, (200, {"data": words("a"), "updated_at": at + 10}))
    cloud.sync_now(config.Config.load())
    assert len(sent) == 1 and config.Config.load().vocabulary == "a"
    # ...and the applied words are the new baseline, not a local change.
    sent = stub(monkeypatch, (200, {"data": words("z"), "updated_at": at + 20}))
    cloud.sync_now(config.Config.load())
    assert len(sent) == 1 and config.Config.load().vocabulary == "z"


def test_only_local_changed_pushes_it_even_if_another_clock_ran_ahead(monkeypatch):
    first_push(monkeypatch, vocabulary="a, b")
    ahead = 10 ** 14
    cloud.save({**cloud.load(), "synced_at": ahead})
    edit_words("a")
    sent = stub(monkeypatch, (200, {"data": words("a, b"), "updated_at": ahead}),
                (200, {"ok": True}))
    cloud.sync_now(config.Config.load())
    body = json.loads(sent[1].data)
    assert body == {"data": words("a"), "updated_at": ahead + 1}


def test_nothing_changed_pushes_nothing(monkeypatch):
    # A no-op push would look "newer" to other PCs and merge deleted words back.
    at = first_push(monkeypatch, vocabulary="a")
    before = cloud.load()
    sent = stub(monkeypatch, (200, {"data": words("a"), "updated_at": at}))
    cloud.sync_now(config.Config.load())
    assert len(sent) == 1 and cloud.load() == before


def test_an_edit_saved_during_the_get_counts_as_a_local_change(monkeypatch):
    at = first_push(monkeypatch, vocabulary="a")
    stale = config.Config.load()
    sent = []

    def urlopen(req, timeout=None):
        sent.append(req)
        if len(sent) == 1:
            edit_words("a, during")
            return _Resp(json.dumps({"data": words("remote"), "updated_at": at + 10}).encode())
        return _Resp(b'{"ok": true}')

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    cloud.sync_now(stale)
    assert config.Config.load().vocabulary == "a, during, remote"


@pytest.fixture
def fake_local(monkeypatch):
    import sys
    import types

    module = types.ModuleType("wisprlite.engines.local_engine")

    class LocalEngine:
        name, streaming = "local", False

        def __init__(self, **kw):
            pass

    module.LocalEngine = LocalEngine
    monkeypatch.setitem(sys.modules, module.__name__, module)
    return LocalEngine


def bare_app(engine="cloud"):
    from wisprlite.app import App

    app = App.__new__(App)
    app.cfg, app._engines = config.Config(engine=engine), {}
    return app


def test_building_cloud_without_a_licence_gives_the_local_engine(fake_local, caplog):
    app = bare_app()
    with caplog.at_level("WARNING", logger="wisprlite"):
        engine = app._get_engine("cloud")
    assert isinstance(engine, fake_local)
    assert "no licence" in caplog.text.lower()
    assert app._get_engine("local") is engine  # one Whisper model, not two


@pytest.mark.parametrize("name", [None, "cloud"])  # the setting, and a Voice override
def test_the_engine_cache_follows_the_licence(fake_local, name):
    app = bare_app()
    assert isinstance(app._get_engine(name), fake_local)
    licence()  # activated while the app runs
    assert app._get_engine(name).name == "cloud"
    cloud.clear()  # removed while the cloud engine is cached
    assert isinstance(app._get_engine(name), fake_local)


def test_a_cloud_session_open_during_remove_uploads_nothing(monkeypatch):
    sent = stub(monkeypatch)
    with pytest.raises(RuntimeError, match="Cloud licence not valid"):
        transcribe()
    assert sent == []


def actions(sent):
    return [(r.full_url.rsplit("/", 1)[1], json.loads(r.data)["key"]) for r in sent]


def test_replacing_the_key_frees_the_old_slot_after_the_new_one_works(monkeypatch):
    cloud.save({"key": "OLD", "activation_id": "a0", "synced_at": 5})
    sent = stub(monkeypatch, (200, {"id": "a2"}), (200, None))
    assert cloud.activate(KEY) == (True, "Active on this PC")
    assert actions(sent) == [("activate", KEY), ("deactivate", "OLD")]
    assert json.loads(sent[1].data)["activation_id"] == "a0"
    assert cloud.load()["key"] == KEY and "synced_at" not in cloud.load()


def test_replacing_the_key_continues_when_freeing_fails(monkeypatch):
    cloud.save({"key": "OLD", "activation_id": "a0"})
    stub(monkeypatch, (200, {"id": "a2"}), urllib.error.URLError("x"))
    assert cloud.activate(KEY)[0] and cloud.load()["key"] == KEY


@pytest.mark.parametrize("reply", [(404, {}), (403, {}), urllib.error.URLError("x")])
def test_a_rejected_new_key_keeps_the_working_licence(monkeypatch, reply):
    old = {"key": "OLD", "activation_id": "a0"}
    cloud.save(old)
    sent = stub(monkeypatch, reply)
    assert not cloud.activate(KEY)[0]
    assert cloud.load() == old and actions(sent) == [("activate", KEY)]


# --- Free trial (trial.json, pvt_ credential, a fake local server) -----------

import http.server  # noqa: E402
import re  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402

PCM_10S = np.full(160_000, 0.1, dtype=np.float32)


class Fake:
    """A local HTTP server standing in for pipevoice.app. replies: [(code, body)]."""

    def __init__(self):
        self.replies, self.requests = [], []
        fake = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                size = int(self.headers.get("Content-Length") or 0)
                fake.requests.append((self.headers.get("Authorization"), self.rfile.read(size)))
                code, body = fake.replies.pop(0) if fake.replies else (200, {"text": "hi"})
                raw = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *a):
                pass

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_port}/api/stt"

    def ok(self, used, cap=1800, text="hi"):
        return (200, {"text": text, "used_seconds": used, "cap_seconds": cap, "trial": True})


@pytest.fixture
def server(monkeypatch):
    fake = Fake()
    monkeypatch.setenv("WISPRLITE_CLOUD_URL", fake.url)
    monkeypatch.setattr(cloud_engine, "_trial_blocked_until", 0.0)
    yield fake
    fake.httpd.shutdown()
    fake.httpd.server_close()


ID_RE = re.compile(r"^pvt_[0-9a-f]{32}$")


def test_start_trial_twice_gives_one_id_and_makes_no_request(server):
    first = cloud.start_trial()
    assert ID_RE.match(first["id"]) and cloud.start_trial()["id"] == first["id"]
    assert (first["used"], first["cap"], first["ended"]) == (0, 1800, False)
    assert server.requests == []


@pytest.mark.parametrize("raw", ["", "{", "[]", '{"id": "pvt_xyz"}', '{"id": 5}',
                                 '{"id": "PVT_' + "A" * 32 + '"}'])
def test_a_broken_trial_file_counts_as_no_trial(isolated, raw):
    (isolated / "trial.json").write_text(raw, encoding="utf-8")
    assert cloud.load_trial() == {} and cloud.credential() == ""


def test_non_number_used_and_cap_count_as_zero_and_1800(isolated):
    (isolated / "trial.json").write_text(json.dumps({"id": "pvt_" + "a" * 32, "used": "x", "cap": None}))
    assert cloud.load_trial()["used"] == 0 and cloud.load_trial()["cap"] == 1800


def test_licence_changes_and_word_sync_never_touch_the_trial_file(monkeypatch, isolated):
    cloud.start_trial()
    before = (isolated / "trial.json").read_bytes()
    assert not cloud.has_licence() and cloud.has_access()
    sent = stub(monkeypatch)
    cloud.sync_now(config.Config())
    assert sent == []  # a trial never syncs
    stub(monkeypatch, (200, {"id": "act1"}), (204, None))
    assert cloud.activate("KEY-1")[0]
    stub(monkeypatch, (204, None))
    cloud.remove()
    cloud.clear()
    assert (isolated / "trial.json").read_bytes() == before


def test_the_paid_key_wins_and_a_bad_paid_key_never_uses_the_trial(server):
    cloud.start_trial()
    licence()
    server.replies += [(200, {"text": "paid"}), (401, {"error": "invalid_licence"})]
    assert transcribe() == "paid"
    assert server.requests[0][0] == "Bearer " + KEY
    with pytest.raises(RuntimeError, match="Cloud licence not valid"):
        transcribe()
    assert [r[0] for r in server.requests] == ["Bearer " + KEY] * 2
    assert not cloud.load_trial()["ended"]


def test_200_saves_used_and_cap_and_200_at_the_cap_ends_the_trial(server):
    t = cloud.start_trial()
    server.replies += [server.ok(10, 20), server.ok(20, 20, "last words")]
    assert transcribe() == "hi"
    assert server.requests[0][0] == "Bearer " + t["id"]
    assert (cloud.load_trial()["used"], cloud.load_trial()["cap"]) == (10, 20)
    assert not cloud.load_trial()["ended"]
    assert transcribe() == "last words"  # the text still comes back
    assert cloud.load_trial()["ended"] and cloud.credential() == ""


@pytest.mark.parametrize("body", [{"text": "x", "trial": True},
                                  {"text": "x", "trial": True, "used_seconds": -1, "cap_seconds": 5},
                                  {"text": "x", "trial": True, "used_seconds": "a", "cap_seconds": 5}])
def test_a_trial_reply_without_good_numbers_saves_nothing(server, body, isolated):
    cloud.start_trial()
    before = (isolated / "trial.json").read_bytes()
    server.replies.append((200, body))
    assert transcribe() == "x"
    assert (isolated / "trial.json").read_bytes() == before


def test_trial_402_ends_it_and_the_same_audio_goes_to_local(server):
    cloud.start_trial()
    server.replies.append((402, {"error": "trial_used", "used_seconds": 1800, "cap_seconds": 1800}))
    app, got = fallback_app()
    audio = np.zeros(1600, dtype=np.float32)
    with pytest.raises(RuntimeError) as err:
        transcribe(audio)
    assert str(err.value) == "Free Cloud minutes used" and "monthly" not in str(err.value)
    assert cloud.load_trial()["ended"] and cloud.load_trial()["used"] == 1800
    assert app._fallback(audio, err.value) == "local text" and got == [audio]


def test_a_paid_402_still_says_monthly_limit_even_with_a_trial_body(server):
    licence()
    server.replies.append((402, {"error": "trial_used"}))
    with pytest.raises(RuntimeError, match="Cloud monthly limit reached"):
        transcribe()


def test_403_blocks_trial_clips_for_an_hour_and_does_not_end_the_trial(server, monkeypatch):
    cloud.start_trial()
    server.replies.append((403, {"error": "trial_unavailable"}))
    with pytest.raises(RuntimeError, match="not available right now"):
        transcribe()
    with pytest.raises(RuntimeError, match="not available right now"):
        transcribe()
    assert len(server.requests) == 1 and not cloud.load_trial()["ended"]
    now = time.monotonic()
    monkeypatch.setattr(cloud_engine.time, "monotonic", lambda: now + 3601)
    assert transcribe() == "hi" and len(server.requests) == 2


def test_busy_does_not_end_the_trial_and_the_next_clip_is_sent(server):
    cloud.start_trial()
    server.replies.append((503, {"error": "trial_busy"}))
    with pytest.raises(RuntimeError, match="The free trial is busy"):
        transcribe()
    assert not cloud.load_trial()["ended"] and transcribe() == "hi"
    assert len(server.requests) == 2


@pytest.mark.parametrize("code, body", [(401, {}), (413, {}), (503, {"error": "upstream_failed"}),
                                        (403, "not json")])
def test_other_trial_errors_use_todays_messages(server, code, body):
    cloud.start_trial()
    server.replies.append((code, body))
    want = {401: "Cloud licence not valid", 413: "Clip too long for Cloud"}.get(code, "Cloud unavailable")
    with pytest.raises(RuntimeError, match=want):
        transcribe()


def fallback_app(engine="cloud"):
    """An App whose local engine records the audio it was given."""
    from wisprlite.app import App

    got = []

    class Local:
        def start_session(self, on_partial=None):
            return type("S", (), {"finish": lambda s, audio: (got.append(audio), "local text")[1]})()

    app = App.__new__(App)
    app.cfg, app._active = config.Config(engine=engine), {}
    states = []
    app.overlay = type("O", (), {"set_state": lambda s, *a: states.append(a), "set_text": None})()
    app._get_engine = lambda name=None: Local()
    app.states = states
    return app, got


def test_a_limit_between_two_parts_sends_the_whole_clip_to_local(server):
    cloud.start_trial()
    server.replies.append(server.ok(1800, 1800, "part one"))
    audio = np.full(2_200_000, 0.1, dtype=np.float32)  # two parts
    app, got = fallback_app()
    with pytest.raises(RuntimeError) as err:
        transcribe(audio)
    assert str(err.value) == "Free Cloud minutes used" and len(server.requests) == 1
    assert app._fallback(audio, err.value) == "local text"
    assert got[0] is audio  # the whole clip, not part two


def test_a_trial_that_ends_with_no_trial_file_says_licence_not_valid(server):
    with pytest.raises(RuntimeError, match="Cloud licence not valid"):
        transcribe()
    assert server.requests == []


# --- _trial_notices, _fallback texts, screen 8 --------------------------------

def notice_app(engine="cloud"):
    from wisprlite.app import App

    app = App.__new__(App)
    app.cfg, app._engines = config.Config(engine=engine), {}
    app._clip_engine = engine
    app.notes, app.warm = [], []
    app._notify = lambda msg: app.notes.append(msg) or True
    app.tray = type("T", (), {"update": lambda s: None})()
    app._get_engine = lambda name=None: (app.warm.append(name), app._engines.update({name: 1}))
    return app


def set_trial(**fields):
    t = cloud.start_trial()
    cloud.update_trial(t["id"], **fields)
    return t


def test_the_end_moves_the_engine_to_local_keeps_other_edits_and_says_so_once(isolated):
    set_trial(used=1800, ended=True)
    config.Config(engine="cloud", hotkey="f9").save()
    app = notice_app()
    app.cfg.hotkey = "unsaved-in-memory"
    app._trial_notices(app._clip_engine)
    assert config.Config.load().engine == "local" and app.cfg.engine == "local"
    assert config.Config.load().hotkey == "f9"
    assert len(app.notes) == 1 and "free Cloud minutes are used" in app.notes[0]
    again = notice_app("local")  # a restart
    again._trial_notices(again._clip_engine)
    assert again.notes == []


def test_a_voice_that_used_cloud_still_gets_the_end_message(isolated):
    set_trial(used=1800, ended=True)
    app = notice_app("local")
    app._trial_notices(app._clip_engine)
    assert len(app.notes) == 1 and config.Config.load().engine == "cloud"  # engine left alone


def test_five_minute_message_once_with_real_minutes_and_never_after_the_end(isolated):
    set_trial(used=1500)
    app = notice_app()
    app._trial_notices(app._clip_engine)
    app._trial_notices(app._clip_engine)
    assert app.notes == ["5 free Cloud minutes left. To keep Cloud, right-click PipeVoice by the "
                         "clock → Get PipeVoice Cloud…"]
    cloud.update_trial(cloud.load_trial()["id"], used=1740, warned=False)
    app = notice_app()
    app._trial_notices(app._clip_engine)
    assert app.notes[0].startswith("1 free Cloud minute left. ")
    cloud.update_trial(cloud.load_trial()["id"], used=1800, ended=True, warned=False)
    app = notice_app()
    app._trial_notices(app._clip_engine)
    assert len(app.notes) == 1 and "are used" in app.notes[0]  # steps 2 and 3: only the end speaks


def test_the_local_model_warms_once_per_run_from_ten_minutes_before_the_end(isolated):
    set_trial(used=1000)
    app = notice_app()
    app._trial_notices(app._clip_engine)
    assert app.warm == []
    cloud.update_trial(cloud.load_trial()["id"], used=1200)
    app._trial_notices(app._clip_engine)
    app._trial_notices(app._clip_engine)
    for _ in range(50):
        if app.warm:
            break
        time.sleep(0.02)
    assert app.warm == ["local"]


def test_trial_notices_do_nothing_with_a_licence_or_without_a_trial(isolated):
    app = notice_app()
    app._trial_notices(app._clip_engine)  # no trial
    set_trial(used=1800, ended=True)
    licence()
    app._trial_notices(app._clip_engine)
    assert app.notes == [] and config.Config.load().engine != "local"


def test_a_cloud_clip_gets_its_local_retry_after_go_back_to_free_mode():
    app, got = fallback_app()
    app._clip_engine = "cloud"
    app.cfg.engine = "local"  # pressed in Settings while the clip was on its way
    assert app._fallback(np.zeros(4), RuntimeError("Cloud unavailable")) == "local text"
    assert len(got) == 1


@pytest.mark.parametrize("paid", [False, True])
def test_the_end_never_overwrites_a_choice_made_in_settings(isolated, monkeypatch, paid):
    set_trial(used=1800, ended=True)
    app = notice_app("cloud")  # this process has not reloaded yet
    config.Config(engine="cloud" if paid else "groq").save()
    if paid:  # the key lands between the first check and the save
        answers = iter([False, True])
        monkeypatch.setattr(cloud, "has_licence", lambda: next(answers, True))
    app._trial_notices(app._clip_engine)
    assert config.Config.load().engine == ("cloud" if paid else "groq")


def test_messages_do_not_repeat_when_trial_json_cannot_be_written(isolated, monkeypatch):
    set_trial(used=1500)
    monkeypatch.setattr(cloud, "_save_trial", lambda state: (_ for _ in ()).throw(OSError()))
    app = notice_app()
    for _ in range(3):
        app._trial_notices(app._clip_engine)
    assert len(app.notes) == 1
    ended = {**cloud.load_trial(), "used": 1800, "ended": True}
    monkeypatch.setattr(cloud, "load_trial", lambda: dict(ended))
    for _ in range(3):
        app._trial_notices(app._clip_engine)
    assert len(app.notes) == 2


def test_the_end_message_does_not_claim_free_mode_to_a_groq_user(isolated):
    set_trial(used=1800, ended=True)  # only a Voice used Cloud
    config.Config(engine="groq").save()
    app = notice_app("groq")
    app._trial_notices(app._clip_engine)
    assert len(app.notes) == 1 and "Free mode" not in app.notes[0]


def test_someone_who_left_cloud_gets_no_model_load_and_no_warning(isolated):
    set_trial(used=1600)
    app = notice_app("deepgram")
    app._trial_notices(app._clip_engine)
    time.sleep(0.1)
    assert app.warm == [] and app.notes == []


def test_fallback_texts(monkeypatch):
    from wisprlite.engines import local_engine

    app, _ = fallback_app()
    app.cfg.local_model_size = "base.en"
    monkeypatch.setattr(local_engine, "model_on_disk", lambda size: False)
    app._fallback(np.zeros(4), RuntimeError("x"))
    assert app.states[-1][1] == "Downloading Free mode, a minute or two…"
    monkeypatch.setattr(local_engine, "model_on_disk", lambda size: True)
    seq = [("The free trial is not available right now", "Free trial unavailable. Using Free mode."),
           ("The free trial is not available right now", "Cloud failed. Using Free mode on this PC…"),
           ("The free trial is busy", "Free trial is busy. Using Free mode."),
           ("The free trial is busy", "Cloud failed. Using Free mode on this PC…"),
           ("Cloud unavailable", "Cloud failed. Using Free mode on this PC…")]
    for err, want in seq:
        app._fallback(np.zeros(4), RuntimeError(err))
        assert app.states[-1][1] == want
    from wisprlite.overlay import WIN_W, Overlay
    for _, text in app.states:  # the bar drops the START of a long line
        assert Overlay._fit(text, WIN_W - 68) == text
    deepgram, _ = fallback_app("deepgram")
    deepgram._fallback(np.zeros(4), RuntimeError("The free trial is busy"))
    assert deepgram.states[-1][1] == "Cloud failed — using local…"


def test_model_on_disk_never_downloads_and_says_no_on_any_error(tmp_path):
    from wisprlite.engines.local_engine import model_on_disk

    assert model_on_disk(str(tmp_path)) is True  # an existing folder
    assert model_on_disk("no-such-model-xyz") is False


def announce(monkeypatch, action, remind=False):
    from wisprlite import app as app_mod, updater, welcome

    app = notice_app()
    opened = []
    app.open_settings = lambda **kw: opened.append(kw) or True
    app.cfg.last_version = "2.53.4"
    monkeypatch.setattr(updater, "take_pending", lambda ver: action == "about")
    monkeypatch.setattr(app_mod, "_after_update", lambda pending, changed: action)
    monkeypatch.setattr(welcome, "unfinished_signup", remind)
    app._announce_update("2.54.0")
    return app, opened


def test_screen_8_opens_settings_once_after_the_end(monkeypatch, isolated):
    set_trial(used=1800, ended=True)
    app, opened = announce(monkeypatch, "toast")
    assert opened == [{"tab": "Settings", "select": "cloud"}]
    assert cloud.load_trial()["end_shown"]
    _, opened = announce(monkeypatch, "toast")
    assert opened == []


def test_screen_8_waits_when_about_opened_and_skips_with_a_licence(monkeypatch, isolated):
    set_trial(used=1800, ended=True)
    _, opened = announce(monkeypatch, "about")
    assert opened == [{"tab": "About"}] and not cloud.load_trial()["end_shown"]
    licence()
    _, opened = announce(monkeypatch, "toast")
    assert opened == []


def test_screen_8_replaces_the_signup_reminder_and_a_live_trial_opens_nothing(monkeypatch, isolated):
    set_trial(used=100)
    _, opened = announce(monkeypatch, "toast")
    assert opened == []
    cloud.update_trial(cloud.load_trial()["id"], used=1800, ended=True)
    app, opened = announce(monkeypatch, "toast", remind=True)
    assert opened == [{"tab": "Settings", "select": "cloud"}] and app.notes == []


# --- end to end: a 20 s cap, three 10 s clips, the real _finish ----------------

def test_three_clips_on_a_twenty_second_cap_go_cloud_cloud_local(server, monkeypatch, isolated):
    import types
    from unittest import mock

    from wisprlite import app as app_mod

    cloud.start_trial()
    config.Config(engine="cloud", min_seconds=0.1).save()
    server.replies += [server.ok(10, 20, "one"), server.ok(20, 20, "two")]
    app = notice_app()
    app.cfg = config.Config.load()
    app._engines = {}
    app._pending_agent_listen, app._active, app._fg_ctx = None, {}, {}
    app._clipboard_only, app._polish_error = False, None
    app.recorder = types.SimpleNamespace(device=None)
    app.overlay, app._set_icon, app._release = mock.Mock(), mock.Mock(), mock.Mock()
    app._beep = lambda *a: None
    app._polish = lambda t: t
    typed, order = [], []
    app._deliver = lambda text, *a: (typed.append(text), order.append("text"), True)[2]
    app._notify = lambda msg: order.append("note") or True
    app._eff = lambda key: {"output_mode": "paste", "auto_enter": False}[key]
    from wisprlite import foreground
    monkeypatch.setattr(foreground, "is_no_text_target", lambda ctx: False)

    class Local:
        streaming = False

        def start_session(self, on_partial=None):
            return type("S", (), {"finish": lambda s, audio: "three"})()

    real = app_mod.App._get_engine

    def get_engine(name=None):
        return Local() if (name or app.cfg.engine) == "local" else real(app, name)

    app._get_engine = get_engine
    for _ in range(3):
        app._session = app._get_engine().start_session()
        app_mod.App._finish(app, PCM_10S, 10.0)
    assert typed == ["one", "two", "three"]
    assert len(server.requests) == 2  # the third clip never left the PC
    # the 5-minute warning fires on clip 1 (cap 20 s), the end message on clip 2
    assert order == ["text", "note", "text", "note", "text"]  # words first, message after
    assert config.Config.load().engine == "local"


# --- round 2: the gate where audio leaves, a failed read is never a save ------

def _locked(monkeypatch, target):
    """Reading `target` raises PermissionError, whatever else happens."""
    from pathlib import Path
    real = Path.read_text

    def read_text(self, *a, **k):
        if self == target:
            raise PermissionError("locked")
        return real(self, *a, **k)

    monkeypatch.setattr(Path, "read_text", read_text)


def _route(session, engine="cloud", voices=(), profiles=()):
    return session.route(SimpleNamespace(engine=engine, voices=list(voices), profiles=list(profiles)))


def _bare_app(app_mod, monkeypatch, engine="cloud"):
    import threading
    import types
    from unittest import mock

    app = notice_app(engine)
    app.cfg = config.Config.load()
    app._busy, app._armed_voice, app._active, app._fg_ctx = threading.Lock(), None, {}, {}
    app._meeting_active = False
    app._pending_agent_listen, app._clipboard_only, app._polish_error = None, False, None
    app.recorder = mock.Mock(level=0.0)
    app.recorder.stop.return_value = PCM_10S
    app.overlay, app._set_icon = mock.Mock(), mock.Mock()
    app._beep = lambda *a: None
    app._get_engine = lambda name=None: cloud_engine.CloudEngine()
    return app


def _local_recorder(app):
    """Make app._fallback's local engine record the audio it is given."""
    got = []

    class Local:
        streaming = False

        def start_session(self, on_partial=None):
            return type("S", (), {"finish": lambda s, audio: (got.append(audio), "local text")[1]})()

    real = app._get_engine
    app._get_engine = lambda name=None: Local() if name == "local" else real(name)
    return got


def test_on_start_marks_the_session_and_a_clip_after_the_engine_changed_on_disk_uploads_nothing(
        server, monkeypatch):
    from wisprlite import app as app_mod
    from wisprlite import profiles

    cloud.start_trial()
    config.Config(engine="cloud").save()
    app = _bare_app(app_mod, monkeypatch)
    got = _local_recorder(app)
    monkeypatch.setattr(profiles, "resolve", lambda cfg, ctx: {})
    app_mod.App._on_start(app)
    assert _route(app._session) == "cloud"   # no Voice or profile: the main engine
    config.Config(engine="local").save()  # Settings in another process, while recording
    audio = np.full(16_000, 0.1, dtype=np.float32)
    with pytest.raises(RuntimeError) as err:
        app._session.finish(audio)
    assert str(err.value) == "Cloud is off" and server.requests == []
    assert app._fallback(audio, err.value) == "local text" and got[0] is audio
    app._active = {"engine": "cloud"}  # a profile that names Cloud
    monkeypatch.setattr(profiles, "resolve", lambda cfg, ctx: {"engine": "cloud"})
    app._busy.release()
    app_mod.App._on_start(app)
    assert app._session.route(SimpleNamespace(engine="local", voices=[], profiles=[])) == "cloud"


def test_hands_free_clip_after_the_engine_changed_on_disk_uploads_nothing(server, monkeypatch):
    from wisprlite import app as app_mod, vad

    cloud.start_trial()
    config.Config(engine="cloud").save()
    app = _bare_app(app_mod, monkeypatch)
    got = _local_recorder(app)
    app._polish = lambda t: t

    class Endpoint:
        heard_speech = True

        def __init__(self, silence_ms=0):
            pass

        def feed(self, level):
            config.Config(engine="local").save()  # changed while listening
            return True

    monkeypatch.setattr(vad, "SilenceEndpointer", Endpoint)
    out = app_mod.App._agent_listen_hands_free(app, timeout=5)
    assert out == {"status": "ok", "text": "local text"}
    assert server.requests == [] and got[0] is PCM_10S


def test_a_two_part_clip_with_the_engine_changed_between_the_parts_uploads_one_part(server, monkeypatch):
    cloud.start_trial()
    config.Config(engine="cloud").save()
    server.replies.append(server.ok(10, 1800, "part one"))
    real, calls = cloud.allowed_now, []

    def flip(override):
        calls.append(override)
        answer = real(override)
        config.Config(engine="local").save()  # after the first part's check
        return answer

    monkeypatch.setattr(cloud, "allowed_now", flip)
    audio = np.full(2_200_000, 0.1, dtype=np.float32)  # two parts
    app, got = fallback_app()
    with pytest.raises(RuntimeError) as err:
        transcribe(audio)
    assert str(err.value) == "Cloud is off" and len(server.requests) == 1
    assert app._fallback(audio, err.value) == "local text" and got[0] is audio


def test_a_paid_session_never_moves_to_the_trial_when_the_licence_is_removed(server):
    cloud.start_trial()
    licence()
    session = cloud_engine.CloudEngine().start_session()
    cloud.clear()  # Remove in Settings, mid-clip
    with pytest.raises(RuntimeError, match="Cloud licence not valid"):
        session.finish(np.full(16_000, 0.1, dtype=np.float32))
    assert server.requests == []


def test_a_voice_that_names_cloud_uploads_and_a_main_engine_clip_does_not(server):
    cloud.start_trial()
    config.Config(engine="local", voices=[{"name": "V", "engine": "cloud"}]).save()
    audio = np.full(16_000, 0.1, dtype=np.float32)
    voice = cloud_engine.CloudEngine().start_session()
    voice.route = lambda c: next(v["engine"] for v in c.voices if v["name"] == "V")
    assert voice.finish(audio) == "hi" and len(server.requests) == 1
    main = cloud_engine.CloudEngine().start_session()
    with pytest.raises(RuntimeError, match="Cloud is off"):
        main.finish(audio)
    assert len(server.requests) == 1


def test_a_locked_config_uploads_nothing_and_so_does_a_missing_one(server, monkeypatch, isolated):
    cloud.start_trial()
    audio = np.full(16_000, 0.1, dtype=np.float32)
    config.CONFIG_PATH.unlink()
    with pytest.raises(RuntimeError, match="Cloud is off"):
        transcribe(audio)
    assert server.requests == []
    config.Config(engine="cloud").save()
    assert transcribe(audio) == "hi" and len(server.requests) == 1
    _locked(monkeypatch, config.CONFIG_PATH)
    app, got = fallback_app()
    with pytest.raises(RuntimeError, match="Cloud is off") as err:
        transcribe(audio)
    assert len(server.requests) == 1
    assert app._fallback(audio, err.value) == "local text"


def test_routing_reads_every_shape_and_never_writes(isolated):
    path = isolated / "config.json"

    def route(data):
        path.write_text(json.dumps(data), encoding="utf-8")
        before = path.read_bytes()
        out = cloud.routing()
        assert path.read_bytes() == before
        return out

    assert route({"engine": "cloud"}) == (True, False)
    assert route({"engine": "local", "voices": None, "profiles": None}) == (False, False)
    assert route({"voices": [None, 3, {"engine": "cloud"}]}) == (False, True)
    assert route({"profiles": [None, {"overrides": {"engine": "cloud"}}]}) == (False, True)
    assert route({"profiles": [{"overrides": None}, {"engine": "cloud"}]}) == (False, True)
    assert route({"voices": "cloud", "profiles": {"engine": "cloud"}}) == (False, False)
    path.write_text("{", encoding="utf-8")
    with pytest.raises(ValueError):
        cloud.routing()
    path.unlink()
    with pytest.raises(FileNotFoundError):
        cloud.routing()


def test_a_config_that_cannot_be_read_is_never_saved_over(isolated, monkeypatch):
    path = config.CONFIG_PATH
    path.write_text(json.dumps({"engine": "groq", "hotkey": "f9"}), encoding="utf-8")
    before = path.read_bytes()
    _locked(monkeypatch, path)
    cfg = config.Config.load()
    assert cfg._read_failed and cfg.save() is False
    assert "_read_failed" not in json.dumps(__import__("dataclasses").asdict(cfg))
    assert path.read_bytes() == before
    from wisprlite import app as app_mod

    app = notice_app("groq")
    app.cfg = old = config.Config(engine="groq")
    assert app_mod.App._reload_config(app) is False and app.cfg is old


def test_the_watcher_tries_a_locked_reload_again(isolated, monkeypatch):
    import os
    import threading
    import types
    from unittest import mock

    from wisprlite import app as app_mod

    config.Config().save()
    app = app_mod.App.__new__(app_mod.App)
    app._stop, app._meeting_active, app.tray = threading.Event(), False, mock.Mock()
    answers = iter([False, True])
    seen = []

    def reload():
        seen.append(1)
        ok = next(answers)
        if ok:
            app._stop.set()
        return ok

    app._reload_config = reload
    ticks = []

    def sleep(_):
        ticks.append(1)
        if len(ticks) == 1:
            st = config.CONFIG_PATH.stat()
            os.utime(config.CONFIG_PATH, (st.st_atime + 5, st.st_mtime + 5))
        assert len(ticks) < 20

    monkeypatch.setattr(app_mod.time, "sleep", sleep)
    app_mod.App._watch_config(app)
    assert len(seen) == 2  # the False poll did not mark the change as seen


def test_start_trial_with_a_locked_file_raises_and_changes_nothing(isolated, monkeypatch):
    path = isolated / "trial.json"
    path.write_bytes(b'{"id": "pvt_' + b"a" * 32 + b'", "used": 5}')
    before = path.read_bytes()
    _locked(monkeypatch, path)
    with pytest.raises(OSError):
        cloud.start_trial()
    assert path.read_bytes() == before and not list(isolated.glob("trial.json.*"))


def test_two_processes_starting_together_end_with_one_trial_id(tmp_path):
    import subprocess
    import sys
    import time

    code = ("import sys,time,pathlib;sys.path.insert(0,sys.argv[2]);"
            "from wisprlite import config,cloud;p=pathlib.Path(sys.argv[1]);"
            "config.config_dir=lambda:p;"
            "time.sleep(max(0,float(sys.argv[3])-time.time()));"
            "print(cloud.start_trial()['id'])")
    root = str(__import__("pathlib").Path(__file__).resolve().parent.parent)
    at = str(time.time() + 3)
    procs = [subprocess.Popen([sys.executable, "-I", "-c", code, str(tmp_path), root, at],
                              stdout=subprocess.PIPE, text=True) for _ in range(2)]
    ids = [p.communicate(timeout=60)[0].strip() for p in procs]
    assert ids[0] == ids[1] and ID_RE.match(ids[0])
    assert cloud.load_trial()["id"] == ids[0]


@pytest.mark.parametrize("bad", ["Infinity", "NaN", "1" + "0" * 400, "-1", "true"])
def test_a_trial_file_with_a_number_that_fails_the_check_still_gives_usable_minutes(isolated, bad):
    (isolated / "trial.json").write_text(
        '{"id": "pvt_' + "b" * 32 + '", "used": ' + bad + ', "cap": ' + bad + '}', encoding="utf-8")
    trial = cloud.load_trial()
    assert (trial["used"], trial["cap"]) == (0, 1800)
    assert cloud.trial_minutes(trial) == (0, 30)
    assert cloud.start_trial()["id"] == "pvt_" + "b" * 32


def test_the_next_clip_does_not_hide_the_first_clips_warning(isolated):
    set_trial(used=1500)
    app = notice_app("cloud")
    app._clip_engine = "local"  # the next clip already started
    app._trial_notices("cloud")
    assert len(app.notes) == 1 and "free Cloud minutes left" in app.notes[0]


def test_an_undelivered_notice_is_tried_again_after_the_next_clip(isolated):
    set_trial(used=1500)
    app = notice_app()
    sent = []
    app._notify = lambda msg: sent.append(msg) and False  # no tray
    app._trial_notices("cloud")
    assert len(sent) == 1 and not cloud.load_trial()["warned"]
    app._notify = lambda msg: sent.append(msg) or True
    app._trial_notices("cloud")
    app._trial_notices("cloud")
    assert len(sent) == 2 and cloud.load_trial()["warned"]


def test_end_shown_waits_until_settings_really_opened(monkeypatch, isolated):
    set_trial(used=1800, ended=True)
    from wisprlite import app as app_mod, updater, welcome

    app = notice_app()
    app.open_settings = lambda **kw: False
    app.cfg.last_version = "2.53.4"
    monkeypatch.setattr(updater, "take_pending", lambda ver: False)
    monkeypatch.setattr(app_mod, "_after_update", lambda pending, changed: "toast")
    monkeypatch.setattr(welcome, "unfinished_signup", True)
    app._announce_update("2.54.0")
    assert not cloud.load_trial()["end_shown"]
    assert len(app.notes) == 1  # the reminder was not swallowed by a card that never opened


def test_the_end_of_the_trial_warms_local_and_a_failed_warm_up_is_tried_again(isolated):
    set_trial(used=1800, ended=True)
    config.Config(engine="cloud").save()
    app = notice_app()
    app._trial_notices("cloud")
    for _ in range(100):
        if app.warm:
            break
        time.sleep(0.02)
    assert app.warm and app.cfg.engine == "local"


def test_a_failed_warm_up_is_tried_again_after_the_next_clip(isolated):
    set_trial(used=1300)
    app2 = notice_app()
    tries = []

    def get_engine(name=None):
        tries.append(name)
        if len(tries) == 1:
            raise OSError("download failed")
        app2._engines["local"] = 1

    app2._get_engine = get_engine
    for _ in range(3):
        app2._trial_notices("cloud")
        for _ in range(100):
            if not app2._local_warming:
                break
            time.sleep(0.02)
    assert tries == ["local", "local"]


def test_save_returns_whether_it_wrote(isolated, monkeypatch):
    assert config.Config().save() is True
    _locked(monkeypatch, config.CONFIG_PATH)   # unreadable file: nothing is written
    assert config.Config().save() is False


def test_a_lock_after_the_first_read_never_replaces_a_valid_trial(isolated, monkeypatch):
    """start_trial reads the file once per try: a second, failing read is not "damaged"."""
    path = isolated / "trial.json"
    path.write_bytes(b'{"id": "pvt_' + b"a" * 32 + b'", "used": 5}')
    monkeypatch.setattr(cloud, "load_trial", lambda: {})  # every other read fails
    assert cloud.start_trial()["id"] == "pvt_" + "a" * 32


def test_an_app_started_on_a_locked_config_reads_it_when_it_can(monkeypatch):
    from wisprlite.app import App

    app = object.__new__(App)
    app.cfg, app._meeting_active, polls = config.Config(), False, []
    app.cfg._read_failed = True
    config.Config().save()
    app.tray = type("T", (), {"update": lambda self: None})()
    app._stop = type("S", (), {"is_set": lambda self: len(polls) >= 3})()
    monkeypatch.setattr("time.sleep", lambda s: polls.append(s))
    seen = []
    app._reload_config = lambda: (seen.append(1), setattr(app, "cfg", config.Config()), True)[-1]
    app._watch_config()
    assert seen == [1]


@pytest.mark.parametrize("fault", ["read", "write"])
def test_remove_keeps_the_licence_when_cloud_cannot_be_turned_off(monkeypatch, fault):
    config.Config(engine="cloud").save()
    licence()
    cloud.start_trial()
    if fault == "read":
        monkeypatch.setattr(config.Config, "_read_failed", True)
    else:
        monkeypatch.setattr(config.Config, "save", lambda self, *a: False)
    with pytest.raises(OSError):
        cloud.remove()
    assert cloud.has_licence() and not cloud.credential().startswith("pvt_")
