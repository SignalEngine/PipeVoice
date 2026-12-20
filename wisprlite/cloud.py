"""PipeVoice Cloud: the licence (Polar) and word sync.

The licence lives in cloud.json, never in config.json.
Contract: vault/Plans/cloud-build-contract.md.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import platform
import re
import secrets
import threading
import time
import urllib.error
import urllib.request

from . import config

log = logging.getLogger("wisprlite")

POLAR_API = "https://api.polar.sh"  # production store (sandbox: https://sandbox-api.polar.sh)
ORG_ID = "c041fdaa-adf3-449f-81ed-aa10140070b2"
USER_AGENT = "Pipevoice-cloud"  # Polar's Cloudflare rejects Python's default
# Monthly £3 + yearly £25, 7 days free.
CHECKOUT_URL = "https://buy.polar.sh/polar_cl_Nnzu2K90SyW4oORnlZydgfwt4y29fLgjIyGSZ1HIRYK"
# The brain puts the two new Polar links in here before the release.
CHECKOUT_URL_WELCOME = CHECKOUT_URL  # first screen "Subscribe"
CHECKOUT_URL_SETTINGS = CHECKOUT_URL  # Settings "Get Cloud" buttons
PORTAL_URL = "https://polar.sh/pipevoice/portal"  # sign in: checkout email + 6-digit code
ENGINE_AFTER_REMOVE = "local"  # needs no key, so dictation keeps working

_sync_lock = threading.Lock()
_trial_lock = threading.Lock()
TRIAL_CAP = 1800
_TRIAL_ID = re.compile(r"pvt_[0-9a-f]{32}\Z")


def _path():
    return config.config_dir() / "cloud.json"


def mtime() -> float | None:
    try:
        return _path().stat().st_mtime
    except OSError:
        return None


class LicenceNotRemoved(OSError):
    """The main engine left Cloud, but cloud.json could not be deleted. A Voice or app
    profile that names Cloud still uploads."""


def _read_licence() -> tuple:
    """(state, locked). A locked file (OSError after 3 tries) is not an empty one."""
    for attempt in range(3):
        try:
            data = json.loads(_path().read_text(encoding="utf-8"))
            return (data if isinstance(data, dict) else {}), False
        except FileNotFoundError:
            return {}, False
        except OSError:
            if attempt < 2:
                time.sleep(0.05)
        except Exception:
            return {}, False
    return {}, True


def load() -> dict:
    return _read_licence()[0]


def save(state: dict) -> None:
    tmp = _path().with_name("cloud.json.tmp")
    tmp.write_text(json.dumps(state), encoding="utf-8")
    os.replace(tmp, _path())


def clear() -> None:
    _path().unlink(missing_ok=True)


def routing() -> tuple:
    """(main engine is Cloud, some Voice or app profile names Cloud). Read-only; raises on a bad file."""
    data = json.loads(config.CONFIG_PATH.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("config is not an object")
    def entries(name):
        v = data.get(name)
        return [e for e in v if isinstance(e, dict)] if isinstance(v, list) else []

    return data.get("engine") == "cloud", names_cloud(entries("voices"), entries("profiles"))


def names_cloud(voices, profiles) -> bool:
    """Does a Voice or app profile (lists of dicts) name Cloud?"""
    named = any(isinstance(v, dict) and v.get("engine") == "cloud" for v in voices or [])
    for p in profiles or []:
        if not isinstance(p, dict):
            continue
        ov = p.get("overrides")
        named = named or p.get("engine") == "cloud" or (isinstance(ov, dict) and ov.get("engine") == "cloud")
    return named


def allowed_now(route) -> bool:
    """May this clip go to Cloud right now? route: settings -> engine name, as the clip resolved it.

    Reads config.json read-only. Missing, locked, damaged, or a route that raises: False."""
    from types import SimpleNamespace
    for attempt in range(3):
        try:
            data = json.loads(config.CONFIG_PATH.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("config is not an object")

            def entries(name):
                v = data.get(name)
                return [e for e in v if isinstance(e, dict)] if isinstance(v, list) else []

            cfg = SimpleNamespace(engine=data.get("engine"), voices=entries("voices"),
                                  profiles=entries("profiles"))
            return route(cfg) == "cloud"
        except Exception:
            if attempt < 2:
                time.sleep(0.05)
    return False   # unreadable or missing: local keeps the words


def has_licence() -> bool:
    state, locked = _read_licence()
    return locked or bool(state.get("key"))   # a locked file is never "no licence"


# --- Free trial: its own file (trial.json), never cloud.json -----------------
# Settings is another process; a trial write must never race a licence write.

def _trial_path():
    return config.config_dir() / "trial.json"


def good_number(value) -> bool:
    """int or float, not bool, 0 <= v < 1e9 (rejects infinity, NaN and huge integers)."""
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value < 1e9


def _num(value, default):
    return value if good_number(value) else default


def load_trial() -> dict:
    """The trial, or {} when there is none or the file is not valid."""
    try:
        return _parse_trial(_trial_path().read_text(encoding="utf-8"))
    except Exception:
        return {}


def _parse_trial(text: str) -> dict:
    try:
        data = json.loads(text)
    except ValueError:
        return {}
    if not (isinstance(data, dict) and isinstance(data.get("id"), str) and _TRIAL_ID.match(data["id"])):
        return {}
    return {"id": data["id"], "used": _num(data.get("used"), 0), "cap": _num(data.get("cap"), TRIAL_CAP),
            "ended": bool(data.get("ended")), "warned": bool(data.get("warned")),
            "end_notified": bool(data.get("end_notified")), "end_shown": bool(data.get("end_shown"))}


def _save_trial(state: dict) -> None:
    tmp = _trial_path().with_name(f"trial.json.{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(state), encoding="utf-8")
        os.replace(tmp, _trial_path())
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _read_trial_file() -> tuple:
    """(trial or {}, file_exists). A locked file raises OSError."""
    try:
        return _parse_trial(_trial_path().read_text(encoding="utf-8")), True
    except FileNotFoundError:
        return {}, False
    except UnicodeDecodeError:
        return {}, True


def start_trial() -> dict:
    """The existing trial, else a new one. No network call. A write or read error goes up.

    A locked file is an OSError and never counts as an invalid one: no new ID is written then.
    """
    with _trial_lock, config.file_lock():
        trial, _exists = _read_trial_file()
        if trial:
            return trial
        new = {"id": "pvt_" + secrets.token_hex(16), "used": 0, "cap": TRIAL_CAP, "ended": False,
               "warned": False, "end_notified": False, "end_shown": False}
        _save_trial(new)
        return new


def update_trial(trial_id: str, **fields) -> None:
    """Merge fields into the trial with this ID. Never raises, never un-ends a trial."""
    try:
        with _trial_lock, config.file_lock():
            trial = load_trial()
            if not trial or trial["id"] != trial_id:
                return
            if trial["ended"]:
                fields.pop("ended", None)
            _save_trial({**trial, **fields})
    except Exception as exc:
        log.debug("trial save failed: %s", type(exc).__name__)


def trial_minutes(trial: dict) -> tuple:
    """(minutes used rounded down, minutes left rounded up), never below 0."""
    used = max(0, trial.get("used", 0))
    left = max(0, trial.get("cap", TRIAL_CAP) - used)
    return int(used // 60), int(-(-left // 60))


def credential() -> str:
    """The paid key, else the trial ID while the trial runs, else ''."""
    state, locked = _read_licence()
    if locked:
        return ""   # never the trial: the file may hold a paid key
    key = state.get("key")
    if key:
        return key
    trial = load_trial()
    return trial["id"] if trial and not trial["ended"] else ""


def has_access() -> bool:
    return bool(credential())


def stt_url() -> str:
    return os.getenv("WISPRLITE_CLOUD_URL") or "https://pipevoice.app/api/stt"


def sync_url() -> str:
    # One override variable (preview deployments): .../api/stt -> .../api/sync
    url = os.getenv("WISPRLITE_CLOUD_URL")
    return re.sub(r"/stt$", "/sync", url) if url else "https://pipevoice.app/api/sync"


def _request(url: str, method: str, body=None, headers=None, timeout: float = 15):
    """JSON in, JSON out. Raises urllib's errors."""
    headers = {"User-Agent": USER_AGENT, **(headers or {})}
    if body is not None:
        body = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    return json.loads(raw) if raw else None  # 204 has no body


