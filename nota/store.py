"""Per-chat JSON state with an exclusive file lock and atomic replace."""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import tempfile
from contextlib import contextmanager
from pathlib import Path

from .paths import state_dir


def chat_key(chat: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", chat)[:40]
    return f"{safe}-{hashlib.sha1(chat.encode()).hexdigest()[:8]}"


def empty_chat(chat: str) -> dict:
    return {"chat": chat, "game": None, "history": [], "leaderboard": {}, "colors": {}, "seen": {}, "game_seq": 0}


@contextmanager
def locked_chat(chat: str):
    """Yield the chat state dict under an exclusive lock; save it atomically on clean exit."""
    d = state_dir() / "chats"
    d.mkdir(parents=True, exist_ok=True)
    key = chat_key(chat)
    path = d / f"{key}.json"
    with open(d / f"{key}.lock", "a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            state = json.loads(path.read_text()) if path.exists() else empty_chat(chat)
            yield state
            write_atomic(path, state)
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)


def write_atomic(path: Path, data: dict) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=1, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def banter_hint_seen(chat: str) -> bool:
    """Whether this player already knows how banter works (saw the hint once, or used banter on/off)."""
    with locked_chat(chat) as st:
        return bool(st.get("banter_hint_seen"))


def mark_banter_hint_seen(chat: str) -> None:
    with locked_chat(chat) as st:
        st["banter_hint_seen"] = True


def chat_banter(chat: str) -> bool:
    """Whether in-game banter is enabled for this chat (on by default)."""
    with locked_chat(chat) as st:
        return st.get("banter") is not False
