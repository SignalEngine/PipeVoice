"""Configuration: persisted user settings + secrets from the environment.

Non-secret settings live in %APPDATA%\\Pipevoice\\config.json so the tray menu
can change them at runtime. API keys are read from the environment / .env only
and are never written to disk.
"""

from __future__ import annotations

import contextlib
import copy
import json
import logging
import os
import sys
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .voices import STARTER_VOICES
from .meeting import DEFAULT_BOOKMARK_PHRASES

APP_NAME = "Pipevoice"


def config_dir() -> Path:
    base = os.getenv("APPDATA") or str(Path.home())
    d = Path(base) / APP_NAME
    try:
        d.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    return d


CONFIG_PATH = config_dir() / "config.json"


_lock_held = threading.local()


@contextlib.contextmanager
def file_lock():
    """Cross-process lock for read-modify-write of the files in the config dir.

    Never deleted. Tries for 2 s, then OSError. A thread that holds it may take it
    again, so a caller can keep it from load() through save()."""
    if getattr(_lock_held, "on", False):
        yield
        return
    with _file_lock():
        _lock_held.on = True
        try:
            yield
        finally:
            _lock_held.on = False


@contextlib.contextmanager
def _file_lock():
    fh = open(config_dir() / "pipevoice.lock", "a+b")
    try:
        deadline = time.monotonic() + 2.0
        while True:
            try:
                if sys.platform == "win32":
                    import msvcrt
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise OSError("config lock is busy")
                time.sleep(0.02)
        try:
            yield
        finally:
            try:
                if sys.platform == "win32":
                    import msvcrt
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
    finally:
        fh.close()


def _load_env() -> None:
    """Load API keys from .env — config dir first, then the exe's dir, then cwd.

    A key that is present but BLANK does not count as set. That one rule is the
    whole fix for "Deepgram API key is missing" on an install that plainly had
    one: the installer used to seed {app}\\.env from .env.example, which ships
    `DEEPGRAM_API_KEY=` empty, and python-dotenv's override=False treats "" as
    already-set. So the blank line won and the real key in %APPDATA% was never
    read. It only bit the SHIPPED build: PyInstaller sets sys.frozen, which is
    what makes dotenv search the working directory — and every Windows shortcut
    starts Pipevoice with its working directory set to {app}.

    Order is now explicit rather than a side effect of which call ran first.
    %APPDATA%\\Pipevoice\\.env is the store of record because that is where
    Settings and the first-run prompt write.
    """
    _apply_env_files(override=False)


def reload_keys() -> None:
    """Re-read the .env files after the user saves a key, and adopt the changes.

    Same precedence as startup, and the same blank rule — this used to be a bare
    load_dotenv(override=True) on the config dir alone, which read only one of
    the three locations and would happily overwrite a working key with an empty
    string if the file carried a blank line for it.
    """
    _apply_env_files(override=True)


def _env_paths() -> list:
    """The .env files we read, in precedence order. First non-blank value wins."""
    paths = [config_dir() / ".env"]
    try:
        paths.append(Path(sys.executable).resolve().parent / ".env")
    except Exception:
        pass
    try:
        from dotenv import find_dotenv

        found = find_dotenv(usecwd=True)
        if found:
            paths.append(Path(found))
    except Exception:
        pass
    return paths


# Keys this process took from a .env file. A reload may replace those; it must
# not touch a variable the user exported in their own environment, which outranks
# every file and is nobody's business but theirs.
_FROM_FILE: set = set()

# Which .env supplied each key, for the startup log. Diagnosing "the key is
# missing" took a theory and a repro because nothing recorded WHERE each key
# came from — with three candidate files, that is the one fact that settles it.
KEY_SOURCES: dict = {}


