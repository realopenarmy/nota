"""In-chat update notice: when the player starts a solo game or a round ends, mention a newer Nota once.

No background checks: maybe_notify only runs from a chat message the player typed. The remote VERSION is
fetched at most once every 6 hours and cached in state/.update_check.json; any failure is silent.
Test seam: NOTA_UPDATE_VERSION set to a version string acts as the remote VERSION (no network);
set to "offline" it acts as a failed fetch; set to "off" (or NOTA_UPDATE_CHECK=off) turns the check off."""
from __future__ import annotations

import json
import os
import re
import time
import urllib.request

from .paths import HOME, state_dir
from .store import chat_key, write_atomic

REMOTE_URL = "https://raw.githubusercontent.com/realopenarmy/nota/main/VERSION"
CHECK_EVERY_S = 6 * 3600
TIMEOUT_S = 2
VERSION_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})\.(\d+)$")

# chat commands that can start a SOLO game. The notice never rides on opening, inviting or joining a room
# (that flow must not be interrupted); a shared round only gets it when it ends.
SOLO_START_CMDS = frozenset({"new", "new_bare", "start", "start_direct", "solo", "solo_bare", "rematch",
                             "leave_play_solo"})
# a round that just ended (won, cancelled, or a shared round that closed)
END_STATUSES = frozenset({"won", "cancelled", "game_over", "room_closed"})


def parse_version(text: str | None) -> tuple[int, int, int, int] | None:
    m = VERSION_RE.match((text or "").strip())
    return tuple(int(x) for x in m.groups()) if m else None  # type: ignore[return-value]


def local_version() -> str:
    try:
        return (HOME / "VERSION").read_text().strip()
    except OSError:
        return ""


def fetch_remote_version() -> str | None:
    """The VERSION on GitHub main, or None on any problem. Never raises."""
    seam = os.environ.get("NOTA_UPDATE_VERSION")
    if seam is not None:
        seam = seam.strip()
        return None if seam.lower() in ("", "off", "offline") else seam
    if os.environ.get("NOTA_UPDATE_CHECK", "").strip().lower() == "off":
        return None
    try:
        req = urllib.request.Request(REMOTE_URL, headers={"User-Agent": "nota-update-check"})
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            return resp.read(64).decode("utf-8", "replace").strip()
    except Exception:
        return None


def _cache_path():
    return state_dir() / ".update_check.json"


def _load() -> dict:
    try:
        data = json.loads(_cache_path().read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: dict) -> None:
    try:
        p = _cache_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(p, data)
    except OSError:
        pass


def eligible(cmd: str, res: dict) -> bool:
    if res.get("duplicate") or res.get("status") in ("ignored", "error"):
        return False
    if res.get("status") in END_STATUSES:
        return True
    # a solo game just started: a new game has the "started" status and (unlike a shared round) no room
    return cmd in SOLO_START_CMDS and res.get("status") == "started" and not res.get("room")


def maybe_notify(chat: str, cmd: str, res: dict, now: float | None = None) -> dict:
    """Append the one-line update notice to res when a newer version is out and this chat hasn't seen it yet."""
    try:
        if not eligible(cmd, res) or not isinstance(res.get("message"), str):
            return res
        t = time.time() if now is None else now
        cache = _load()
        checked = cache.get("checked_at")
        if not isinstance(checked, (int, float)) or t - checked >= CHECK_EVERY_S or t < checked:
            remote = fetch_remote_version()
            cache["checked_at"] = t
            if remote is not None and parse_version(remote):
                cache["remote"] = remote.strip()
            _save(cache)
        remote = cache.get("remote")
        rv, lv = parse_version(remote), parse_version(local_version())
        if not rv or not lv or rv <= lv:
            return res
        key = chat_key(chat)
        notified = cache.setdefault("notified", {})
        seen = parse_version(notified.get(key))
        if seen and seen >= rv:
            return res
        notified[key] = remote
        _save(cache)
        line = f"Update available ({remote}). Type update Nota to get it."
        res = dict(res)
        res["message"] = (res["message"] + "\n" + line) if res["message"] else line
        res["update_available"] = remote
    except Exception:
        return res
    return res
