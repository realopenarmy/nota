"""nota CLI. Every command prints one JSON object:
{"status", "message", "image", "images", ...}. Post `message` with `images` (in order)."""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time

from . import game
from . import rules
from .paths import HOME
from .store import chat_key, locked_chat

COMMANDS = ("new", "guess", "vote", "board", "scores", "rules", "help")
SAY_PATTERNS = [
    (re.compile(r"^\s*new(\s+game)?\s*[.!]*\s*$", re.I), "new"),
    (re.compile(r"^\s*vote(\s+cancel)?\s*[.!]*\s*$", re.I), "vote"),
    (re.compile(r"^\s*board\s*[?.!]*\s*$", re.I), "board"),
    (re.compile(r"^\s*(scores?|leaderboard)\s*[?.!]*\s*$", re.I), "scores"),
    (re.compile(r"^\s*(rules|help)\s*[?.!]*\s*$", re.I), "rules"),
]
# old "probe WORD" / "call WORD" still work, silently
PREFIXED = re.compile(r"^\s*(?:probe|call)\s+([A-Za-z]+)\s*[.!?]*\s*$", re.I)
# a message that is exactly one word (trailing punctuation allowed) is a guess
BARE = re.compile(r"^\s*([A-Za-z]+)\s*[.!?,]*\s*$")
# not words, but chatter: stay quiet instead of "X isn't in my word list"
CHATTER = frozenset("lol lmao lmfao rofl ok okk haha hahaha hehe hmm hm hmmm yay wow omg thx ty tysm gg wtf "
                    "yep yea nah brb idk xd ikr smh bruh ugh aw aww yeet ez gl hf".split())


def parse(text: str) -> tuple[str, str | None] | None:
    """Route chat text. Returns (command, word) or None when it is not for Nota.
    command "guess" is an explicit `probe`/`call` prefix; "bare" is a lone word that
    only counts when a game is running (see run)."""
    for rx, cmd in SAY_PATTERNS:
        if rx.match(text):
            return cmd, None
    m = PREFIXED.match(text)
    if m:
        return "guess", m.group(1)
    m = BARE.match(text)
    if m:
        return "bare", m.group(1)
    return None


def now_ts(arg: float | None) -> float:
    if arg is not None:
        return arg
    env = os.environ.get("NOTA_NOW")
    return float(env) if env else time.time()


def run(cmd: str, chat: str, player: str | None, word: str | None = None, now: float | None = None,
        msg_id: str | None = None, secret: str | None = None, seed: int | None = None) -> dict:
    t = now_ts(now)
    rng = random.Random(seed) if seed is not None else None
    if cmd == "probe" or cmd == "call":  # old names for guess
        cmd = "guess"
    if cmd in ("rules", "help"):
        res = game.rules_text()
    else:
        with locked_chat(chat) as st:
            seen = st.setdefault("seen", {})
            if msg_id and msg_id in seen:
                res = dict(seen[msg_id], duplicate=True)
            else:
                if cmd == "bare":
                    if not game.active_game(st) or (not rules.is_word(word or "") and (word or "").lower() in CHATTER):
                        return {"status": "ignored", "message": "", "images": [], "image": None}
                    cmd = "guess"
                if cmd in ("new", "guess", "vote", "bare") and not player:
                    raise SystemExit(f"--player is required for {cmd}")
                if cmd == "new":
                    res = game.new_game(st, player, t, rng, secret)
                elif cmd == "guess":
                    res = game.guess(st, player, word or "", t)
                elif cmd == "vote":
                    res = game.vote(st, player, t, rng, secret)
                elif cmd == "board":
                    res = game.board(st)
                elif cmd == "scores":
                    res = game.scores(st)
                else:
                    raise SystemExit(f"unknown command {cmd}")
                if msg_id:
                    seen[msg_id] = res
                    if len(seen) > game.SEEN_CAP:
                        for k in list(seen)[: len(seen) - game.SEEN_CAP]:
                            del seen[k]
    key = chat_key(chat)
    specs = res.get("renders", [])
    if specs:
        from . import render  # PIL/numpy only when there is a picture to draw
        images = [str(render.render(key, spec)) for spec in specs]
    else:
        images = []
    out = {k: v for k, v in res.items() if k != "renders"}
    out["command"] = cmd
    out["images"] = images
    out["image"] = images[0] if images else None
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="nota", description="Nota word game engine .")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp, need_player=True, need_chat=True):
        if need_chat:
            sp.add_argument("--chat", required=True, help="chat id (one game per chat)")
        if need_player:
            sp.add_argument("--player", required=True, help="player display name/handle")
        sp.add_argument("--msg", help="message id, makes the call idempotent")
        sp.add_argument("--now", type=float, help=argparse.SUPPRESS)

    for name in ("new", "vote"):
        sp = sub.add_parser(name)
        common(sp)
        sp.add_argument("--secret", help=argparse.SUPPRESS)  # tests only
        sp.add_argument("--seed", type=int, help=argparse.SUPPRESS)
        if name == "vote":
            sp.add_argument("what", nargs="?", default="cancel")
    for name in ("guess", "probe", "call"):  # probe/call: old names, same thing
        sp = sub.add_parser(name)
        common(sp)
        sp.add_argument("word")
    for name in ("board", "scores"):
        common(sub.add_parser(name), need_player=False)
    sub.add_parser("rules")
    sub.add_parser("help")
    sp = sub.add_parser("say", help="route a raw chat message; status 'ignored' if not a command")
    common(sp)
    sp.add_argument("text")
    sp = sub.add_parser("avatar", help="render avatar.png")
    sp.add_argument("--out", default=str(HOME / "avatar.png"))
    sub.add_parser("version")
    sub.add_parser("warm", help="pre-draw paper backgrounds (install.sh does this)")

    a = p.parse_args(argv)
    if a.cmd == "version":
        out = {"status": "ok", "version": (HOME / "VERSION").read_text().strip()}
    elif a.cmd == "warm":
        from . import render
        out = {"status": "ok", "built": render.warm()}
    elif a.cmd == "avatar":
        from pathlib import Path
        from . import render
        out = {"status": "ok", "image": str(render.render_avatar(Path(a.out)))}
    elif a.cmd in ("rules", "help"):
        out = run("rules", "-", None)
    elif a.cmd == "say":
        parsed = parse(a.text)
        if not parsed:
            out = {"status": "ignored", "message": "", "images": [], "image": None}
        else:
            cmd, word = parsed
            out = run(cmd, a.chat, a.player, word, a.now, a.msg)
    else:
        out = run(a.cmd, a.chat, getattr(a, "player", None), getattr(a, "word", None), a.now, a.msg,
                  getattr(a, "secret", None), getattr(a, "seed", None))
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