def _apply_env_files(*, override: bool) -> None:
    try:
        from dotenv import dotenv_values
    except Exception:
        return
    seen = set()
    for p in _env_paths():
        try:
            if not p.exists():
                continue
            for k, v in dotenv_values(p).items():
                if k in seen or not (v or "").strip():
                    continue
                seen.add(k)   # a later file must not undercut an earlier one
                current = os.environ.get(k, "").strip()
                if current and not (override and k in _FROM_FILE):
                    continue
                os.environ[k] = v
                _FROM_FILE.add(k)
                KEY_SOURCES[k] = str(p)
        except Exception:
            pass


def key_sources_summary() -> str:
    """One log line: where each API key came from. NEVER the key itself."""
    names = ("DEEPGRAM_API_KEY", "GEMINI_API_KEY", "GROQ_API_KEY",
             "OPENAI_API_KEY", "OPENROUTER_API_KEY")
    bits = []
    for name in names:
        if not os.getenv(name, "").strip():
            bits.append(f"{name}=MISSING")
        else:
            bits.append(f"{name}<-{KEY_SOURCES.get(name, 'environment')}")
    files = [str(p) for p in _env_paths() if p.exists()]
    return f"cwd={os.getcwd()} env files={files or 'none'} | " + " ".join(bits)


_load_env()