def _polar(action: str, body: dict):
    base = os.getenv("WISPRLITE_POLAR_API") or POLAR_API
    return _request(base.rstrip("/") + "/v1/customer-portal/license-keys/" + action, "POST", body)


def remove() -> dict:
    """Leave the Cloud engine and forget the licence. Returns the old state for deactivate().

    The engine goes first, and OSError when it cannot be saved: a licence removed with
    Cloud still on would move the next clips to an unfinished trial."""
    with config.file_lock():   # an engine picked meanwhile waits, then wins
        return _remove_locked()


def _remove_locked() -> dict:
    state, locked = _read_licence()
    if locked:   # without the old state this PC's slot on the key could never be freed
        raise OSError("cloud.json could not be read")
    cfg = config.Config.load()
    if cfg._read_failed:
        raise OSError("config.json could not be read")
    if cfg.engine == "cloud":
        cfg.engine = ENGINE_AFTER_REMOVE
        if not cfg.save("engine"):
            raise OSError("config.json could not be written")
    try:
        clear()
    except OSError as exc:
        raise LicenceNotRemoved(str(exc)) from exc
    return state


def deactivate(state: dict) -> bool:
    """Best effort: free this PC's slot on the key. Never raises."""
    if not (state.get("key") and state.get("activation_id")):
        return False
    try:
        _polar("deactivate", {"key": state["key"], "organization_id": ORG_ID,
                              "activation_id": state["activation_id"]})
        return True
    except Exception as exc:
        log.debug("cloud deactivation failed: %s", type(exc).__name__)
        return False


