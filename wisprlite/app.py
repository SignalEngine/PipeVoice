"""Pipevoice application: wires hotkey -> record -> transcribe -> type, plus the
tray icon and the live overlay. State machine: idle -> recording -> transcribing.
"""

from __future__ import annotations

import logging
import sys
import threading
import time
from pathlib import Path

from . import autostart, config
from .audio import Recorder
from .hotkey import HotkeyManager
from .meeting import MeetingRecorder, meetings_dir
from .overlay import Overlay
from .tray import Tray
from .typer import apply_replacements, copy_clipboard, type_text

log = logging.getLogger("wisprlite")

_WELCOMED = False  # main() showed the update welcome: no star nudge this launch


def _after_update(pending: bool, changed: bool) -> str | None:
    """What a launch opens after an update: "about", "toast" or nothing.
    About opens after the update welcome too (James, 30 Nov: Done must open the window)."""
    if pending:
        return "about"
    return "toast" if pending or changed else None

try:
    import winsound  # Windows audio cues
except Exception:
    winsound = None


class ScreenrecUI:
    """The pill's phase, shared between the finish thread and the Tk thread.

    Kept out of App because both threads touch it every frame: one lock and one
    dict beats sprinkling attributes that are read mid-write.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state = {"phase": "recording"}
        self._name_event = threading.Event()
        self._name = ""

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self._state)

    def update(self, **fields) -> None:
        with self._lock:
            self._state.update(fields)

    def clear(self) -> None:
        with self._lock:
            self._state = {"phase": "recording"}

    def expect_name(self, default: str) -> threading.Event:
        with self._lock:
            self._name = ""
            self._name_event.clear()
            self._state.update(phase="naming", name=default)
        return self._name_event

    def answer_name(self, typed: str) -> None:
        with self._lock:
            self._name = (typed or "").strip()
            # Phase only. The status line belongs to whoever is doing the work,
            # and setting one here flashed a string nobody owned for a frame.
            self._state.update(phase="working")
        self._name_event.set()

    def abandon_name(self) -> None:
        """Nobody answered. Drop the field so a very late Save cannot strand a
        name that the finished recording will never see."""
        with self._lock:
            self._name = ""
            self._state.update(phase="working")
        self._name_event.set()

    def take_name(self) -> str:
        with self._lock:
            name, self._name = self._name, ""
            return name


# The after-call pill's second line: what the primary button will do.
AFTER_CALL_PROMPT = "Answer their questions from your docs?"

class App:
    def __init__(self) -> None:
        self.cfg = config.Config.load()
        self.paused = False
        self._meeting = MeetingRecorder(
            device=config.device_arg(self.cfg),
            max_minutes=self.cfg.meeting_max_minutes,
            retention_sessions=self.cfg.meeting_retention_sessions,
            bookmark_acoustic=self.cfg.bookmark_acoustic,
            bookmark_sensitivity=self.cfg.bookmark_sensitivity,
            on_auto_stop=self._on_meeting_auto_stop,
            video_fps=self.cfg.meeting_video_fps if self.cfg.meeting_video else 0,
            on_video_ready=self._meeting_video_ready,
        )
        # Serialises the "Preparing…" notice against the mux thread's final one,
        # so the final message can never be overwritten by a late "Preparing…".
        self._video_msg_lock = threading.Lock()
        self._meeting_video_sender = None   # the thread scp-ing the finished video
        self._meeting_auto_transcriber = None   # the thread transcribing a meeting that just ended
        self._meeting_plans: dict[str, tuple] = {}   # session dir -> video send plan taken at its start
        self._meeting_active = False
        self._meeting_degraded = False
        self._meeting_errors_reported = set()

        self.recorder = Recorder(device=config.device_arg(self.cfg))
        self.overlay = Overlay(
            level_provider=lambda: self.recorder.level,
            meeting_provider=self._meeting_overlay_state,
            on_meeting_click=self.toggle_meeting,
            screenrec_provider=self._screenrec_overlay_state,
            on_screenrec_action=self._screenrec_action,
            enabled=self.cfg.overlay,
        )
        self.tray = Tray(self)
        self.hotkeys = HotkeyManager(
            get_hotkey=lambda: self.cfg.hotkey,
            get_mode=lambda: self.cfg.mode,
            on_start=lambda: self._on_start(clipboard=False),
            on_stop=self._on_stop,
            is_paused=lambda: self.paused or self._meeting_active,
        )
        # second hotkey: same record flow, but the result goes to the clipboard
        self.clip_hotkeys = HotkeyManager(
            get_hotkey=lambda: self.cfg.clipboard_hotkey,
            get_mode=lambda: self.cfg.mode,
            on_start=lambda: self._on_start(clipboard=True),
            on_stop=self._on_stop,
            is_paused=lambda: self.paused or self._meeting_active,
        )
        self.meeting_hotkeys = HotkeyManager(
            get_hotkey=lambda: self.cfg.meeting_hotkey,
            get_mode=lambda: "toggle",
            on_start=self.toggle_meeting,
            on_stop=self.toggle_meeting,
            is_paused=lambda: self.paused and not self._meeting_active,
        )
        self.screenrec_hotkeys = HotkeyManager(
            get_hotkey=lambda: self.cfg.screenrec_hotkey,
            get_mode=lambda: "toggle",
            on_start=self.toggle_screen_recording,
            on_stop=self.toggle_screen_recording,
            is_paused=self._screen_recording_paused,
        )
        self.bookmark_hotkeys = HotkeyManager(
            get_hotkey=lambda: self.cfg.bookmark_hotkey,
            get_mode=lambda: "ptt",
            on_start=lambda: self._meeting.mark_bookmark("hotkey"),
            on_stop=lambda: None,
            is_paused=lambda: not self._meeting_active,
        )
        # Read Aloud: one press captures + OCRs + speaks. Which modifiers were
        # ALSO held at that moment (checked inside the trigger, not encoded as a
        # separate hotkey) picks the mode — see readaloud.capture_mode_for.
        self.read_aloud_hotkeys = HotkeyManager(
            get_hotkey=lambda: self.cfg.read_aloud_hotkey,
            get_mode=lambda: "ptt",
            on_start=self._read_aloud_trigger,
            on_stop=lambda: None,
            is_paused=lambda: self.paused or self._meeting_active,
        )
        self._read_aloud_speaker = None   # the live readaloud.Speaker, None when idle
        self._read_aloud_busy = threading.Lock()   # one read at a time
        self._read_aloud_last_text = None   # so Restart can re-speak without re-OCR
        self._read_aloud_last_mode = "read_all"   # so Restart repeats the same mode
        self._ra_choice_event = None      # set while the Read all/Summarise pill is up
        self._ra_choice_result = None
        self._last_meeting_dir = None     # newest stopped meeting, for the after-call pill

        self._screenrec = None        # the live ScreenRecording, None when idle
        self._screenrec_selecting = False   # the region selector is open
        self._screenrec_finishing = None    # the thread muxing/sending, if any
        self._screenrec_agent = None        # Event an MCP caller is waiting on
        self._screenrec_agent_result = None
        self._screenrec_ui = ScreenrecUI()   # the pill's phase
        self._finished_recording = None      # what its Play/Copy act on
        self._armed_voice = None      # a Voice armed by the picker, consumed by the next utterance
        self._voice_mgrs = []         # dedicated voice HotkeyManagers
        self._picker_mgr = None       # the picker HotkeyManager
        self._picker_open = False
        self._build_voice_hotkeys()

        self._engines = {}            # per-engine cache (name -> engine), for per-app profiles
        self._session = None
        self._clipboard_only = False
        self._polish_error: str | None = None
        self._finished_transcript = None
        self._sending_recording = False
        self._active = {}             # per-utterance profile overrides (never mutates cfg)
        self._fg_ctx = {}             # foreground window captured at hotkey-press time
        self._started_at = 0.0
        self._busy = threading.Lock()
        self._stop = threading.Event()
        self._pending_agent_listen = None   # set while a listen() awaits the user's hotkey
        self._bridge = None                  # agent_bridge.ControlListener when MCP is on

    # ---- engine -----------------------------------------------------------
    def _build_engine(self, name: str | None = None):
        name = name or self.cfg.engine
        vocab = (self.cfg.vocabulary or "").strip()
        lang = (self.cfg.language or "").split("-")[0] or None
        if name == "gemini":
            from .engines.gemini_engine import GeminiEngine

            if not config.gemini_key():
                raise RuntimeError("GEMINI_API_KEY is not set")
            return GeminiEngine(model=self.cfg.gemini_model, language=lang, prompt=vocab)
        if name == "groq":
            from .engines.groq_engine import GroqEngine

            if not config.groq_key():
                raise RuntimeError("GROQ_API_KEY is not set")
            return GroqEngine(model=self.cfg.groq_model, language=lang, prompt=vocab)
        if name == "cloud":
            from .engines.cloud_engine import CloudEngine

            return CloudEngine(language=lang, prompt=vocab)
        if name == "openai":  # legacy: dropped from the UI, kept for existing configs
            from .engines.openai_engine import OpenAIEngine

            if not config.openai_key():
                raise RuntimeError("OPENAI_API_KEY is not set")
            return OpenAIEngine(model=self.cfg.openai_model,
                                language=(self.cfg.language or "").split("-")[0] or None, prompt=vocab)
        if name == "deepgram":
            from .engines.deepgram_engine import DeepgramEngine

            if not config.deepgram_key():
                raise RuntimeError("DEEPGRAM_API_KEY is not set")
            kw = [t.strip() for t in vocab.split(",") if t.strip()] or None
            return DeepgramEngine(
                api_key=config.deepgram_key(),
                model=self.cfg.deepgram_model,
                language=self.cfg.language or "en-US",
                keywords=kw,
                finish_timeout=self.cfg.deepgram_finish_timeout,
            )
        if name == "local":
            from .engines.local_engine import LocalEngine

            return LocalEngine(model_size=self.cfg.local_model_size,
                               language=(self.cfg.language or "").split("-")[0] or None, prompt=vocab,
                               device=self.cfg.local_device, compute_type=self.cfg.local_compute_type)
        raise RuntimeError(f"Unknown engine: {name}")

    _engine_guard = threading.Lock()
    _engine_locks: dict = {}

    def _get_engine(self, name: str | None = None):
        name = name or self.cfg.engine
        if name == "cloud":
            from . import cloud

            # Checked on every use, before the cache: Activate and Remove happen in
            # another process and need not change any setting that clears it.
            if not cloud.has_access():
                log.warning("Cloud engine selected but there is no licence; using local")
                name = "local"
        eng = self._engines.get(name)
        if eng is None:
            with App._engine_guard:
                lock = App._engine_locks.setdefault(name, threading.Lock())
            with lock:   # a warm-up and a clip must not load two Whisper models; other engines never wait
                eng = self._engines.get(name)
                if eng is None:
                    engines = self._engines   # a settings change swaps the dict meanwhile
                    eng = engines[name] = self._build_engine(name)
        return eng

    def _eff(self, key):
        """Effective value for this utterance: a per-app profile override, else the setting."""
        value = self._active.get(key, getattr(self.cfg, key))
        return "paste" if key == "output_mode" and value == "type" else value

    @staticmethod
    def _clip_route(voice, ctx):
        """settings -> engine name for ONE clip, resolved from its own Voice or app, as _on_start does."""
        def route(c):
            from . import profiles, voices
            active = voices.resolve(c, voice) if voice else profiles.resolve(c, dict(ctx))
            return active.get("engine") or c.engine
        return route

    def _prewarm(self) -> None:
        def work():
            try:
                self._get_engine()
            except Exception as exc:
                print("engine warm-up:", exc, file=sys.stderr)

        threading.Thread(target=work, daemon=True).start()

    def _sync_cloud(self) -> None:
        def work():
            try:
                from . import cloud

                if cloud.has_licence():
                    # A fresh copy: the sync thread must not mutate the live cfg.
                    cloud.sync_now(config.Config.load())
            except Exception:
                log.debug("cloud sync not run", exc_info=True)

        threading.Thread(target=work, daemon=True).start()

    # ---- voice hotkeys + picker -------------------------------------------
    def _build_voice_hotkeys(self) -> None:
        # stop any existing ones first (called on init and on config reload)
        for m in self._voice_mgrs:
            try: m.stop()
            except Exception: pass
        if self._picker_mgr:
            try: self._picker_mgr.stop()
            except Exception: pass
        self._voice_mgrs = []
        self._picker_mgr = None
        for entry in (self.cfg.voice_hotkeys or []):
            hk = (entry.get("hotkey") or "").strip()
            vn = (entry.get("voice") or "").strip()
            if not hk or not vn:
                continue
            mgr = HotkeyManager(
                get_hotkey=(lambda h=hk: h),
                get_mode=lambda: self.cfg.mode,
                on_start=(lambda v=vn: self._on_start(voice=v)),
                on_stop=self._on_stop,
                is_paused=lambda: self.paused or self._meeting_active,
            )
            self._voice_mgrs.append(mgr)
        pk = (self.cfg.voice_picker_hotkey or "").strip()
        if pk:
            self._picker_mgr = HotkeyManager(
                get_hotkey=(lambda h=pk: h),
                get_mode=lambda: "ptt",             # fire on every press (toggle would skip every 2nd press)
                on_start=self._open_picker,
                on_stop=lambda: None,
                is_paused=lambda: self.paused or self._meeting_active,
            )

    def _start_voice_hotkeys(self) -> None:
        for m in self._voice_mgrs:
            m.start()
        if self._picker_mgr:
            self._picker_mgr.start()

    def _open_picker(self) -> None:
        if self._picker_open:
            return
        names = []
        try:
            from . import voices
            names = voices.names(self.cfg)
        except Exception:
            names = []
        if not names:
            return
        self._picker_open = True
        self.overlay.show_picker(names[:6], "Pick a voice (1-6, Esc)")
        threading.Thread(target=self._picker_loop, args=(names[:6],), daemon=True).start()

    def _picker_loop(self, names: list) -> None:
        import keyboard
        deadline = time.time() + 8.0     # auto-cancel after 8s
        chosen = None
        try:
            while time.time() < deadline and self._picker_open:
                if keyboard.is_pressed("esc"):
                    break
                hit = False
                for i, nm in enumerate(names, start=1):
                    if keyboard.is_pressed(str(i)):
                        chosen = nm; hit = True; break
                if hit:
                    break
                time.sleep(0.03)
        except Exception:
            pass
        self._picker_open = False
        if chosen:
            self._armed_voice = chosen
            self.overlay.set_state("done", f"Voice: {chosen} — talk now")
            # auto-disarm if not used within 12s
            def _disarm(name=chosen):
                if self._armed_voice == name:
                    self._armed_voice = None
            threading.Timer(12.0, _disarm).start()
        else:
            self.overlay.hide()

    # ---- read aloud ---------------------------------------------------------
    def _read_aloud_trigger(self) -> None:
        speaker = self._read_aloud_speaker
        if speaker is not None:
            # Pressed again mid-read: the hotkey itself is also a stop.
            speaker.stop()
            return
        # A second press during the OCR pass - seconds on a full-screen grab -
        # arrives while _read_aloud_speaker is still None, so the check above
        # does not catch it. Without this, two threads race to own the speaker
        # and you hear both reads at once over a torn overlay. Dictation has
        # guarded this since forever; read-aloud needs its own, since the two
        # are independent and either may be running.
        if not self._read_aloud_busy.acquire(blocking=False):
            return
        threading.Thread(target=self._read_aloud_run, daemon=True).start()

    def _read_aloud_run(self) -> None:
        try:
            self._read_aloud_body()
        finally:
            # Released HERE, not at any early return inside the body. Every path
            # out of a read - no text, no engine, an exception - must free the
            # lock, or the hotkey is dead for the rest of the session.
            try:
                self._read_aloud_busy.release()
            except RuntimeError:
                pass

    def _read_aloud_body(self) -> None:
        from . import readaloud

        try:
            import keyboard
            # Subtract the modifiers the hotkey chord itself holds. Without that,
            # a hotkey containing ctrl reads as "ctrl is down" on every press and
            # always opened the region selector.
            shift, ctrl = readaloud.extra_modifiers(
                self.cfg.read_aloud_hotkey,
                shift_down=keyboard.is_pressed("shift"),
                ctrl_down=keyboard.is_pressed("ctrl"))
        except Exception:
            shift = ctrl = False
        mode = readaloud.capture_mode_for(shift=shift, ctrl=ctrl)

        region = None
        if mode == "window":
            region = readaloud.focused_window_rect()
        elif mode == "region":
            from . import screenrec
            region = screenrec.select_region()
            if region is None:
                return  # cancelled
        # mode == "screen" keeps region=None -> the whole virtual desktop

        self.overlay.show("transcribing", "Reading…")
        try:
            png = readaloud.grab_png(region)
            text = readaloud.ocr_png(png, language=self.cfg.read_aloud_ocr_language)
        except readaloud.ReadAloudError as exc:
            self.overlay.set_state("error", str(exc)[:80])
            return
        except Exception as exc:
            self.overlay.set_state("error", f"Read Aloud failed: {exc}"[:80])
            return

        if not text:
            self.overlay.set_state("done", "No text found")
            return

        self._read_aloud_last_text = text
        readaloud.keep_last_text(text, config.config_dir())
        mode = self._ask_read_mode_in_pill(len(text))
        self._read_aloud_speak(text, mode)

    def _ask_read_mode_in_pill(self, char_count: int) -> str:
        """Read all vs Summarise, decided AT the pill. Read all is the fast
        path: the read-aloud hotkey pressed again, or Enter, takes it
        immediately - Summarise is the deliberate click. Falls back to
        read_all if the pill is off or nobody answers within a generous
        window, so this can never hang a read forever."""
        from . import readaloud

        if not self.cfg.overlay:
            return "read_all"
        self._ra_choice_result = None
        event = threading.Event()
        self._ra_choice_event = event
        self.overlay.show_ra_choice(readaloud.duration_estimate(char_count),
                                    self.cfg.read_aloud_last_mode)
        threading.Thread(target=self._ra_choice_watch_hotkey, args=(event,), daemon=True).start()
        answered = event.wait(timeout=15.0)
        return self._ra_choice_result if answered and self._ra_choice_result else "read_all"

    def _ra_choice_watch_hotkey(self, event: threading.Event) -> None:
        """Enter or the read-aloud hotkey (pressed again) both mean "Read
        all" while the choice pill is up - the point is that the fast path
        costs no extra decision."""
        import keyboard

        from .hotkey import _all_pressed

        prev_hotkey = True   # already down to have triggered the read; arm on release
        while not event.is_set():
            try:
                if keyboard.is_pressed("enter"):
                    self._ra_choice_answer("read_all")
                    return
                hotkey_down = _all_pressed(self.cfg.read_aloud_hotkey)
                if hotkey_down and not prev_hotkey:
                    self._ra_choice_answer("read_all")
                    return
                prev_hotkey = hotkey_down
            except Exception:
                pass
            time.sleep(0.02)

    def _ra_choice_answer(self, mode: str) -> None:
        event = self._ra_choice_event
        if event is None or event.is_set():
            return
        self._ra_choice_result = mode
        self.cfg.read_aloud_last_mode = mode
        self.cfg.save("read_aloud_last_mode")
        event.set()

    def _read_aloud_speak(self, text: str, mode: str = "read_all") -> None:
        """Copy + speak already-captured text. Shared by the initial read and
        `ra_restart`, so restarting never re-runs OCR - re-OCRing would be
        slower and could return different text, which is not what "again"
        means. `mode` is "read_all" (verbatim) or "summarise" (through the
        existing Flow-mode LLM first) - chosen once at the pill and reused on
        restart, never re-asked."""
        from . import readaloud

        self._read_aloud_last_mode = mode
        spoken_text = text
        note = ""
        if mode == "summarise":
            from . import cleanup

            self.overlay.set_state("transcribing", "Summarising…")
            summary = cleanup.clean(text, self.cfg.cleanup_provider, self.cfg.cleanup_model,
                                    self.cfg.language, style="summarise")
            if summary:
                spoken_text = summary
            else:
                # Never a truncated summary passed off as the whole thing:
                # a failed summarise reads the FULL text and says so.
                reason = cleanup.last_error() or "AI cleanup unavailable"
                note = f"Summarise failed ({reason}) — reading full text. "

        copied = bool(self.cfg.read_aloud_clipboard)
        if copied:
            copy_clipboard(spoken_text)
        preview = spoken_text if len(spoken_text) <= 140 else spoken_text[:137] + "…"
        mode_label = "Summary" if (mode == "summarise" and not note) else "Read all"
        self.overlay.set_state(
            "reading", f"{note}{mode_label}: {preview}" + (" (copied)" if copied else ""))

        if not readaloud.should_speak(quiet_with_screenreader=self.cfg.read_aloud_quiet_with_screenreader):
            self.overlay.set_state("done", "Copied — staying quiet (screen reader running)")
            return

        speaker, chunks, player_builder, fallback_reason = readaloud.build_chunked_speaker(
            spoken_text, self.cfg)
        self._read_aloud_speaker = speaker
        threading.Thread(target=self._read_aloud_watch_interrupt, args=(speaker,), daemon=True).start()
        failed = False
        try:
            speaker.speak_chunks(chunks, player_builder)
        except readaloud.ReadAloudError as exc:
            failed = True
            self.overlay.set_state("error", str(exc)[:80])
        finally:
            self._read_aloud_speaker = None
            # The finally used to overwrite unconditionally, so the error set
            # two lines above was replaced by "done" before anyone could read
            # it - a failed read looked exactly like a successful one.
            if not failed:
                self.overlay.set_state("done", fallback_reason[:80])

    def _read_aloud_restart(self) -> None:
        """Stop whatever is speaking and read the last-captured text again,
        from the start - the achievable form of "rewind". Repeats the same
        Read all/Summarise mode as the read it is restarting; the choice was
        already made once."""
        text = self._read_aloud_last_text
        if not text:
            return
        speaker = self._read_aloud_speaker
        if speaker is not None:
            speaker.stop()
        # Blocks until the interrupted read's own thread has actually released
        # this lock (it does so right after speaker.speak() returns, which
        # stop() forces within ~200ms) - so that thread's finally cannot clear
        # the NEW speaker this call is about to set.
        if not self._read_aloud_busy.acquire(timeout=5):
            return
        try:
            self._read_aloud_speak(text, getattr(self, "_read_aloud_last_mode", "read_all"))
        finally:
            try:
                self._read_aloud_busy.release()
            except RuntimeError:
                pass

    def _read_aloud_watch_interrupt(self, speaker) -> None:
        """Esc stops, Space pauses/resumes, the hotkey again stops. Polled at
        ~50Hz so an interrupt lands well inside the ~200ms budget — stopping
        itself (readaloud.Speaker.stop) pauses playback synchronously rather
        than waiting for the current sentence, which is what actually keeps
        the latency down regardless of poll rate."""
        import keyboard

        from .hotkey import _all_pressed

        prev_space = False
        prev_hotkey = True   # already down to have triggered this; arm on release
        while self._read_aloud_speaker is speaker:
            try:
                if keyboard.is_pressed("esc"):
                    speaker.stop()
                    return
                space = keyboard.is_pressed("space")
                if space and not prev_space:
                    (speaker.resume if speaker.paused else speaker.pause)()
                    # The pill has to hear about a KEYBOARD pause too, or the
                    # button says "Pause" while clicking it resumes.
                    self.overlay.set_reading_paused(speaker.paused)
                prev_space = space
                hotkey_down = _all_pressed(self.cfg.read_aloud_hotkey)
                if hotkey_down and not prev_hotkey:
                    speaker.stop()
                    return
                prev_hotkey = hotkey_down
            except Exception:
                pass
            time.sleep(0.02)

    # ---- hotkey callbacks (run on the hotkey thread) ----------------------
    def _on_start(self, clipboard: bool = False, voice: str | None = None) -> None:
        if not self._busy.acquire(blocking=False):
            return  # still finishing the previous utterance
        self._clipboard_only = clipboard
        # Capture the focused app NOW (before our overlay shows) and resolve a
        # per-app profile into per-utterance overrides. Never mutates self.cfg.
        voice = voice or self._armed_voice     # picker arms a one-shot voice
        self._armed_voice = None
        try:
            from . import foreground, profiles, voices
            self._fg_ctx = foreground.detect()
            if voice:
                self._active = voices.resolve(self.cfg, voice)   # explicit Voice overrides any profile
            else:
                self._active = profiles.resolve(self.cfg, self._fg_ctx)
        except Exception:
            self._fg_ctx, self._active = {}, {}
        self._clip_engine = self._active.get("engine") or self.cfg.engine
        try:
            engine = self._get_engine(self._active.get("engine"))
            self._session = engine.start_session(on_partial=self.overlay.set_text)
            if hasattr(self._session, "route"):   # Cloud: decide from the clip's own Voice / profile
                self._session.route = self._clip_route(voice, dict(self._fg_ctx))
        except Exception as exc:
            self._session = None
            log.exception("could not start session (engine=%s)", self._active.get("engine") or self.cfg.engine)
            self._fail(str(exc))
            self._release()
            return
        self._beep(880, 70)
        self._set_icon("recording")
        self.overlay.show("listening", "")
        self.recorder.start(on_frame=self._session.feed if engine.streaming else None)
        self._started_at = time.time()

    def _on_stop(self) -> None:
        if self._session is None and not self._busy.locked():
            return
        self._beep(620, 60)
        audio = self.recorder.stop()
        duration = time.time() - self._started_at
        self._set_icon("transcribing")
        threading.Thread(target=self._finish, args=(audio, duration), daemon=True).start()

    def _finish(self, audio, duration) -> None:
        try:
            if duration < self.cfg.min_seconds or audio.size == 0:
                # Close the socket we opened on key-down. Without this a tap too
                # short to transcribe left a live Deepgram connection with no
                # audio on it, and ten seconds later the server killed it with a
                # 1011 - two ERROR lines per accidental tap, and a connection
                # held open for nothing. 59 of them in one log.
                if self._session is not None:
                    try:
                        self._session.cancel()
                    except Exception:
                        log.exception("cancel failed on short press")
                if duration >= self.cfg.min_seconds:   # held long enough, mic sent no frames
                    log.info("empty recording: %.1fs held, 0 frames from the mic", duration)
                    self.overlay.set_state("done", "Mic sent no audio - check input device")
                else:
                    self.overlay.hide()
                self._set_icon("idle")
                return

            self.overlay.set_state("transcribing", "Transcribing…")
            failed = False
            try:
                text = self._session.finish(audio) if self._session else ""
            except Exception as exc:
                log.exception("transcription failed (engine=%s)", self.cfg.engine)
                text = self._fallback(audio, exc)
                failed = text is None

            text = (text or "").strip()

            # Agent MCP listen: route the transcript to the caller instead of typing.
            if self._pending_agent_listen is not None:
                import concurrent.futures
                pending = self._pending_agent_listen
                self._pending_agent_listen = None
                try:
                    answer = apply_replacements(self._polish(text), self.cfg.replacements) if text else ""
                except Exception:
                    log.exception("agent-listen polish failed")
                    answer = text  # fall back to the raw transcript so the caller still gets it
                try:
                    pending["future"].set_result({"status": "ok", "text": answer})
                except concurrent.futures.InvalidStateError:
                    pass  # caller already timed out / cancelled
                self.overlay.set_state("done", "↩ sent to agent" if text else "↩ (nothing heard)")
                self._set_icon("idle")
                return

            if not text and failed:
                self._set_icon("idle")   # _fallback already showed the error
                return

            if not text:
                # Used to hide the overlay and log nothing, so a dead or wrong
                # mic looked exactly like a missed hotkey press. Peak level
                # tells the two apart: ~0 means the mic sent silence.
                peak = float(abs(audio).max()) if audio.size else 0.0
                try:
                    import sounddevice as sd
                    mic = sd.query_devices(self.recorder.device, "input")["name"]
                except Exception:
                    mic = "unknown"
                log.info("empty transcript: %.1fs, peak %.3f, mic=%s (engine=%s)",
                         duration, peak, mic, self._active.get("engine") or self.cfg.engine)
                self.overlay.set_state("done", "Mic silent - check input device" if peak < 0.01
                                       else "Nothing heard")
                self._set_icon("idle")
                return

            # Spoken commands (terminal actions) — run on the RAW transcript so
            # cleanup can't reword "scratch that" / "send it".
            from . import commands

            cmd = commands.pre(text, self.cfg.voice_commands)
            if cmd.discard:
                self.overlay.set_state("done", "✗ scratched")
                self._beep(440, 80)
                self._set_icon("idle")
                return
            text = cmd.text

            # AI cleanup ("Flow mode") — OpenAI / Gemini / OpenRouter / local Ollama.
            text = self._polish(text)

            # inline formatting commands ("new line") — after cleanup so newlines survive
            text = commands.inline(text, self.cfg.voice_commands)

            # user word-fixes, applied last so they always stick
            text = apply_replacements(text, self.cfg.replacements)

            press_enter = self._eff("auto_enter") or cmd.press_enter
            if not text and not press_enter:
                self.overlay.hide()
                self._set_icon("idle")
                return

            # Output: clipboard hotkey, a profile's clipboard output, or no text
            # target focused (desktop/shell) -> copy instead of typing into the void.
            from . import foreground

            out = self._eff("output_mode")
            to_clipboard = (self._clipboard_only or out == "clipboard"
                            or foreground.is_no_text_target(self._fg_ctx))
            if self._deliver(text, to_clipboard, out, press_enter) and self._polish_error:
                self.overlay.set_state(
                    "error", f"Raw text — polish failed: {self._polish_error}"[:110])
            self._beep(990, 60)
            self._set_icon("idle")
        finally:
            self._session = None
            self._active = {}
            self._fg_ctx = {}
            clip_engine = self._clip_engine   # the next clip may change it once released
            self._release()
            self._trial_notices(clip_engine)

    def _deliver(self, text: str, to_clipboard: bool, out: str, press_enter: bool) -> bool:
        """Save the words, then hand them over. In that order, deliberately.

        Returns True when delivery landed cleanly, so a caller can add a softer
        warning on top without stomping a real failure message.
        """
        # Record BEFORE delivering. Typing is the fragile half - a window
        # that refuses synthetic input, a keyboard backend that raises - and
        # this used to run AFTER it, inside a try that has only a finally.
        # So a failed paste took the transcript down with it: nothing in the
        # box AND nothing in the history, which is how you lose words you
        # have already said.
        if self.cfg.history_enabled and text:
            try:
                from . import history

                history.record(text, "clipboard" if to_clipboard else "typed",
                               raw=getattr(self, "_polish_raw", None))
            except Exception:
                log.exception("history record failed")
        self._polish_raw = None

        if to_clipboard:
            if text:
                copy_clipboard(text)
            self.overlay.set_state("done", "Copied to clipboard" if text else "↵")
            return True
        else:
            try:
                type_text(text, out, press_enter=press_enter,
                          paste_speed=self.cfg.paste_speed)
                # "done" only once it IS done. Set before the attempt, a failure
                # showed the polished text as a success for a frame and then
                # flipped to an error - two contradictory answers to "did that
                # work?", in the order that reads as yes.
                self.overlay.set_state("done", text or "↵")
                return True
            except Exception as exc:
                # Never swallow the words. Put them somewhere usable and say
                # so, rather than showing the polished text on the overlay
                # and delivering nothing.
                log.exception("typing failed (mode=%s)", out)
                if text and copy_clipboard(text):
                    self.overlay.set_state(
                        "error", "Couldn't type there — copied instead, press Ctrl+V")
                else:
                    self._fail(f"couldn't type that: {exc}")
                return False

    _local_warming = False  # a local warm-up is running
    _clip_engine = None  # the engine the current (or last) clip started on
    # The bar shows 43 characters and cuts the START of anything longer (Overlay._fit).
    _TRIAL_REFUSALS = {"The free trial is not available right now": "Free trial unavailable. Using Free mode.",
                       "The free trial is busy": "Free trial is busy. Using Free mode.",
                       "Cloud is off": "Cloud off for this clip. Using Free mode."}

    def _fallback_text(self, active_engine, err) -> str:
        """What the bar says while local redoes the clip. Only Cloud gets new words."""
        if active_engine != "cloud":
            return "Cloud failed — using local…"
        try:
            from .engines.local_engine import model_on_disk
            if not model_on_disk(self.cfg.local_model_size):
                return "Downloading Free mode, a minute or two…"
        except Exception:
            log.debug("local model check failed", exc_info=True)
        msg = self._TRIAL_REFUSALS.get(str(err))
        shown = self.__dict__.setdefault("_refusals_shown", set())
        if msg and msg not in shown:  # once per app run, for each
            shown.add(msg)
            return msg
        return "Cloud failed. Using Free mode on this PC…"

    def _fallback(self, audio, err):
        """If a cloud engine failed (e.g. offline), try local Whisper once.
        None = it failed too and the error is already on the overlay."""
        # The engine this clip STARTED on: Settings can change the config while it runs,
        # and a Cloud clip must still get its local retry.
        active_engine = self._clip_engine or self._active.get("engine") or self.cfg.engine
        if active_engine == "local":
            self._fail(str(err))
            return None
        try:
            self.overlay.set_state("transcribing", self._fallback_text(active_engine, err))
            # Through the CACHE, not a fresh LocalEngine. Building one loads the
            # whole Whisper model, and this path built a new one for every failed
            # utterance — so a spell of cloud trouble meant paying a full model
            # load on every single thing you said. That is the "it got much
            # slower" people report when their key or quota goes bad.
            local = self._get_engine("local")
            # Local's own "Transcribing…" would wipe the reason we just gave for leaving Cloud.
            partial = None if active_engine == "cloud" else self.overlay.set_text
            return local.start_session(on_partial=partial).finish(audio)
        except Exception as exc:
            self._fail(f"{err} (local fallback: {exc})")
            return None

    # ---- tray actions -----------------------------------------------------
    def _save_choice(self, field: str, value) -> bool:
        """Set and save one tray choice. When it cannot be saved it goes back and says so."""
        old = getattr(self.cfg, field)
        setattr(self.cfg, field, value)
        saved = self.cfg.save(field)
        if not saved:
            setattr(self.cfg, field, old)
        self.tray.update()
        if not saved:
            self._fail("Could not save your choice. Try again.")
        return saved

    def set_engine(self, name: str) -> None:
        if self._save_choice("engine", name):
            self._prewarm()

    def set_mode(self, mode: str) -> None:
        self._save_choice("mode", mode)

    def set_output(self, mode: str) -> None:
        self._save_choice("output_mode", "paste" if mode == "type" else mode)

    def toggle_overlay(self) -> None:
        if not self._save_choice("overlay", not self.cfg.overlay):
            return
        if self.cfg.overlay:
            self.overlay.enabled = True
            self.overlay.start()  # no-op if already running
        else:
            self.overlay.hide()

    def toggle_sounds(self) -> None:
        self._save_choice("sounds", not self.cfg.sounds)

    def toggle_pause(self) -> None:
        self.paused = not self.paused
        self.tray.update()

    @property
    def meeting_active(self) -> bool:
        return self._meeting_active

    def _meeting_overlay_state(self) -> dict:
        return {
            "elapsed": self._meeting.elapsed,
            "levels": self._meeting.levels,
            "errors": self._meeting.fatal_errors,
            "bleed": self._meeting.bleed_suspected,
            "mic_silent": self._meeting.mic_silent_suspected or self._meeting.mic_dead_at_start,
            "video": self._meeting.video_state,
        }

    # ---- screen recording ------------------------------------------------

    def _screen_recording_paused(self) -> bool:
        """Paused means paused.

        Screen + microphone is the most invasive capture this app performs, so
        it must not be the one that ignores the switch. A recording that is
        already running can still be STOPPED while paused — otherwise pausing
        mid-recording would strand it with no way to finish the file.
        """
        return bool(self.paused) and self._screenrec is None


    def _screenrec_overlay_state(self) -> dict:
        """What the pill draws. Live numbers from the recorder, phase from here."""
        info = dict(self._screenrec_ui.snapshot())
        recording = self._screenrec
        if recording is not None:
            try:
                info["elapsed"] = recording.elapsed()
                info["paused"] = recording.paused
            except Exception:
                pass
            if recording.video_failed.is_set():
                self._abort_failed_screen_recording(recording)
        return info

    def _abort_failed_screen_recording(self, recording) -> None:
        """The encoder died mid-recording: stop NOW and say so.

        Called from the pill's redraw, so it runs within a frame of the failure
        instead of whenever the user next presses Stop. Same finish path as the
        hotkey, so the error, the saved narration and any waiting agent are all
        handled in one place.
        """
        if self._screenrec is not recording:
            return
        log.error("screenrec: video stopped after %.1fs, aborting", recording.elapsed())
        self.toggle_screen_recording()

    def _ask_name_in_pill(self, default: str) -> str:
        """Show the name field IN the pill and wait for Save or Skip.

        A separate dialog for one short field meant three windows for one
        action. Bounded: if the pill is switched off, or nobody ever answers,
        the recording keeps its timestamp rather than waiting for ever.
        """
        if not self.cfg.overlay:
            return ""
        answered = self._screenrec_ui.expect_name(default)
        if not answered.wait(timeout=180.0):
            self._screenrec_ui.abandon_name()
            return ""
        return self._screenrec_ui.take_name()

    def _screenrec_action(self, action: str, value: str = "") -> None:
        """A control on the pill. Runs on the overlay's worker thread."""
        if action in ("ra_read_all", "ra_summarise"):
            self._ra_choice_answer("read_all" if action == "ra_read_all" else "summarise")
            return
        if action == "md_answer":
            self.open_settings(tab="Meetings", select=str(self._last_meeting_dir),
                               auto="answer")
            self.overlay.hide()
            return
        if action == "md_later":
            self.overlay.hide()
            return
        if action in ("ra_pause", "ra_stop", "ra_restart"):
            speaker = self._read_aloud_speaker
            if action == "ra_pause":
                if speaker is not None:
                    (speaker.resume if speaker.paused else speaker.pause)()
                    # Push the REAL state back, so the label cannot drift from
                    # the speaker - and so a click with no live speaker does
                    # not flip the label onto nothing.
                    self.overlay.set_reading_paused(speaker.paused)
            elif action == "ra_stop":
                if speaker is not None:
                    speaker.stop()
            else:
                self._read_aloud_restart()
            return
        if action in ("save", "skip"):
            self._screenrec_ui.answer_name(value if action == "save" else "")
            return
        if action == "send":
            self._send_finished_recording()
            return
        if action in ("play", "copy", "open"):
            self._screenrec_done_action(action)
            return
        recording = self._screenrec
        if recording is None:
            # Stop clears _screenrec immediately and then muxes, transcribes and
            # uploads on a thread — seconds during which the pill is still up.
            # Without this guard a second press of Stop in that window falls
            # through to toggle_screen_recording's "nothing is recording" branch
            # and opens a region selector to start a NEW one.
            return
        if action == "stop":
            # Same path as the hotkey, so there is exactly one way to finish a
            # recording and both routes get the naming, transcript and send.
            self.toggle_screen_recording()
            return
        try:
            if action == "pause":
                recording.pause()
            elif action == "resume":
                recording.resume()
        except Exception as exc:
            self._fail(f"screen recording: {exc}")

    def _screenrec_done_action(self, action: str) -> None:
        """Play / Copy path / Open, from the finished-clip pill."""
        video = self._finished_recording
        if video is None:
            return
        try:
            if action == "play":
                from .screenrec_tab import _play

                _play(Path(video))
            elif action == "copy":
                copy_clipboard(str(video))
            elif action == "open":
                self.open_settings(tab="Screen recordings", select=Path(video).stem)
        except Exception as exc:
            log.info("screenrec: %s failed: %s", action, exc)
        if action in ("play", "open"):
            # The pill has done its job once you have gone somewhere else.
            self._screenrec_ui.clear()
            self.overlay.hide()

    def toggle_screen_recording(self) -> None:
        """Hotkey once: pick a region and record. Again: stop, transcribe, send."""
        if self._screenrec is not None:
            thread = threading.Thread(target=self._finish_screen_recording,
                                      name="screenrec-finish", daemon=True)
            self._screenrec_finishing = thread
            thread.start()
            return
        if self._screenrec_selecting:
            # The region selector is already open. A second press is the user
            # trying again, not asking for a second selector on top.
            return
        self._screenrec_selecting = True
        threading.Thread(target=self._begin_screen_recording,
                         name="screenrec-begin", daemon=True).start()

    def _begin_screen_recording(self) -> None:
        from . import screenrec

        try:
            # The overlay would otherwise sit on top of the very thing being
            # framed, and end up inside the recording.
            self.overlay.hide()
            region = screenrec.select_region()
            if not region:
                return
            out_dir = (self.cfg.screenrec_dir or "").strip()
            recording = screenrec.ScreenRecording(
                region,
                Path(out_dir) if out_dir else screenrec.default_output_dir(),
                fps=self.cfg.screenrec_fps,
                device=config.device_arg(self.cfg),
            )
            recording.start()
            self._screenrec = recording
            self._screenrec_ui.clear()
            self._finished_recording = None
            self.overlay.show_screenrec()
        except Exception as exc:
            self._screenrec = None
            self._fail(f"screen recording: {exc}")
        finally:
            self._screenrec_selecting = False

    def _finish_screen_recording(self, ask: bool = True) -> None:
        """Mux, transcribe and send. `ask=False` skips the naming dialog.

        Shutdown passes ask=False: a modal that waits for input is the one
        thing quitting must not do. Nobody is looking at a window that is in
        the middle of closing, so it would hang the quit until the dialog is
        found and dismissed. The recording keeps its timestamp name.
        """
        from . import screenrec

        recording, self._screenrec = self._screenrec, None
        if recording is None:
            return
        try:
            self._screenrec_ui.update(phase="working", status="Wrapping up the video\u2026")
            video = recording.stop()
            if video is None:
                self._fail("screen recording: " + "; ".join(recording.errors[:3]))
                return

            # Named AFTER the fact: the moment you want to hit record is the
            # wrong moment to be filling in a form. The timestamp always leads
            # so an inbox full of these still sorts.
            # An agent is blocked waiting on this, and the user recorded because
            # the agent asked — do not stop them for a filename.
            agent_call = self._screenrec_agent is not None
            typed = self._ask_name_in_pill(recording.stem) if (ask and not agent_call) else ""
            if typed:
                recording.rename(screenrec.stamped_stem(recording.stem, typed))
                video = recording.video_path
            # An agent is BLOCKED on the transcript, so that one path still
            # waits for it. A person is not: they recorded a clip and want to
            # watch or send it, and Whisper over a two-minute video kept them
            # staring at "Writing down what you said..." before a single button
            # appeared. For them the buttons come first and the text follows.
            if self._screenrec_agent is None:
                self._hand_over_then_transcribe(recording, video)
                return

            files = [video]
            self._screenrec_ui.update(phase="working", status="Writing down what you said\u2026")
            transcript = self._transcribe_recording(recording)
            if transcript is not None:
                files.append(transcript)
            # Say so. The transcript is the thing that makes the clip cheap for
            # an agent to read, and silently shipping without it looks
            # identical to shipping with it.
            note = "" if transcript is not None else " (no transcript — check the mic)"

            # An agent asked for this one. It already gets the local path back,
            # so shipping the file to a remote host on the agent's say-so is a
            # second, larger act that nobody consented to. Hand back the path
            # and stop; the user can still send it themselves with the hotkey.
            waiter = self._screenrec_agent
            if waiter is not None:
                self._screenrec_agent = None
                self._screenrec_agent_result = {
                    "status": "ok",
                    "video_path": str(video),
                    "transcript_path": str(transcript) if transcript else "",
                    "transcript": self._read_text(transcript),
                    "uploaded": False,
                }
                self.overlay.show("done", f"✓ saved to {video.parent}{note}")
                waiter.set()
                return

            destination = (self.cfg.screenrec_destination or "").strip()
            if destination:
                self._screenrec_ui.update(phase="working", status="Sending it over\u2026")
                ok, message = screenrec.send(files, destination)
                if not ok:
                    # Never delete on failure, and never claim it arrived.
                    self._fail(f"kept locally — send failed: {message}")
                    return
                if not self.cfg.screenrec_keep_local:
                    for path in [*files, recording.audio_path]:
                        try:
                            Path(path).unlink()
                        except OSError:
                            pass
            # Deliberately NOT announcing the scp destination. It is a string
            # the user configured, it never changes, and leaving it on screen
            # was one more box to dismiss. Whether a clip was delivered belongs
            # in the Recordings tab, next to the clip.
            self._finished_recording = video
            # The path lands on the clipboard without being asked: it is what
            # gets pasted to an agent, and it costs nothing. OPENING the tab is
            # a button now, not something that steals focus from whatever you
            # were doing.
            try:
                copy_clipboard(str(video))
            except Exception as exc:
                log.info("screenrec: could not copy the path: %s", exc)
            self._screenrec_ui.update(
                phase="done",
                title="Recording saved" + (" and sent" if destination else ""),
                subtitle=(recording.stem + note).strip(),
            )
        except Exception as exc:
            self._fail(f"screen recording: {exc}")
        finally:
            # The pill is driven by a phase, so every early return above (no
            # frames, send failed, exception) would otherwise leave it showing a
            # sweeping progress bar or a name field for ever. Anything that did
            # not reach "done" ends as a dismissable error instead.
            if self._screenrec_ui.snapshot().get("phase") != "done":
                self._screenrec_ui.clear()
                self.overlay.hide()
            # Every early return would equally leave an agent blocked until its
            # own timeout with no idea why. Release it with the reason instead.
            waiter, self._screenrec_agent = self._screenrec_agent, None
            if waiter is not None:
                self._screenrec_agent_result = {
                    "status": "error",
                    "error": "; ".join(recording.errors[:2]) or "the recording produced no file",
                }
                waiter.set()

    def _hand_over_then_transcribe(self, recording, video) -> None:
        """Show the finished clip NOW; transcribe and deliver behind it.

        Everything here is best-effort and must never take the clip down with
        it: the file is already muxed and on disk by the time this runs.
        """
        self._finished_recording = video
        # The REAL path, not video.with_suffix(".txt"). Guessing it happens to
        # work only while the transcript sits beside the clip under the same
        # stem, and the Send button would otherwise ship the video alone while
        # saying the transcript went with it.
        self._finished_transcript = None
        try:
            copy_clipboard(str(video))
        except Exception as exc:
            log.info("screenrec: could not copy the path: %s", exc)

        destination = (self.cfg.screenrec_destination or "").strip()
        self._screenrec_ui.update(
            phase="done",
            title="Recording saved",
            subtitle=(recording.stem + " · transcribing…").strip(),
        )

        def work():
            from . import screenrec

            note = ""
            # Whether everything that was going to be sent actually went. A
            # MISSING transcript is not a send failure - the video still
            # arrived, and the title must say so - but a transcript that failed
            # to upload is, and then "and sent" would be a lie.
            sent_all = bool(destination)
            # The finally below writes the closing message. Without this it also
            # overwrote the send-failure one with "Recording saved and sent" -
            # a failed upload reported as a success, which is the single worst
            # thing this flow can say.
            reported = False
            try:
                # The video goes FIRST and on its own. Waiting for Whisper before
                # sending anything is what made the whole finish feel slow, and
                # the clip is the part that is actually wanted at the far end.
                if destination:
                    ok, message = screenrec.send([video], destination)
                    if not ok:
                        # Never delete on failure, and never claim it arrived.
                        reported = True
                        self._screenrec_ui.update(
                            phase="done", title="Recording saved (not sent)",
                            subtitle=f"{recording.stem} · send failed: {message}"[:120])
                        return

                transcript = self._transcribe_recording(recording)
                note = "" if transcript is not None else " · no transcript (check the mic)"
                if transcript is not None and not Path(transcript).exists():
                    # Returned a path to a file that is not there. Say the
                    # friendly thing rather than letting scp fail on it.
                    transcript, note = None, " · no transcript (check the mic)"
                self._finished_transcript = transcript
                if transcript is not None and destination:
                    ok, message = screenrec.send([transcript], destination)
                    if not ok:
                        sent_all = False
                        note = f" · transcript not sent: {message}"

                # Deleting is LAST, and only once everything that was going to
                # be sent has been. The Play and Open buttons on the pill point
                # at this file, so removing it earlier would leave the user
                # pressing buttons that open nothing.
                # Gated on the SEND, not on the note. "no transcript" is a
                # note but not a delivery failure - the video did arrive - and
                # keying the cleanup off any note at all meant a clip with no
                # narration was never tidied up, however keep_local was set.
                if sent_all and not self.cfg.screenrec_keep_local:
                    for path in [video, recording.transcript_path, recording.audio_path]:
                        if path is None:
                            continue     # a recording that produced no transcript
                        try:
                            Path(path).unlink()
                        except (OSError, TypeError, ValueError):
                            pass         # TypeError is not an OSError, and it
                                         # used to abort the whole loop
                    self._finished_recording = None
                    self._finished_transcript = None
            except Exception:
                log.exception("screenrec: background finish failed")
                note = " · finishing failed, the clip is safe on disk"
            finally:
                try:
                    if not reported and self._screenrec_ui.snapshot().get("phase") == "done":
                        # "and sent" only when everything that was going to be
                        # sent actually was. Saying it beside "finishing failed"
                        # is two answers to one question.
                        self._screenrec_ui.update(
                            phase="done",
                            title="Recording saved" + (" and sent" if sent_all else ""),
                            subtitle=" · ".join(
                                part for part in (recording.stem, note.lstrip(" ·").strip())
                                if part
                            )[:120],
                        )
                except Exception:
                    # The window can be gone by now (quit mid-transcribe). This
                    # is a daemon thread, so an escape here dies unseen.
                    log.exception("screenrec: could not write the closing message")

        threading.Thread(target=work, name="screenrec-deliver", daemon=True).start()

    def _send_finished_recording(self) -> None:
        """The Send button. Re-sends on demand, and is the only route when no
        destination is configured — in which case say that, rather than
        silently doing nothing."""
        from . import screenrec

        video = self._finished_recording
        destination = (self.cfg.screenrec_destination or "").strip()
        if self._sending_recording:
            return                    # a second click is impatience, not a
                                      # request for a second parallel upload
        if video is None or not Path(video).exists():
            self._screenrec_ui.update(phase="done", title="Nothing to send",
                                      subtitle="the clip is no longer on disk")
            return
        if not destination:
            self._screenrec_ui.update(
                phase="done", title="No destination set",
                subtitle="Screen recordings › ⚙ Recording settings › where to send clips")
            return

        def work():
            try:
                files = [Path(video)]
                transcript = self._finished_transcript
                if transcript is not None and Path(transcript).exists():
                    files.append(Path(transcript))
                ok, message = screenrec.send(files, destination)
                self._screenrec_ui.update(
                    phase="done",
                    title="Sent" if ok else "Send failed",
                    subtitle=(Path(video).stem if ok else message)[:120],
                )
            except Exception as exc:
                log.exception("screenrec: send failed")
                self._screenrec_ui.update(phase="done", title="Send failed",
                                          subtitle=str(exc)[:120])
            finally:
                self._sending_recording = False

        self._sending_recording = True
        self._screenrec_ui.update(phase="done", title="Sending\u2026",
                                  subtitle=Path(video).stem)
        threading.Thread(target=work, name="screenrec-send", daemon=True).start()

    def _handoff_recording(self, video, stem: str) -> None:
        """Clipboard, then the Recordings tab open on this clip.

        Deliberately AFTER the send: the path is only worth pasting once the
        file it names is finished. Failures here are cosmetic - the recording
        is already safe on disk - so neither step is allowed to raise.
        """
        try:
            copy_clipboard(str(video))
        except Exception as exc:
            log.info("screenrec: could not copy the path: %s", exc)
        try:
            self.open_settings(tab="Screen recordings", select=stem)
        except Exception as exc:
            log.info("screenrec: could not open the Recordings tab: %s", exc)

    @staticmethod
    def _read_text(path) -> str:
        try:
            return Path(path).read_text(encoding="utf-8") if path else ""
        except OSError:
            return ""

    def on_agent_record_screen(self, prompt: str = "", timeout: int = 300) -> dict:
        """An agent asks the user to SHOW it the problem. Returns clip + words.

        The user drags the region and presses the hotkey to stop, so nothing is
        captured without a deliberate act — an agent cannot silently start
        recording a screen and a microphone. Esc during selection returns
        `cancelled` and writes no file.
        """
        if self._screenrec is not None or self._screenrec_selecting:
            return {"status": "error", "error": "a screen recording is already in progress"}
        if self.paused:
            return {"status": "error", "error": "PipeVoice is paused"}
        hotkey = (self.cfg.screenrec_hotkey or "").strip()
        if not hotkey:
            # Without it the user has started something they cannot stop.
            return {"status": "error",
                    "error": "no screen recording hotkey is set — Screen recordings > ⚙ Recording settings"}

        self._screenrec_agent_result = None
        waiter = threading.Event()
        self._screenrec_agent = waiter
        try:
            self._screenrec_selecting = True
            if prompt:
                self._notify(prompt)
            self._begin_screen_recording()
            if self._screenrec is None:
                return {"status": "cancelled", "error": "no region was selected"}
            if not waiter.wait(timeout=max(5.0, float(timeout))):
                return {"status": "timeout",
                        "error": f"still recording after {timeout}s — press {hotkey} to stop"}
            return self._screenrec_agent_result or {
                "status": "error", "error": "the recording finished without a result"}
        finally:
            if self._screenrec_agent is waiter:
                self._screenrec_agent = None

    def _transcribe_recording(self, recording) -> Path | None:
        """Narration as text, so the agent reads it instead of decoding frames."""
        try:
            from .engines import transcribe as T

            if not recording.audio_path.exists():
                return None
            # transcribe_file returns a dict, not a string.
            result = T.transcribe_file(
                str(recording.audio_path),
                model_size=(self.cfg.transcribe_model_size or self.cfg.local_model_size),
                device=self.cfg.local_device,
                compute_type=self.cfg.local_compute_type,
            )
            text = str((result or {}).get("text") or "").strip()
            if not text:
                return None
            recording.transcript_path.write_text(text, encoding="utf-8")
            return recording.transcript_path
        except Exception as exc:
            log.info("screenrec: transcript failed: %s", exc)
            return None

    def toggle_meeting(self) -> None:
        if self._meeting_active:
            try:
                self._meeting.stop()
            finally:
                self._stop_pipefocus()
                self._meeting_active = False
                self._meeting_degraded = False
                overlay = getattr(self, "overlay", None)
                if overlay is not None:
                    session = getattr(self._meeting, "session_dir", None)
                    if self.cfg.overlay and session and Path(session).exists():
                        self._last_meeting_dir = Path(session)
                        overlay.show_meeting_done(AFTER_CALL_PROMPT)
                    else:
                        overlay.hide()
                self._set_icon("idle")
                self.tray.update()
                self._video_preparing_notice()
                self._auto_transcribe(getattr(self._meeting, "session_dir", None))
            return
        if self.paused:
            return

        self._meeting_active = True
        self._meeting_degraded = False
        self._meeting_errors_reported.clear()
        self._start_pipefocus()
        try:
            # Decided when the meeting STARTS: a settings change while the video
            # is still muxing must never send it somewhere the user did not pick.
            cfg = getattr(self, "cfg", None)
            plan = None
            if cfg is not None:
                # Sending (video, and transcript with it) needs the video ON: the send
                # setting is consent for the meeting video, not for a lone transcript.
                plan = (bool(cfg.meeting_video and cfg.meeting_video_send),
                        (cfg.screenrec_destination or "").strip())
                self._meeting.video_send_plan = plan
            self._meeting.start()
            session = getattr(self._meeting, "session_dir", None)
            if plan is not None and session:
                self._meeting_plans[str(session)] = plan
        except Exception as exc:
            # Focus was started first, so it must be released here or it keeps a
            # billable stream open for a meeting that never began.
            self._stop_pipefocus()
            self._meeting_active = False
            self._fail(f"meeting: {exc}")
            self.tray.update()
            return
        self._talk_checked_at = self._talk_hint_at = float("-inf")
        self._start_live_answers()
        if getattr(self, "_answers_on", False):
            self._open_prep(getattr(self._meeting, "session_dir", None))
        if getattr(self, "overlay", None) is not None:
            self.overlay.show_meeting()
        self._set_icon("meeting")
        self.tray.update()

    def _start_pipefocus(self) -> None:
        """Attach a live focus session, if the user asked for one.

        Deepgram ONLY: PipeFocus needs live streaming transcription and no other
        engine provides it. Rather than half-work elsewhere it simply does not
        run. Anything failing here must leave the RECORDING untouched — losing a
        meeting to a focus problem would be indefensible.
        """
        self._meeting.focus_session = None
        cfg = self.cfg
        answers_wanted = self._answers_wanted()
        self._answers_on = answers_wanted
        if cfg.engine != "deepgram" or not (getattr(cfg, "pipefocus", False) or answers_wanted):
            return
        try:
            from . import cleanup, focus, meeting
            from .engines.deepgram_engine import focus_stream

            def completion(messages):
                return cleanup.chat_completion(
                    messages, cfg.cleanup_provider, cfg.cleanup_model
                )

            # Live answers send ONLY the far side, mono: our own questions cannot
            # trigger a card and it stays one billed channel. PipeFocus, if also
            # on, shares this same stream (and so sees the far side only).
            session = focus.FocusSession(
                connect=lambda on_text: focus_stream(
                    cfg, on_text, sample_rate=meeting.SAMPLE_RATE,
                    channels=1 if answers_wanted else 2,
                ),
                completion=completion if cfg.pipefocus else None,
                on_tip=self._show_focus_tip,
                them_only=answers_wanted,
                on_line=self._on_live_line,
            )
            session.start()
            self._meeting.focus_session = session
        except Exception as exc:
            log.info("PipeFocus unavailable: %s", exc)
            self._meeting.focus_session = None

    def _answers_wanted(self) -> bool:
        """Live answers on. With no docs set the pop-up is where you add a file."""
        return bool(getattr(self.cfg, "live_answers", False))

    def _open_prep(self, session_dir) -> None:
        """The 'Prepare for this call' pop-up, a separate process like settings."""
        import os
        import subprocess

        if not session_dir or getattr(self._meeting, "focus_session", None) is None:
            return
        try:
            if getattr(sys, "frozen", False):
                subprocess.Popen([sys.executable, "--prep", str(session_dir)])
            else:
                from .autostart import _pythonw

                parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                subprocess.Popen([_pythonw(), "-m", "wisprlite", "--prep", str(session_dir)],
                                 cwd=parent)
        except Exception as exc:
            log.info("prep pop-up unavailable: %s", exc)

    def _start_live_answers(self) -> None:
        """Arm the answerer; the pop-up supplies the notes. Never costs the recording."""
        try:
            session_dir = getattr(self._meeting, "session_dir", None)
            if not session_dir or not Path(session_dir).exists():
                return
            session_dir = Path(session_dir)
            notes = session_dir / "call_notes.md"
            if not getattr(self, "_answers_on", False) or \
                    getattr(self._meeting, "focus_session", None) is None:
                # No pop-up opens, so adopt the next-call notes here, or the
                # after-call answers never see them.
                pending = meetings_dir() / "next_call_notes.md"
                if pending.is_file() and not notes.exists():
                    notes.write_text(pending.read_text(encoding="utf-8", errors="replace"),
                                     encoding="utf-8")
                    pending.unlink()
                return
            from . import knowledge, live_answers

            cfg = self.cfg
            answerer = live_answers.LiveAnswerer(
                cfg.knowledge_dir, cfg.knowledge_url, notes,
                knowledge._default_completion(cfg.cleanup_provider, cfg.cleanup_model),
                self._show_answer_card,
                topic_cards=bool(getattr(cfg, "meeting_topic_cards", False)),
                log_path=session_dir / "live_answers.json",
                prep_path=session_dir / "prep.json",
                on_ready=lambda n: self._show_focus_tip(
                    f"Live answers ready \u2014 {n} document{'' if n == 1 else 's'}", ""),
            )
            answerer.start()
            self._live_answers = answerer
        except Exception as exc:
            log.info("live answers unavailable: %s", exc)
            self._live_answers = None

    def _on_live_line(self, speaker: str, text: str) -> None:
        answerer = getattr(self, "_live_answers", None)
        if answerer is not None:
            answerer.on_line(speaker, text)

    def _show_answer_card(self, headline: str, points, quote: str, source: str,
                          kind: str = "answer") -> None:
        overlay = getattr(self, "overlay", None)
        if overlay is not None and hasattr(overlay, "show_answer_card"):
            if kind == "answer":
                overlay.show_answer_card(headline, points, quote, source)
            else:
                overlay.show_answer_card(headline, points, quote, source, kind=kind)

    def _stop_pipefocus(self) -> None:
        answerer, self._live_answers = getattr(self, "_live_answers", None), None
        if answerer is not None:
            try:
                answerer.stop()
            except Exception:
                pass
        session = getattr(self._meeting, "focus_session", None)
        self._meeting.focus_session = None
        if session is not None:
            try:
                session.stop()
            except Exception:
                pass

    def _show_focus_tip(self, tip: str, because: str) -> None:
        overlay = getattr(self, "overlay", None)
        if overlay is not None and hasattr(overlay, "show_focus_tip"):
            overlay.show_focus_tip(tip, because)

    TALK_CHECK_EVERY = 15.0      # seconds between looks at the talk share
    TALK_HINT_EVERY = 600.0      # at most one hint per ten minutes
    TALK_HINT_SHARE = 0.70

    def _check_talk_hint(self, now: float | None = None) -> None:
        """Tell the user they have done most of the talking. Loudness only, any engine."""
        try:
            if not getattr(self.cfg, "meeting_talk_hint", False):
                return
            now = time.monotonic() if now is None else now
            if now - getattr(self, "_talk_checked_at", float("-inf")) < self.TALK_CHECK_EVERY:
                return
            self._talk_checked_at = now
            share = getattr(self._meeting, "talk_share_recent", None)
            if share is None or share < self.TALK_HINT_SHARE:
                return
            if now - getattr(self, "_talk_hint_at", float("-inf")) < self.TALK_HINT_EVERY:
                return
            self._talk_hint_at = now
            self._show_focus_tip("You've done most of the talking for a few minutes.",
                                 f"talk share {round(share * 100)}%")
        except Exception as exc:
            log.info("talk hint failed: %s", exc)

    def _check_meeting_errors(self) -> None:
        if not self._meeting_active:
            return
        errors = self._meeting.errors
        fatal_errors = self._meeting.fatal_errors
        failures = []
        for label, error in errors.items():
            failure = (label, error)
            if error is not None and failure not in self._meeting_errors_reported:
                self._meeting_errors_reported.add(failure)
                failures.append(f"{label}: {error}")
        if any(error is not None for error in fatal_errors.values()):
            self._meeting_degraded = True
        if failures:
            self._fail("meeting capture: " + "; ".join(failures))
            timer = threading.Timer(2.2, self._restore_meeting_overlay)
            timer.daemon = True
            timer.start()

    def _restore_meeting_overlay(self) -> None:
        if self._meeting_active and getattr(self, "overlay", None) is not None:
            self.overlay.show_meeting()

    def _on_meeting_auto_stop(self, reason: str) -> None:
        if not self._meeting_active:
            return
        # The recorder can stop itself (max minutes, fatal capture error) without
        # going through toggle_meeting. Releasing the socket ONLY there left a
        # live, billable Deepgram stream open for the rest of the session.
        self._stop_pipefocus()
        self._meeting_active = False
        self._meeting_degraded = False
        if getattr(self, "overlay", None) is not None:
            self.overlay.hide()
        self._fail(f"meeting stopped: {reason}")
        self.tray.update()
        self._video_preparing_notice()
        self._auto_transcribe(getattr(self._meeting, "session_dir", None))

    # ---- meeting auto-transcribe -----------------------------------------------

    def _auto_transcribe(self, session_dir) -> None:
        """Transcribe a meeting that just ended, if the user turned that on.

        Runs on its own non-daemon thread so quitting mid-run does not cut it off.
        The folder stays held (.busy-transcribe-*) the whole time: retention and
        Delete skip it, and the Meetings tab shows "Transcribing…" instead of
        offering a second transcription. Never raises.
        """
        try:
            if not session_dir or not getattr(self.cfg, "meeting_auto_transcribe", False):
                # Drop the plan saved at start, or one entry per meeting piles up forever.
                if session_dir:
                    self._meeting_plans.pop(str(session_dir), None)
                return
            from .meetings_tab import _has_audio
            session_dir = Path(session_dir)
            if not _has_audio(session_dir):
                return
            # Stop and the max-length timer can both land here for one meeting:
            # only the first call transcribes (and only it holds the send plan).
            with self._video_msg_lock:
                done = self.__dict__.setdefault("_auto_transcribe_started", set())
                if str(session_dir) in done:
                    return
                done.add(str(session_dir))
            from . import meeting as meeting_mod

            hold = meeting_mod.hold_session(session_dir, "transcribe")
            # No plan saved at meeting start = never send: a later settings change
            # must not upload a meeting recorded under the old choice.
            plan = self._meeting_plans.pop(str(session_dir), None) or (False, "")
            thread = threading.Thread(
                target=self._auto_transcribe_work, args=(session_dir, hold, plan),
                name="meeting-auto-transcribe", daemon=False)
            self._meeting_auto_transcriber = thread
            thread.start()
        except Exception as exc:
            log.warning("meeting auto-transcribe: could not start: %s", exc)

    def _auto_transcribe_work(self, session_dir: Path, hold, plan) -> None:
        from . import meeting as meeting_mod, screenrec
        from .meetings_tab import gather_session_export_data
        from . import export

        try:
            try:
                meeting_mod.transcribe_session(session_dir, config.Config.load())
            except Exception as exc:
                log.warning("meeting auto-transcribe failed: %s", exc)
                self._notify(f"Meeting transcription failed: {type(exc).__name__}: {exc}"[:80])
                return
            self._notify("\u2713 Meeting transcribed: "
                         + (meeting_mod.load_title(session_dir) or session_dir.name))
            send_on, destination = plan
            if not (send_on and destination):
                return
            try:
                md = session_dir / f"{session_dir.name}-transcript.md"   # own name: never overwrites a user export
                export.write_export(gather_session_export_data(session_dir, polished=True), md)
                ok, message = screenrec.send([md], destination)
            except Exception as exc:
                ok, message = False, f"{type(exc).__name__}: {exc}"
            log.info("meeting transcript: sent=%s", ok)
            self._notify("\u2713 Meeting transcript sent" if ok else
                         f"Transcript kept locally \u2014 send failed: {message}"[:80])
        except Exception as exc:   # a notify/log problem must never kill the thread silently
            log.warning("meeting auto-transcribe: %s", exc)
        finally:
            meeting_mod.release_session(hold)

    # ---- meeting screen video ----------------------------------------------

    def _sync_meeting_video(self, cfg) -> None:
        """Same pattern as the other meeting settings: pushed on every config reload."""
        self._meeting.video_fps = cfg.meeting_video_fps if cfg.meeting_video else 0

    def _video_say(self, state: str, text: str) -> None:
        # A Windows notification, NOT the overlay: the overlay is showing the
        # after-call card (transcribe / answer their questions) at this moment,
        # and a set_state() here would replace it before the user can click.
        self._notify(text)

    def _video_preparing_notice(self) -> None:
        """After a meeting stops: tell the user the video is being made.

        Only while the mux is still pending; under the lock so the mux thread's
        final message (which takes the same lock) always lands after this one.
        """
        if not getattr(self._meeting, "video_mux_pending", False):
            return
        with self._video_msg_lock:
            if self._meeting.video_mux_pending:
                self._video_say("transcribing", "Preparing meeting video\u2026")

    def _meeting_video_ready(self, path, error, plan=None) -> None:
        """Called once per meeting video from the mux thread (or stop() if nothing
        was captured). The local file is never deleted."""
        if error or path is None:
            log.warning("meeting video: failed: %s", error)
            with self._video_msg_lock:
                self._video_say(
                    "error", f"Meeting video failed (audio is fine): {error}"[:80])
            return
        path = Path(path)
        try:
            size_mb = path.stat().st_size / 1e6
        except OSError:
            size_mb = 0.0
        # The picture died part-way: say so in every message, never "ready" alone.
        import json

        try:
            partial = json.loads((path.parent / "video.json").read_text(encoding="utf-8")).get("partial")
        except (OSError, ValueError, AttributeError):
            partial = None
        note = " (picture stopped early; audio is complete)" if partial else ""
        send_on, destination = plan or (
            bool(self.cfg.meeting_video_send), (self.cfg.screenrec_destination or "").strip())
        if not send_on:
            log.info("meeting video: %.1f MB, sent=False", size_mb)
            with self._video_msg_lock:
                self._video_say("done", "\u2713 Meeting video ready" + note)
            return
        if not destination:
            log.info("meeting video: %.1f MB, sent=False (no destination)", size_mb)
            with self._video_msg_lock:
                self._video_say(
                    "done",
                    "Video saved locally. Set a Screen recording destination to send it.")
            return

        from .meeting import hold_session, release_session

        hold = hold_session(path.parent)   # retention must not delete it mid-upload

        def work() -> None:
            from . import screenrec

            try:
                # An hour of meeting is far bigger than a bug clip: allow ~1 MB/s
                # minimum upload instead of the clip default of 300 s total.
                ok, message = screenrec.send(
                    [path], destination,
                    timeout=max(screenrec.UPLOAD_TIMEOUT, size_mb * 1.0 + 60))
            except Exception as exc:
                ok, message = False, f"{type(exc).__name__}: {exc}"
            finally:
                release_session(hold)
            log.info("meeting video: %.1f MB, sent=%s", size_mb, ok)
            with self._video_msg_lock:
                self._video_say(
                    "done" if ok else "error",
                    "\u2713 Meeting video sent" + note if ok else
                    f"Meeting video kept locally \u2014 send failed: {message}"[:80])

        thread = threading.Thread(target=work, name="meeting-video-send", daemon=False)
        self._meeting_video_sender = thread
        thread.start()

    # ---- agent MCP -------------------------------------------------------
    def _polish(self, text: str) -> str:
        """Optional LLM cleanup ('Flow mode'); returns the input unchanged if off/unavailable."""
        self._polish_error = None
        self._polish_raw = None
        if not (text and self._eff("ai_cleanup")):
            return text
        from . import cleanup
        if not cleanup.provider_ready(self.cfg.cleanup_provider):
            return text
        self.overlay.set_state("transcribing", "Polishing…")
        self._polish_raw = text   # history keeps what was heard next to the polish
        started = time.monotonic()
        polished = cleanup.clean(text, self.cfg.cleanup_provider, self.cfg.cleanup_model,
                                 self.cfg.language, self.cfg.speech_notes,
                                 style=self._eff("cleanup_style"),
                                 custom_instruction=self._eff("cleanup_instruction"),
                                 timeout=cleanup.polish_timeout(text))
        log.info("polish %s in %.1fs (%d words)", "ok" if polished else "failed",
                 time.monotonic() - started, len(text.split()))
        if polished is None:
            # Flow mode was ON and the provider was reachable, yet nothing came
            # back - a dead model id, a revoked key, a quota wall. This used to
            # return the raw text with only a log line, so the words simply got
            # worse and nobody could see why. One log carried 235 of these.
            self._polish_error = cleanup.last_error() or "AI cleanup unavailable"
            log.warning("polish failed, delivering raw text: %s", self._polish_error)
        return polished or text

    def _agent_dispatch(self, req: dict) -> dict:
        op = req.get("op")
        if op == "listen":
            return self.on_agent_listen(req.get("prompt", ""), req.get("timeout", 45), req.get("mode", ""))
        if op == "transcribe":
            return self.on_agent_transcribe(req.get("path", ""), req.get("format", "json"),
                                            req.get("language", ""), req.get("model_size", ""))
        if op == "record_screen":
            return self.on_agent_record_screen(req.get("prompt", ""), req.get("timeout", 300))
        return {"status": "error", "error": f"unknown op: {op}"}

    def on_agent_transcribe(self, path="", fmt="json", language="", model_size="") -> dict:
        import os
        if not path or not os.path.exists(path):
            return {"status": "error", "error": f"file not found: {path}"}
        size = model_size or self.cfg.transcribe_model_size or self.cfg.local_model_size
        try:
            from .engines.transcribe import transcribe_file
            r = transcribe_file(path, language=(language or None), model_size=size)
        except Exception as exc:
            log.exception("agent transcribe failed")
            return {"status": "error", "error": str(exc)}
        out = {"status": "ok", "text": r["text"], "language": r["language"], "duration": r["duration"]}
        fmt = (fmt or "json").lower()
        if fmt in ("srt", "vtt"):
            from . import captions
            out["captions"] = captions.to_srt(r["segments"]) if fmt == "srt" else captions.to_vtt(r["segments"])
        else:
            out["segments"] = r["segments"]
        return out

    def on_agent_listen(self, prompt="", timeout=45, mode="") -> dict:
        import concurrent.futures
        mode = mode or self.cfg.mcp_default_mode
        if (
            self._meeting_active
            or self._busy.locked()
            or self._pending_agent_listen is not None
        ):
            return {"status": "busy", "text": ""}
        if mode == "hands_free":
            return self._agent_listen_hands_free(prompt, timeout)
        # push-to-talk: arm, cue the overlay, wait for the user's normal hotkey cycle.
        fut = concurrent.futures.Future()
        self._pending_agent_listen = {"future": fut}
        self.overlay.show("listening", prompt or "🎙 your agent is listening — hold your hotkey & speak")
        try:
            return fut.result(timeout=max(1, int(timeout)))
        except concurrent.futures.TimeoutError:
            fut.cancel()
            # If the user is mid-utterance when we time out, KEEP _pending_agent_listen
            # set so _finish() routes (and discards) that utterance instead of typing it
            # into the foreground app. If nothing is in flight, disarm so the next normal
            # dictation behaves normally.
            if not self._busy.locked():
                self._pending_agent_listen = None
                self.overlay.hide()
            return {"status": "timeout", "text": ""}

    def _agent_listen_hands_free(self, prompt="", timeout=45) -> dict:
        import time
        from .vad import SilenceEndpointer
        if self._meeting_active or not self._busy.acquire(blocking=False):
            return {"status": "busy", "text": ""}
        try:
            self._clip_engine = self.cfg.engine
            try:
                engine = self._get_engine()
                self._session = engine.start_session(on_partial=self.overlay.set_text)
            except Exception as exc:
                self._fail(str(exc))
                return {"status": "error", "text": "", "error": str(exc)}
            self.overlay.show("listening", prompt or "🎙 your agent is listening…")
            self._set_icon("recording")
            self.recorder.start(on_frame=self._session.feed if engine.streaming else None)
            endpointer = SilenceEndpointer(silence_ms=self.cfg.hands_free_silence_ms)
            deadline = time.time() + max(1, int(timeout))
            while time.time() < deadline:
                time.sleep(0.05)
                if endpointer.feed(self.recorder.level):
                    break
            audio = self.recorder.stop()
            self._set_icon("transcribing")
            if not endpointer.heard_speech:
                self.overlay.hide(); self._set_icon("idle")
                return {"status": "timeout", "text": ""}
            try:
                text = self._session.finish(audio) if self._session else ""
            except Exception as exc:
                text = self._fallback(audio, exc)
            text = apply_replacements(self._polish((text or "").strip()), self.cfg.replacements)
            self.overlay.set_state("done", "↩ sent to agent")
            self._beep(990, 60); self._set_icon("idle")
            return {"status": "ok", "text": text}
        finally:
            self._session = None
            clip_engine = self._clip_engine
            self._release()
            self._trial_notices(clip_engine)

    def _mcp_add_command(self) -> str:
        if getattr(sys, "frozen", False):
            return f'claude mcp add pipevoice -- "{sys.executable}" --mcp'
        return "claude mcp add pipevoice -- python -m wisprlite --mcp"

    def start_mcp_bridge(self) -> None:
        if self._bridge is not None:
            return
        try:
            from .agent_bridge import ControlListener
            self._bridge = ControlListener(self.cfg.mcp_port, self._agent_dispatch)
            self._bridge.start()
            log.info("MCP control bridge on 127.0.0.1:%s", self.cfg.mcp_port)
        except Exception as exc:
            self._bridge = None
            log.warning("MCP bridge failed to start: %s", exc)
            self._fail(f"MCP bridge: {exc}")

    def stop_mcp_bridge(self) -> None:
        if self._bridge is not None:
            try:
                self._bridge.stop()
            except Exception:
                pass
            self._bridge = None

    def toggle_mcp(self) -> None:
        if not self._save_choice("mcp_enabled", not self.cfg.mcp_enabled):
            return
        if self.cfg.mcp_enabled:
            self.start_mcp_bridge()
            self._notify("Agent MCP on. Register once:\n" + self._mcp_add_command())
        else:
            self.stop_mcp_bridge()
        self.tray.update()

    def open_settings(self, tab: str = "", select: str = "", auto: str = "") -> bool:
        """True when the settings process started."""
        import os
        import subprocess

        # The settings window is a separate process, so "open it on the
        # Recordings tab with this clip picked" has to travel as environment.
        env = dict(os.environ)
        if tab:
            env["PV_TAB"] = tab
        if select:
            env["PV_SELECT"] = select
        if auto:
            env["PV_AUTO"] = auto
        try:
            if getattr(sys, "frozen", False):
                subprocess.Popen([sys.executable, "--settings"], env=env)
            else:
                from .autostart import _pythonw

                parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                subprocess.Popen([_pythonw(), "-m", "wisprlite", "--settings"],
                                 cwd=parent, env=env)
            return True
        except Exception as exc:
            self._fail(f"settings: {exc}")
            return False

    def open_history(self) -> None:
        import os
        import subprocess

        try:
            if getattr(sys, "frozen", False):
                subprocess.Popen([sys.executable, "--history"])
            else:
                from .autostart import _pythonw

                parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                subprocess.Popen([_pythonw(), "-m", "wisprlite", "--history"], cwd=parent)
        except Exception as exc:
            self._fail(f"history: {exc}")

    def open_transcribe(self) -> None:
        import os
        import subprocess

        try:
            if getattr(sys, "frozen", False):
                subprocess.Popen([sys.executable, "--transcribe"])
            else:
                from .autostart import _pythonw

                parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                subprocess.Popen([_pythonw(), "-m", "wisprlite", "--transcribe"], cwd=parent)
        except Exception as exc:
            self._fail(f"transcribe: {exc}")

    def open_about(self) -> None:
        import os
        import subprocess

        try:
            if getattr(sys, "frozen", False):
                subprocess.Popen([sys.executable, "--about"])
            else:
                from .autostart import _pythonw

                parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                subprocess.Popen([_pythonw(), "-m", "wisprlite", "--about"], cwd=parent)
        except Exception as exc:
            self._fail(f"about: {exc}")

    def open_feedback(self) -> None:
        import os
        import subprocess

        try:
            if getattr(sys, "frozen", False):
                subprocess.Popen([sys.executable, "--feedback"])
            else:
                from .autostart import _pythonw

                parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                subprocess.Popen([_pythonw(), "-m", "wisprlite", "--feedback"], cwd=parent)
        except Exception as exc:
            self._fail(f"feedback: {exc}")

    def open_profiles(self) -> None:
        import os
        import subprocess

        try:
            if getattr(sys, "frozen", False):
                subprocess.Popen([sys.executable, "--profiles"])
            else:
                from .autostart import _pythonw

                parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                subprocess.Popen([_pythonw(), "-m", "wisprlite", "--profiles"], cwd=parent)
        except Exception as exc:
            self._fail(f"profiles: {exc}")

    def autostart_enabled(self) -> bool:
        return autostart.is_enabled()

    def toggle_autostart(self) -> None:
        try:
            if autostart.is_enabled():
                autostart.disable()
            else:
                autostart.enable()
        except Exception as exc:
            self._fail(f"autostart: {exc}")
        self.tray.update()

    _trial_notice_lock = threading.Lock()

    def _trial_notices(self, clip_engine) -> None:
        """After a clip: leave Cloud when the free minutes are gone, tell the user once,
        and warm the local model before that happens. Never raises.

        One at a time: a second clip waits, then reads what the first one recorded."""
        with App._trial_notice_lock:
            self._trial_notices_locked(clip_engine)

    def _trial_notices_locked(self, clip_engine) -> None:
        try:
            from . import cloud
            trial = cloud.load_trial()
            if cloud.has_licence() or not trial:
                return
            # Also kept in memory: an unwritable trial.json must not repeat a message per clip.
            told = self.__dict__.setdefault("_trial_told", set())
            if trial["ended"]:
                switched = False
                if self.cfg.engine == "cloud":
                    with config.file_lock():   # an engine picked meanwhile waits, then wins
                        fresh = config.Config.load()
                        # Settings may have just saved another engine, or a paid key.
                        if fresh.engine == "cloud" and not cloud.has_licence():
                            fresh.engine = "local"
                            switched = fresh.save("engine")   # else the next clip tries again
                    if switched:
                        self.cfg.engine = "local"
                        self.tray.update()
                        self._prewarm()
                # Said once, and again when the user picked Cloud after the end.
                if switched or (not trial["end_notified"] and "end" not in told):
                    now = "You're now on Free mode, on this PC. " if self.cfg.engine == "local" else ""
                    if self._notify(f"Your free Cloud minutes are used. {now}"
                                    "Cloud is £3 a month: right-click PipeVoice by the clock → Get PipeVoice Cloud…"):
                        told.add("end")   # an undelivered notice is tried again after the next clip
                        cloud.update_trial(trial["id"], end_notified=True)
                return  # an ended trial never gets the 5-minute message
            left_s = trial["cap"] - trial["used"]
            if clip_engine != "cloud":
                return  # nothing to prepare for someone who left Cloud
            if left_s <= 300 and not trial["warned"] and "warned" not in told:
                n = cloud.trial_minutes(trial)[1]
                if self._notify(f"{n} free Cloud minute{'' if n == 1 else 's'} left. "
                                "To keep Cloud, right-click PipeVoice by the clock → Get PipeVoice Cloud…"):
                    told.add("warned")
                    cloud.update_trial(trial["id"], warned=True)
            if (trial["used"] >= trial["cap"] - 600 and "local" not in self._engines
                    and not self._local_warming):
                self._local_warming = True

                def warm():
                    try:
                        self._get_engine("local")
                    except Exception as exc:
                        log.debug("local warm-up failed: %s", exc)
                    finally:
                        self._local_warming = False

                threading.Thread(target=warm, daemon=True).start()
        except Exception:
            log.debug("trial notices failed", exc_info=True)

    def _notify(self, msg: str) -> bool:
        """True when the tray accepted the message; without a tray it only prints."""
        try:
            if self.tray is not None and self.tray.icon is not None:
                self.tray.icon.notify(msg, "Pipevoice")
                return True
        except Exception:
            pass
        print(msg)
        return False

    def check_for_updates(self, manual: bool = False) -> None:
        def work():
            try:
                from . import updater
                info = updater.check()
                if not info:
                    if manual:
                        self._notify("Pipevoice is up to date.")
                    return
                self._notify(f"Updating Pipevoice to {info['version']}…")
                if updater.download_and_run(info):
                    self.quit()
                elif manual:
                    self._notify("Update download failed — try again later.")
            except Exception as exc:
                log.warning("update flow failed: %s", exc)
        threading.Thread(target=work, daemon=True).start()

    def quit(self) -> None:
        self._stop.set()
        self.stop_mcp_bridge()
        self.hotkeys.stop()
        self.clip_hotkeys.stop()
        self.meeting_hotkeys.stop()
        self.screenrec_hotkeys.stop()
        from . import screenrec

        if self._screenrec is not None:
            # Quitting must not throw away what was already recorded: the
            # capture threads are daemons, so without this they die with no
            # mux step and leave no playable file at all.
            try:
                self._finish_screen_recording(ask=False)
            except Exception:
                pass
        finishing = self._screenrec_finishing
        if finishing is not None and finishing.is_alive():
            # Already muxing, transcribing or uploading. That work is on a
            # daemon thread, so returning here would kill it mid-file.
            # Must exceed the scp timeout in screenrec.send, or quitting
            # kills a slow upload that was still perfectly on track.
            finishing.join(timeout=screenrec.UPLOAD_TIMEOUT + 60.0)
        self.bookmark_hotkeys.stop()
        for m in self._voice_mgrs:
            m.stop()
        if self._picker_mgr:
            self._picker_mgr.stop()
        if self._meeting_active:
            try:
                self._meeting.stop()
            finally:
                self._stop_pipefocus()
                self._meeting_active = False
        self.overlay.stop()
        self.tray.stop()

    # ---- live config reload (settings window writes config.json) ----------
    def _watch_config(self) -> None:
        from . import cloud
        licence = cloud.mtime()
        try:
            last = config.CONFIG_PATH.stat().st_mtime
        except Exception:
            last = None
        while not self._stop.is_set():
            time.sleep(1.0)
            if self._meeting_active:
                self._check_meeting_errors()
                self._check_talk_hint()
            if (now := cloud.mtime()) != licence:  # Settings activated or removed a key
                licence = now
                self.tray.update()  # the "Get PipeVoice Cloud…" item follows it
            try:
                mtime = config.CONFIG_PATH.stat().st_mtime
            except Exception:
                continue
            if last is None:
                last = mtime
                continue
            if mtime != last or self.cfg._read_failed:   # started on a locked file: read it now
                try:
                    if self._reload_config() is not False:
                        last = mtime   # a locked file is tried again on the next poll
                except Exception as exc:
                    last = mtime
                    print("config reload error:", exc, file=sys.stderr)

    def _reload_config(self) -> bool:
        # Pick up any API key the settings window just saved to the .env file.
        try:
            config.reload_keys()
        except Exception:
            pass

        old, new = self.cfg, config.Config.load()
        if new._read_failed:   # locked: keep what we have
            return False
        self.cfg = new  # hotkey/mode/output read live via lambdas
        self._meeting.device = config.device_arg(new)
        # A changed "Save meetings to" was ignored until restart, so the next
        # recording silently landed in the old folder.
        self._meeting.base_dir = meetings_dir()
        self._meeting.max_minutes = new.meeting_max_minutes
        self._sync_meeting_video(new)
        self._meeting.retention_sessions = max(
            1, new.meeting_retention_sessions
        )

        engine_keys = ("engine", "gemini_model", "groq_model", "openai_model",
                       "deepgram_model", "local_model_size", "local_device",
                       "local_compute_type", "language", "device", "vocabulary",
                       "deepgram_finish_timeout")
        if any(getattr(old, k) != getattr(new, k) for k in engine_keys):
            self._engines = {}
            self.recorder.device = config.device_arg(new)
            self._prewarm()
        elif not self._engines:
            # engine wasn't built yet (e.g. key was missing) — try now
            self._prewarm()

        if new.overlay and not self.overlay._started:
            self.overlay.enabled = True
            self.overlay.start()
        elif not new.overlay:
            self.overlay.hide()

        if (new.voice_hotkeys != old.voice_hotkeys
                or new.voice_picker_hotkey != old.voice_picker_hotkey):
            self._build_voice_hotkeys()
            self._start_voice_hotkeys()

        self.tray.update()
        self._sync_cloud()
        return True

    # ---- helpers ----------------------------------------------------------
    def _release(self) -> None:
        try:
            self._busy.release()
        except RuntimeError:
            pass

    def _set_icon(self, state: str) -> None:
        if self._meeting_active and state != "error":
            state = "meeting_degraded" if self._meeting_degraded else "meeting"
        self.tray.set_state(state)

    def _fail(self, msg: str) -> None:
        log.error("Pipevoice error: %s", msg)
        self._beep(220, 200)
        self.overlay.set_state("error", msg[:80])
        self.tray.set_state("error")
        timer = threading.Timer(1.6, lambda: self._set_icon("idle"))
        timer.daemon = True
        timer.start()

    def _beep(self, freq: int, ms: int) -> None:
        if self.cfg.sounds and winsound is not None:
            try:
                winsound.Beep(freq, ms)
            except Exception:
                pass

    # ---- run --------------------------------------------------------------
    def _announce_update(self, ver: str) -> None:
        """This launch's notices: About or the update toast, and the sign-up reminder.
        Never two toasts: the reminder replaces "Updated to"."""
        remind = False
        try:
            from . import cloud, welcome
            # Checked again here: the key may have been pasted in Settings since.
            remind = welcome.unfinished_signup and not cloud.has_licence()
            trial = cloud.load_trial()
            show_end = bool(trial and trial["ended"] and not trial["end_shown"]
                            and not cloud.has_licence())
        except Exception:
            log.exception("unfinished sign-up check failed")
            show_end = False
        changed = bool(self.cfg.last_version and self.cfg.last_version != ver)
        updated = f"Updated to Pipevoice {ver}. Tray menu, About, to see what's new."
        try:
            from . import updater as _upd
            # take_pending always runs: it consumes the marker.
            action = _after_update(_upd.take_pending(ver), changed)
            if action == "about":
                self.open_settings(tab="About")
                show_end = False  # one Settings window per launch: the end card waits
            elif action == "toast" and not remind:
                self._notify(updated)
        except Exception:
            log.exception("post-update About failed")
            if changed and not remind:
                self._notify(updated)
        if show_end:
            try:
                if self.open_settings(tab="Settings", select="cloud"):
                    cloud.update_trial(trial["id"], end_shown=True)   # else: tried again at the next launch
                    remind = False  # the card replaces the sign-up reminder
            except Exception:
                log.exception("trial end card failed")
        if remind:
            self._notify(welcome.UNFINISHED_TOAST)

    def _acquire_single_instance(self) -> bool:
        import socket

        self._lock_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self._lock_sock.bind(("127.0.0.1", 49517))
            self._lock_sock.listen(1)
            return True
        except OSError:
            return False

    def run(self) -> None:
        if not self._acquire_single_instance():
            print("Pipevoice is already running.", file=sys.stderr)
            return

        # Upgrade any legacy per-app profile overrides into named Voices on launch,
        # so a normal start (not just opening the profiles editor) migrates them.
        try:
            from . import voices
            if voices.migrate_profiles(self.cfg):
                self.cfg.save()
        except Exception:
            pass

        # First run: if a cloud engine has no key, ask for it in a dialog.
        from . import keyprompt

        keyprompt.ensure_api_key(self.cfg)

        # One-time, dismissible "star us on GitHub" nudge (counts launches, shows once).
        try:
            if not _WELCOMED:  # one window per launch
                from . import star_prompt
                star_prompt.maybe_show(self.cfg)
        except Exception:
            pass

        self.overlay.start()
        self.tray.start()
        self.hotkeys.start()
        self.clip_hotkeys.start()
        self.meeting_hotkeys.start()
        self.screenrec_hotkeys.start()
        self.bookmark_hotkeys.start()
        self.read_aloud_hotkeys.start()
        self._start_voice_hotkeys()
        if self.cfg.mcp_enabled:
            self.start_mcp_bridge()
        self._prewarm()
        threading.Thread(target=self._watch_config, daemon=True).start()
        try:
            from . import updater
            updater.cleanup_old()
        except Exception:
            pass
        # If the version changed since last run, we were just updated -> tell the user.
        from . import __version__ as _ver
        # Did WE just install this? The installer relaunches with
        # /RESTARTAPPLICATIONS, which brings the app back the way it was - a
        # tray icon, nothing open - so an update the user asked for finished
        # with no window and no way to see what changed. Land on About instead.
        # Gated on the marker, not on the version alone: a hand reinstall or a
        # restored backup also changes the version, and a tray app that starts
        # at boot must not open a window uninvited.
        self._announce_update(_ver)
        if self.cfg.last_version != _ver:
            self.cfg.last_version = _ver
            try:
                self.cfg.save()
            except Exception:
                pass
        try:
            from . import usage
            threading.Thread(target=usage.maybe_send, args=(self.cfg,), daemon=True).start()
        except Exception:
            log.debug("usage count not started", exc_info=True)
        self._sync_cloud()
        if self.cfg.auto_update:
            self.check_for_updates(manual=False)

        print("Pipevoice running.")
        print(f"  Engine: {self.cfg.engine}   Mode: {self.cfg.mode}   Hotkey: [{self.cfg.hotkey}]")
        print(f"  Output: {self.cfg.output_mode}   Overlay: {self.cfg.overlay}")
        if not self.tray.ok:
            print("  (tray icon unavailable — install pystray + Pillow for the menu)")
        print("  Right-click the tray icon for settings.  Ctrl+C here to quit.")

        try:
            while not self._stop.is_set():
                time.sleep(0.2)
        except KeyboardInterrupt:
            self.quit()