@dataclass
class Config:
    engine: str = "gemini"          # gemini | groq | deepgram | local (openai = legacy)
    mode: str = "ptt"               # ptt | toggle
    hotkey: str = "ctrl+\\"          # any key/combo, e.g. "ctrl+alt", "f9"
    clipboard_hotkey: str = "right ctrl+right shift"  # 2nd hotkey -> dictate to clipboard (no typing); safe to hold. "" = off
    # Defaults, not blanks: shipped as "" these features were invisible to anyone
    # who never opened Settings. Ctrl+Alt, not Ctrl+Shift+M (Teams mute; the
    # hook does not suppress keys, so it would mute you as it started recording).
    meeting_hotkey: str = "ctrl+alt+m"   # toggle meeting capture; "" = disabled
    bookmark_hotkey: str = "ctrl+alt+b"  # mark the current moment while a meeting records
    bookmark_acoustic: bool = False # double-snap detector, opt-in
    bookmark_sensitivity: float = 0.5
    bookmark_phrases: str = DEFAULT_BOOKMARK_PHRASES
    meeting_max_minutes: int = 240  # safety cap for an unattended meeting capture
    meeting_retention_sessions: int = 20  # newest local meeting sessions to keep
    meeting_auto_name: bool = False  # also use AI (name, promises) on LOCALLY transcribed meetings (Deepgram ones always do)
    meeting_auto_transcribe: bool = False  # transcribe a meeting as soon as it ends
    meeting_video: bool = False  # also record the screen during meetings
    meeting_video_fps: int = 10  # 4 looked choppy on a real call
    meeting_video_send: bool = False  # scp the finished video to screenrec_destination when the meeting ends
    output_mode: str = "paste"      # type | paste (paste restores your clipboard after)
    language: str = ""              # "" = auto-detect; else ISO code e.g. "en"
    device: str = ""                # mic index or name substring; "" = default
    gemini_model: str = "gemini-3.1-flash-lite"   # free tier; one key also powers AI polish
    groq_model: str = "whisper-large-v3-turbo"    # real Whisper, ~9x cheaper than OpenAI
    openai_model: str = "whisper-1"
    deepgram_model: str = "nova-3"
    local_model_size: str = "base.en"
    local_device: str = "auto"        # auto | cpu | cuda  (faster-whisper device)
    local_compute_type: str = "int8"  # int8 | int8_float16 | float16 | float32
    overlay: bool = True
    sounds: bool = False
    auto_update: bool = True         # check GitHub for a newer release on startup and install it
    usage_count: bool = True         # send one anonymous daily count: version + random install id
    min_seconds: float = 0.35       # ignore taps shorter than this
    ai_cleanup: bool = True         # polish transcript with an LLM
    cleanup_provider: str = "gemini"  # gemini(free) | openai | openrouter | ollama (all OpenAI-compatible)
    cleanup_model: str = ""           # blank = the provider's default model
    cleanup_style: str = "tidy"       # tidy | prompt | custom — how Flow mode polishes
    cleanup_instruction: str = ""     # the instruction used when cleanup_style == "custom"
    auto_enter: bool = False        # press Enter after typing (hands-free send)
    vocabulary: str = ""            # comma-separated terms to bias recognition
    starter_vocab: bool = True      # seed dev terms so they work on install
    starter_vocab_seeded: bool = False   # one-time marker; see apply_starter_vocab
    speech_notes: str = ""          # free text about the user's accent / speech, fed to AI cleanup
    replacements: dict = field(default_factory=dict)  # {wrong: right} post-fixes
    voices: list = field(default_factory=lambda: copy.deepcopy(STARTER_VOICES))
    voice_hotkeys: list = field(default_factory=list)   # [{"hotkey": "...", "voice": "name"}]
    voice_picker_hotkey: str = ""                        # "" = picker off
    key_prompt_skipped_for: str = ""  # engine the user dismissed the key prompt for (stops re-nagging)
    voice_commands: bool = True       # spoken commands: "new line", "scratch that", "send it"
    history_enabled: bool = True      # keep a local dictation history (history.jsonl)
    history_size: int = 50            # entries shown in the history viewer
    deepgram_finish_timeout: float = 6.0  # seconds to wait for Deepgram's final words
    paste_speed: str = "normal"       # fast | normal | slow — clipboard-paste timing
    last_version: str = ""            # app version last run, to detect a fresh update
    meeting_hotkey_migrated: bool = False  # one-time Teams-clash move (ctrl+shift+m -> ctrl+alt+m)
    paste_default_migrated: bool = False  # one-time type -> paste move for existing installs
    launches: int = 0                 # count of app starts (for the one-time star nudge)
    star_prompt_shown: bool = False   # one-time "star us on GitHub" nudge already shown
    welcome_v2_seen: bool = False     # saw the Cloud-era welcome screen; updaters see it once
    cloud_trial_seen: bool = False    # saw that screen with the free trial on it; see welcome.due
    profiles: list = field(default_factory=list)  # per-app behaviour overrides
    # Agent MCP server (listen + transcribe). Off by default; opt-in via the tray.
    mcp_enabled: bool = False
    mcp_port: int = 49518             # loopback control bridge (distinct from the 49517 lock)
    mcp_default_mode: str = "push_to_talk"  # push_to_talk | hands_free  (for `listen`)
    hands_free_silence_ms: int = 800  # trailing silence that ends a hands-free capture
    transcribe_model_size: str = ""   # blank = reuse local_model_size
    meetings_dir: str = ""            # where recordings are stored; blank = machine-local default
    knowledge_dir: str = ""           # docs folder (MD/TXT/PDF) for after-call answers
    knowledge_url: str = ""           # one web page of docs for after-call answers
    update_channel: str = "stable"    # stable | beta — beta also sees prereleases
    pipefocus: bool = False           # live focus nudges during a meeting (Deepgram only)
    live_answers: bool = True         # pop up doc answers when the other side asks (Deepgram only)
    meeting_topic_cards: bool = False  # also a doc card for the current topic (needs live_answers)
    meeting_talk_hint: bool = False   # hint when you did most of the talking (loudness only)
    # Screen recorder — off until a hotkey is set, like meeting capture.
    screenrec_hotkey: str = "ctrl+alt+r"  # drag a region, record it with narration
    screenrec_destination: str = ""   # scp target, e.g. root@host:/path/inbox-files/
    screenrec_keep_local: bool = True # keep the files after a successful send
    screenrec_dir: str = ""           # blank = %USERPROFILE%\\Videos\\PipeVoice
    screenrec_fps: int = 12           # pure-python capture; 10-15 is realistic at 1080p
    # Read Aloud — OCR + speech via WinRT. "" = off, like meeting/screenrec hotkeys.
    # Base = drag a region, +Shift = whole screen, +Ctrl = the focused window.
    read_aloud_hotkey: str = ""
    read_aloud_tts: str = "windows"   # windows | deepgram | elevenlabs
    read_aloud_voice: str = ""        # "" = the system default WinRT voice; tier-specific otherwise
    read_aloud_elevenlabs_voice_id: str = ""  # bring-your-own voice ID, per-account catalogue
    read_aloud_rate: float = 1.0      # 0.5-2.0, passed straight to SpeechSynthesisStream
    read_aloud_ocr_language: str = "" # "" = user's profile languages
    read_aloud_clipboard: bool = True # also copy the recognized text; never silent about it
    read_aloud_quiet_with_screenreader: bool = False  # default OFF: speak even with NVDA/JAWS running
    read_aloud_last_mode: str = "read_all"  # read_all | summarise - remembered, highlighted next time

    @property
    def meetings_keep(self) -> int:
        """Compatibility name used by the Meetings settings UI."""
        return self.meeting_retention_sessions

    @meetings_keep.setter
    def meetings_keep(self, value: int) -> None:
        self.meeting_retention_sessions = int(value)

    _read_failed = False   # no annotation: a plain attribute, not a dataclass field
    _base = None           # the settings as last read or written; save() writes only what differs

    @classmethod
    def load(cls) -> "Config":
        cfg = cls()
        text = None
        if CONFIG_PATH.exists():
            for attempt in range(3):   # a locked file is not an empty one
                try:
                    text = CONFIG_PATH.read_text(encoding="utf-8")
                    break
                except UnicodeDecodeError:
                    text = ""   # damaged content, not a locked file
                    break
                except OSError:
                    if attempt < 2:
                        time.sleep(0.05)
            else:
                cfg._read_failed = True   # defaults to look at; save() keeps the disk values
                cfg._base = asdict(cfg)
                logging.getLogger("wisprlite").warning("config.json could not be read")
                return cfg
        if text is not None:
            try:
                data = json.loads(text)
                for k, v in data.items():
                    if hasattr(cfg, k):
                        current = getattr(cfg, k)
                        try:
                            if type(current) is int:
                                v = int(v)
                            elif type(current) is float:
                                v = float(v)
                        except (TypeError, ValueError):
                            continue
                        setattr(cfg, k, v)
                cfg._base = asdict(cfg)   # before the migrations, so they count as changes
            except Exception:
                pass
            # An existing install has never seen the starter vocabulary, and the
            # 1,760 of them are most of the users. Seed once here too.
            changed = cfg.apply_starter_vocab()
            changed = cfg.migrate_paste_default() or changed
            changed = cfg.migrate_meeting_hotkey() or changed
            if cfg.output_mode == "type":   # typing is gone; every load, not once
                cfg.output_mode = "paste"
                changed = True
            if changed:
                cfg.save()
        else:
            # First run: seed a few settings from the environment, then persist.
            cfg.engine = os.getenv("WISPRLITE_ENGINE", cfg.engine)
            cfg.hotkey = os.getenv("WISPRLITE_HOTKEY", cfg.hotkey)
            cfg.mode = os.getenv("WISPRLITE_MODE", cfg.mode)
            cfg.language = os.getenv("WISPRLITE_LANG", cfg.language)
            cfg.device = os.getenv("WISPRLITE_DEVICE", cfg.device)
            cfg.openai_model = os.getenv("WISPRLITE_MODEL", cfg.openai_model)
            cfg.apply_starter_vocab()
            cfg.paste_default_migrated = True   # born on paste; nothing to migrate
            cfg.meeting_hotkey_migrated = True
            cfg._base = asdict(cfg)   # nothing here is a user's change: a file made meanwhile wins
            if cfg.save():   # marker included, so it never runs twice
                try:
                    if json.loads(CONFIG_PATH.read_text(encoding="utf-8")) != asdict(cfg):
                        return cls.load()
                except (OSError, ValueError):
                    pass
        return cfg

    def migrate_paste_default(self) -> bool:
        """Move an existing install from letter-by-letter typing to paste, ONCE.

        "type" was the default, and config.json saves every field, so a saved
        "type" cannot be told apart from a deliberate choice. Switch it once,
        marked by `paste_default_migrated`; pick "type" again afterwards and it
        stays. True if anything changed.
        """
        if self.paste_default_migrated:
            return False
        self.paste_default_migrated = True
        if self.output_mode == "type":
            self.output_mode = "paste"
        return True

    def migrate_meeting_hotkey(self) -> bool:
        """Move Ctrl+Shift+M (Teams' mute toggle) to Ctrl+Alt+M, ONCE."""
        if self.meeting_hotkey_migrated:
            return False
        self.meeting_hotkey_migrated = True
        keys = lambda k: frozenset(p for p in str(k or "").lower().replace(" ", "").split("+") if p)
        others = [getattr(self, f) for f in vars(self) if f.endswith("hotkey") and f != "meeting_hotkey"]
        others += [v.get("hotkey") for v in (self.voice_hotkeys or []) if isinstance(v, dict)]
        target = keys("ctrl+alt+m")
        # Never move onto keys another hotkey fires on (same keys, or a subset like ctrl+alt).
        clash = any(k and k <= target for k in map(keys, others))
        if keys(self.meeting_hotkey) == keys("ctrl+shift+m") and not clash:
            self.meeting_hotkey = "ctrl+alt+m"
        return True

    def apply_starter_vocab(self) -> bool:
        """Seed the dev terms every engine mishears. True if anything changed.

        Both `vocabulary` and `replacements` have shipped EMPTY since they were
        added, so the feature only ever worked for someone who found Settings and
        typed a list by hand. Merged, never assigned: anything the user already
        set wins.

        Runs ONCE, tracked by `starter_vocab_seeded`. Re-running on every load
        would be idempotent against the file but wrong against the user - delete
        a term you do not want and it would reappear at the next launch, which is
        the app arguing with you.
        """
        if not self.starter_vocab or self.starter_vocab_seeded:
            return False
        try:
            from . import starter_vocab

            self.vocabulary, self.replacements = starter_vocab.merge_into(
                self.vocabulary, self.replacements)
            self.starter_vocab_seeded = True
            return True
        except Exception:
            # Never stop the app loading over a word list. But log it: a broken
            # starter_vocab retries on EVERY launch, and swallowed silently that
            # is a permanent no-op nobody can diagnose.
            logging.getLogger("wisprlite").warning(
                "starter vocabulary could not be applied", exc_info=True)
            return False

    def save(self, *always: str) -> bool:
        """True when the file was written; False when it failed.

        Writes only the fields that differ from what was read (or are named in
        `always`); the rest keep the value on disk, so an old copy of the settings
        cannot undo what another window saved."""
        try:
            with file_lock():
                disk = None
                if CONFIG_PATH.exists():
                    text = None
                    for attempt in range(3):
                        try:
                            text = CONFIG_PATH.read_text(encoding="utf-8")
                            break
                        except UnicodeDecodeError:
                            break   # damaged: rewritten whole
                        except OSError:
                            if attempt == 2:
                                logging.getLogger("wisprlite").warning("config not saved: the file could not be read")
                                return False
                            time.sleep(0.05)
                    try:
                        disk = json.loads(text) if text is not None else None
                    except ValueError:
                        disk = None
                    if not isinstance(disk, dict):
                        disk = None
                mine = asdict(self)
                if self._base is None or disk is None:
                    out = mine
                else:
                    out = {k: (v if k in always or k not in disk or v != self._base.get(k) else disk[k])
                           for k, v in mine.items()}
                tmp = CONFIG_PATH.with_suffix(".tmp")
                tmp.write_text(json.dumps(out, indent=2), encoding="utf-8")
                os.replace(tmp, CONFIG_PATH)
                self._base = mine
                return True
        except Exception:
            return False