def activate(key: str) -> tuple:
    """Activate the key for this PC. Returns (ok, message)."""
    key = (key or "").strip()
    if not key:
        return False, "Paste your licence key first"
    state, locked = _read_licence()
    if locked:   # it may hold this very key: another activate would use another slot
        return False, "Could not read the saved key. Try again"
    if state.get("key") == key and state.get("activation_id"):
        return True, "Active on this PC"  # another activate would use another slot
    label = platform.node() or "PC"
    try:  # activate the new key first so a mistyped key never costs the working one
        data = _polar("activate", {"key": key, "organization_id": ORG_ID, "label": label})
    except urllib.error.HTTPError as exc:
        if exc.code == 403:
            return False, "This key is already on 3 PCs, or it was cancelled"
        if exc.code == 404:
            return False, "Key not found"
        return False, f"Activation failed (error {exc.code}). Try again later"
    except Exception as exc:
        log.debug("cloud activation failed: %s", type(exc).__name__)
        return False, "Could not reach the licence server. Check your internet and try again"
    new = {"key": key, "activation_id": data["id"], "label": label}
    try:
        save(new)
    except OSError as exc:
        log.warning("licence not saved: %s", type(exc).__name__)
        deactivate(new)  # or each retry would use another of the key's 3 PCs
        return False, "Could not save the key on this PC. Try again"
    if state.get("key") != key:
        deactivate(state)  # replacing: free the old key's slot (best effort)
    return True, "Active on this PC"


def _words_and_fixes(remote) -> tuple:
    words, fixes = remote["vocabulary"], remote["replacements"]
    if not (isinstance(words, str) and isinstance(fixes, dict)
            and all(isinstance(v, str) for v in fixes.values())):
        raise ValueError("bad sync data")
    return words, fixes


def _digest(cfg) -> str:
    data = json.dumps([cfg.vocabulary, cfg.replacements], sort_keys=True)
    return hashlib.sha256(data.encode()).hexdigest()


def _merge(local, remote) -> dict:
    """Both sides changed (or never synced): keep both. Local comes first and wins clashes."""
    words, fixes = _words_and_fixes(remote)
    terms = {}
    for term in (local.vocabulary + "," + words).split(","):
        if term.strip():
            terms.setdefault(term.strip().casefold(), term.strip())
    # Word fixes ignore case (typer.apply_replacements), so clashes do too.
    mine = {k.casefold() for k in local.replacements}
    return {"vocabulary": ", ".join(terms.values()),
            "replacements": {**local.replacements,
                             **{k: v for k, v in fixes.items() if k.casefold() not in mine}}}


def _apply(cfg, remote) -> None:
    words, fixes = _words_and_fixes(remote)
    # Save onto a fresh load: Settings may have saved while we waited on the network.
    disk = config.Config.load()
    changed = (disk.vocabulary, disk.replacements) != (words, fixes)
    if changed:
        disk.vocabulary, disk.replacements = words, fixes
        if not disk.save():
            raise OSError("synced words could not be saved")  # not recorded as synced
    cfg.vocabulary, cfg.replacements = words, fixes


def sync_now(cfg) -> None:
    """Sync vocabulary and replacements. Never raises.

    One side changed since the last sync: it wins. Both changed, or this PC has
    never synced: merge them.
    """
    try:
        with _sync_lock:
            state = load()
            key = state.get("key")
            if not key:
                return
            auth = {"Authorization": "Bearer " + key}
            remote = _request(sync_url(), "GET", headers=auth)
            # Read after the GET, so words saved meanwhile count as local.
            local = config.Config.load() if config.CONFIG_PATH.exists() else cfg
            first = "synced_at" not in state
            remote_changed = (bool(remote["data"]) if first
                              else remote["updated_at"] > state["synced_at"])
            local_changed = first or _digest(local) != state.get("synced_digest")
            if local_changed:
                if remote_changed:
                    _apply(cfg, _merge(local, remote["data"]))
                    local = cfg
                # Past the server's stamp even if another PC's clock runs ahead.
                stamp = max(int(time.time() * 1000), remote["updated_at"] + 1)
                body = {"data": {"vocabulary": local.vocabulary,
                                 "replacements": local.replacements},
                        "updated_at": stamp}
                # A 409 (someone wrote since the GET) raises like any failure: nothing
                # local is overwritten or recorded, so the next sync merges.
                _request(sync_url(), "PUT", body, auth)
                digest = _digest(local)
            elif remote_changed:
                _apply(cfg, remote["data"])
                stamp, digest = remote["updated_at"], _digest(cfg)
            else:
                return
            current = load()
            if current.get("key") == key:  # not removed or replaced meanwhile
                save({**current, "synced_at": stamp, "synced_digest": digest})
    except Exception as exc:
        log.debug("cloud sync failed: %s", exc)
