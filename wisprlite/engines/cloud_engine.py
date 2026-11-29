"""PipeVoice Cloud (batch): POSTs the clip to pipevoice.app with the licence key.

Every failure raises, so app._fallback runs the same audio through local Whisper.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

import numpy as np

from .. import cloud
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

_ERRORS = {401: "Cloud licence not valid", 402: "Cloud monthly limit reached",
           413: "Clip too long for Cloud"}


class _CloudSession(Session):
    def __init__(self, engine: "CloudEngine") -> None:
        self._engine = engine

    def finish(self, audio: np.ndarray) -> str:
        if audio is None or audio.size == 0:
            return ""
        # any chunk failing raises, so app._fallback still gets the whole clip
        parts = [self._send(_wav_bytes(chunk)) for chunk in split_audio(audio)]
        return " ".join(p for p in parts if p)

    def _send(self, wav: bytes) -> str:
        if len(wav) > MAX_WAV_BYTES:
            raise RuntimeError("Clip too long for Cloud")
        key = cloud.load().get("key")
        if not key:  # removed during this utterance: upload nothing
            raise RuntimeError("Cloud licence not valid")
        url = cloud.stt_url()
        if self._engine.language:
            url += "?" + urllib.parse.urlencode({"lang": self._engine.language})
        headers = {"Authorization": "Bearer " + key,
                   "Content-Type": "audio/wav", "User-Agent": cloud.USER_AGENT}
        if self._engine.prompt:
            headers["X-Prompt"] = urllib.parse.quote(self._engine.prompt[:MAX_PROMPT_CHARS], safe="")
        try:
            req = urllib.request.Request(url, data=wav, method="POST", headers=headers)
            with urllib.request.urlopen(req, timeout=30) as resp:
                text = json.loads(resp.read())["text"]
            return text.strip()
        except urllib.error.HTTPError as exc:
            raise RuntimeError(_ERRORS.get(exc.code, "Cloud unavailable")) from exc
        except Exception as exc:
            raise RuntimeError("Cloud unavailable") from exc


class CloudEngine(Engine):
    name = "cloud"
    streaming = False

    def __init__(self, language: Optional[str] = None, prompt: str = "") -> None:
        self.language = language or None
        self.prompt = (prompt or "").strip()

    def start_session(self, on_partial: Optional[OnPartial] = None) -> Session:
        return _CloudSession(self)