def editor_list(cards, row, apply) -> list:
    """What a list editor saves. A new card saves its form row (None: skipped). A card read
    from disk keeps its item exactly as read, with only the fields written in this window
    changed by `apply(item, card, touched)` (None: the user emptied it, so it goes)."""
    out = []
    for card in cards:
        orig = card.get("orig")
        item = row(card) if orig is None else (
            apply(dict(orig), card, card["touched"]) if card.get("touched") else orig)
        if item:
            out.append(item)
    return out


def watch_card(card) -> None:
    """Mark a card touched on any write to one of its fields, even one that keeps the same
    text after trimming: equal after normalising is not proof nobody edited it."""
    import tkinter as tk
    for k, v in list(card.items()):
        if isinstance(v, tk.Variable):
            v.trace_add("write", lambda *_a, c=card, k=k: c.setdefault("touched", set()).add(k))


def save_editor_list(field: str, opened: list, out: list) -> str:
    """Save one list from an editor window: "same" (nothing to save), "saved", "changed"
    (another window saved this list since this one opened: nothing written; merging
    first-match lists could route a clip somewhere nobody chose) or "failed"."""
    opened = [i for i in opened or [] if isinstance(i, dict)]
    if out == opened:
        return "same"
    try:
        with file_lock():
            fresh = Config.load()
            if fresh._read_failed:
                return "failed"
            if [i for i in getattr(fresh, field) or [] if isinstance(i, dict)] != opened:
                return "changed"
            setattr(fresh, field, out)
            return "saved" if fresh.save(field) else "failed"
    except OSError:
        return "failed"


