"""PipeVoice Cloud (batch): POSTs the clip to pipevoice.app with the licence key.

Every failure raises, so app._fallback runs the same audio through local Whisper.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

import numpy as np

from .. import cloud, config
from .base import Engine, OnPartial, Session
from .openai_engine import _wav_bytes

MAX_WAV_BYTES = 4_400_000
MAX_PROMPT_CHARS = 800
# The server takes one upload of at most 4.4 MB (~137 s of 16 kHz int16), so longer
# dictation is cut into chunks at the quietest moment near each 120 s mark.
SAMPLE_RATE = 16_000
CHUNK_SAMPLES = 120 * SAMPLE_RATE
SEARCH_SAMPLES = 10 * SAMPLE_RATE  # look for a pause in the last 10 s of each chunk
FRAME = SAMPLE_RATE * 3 // 10      # 0.3 s frames


def split_audio(audio: np.ndarray) -> list:
    """Chunks of at most CHUNK_SAMPLES, each cut at the quietest 0.3 s frame near its end."""
    chunks, start, n = [], 0, len(audio)
    while n - start > CHUNK_SAMPLES:
        lo = start + CHUNK_SAMPLES - SEARCH_SAMPLES
        window = np.abs(audio[lo:start + CHUNK_SAMPLES].astype(np.float32))
        frames = window[: len(window) // FRAME * FRAME].reshape(-1, FRAME).mean(axis=1)
        cut = lo + int(np.argmin(frames)) * FRAME + FRAME // 2
        chunks.append(audio[start:cut])
        start = cut
    chunks.append(audio[start:])
    return chunks

# Trial 403 (server switch off): send no trial clips until this monotonic time.
_trial_blocked_until = 0.0
TRIAL_BLOCK_SECONDS = 3600
TRIAL_USED = "Free Cloud minutes used"
TRIAL_UNAVAILABLE = "The free trial is not available right now"
TRIAL_BUSY = "The free trial is busy"
CLOUD_OFF = "Cloud is off"

_ERRORS = {401: "Cloud licence not valid", 402: "Cloud monthly limit reached",
           413: "Clip too long for Cloud"}


class _CheckedBody(bytes):
    """The WAV, checked once more at the moment its first byte is sent, under the settings
    lock: a save that finished before this point stops the upload (the server never gets
    a whole body, so nothing is transcribed or counted); a later save comes after it began."""

    def __new__(cls, wav, route, key):
        self = super().__new__(cls, wav)
        self._route, self._key, self._pos = route, key, 0
        return self

    def read(self, n=-1):
        if self._pos == 0:
            try:
                with config.file_lock():
                    if not cloud.allowed_now(self._route):
                        raise _Refused(CLOUD_OFF)
                    if cloud.credential() != self._key:
                        raise _Refused("Cloud licence not valid")
            except OSError:
                raise _Refused("Cloud unavailable") from None
        end = len(self) if n is None or n < 0 else self._pos + n
        chunk = bytes(self[self._pos:end])
        self._pos += len(chunk)
        return chunk


class _Refused(Exception):
    """Raised from the upload's first read: no audio byte has left this PC."""


class _CloudSession(Session):
    def __init__(self, engine: "CloudEngine") -> None:
        self._engine = engine
        self._paid = cloud.has_licence()   # a licence removed mid-clip must not move the clip to the trial
        # settings -> engine name for THIS clip. Default: the main engine.
        # app._on_start sets the clip's own Voice or app-profile route.
        self.route = lambda c: c.engine

    def finish(self, audio: np.ndarray) -> str:
        if audio is None or audio.size == 0:
            return ""
        # any chunk failing raises, so app._fallback still gets the whole clip
        parts = [self._send(_wav_bytes(chunk)) for chunk in split_audio(audio)]
        return " ".join(p for p in parts if p)

    def _send(self, wav: bytes) -> str:
        if len(wav) > MAX_WAV_BYTES:
            raise RuntimeError("Clip too long for Cloud")
        key = cloud.credential()  # read for every part: the trial may end between parts
        if not key:  # removed during this utterance: upload nothing
            trial = cloud.load_trial()
            raise RuntimeError(TRIAL_USED if trial and trial["ended"] else "Cloud licence not valid")
        is_trial = key.startswith("pvt_")
        if is_trial and self._paid:
            raise RuntimeError("Cloud licence not valid")
        if is_trial and time.monotonic() < _trial_blocked_until:
            raise RuntimeError(TRIAL_UNAVAILABLE)
        url = cloud.stt_url()
        if self._engine.language:
            url += "?" + urllib.parse.urlencode({"lang": self._engine.language})
        headers = {"Authorization": "Bearer " + key,
                   "Content-Type": "audio/wav", "User-Agent": cloud.USER_AGENT}
        if self._engine.prompt:
            headers["X-Prompt"] = urllib.parse.quote(self._engine.prompt[:MAX_PROMPT_CHARS], safe="")
        headers["Content-Length"] = str(len(wav))
        req = urllib.request.Request(url, data=_CheckedBody(wav, self.route, key),
                                     method="POST", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = json.loads(resp.read())
            text = body["text"].strip()
            if is_trial and body.get("trial") is True:
                self._save_usage(key, body)
            return text
        except _Refused as exc:
            raise RuntimeError(str(exc)) from None
        except urllib.error.HTTPError as exc:
            if is_trial:
                self._trial_error(key, exc)
            raise RuntimeError(_ERRORS.get(exc.code, "Cloud unavailable")) from exc
        except Exception as exc:
            raise RuntimeError("Cloud unavailable") from exc

    @staticmethod
    def _save_usage(trial_id: str, body: dict) -> None:
        used, cap = body.get("used_seconds"), body.get("cap_seconds")
        if not all(cloud.good_number(v) for v in (used, cap)):
            return
        cloud.update_trial(trial_id, used=used, cap=cap, **({"ended": True} if used >= cap else {}))

    @staticmethod
    def _trial_error(trial_id: str, exc: urllib.error.HTTPError) -> None:
        """A trial reply the paid path would word differently. Returns for other errors."""
        global _trial_blocked_until
        try:
            body = json.loads(exc.read())
        except Exception:
            body = None
        name = body.get("error") if isinstance(body, dict) else None
        if exc.code == 402 and name == "trial_used":
            fields = {"ended": True}
            used, cap = body.get("used_seconds"), body.get("cap_seconds")
            if all(cloud.good_number(v) for v in (used, cap)):
                fields.update(used=used, cap=cap)
            cloud.update_trial(trial_id, **fields)
            raise RuntimeError(TRIAL_USED) from exc
        if exc.code == 403 and name == "trial_unavailable":
            _trial_blocked_until = time.monotonic() + TRIAL_BLOCK_SECONDS
            raise RuntimeError(TRIAL_UNAVAILABLE) from exc
        if exc.code == 503 and name == "trial_busy":
            raise RuntimeError(TRIAL_BUSY) from exc
        if exc.code == 402:  # a trial never says "monthly limit"
            raise RuntimeError("Cloud unavailable") from exc


class CloudEngine(Engine):
    name = "cloud"
    streaming = False

    def __init__(self, language: Optional[str] = None, prompt: str = "") -> None:
        self.language = language or None
        self.prompt = (prompt or "").strip()

    def start_session(self, on_partial: Optional[OnPartial] = None) -> Session:
        return _CloudSession(self)