def _setup_logging() -> None:
    try:
        logging.basicConfig(
            filename=str(config.config_dir() / "pipevoice.log"),
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(message)s",
        )
    except Exception:
        pass


def _welcome_due() -> bool:
    try:
        from . import welcome
        return welcome.due(config.Config.load())
    except Exception:
        log.exception("welcome check failed")
        return False


def main() -> None:
    global _WELCOMED
    _setup_logging()
    # Where each key came from. Without this, "DEEPGRAM_API_KEY is not set" on a
    # machine that has one is a mystery — three .env files can supply it and the
    # log never said which won. Names and paths only, never key values.
    try:
        logging.info("api keys: %s", config.key_sources_summary())
    except Exception:
        pass
    if not config.CONFIG_PATH.exists():
        # First run: a welcome/tutorial splash, then (if they continue) the
        # settings window pre-filled with the defaults. Start-at-login on too.
        try:
            from . import autostart, settings, welcome
            autostart.enable()
            first = config.Config.load()
            first.welcome_v2_seen = first.cloud_trial_seen = True  # a new install never gets the update welcome
            first.save()  # also writes config.json so we don't re-prompt
            # show_welcome() returns True unless the user explicitly pressed
            # "I'll set up later". Closing the window is not a choice to skip —
            # treating it as one dropped a brand-new user straight to the tray
            # with nothing on screen, which reads as "it minimised itself".
            if welcome.show_welcome():
                settings.main(first_run=True)
        except Exception:
            log.exception("first-run setup failed")
    elif _welcome_due():
        # Updated from before this welcome screen, or before its free trial: show it once.
        try:
            from . import settings, welcome
            seen = config.Config.load()
            trial_only = seen.welcome_v2_seen
            seen.welcome_v2_seen = seen.cloud_trial_seen = True
            # Before the window, so a crash cannot loop it. Not saved: the trial offer waits,
            # or it would hold up dictation at every launch.
            if seen.save() or not trial_only:
                go = welcome.show_welcome(existing=True)
                _WELCOMED = True  # only once they have seen it
                if go:
                    settings.main()
        except Exception:
            _WELCOMED = False
            log.exception("update welcome failed")
    log.info("Pipevoice starting (engine=%s)", config.Config.load().engine)
    try:
        App().run()
    except Exception:
        log.exception("fatal error")
        raise


if __name__ == "__main__":
    main()