def save_api_key(env_name: str, value: str) -> None:
    """Persist an API key to %APPDATA%\\Pipevoice\\.env and the live process."""
    value = (value or "").strip()
    if not value:
        return
    os.environ[env_name] = value
    path = config_dir() / ".env"
    lines = []
    if path.exists():
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except Exception:
            lines = []
    out, replaced = [], False
    for ln in lines:
        if ln.strip().startswith(env_name + "="):
            out.append(f"{env_name}={value}")
            replaced = True
        else:
            out.append(ln)
    if not replaced:
        out.append(f"{env_name}={value}")
    try:
        path.write_text("\n".join(out) + "\n", encoding="utf-8")
    except Exception:
        pass


def asset_path(name: str) -> str | None:
    """Locate a bundled asset (works from source and PyInstaller onefile)."""
    candidates = []
    base = getattr(sys, "_MEIPASS", None)
    if base:
        candidates.append(Path(base) / "assets" / name)
    candidates.append(Path(__file__).resolve().parent.parent / "assets" / name)
    for c in candidates:
        try:
            if c.exists():
                return str(c)
        except Exception:
            pass
    return None


def openai_key() -> str:
    return os.getenv("OPENAI_API_KEY", "").strip()


def deepgram_key() -> str:
    return os.getenv("DEEPGRAM_API_KEY", "").strip()


def gemini_key() -> str:
    return os.getenv("GEMINI_API_KEY", "").strip()


def groq_key() -> str:
    return os.getenv("GROQ_API_KEY", "").strip()


def openrouter_key() -> str:
    return os.getenv("OPENROUTER_API_KEY", "").strip()


def elevenlabs_key() -> str:
    return os.getenv("ELEVENLABS_API_KEY", "").strip()


def device_arg(cfg: Config):
    """Return a sounddevice-compatible device selector (int index, name, or None)."""
    d = (cfg.device or "").strip()
    if not d:
        return None
    try:
        return int(d)
    except ValueError:
        return d
