"""nota CLI. Every command prints one JSON object:
{"status", "message", "image", "images", "files", ...}. Post `message` with `images` then `files` (in order)."""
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
from . import shared
from .paths import HOME
from .store import chat_key, locked_chat

COMMANDS = ("new", "guess", "vote", "board", "scores", "rules", "help")
SAY_PATTERNS = [
    (re.compile(r"^\s*(?:new\s+shared(?:\s+game)?|shared\s+game)(?:\s+(\d+))?\s+confirm\s*[.!]*\s*$", re.I), "shared_new_confirm"),
    (re.compile(r"^\s*(?:new\s+shared(?:\s+game)?|shared\s+game)(?:\s+(\d+))?\s*[.!]*\s*$", re.I), "shared_new"),
    (re.compile(r"^\s*join(?:\s+(?:game|room|invite))?\s*[.!]*\s*$", re.I), "join_invite"),
    (re.compile(r"^\s*join\s+(?:room\s+|game\s+)?([A-Za-z0-9]{4})\s*[.!]*\s*$", re.I), "shared_join"),
    (re.compile(r"^\s*invite\s+(@\w{1,15}(?:(?:\s*,\s*|\s+and\s+|\s+)@\w{1,15}){0,4})\s*[.!]*\s*$", re.I), "invite"),
    # the "Invite a friend" button (bare "invite" stays a word: it can be a guess)
    (re.compile(r"^\s*invite\s+a\s+friend\s*[?.!]*\s*$", re.I), "invite_friend"),
    (re.compile(r"^\s*(?:how\s+(?:do|can)\s+(?:i|we)\s+(?:open|make|create|start)\s+(?:a\s+)?(?:shared\s+)?(?:game\s+)?room"
                r"|how\s+(?:do|can)\s+(?:i|we)\s+(?:open|make|create)\s+a\s+shared\s+game"
                r"|how\s+to\s+(?:open|make|create)\s+(?:a\s+)?room)\s*[?.!]*\s*$", re.I), "how_open_room"),
    (re.compile(r"^\s*(?:video|watch\s+(?:the\s+)?video|show\s+(?:me\s+)?(?:the\s+)?video)\s*[?.!]*\s*$", re.I), "video"),
    (re.compile(r"^\s*(?:invites|my\s+invites)\s*[?.!]*\s*$", re.I), "invites"),
    (re.compile(r"^\s*not\s+now\s*[.!]*\s*$", re.I), "not_now"),
    # family-friendly mode: "family on" / "family off" anywhere in a room; bare "family" only outside a round
    (re.compile(r"^\s*family\s+(on|off)\s*[.!]*\s*$", re.I), "family_set"),
    # dark mode (off by default, per chat): "dark mode" / "light mode" always switch it; bare "dark" / "light"
    # switch it too, except during an active round of that word's length (4 for dark, 5 for light), where they
    # are guesses
    (re.compile(r"^\s*(dark|light)[\s-]+mode\s*[.!]*\s*$", re.I), "theme_set"),
    (re.compile(r"^\s*leave(\s+game|\s+room)?\s*[.!]*\s*$", re.I), "leave"),
    # one-tap buttons: "Leave OLD and join NEW" (invite while in another room), "Leave and open my own room"
    (re.compile(r"^\s*leave\s+and\s+join\s+(?:room\s+)?([A-Za-z0-9]{4})\s*[.!]*\s*$", re.I), "leave_and_join"),
    (re.compile(r"^\s*leave\s+and\s+(?:open|new)\s+(?:my\s+own\s+)?(?:shared\s+)?(?:room|game)?"
                r"(?:\s+(\d+))?\s*[.!]*\s*$", re.I), "leave_and_open"),
    (re.compile(r"^\s*new(?:\s+game)?(?:\s+(\d+))?\s*[.!]*\s*$", re.I), "new"),
    (re.compile(r"^\s*vote(\s+cancel)?\s*[.!]*\s*$", re.I), "vote"),
    (re.compile(r"^\s*cancel\s*[.!]*\s*$", re.I), "cancel"),
    (re.compile(r"^\s*keep\s+playing\s*[.!]*\s*$", re.I), "keep"),
    (re.compile(r"^\s*board\s*[?.!]*\s*$", re.I), "board"),
    (re.compile(r"^\s*(scores?|leaderboard)\s*[?.!]*\s*$", re.I), "scores"),
    (re.compile(r"^\s*(help|commands|\?)\s*[?.!]*\s*$", re.I), "help"),
    (re.compile(r"^\s*rules\s*[?.!]*\s*$", re.I), "rules"),
    (re.compile(r"^\s*(?:guide|how[\s-]+to[\s-]+play)\s*[?.!]*\s*$", re.I), "guide"),
]
# old "probe WORD" / "call WORD" still work, silently
PREFIXED = re.compile(r"^\s*(?:probe|call)\s+([A-Za-z]+)\s*[.!?]*\s*$", re.I)
# a message that is exactly one word (trailing punctuation allowed) is a guess
BARE = re.compile(r"^\s*([A-Za-z]+)\s*[.!?,]*\s*$")
# not words, but chatter: stay quiet instead of "X isn't in my word list"
CHATTER = frozenset("lol lmao lmfao rofl ok okk haha hahaha hehe hmm hm hmmm yay wow omg thx ty tysm gg wtf "
                    "yep yea nah brb idk xd ikr smh bruh ugh aw aww yeet ez gl hf".split())


# start, with optional length and/or fast|normal, in either order: start 5 fast, fast start 5, start fast
START_RE = re.compile(
    r"^\s*(?:(?P<pre>fast|normal)\s+)?start(?:\s+game)?"
    r"(?:\s+(?P<a>\d+|fast|normal))?(?:\s+(?P<b>\d+|fast|normal))?\s*[.!]*\s*$",
    re.I,
)


def _start_spec(m: re.Match) -> str | None | bool:
    """Parsed start extra ('5', 'fast', '5 fast', …), None if bare start, False if conflicting tokens."""
    pace = (m.group("pre") or "").lower() or None
    length = None
    for tok in (m.group("a"), m.group("b")):
        if not tok:
            continue
        if tok.isdigit():
            if length is not None:
                return False
            length = tok
        else:
            if pace is not None:
                return False
            pace = tok.lower()
    parts = [p for p in (length, pace) if p]
    return " ".join(parts) or None


def parse(text: str) -> tuple[str, str | None] | None:
    """Route chat text. Returns (command, word) or None when it is not for Nota.
    command "guess" is an explicit `probe`/`call` prefix; "bare" is a lone word that
    only counts when a game is running (see run)."""
    m = START_RE.match(text)
    if m:
        extra = _start_spec(m)
        if extra is not False:
            return "start", extra
    for rx, cmd in SAY_PATTERNS:
        m = rx.match(text)
        if m:
            extra = m.group(1) if cmd in ("shared_new", "shared_new_confirm", "shared_join", "new", "invite",
                                          "leave_and_join", "leave_and_open", "family_set", "theme_set") else None
            return cmd, extra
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


SHARED_ONLY = ("start", "leave", "cancel")
# words that are also commands in a shared room; in solo play they stay plain guesses
COMMAND_WORDS = {"start": "START", "leave": "LEAVE", "cancel": "CANCEL"}


def run_shared(cmd: str, chat: str, player: str | None, word: str | None) -> dict:
    """Route a parsed chat command when this chat is in a shared room (or is joining/creating one)."""
    if cmd in ("shared_new", "shared_new_confirm", "shared_join", "leave_and_join", "leave_and_open") and not player:
        raise SystemExit("--player is required")
    if cmd == "leave_and_join":
        return shared.leave_and_join(chat, player, word or "")
    if cmd == "leave_and_open":
        return shared.leave_and_open(chat, player, word)
    if cmd == "shared_new":
        return shared.create(chat, player, length=word)
    if cmd == "shared_new_confirm":
        return shared.create(chat, player, length=word, confirm=True)
    if cmd == "shared_join":
        return shared.join(chat, player, word or "")
    if cmd == "start":
        return shared.start(chat, word)
    if cmd == "family_set":
        return shared.set_family(chat, (word or "").lower() == "on")
    if cmd == "invite":
        return shared.invite(chat, invite_handles(word))
    if cmd == "invites":
        return shared.invites(chat)
    if cmd == "leave":
        return shared.leave(chat)
    if cmd == "new":
        return shared.new_in_room(chat)
    if cmd in ("vote", "cancel"):
        return shared.vote(chat)
    if cmd == "keep":
        return shared.keep_playing(chat)
    if cmd == "board":
        return shared.status(chat)
    if cmd == "scores":
        return shared.scores(chat)
    if cmd == "rules":
        return {"status": "rules", "message": shared.SHARED_RULES, "renders": []}
    if cmd == "help":
        return game.help_text()
    if cmd == "guide":
        return game.guide()
    if cmd == "video":
        return game.video()
    if cmd in ("bare", "guess"):
        w = word or ""
        if cmd == "bare" and not rules.is_word(w) and w.lower() in CHATTER:
            return {"status": "ignored", "message": "", "renders": []}
        if cmd == "bare" and w.lower() == "family" and shared.current_room(chat):
            res = shared.family_word(chat)
            if res is not None:
                return res
        if cmd == "bare" and w.lower() in ("fast", "normal") and shared.current_room(chat):
            res = shared.set_pace(chat, w.lower())
            if res["status"] != "game_active":
                return res
        return shared.guess(chat, w, bare=(cmd == "bare"))
    raise SystemExit(f"unknown command {cmd}")


def invite_handles(text: str | None) -> list[str]:
    """'@ben, @cy and dee' -> ['@ben', '@cy', 'dee'] (the server checks each one)."""
    return [h for h in re.split(r"\s*,\s*|\s+and\s+|\s+", (text or "").strip()) if h][:5]


def _solo_active(chat: str) -> bool:
    with locked_chat(chat) as st:
        return bool(game.active_game(st))


# ---------- dark mode (per chat, off by default) ----------

THEME_WORD_LENGTH = {"dark": 4, "light": 5}  # bare word is a guess only in an active round of this length


def chat_theme(chat: str) -> str:
    with locked_chat(chat) as st:
        return "dark" if st.get("theme") == "dark" else "light"


def _active_round_length(chat: str) -> tuple[int | None, dict | None]:
    """Length of the active round this chat is playing (solo or shared), or None outside a round.
    Returns (length, error result) when a shared room's state can't be read."""
    if shared.current_room(chat):
        try:
            rec, body, alt = shared._act(chat, "state")
        except shared.ServerError:
            return None, {"status": "error", "renders": [],
                          "message": "Couldn't reach the Nota server. Try again in a moment."}
        if body is None:
            return None, None  # the room is gone: no round is running
        st = body["state"]
        return (int(st["length"]) if st.get("status") == "active" and st.get("length") else None), None
    with locked_chat(chat) as st:
        g = game.active_game(st)
        return (len(g["secret"]) if g else None), None


def _theme_board(chat: str) -> list[dict]:
    """The current board picture spec, if a round is running, so the switch shows the new look right away."""
    if shared.current_room(chat):
        try:
            res = shared.status(chat)
        except shared.ServerError:
            return []
        return [r for r in res.get("renders", []) if r.get("kind") == "board"] if res.get("status") == "board" else []
    with locked_chat(chat) as st:
        if game.active_game(st):
            return list(game.board(st).get("renders", []))
    return []


def set_theme(chat: str, theme: str) -> dict:
    theme = "dark" if theme == "dark" else "light"
    with locked_chat(chat) as st:
        before = "dark" if st.get("theme") == "dark" else "light"
        if theme == "dark":
            st["theme"] = "dark"
        else:
            st.pop("theme", None)
    if theme == "dark":
        msg = "Dark mode is on. Your boards use the dark theme. Type light mode to switch back."
    else:
        msg = "Light mode is on. Your boards use the light paper theme."
    if before == theme:
        msg = f"{'Dark' if theme == 'dark' else 'Light'} mode is already on."
    return {"status": "theme_set", "message": msg, "theme": theme, "renders": _theme_board(chat)}


def _theme_request(cmd: str, word: str | None, chat: str) -> tuple[str | None, dict | None]:
    """Which theme this message asks for, if it is a dark-mode command. Returns (theme or None, error)."""
    if cmd == "theme_set":
        return (word or "").lower(), None
    if cmd == "bare" and (word or "").lower() in THEME_WORD_LENGTH:
        w = (word or "").lower()
        length, err = _active_round_length(chat)
        if err is not None:
            return None, err
        if length == THEME_WORD_LENGTH[w]:
            return None, None  # an active round of that length: it's a guess
        return w, None
    return None, None


def _solo_seen(chat: str, msg_id: str | None) -> dict | None:
    if not msg_id:
        return None
    with locked_chat(chat) as st:
        return (st.get("seen") or {}).get(msg_id)


def _solo_seen_put(chat: str, msg_id: str | None, res: dict) -> None:
    if not msg_id:
        return
    with locked_chat(chat) as st:
        seen = st.setdefault("seen", {})
        seen[msg_id] = res
        if len(seen) > game.SEEN_CAP:
            for k in list(seen)[: len(seen) - game.SEEN_CAP]:
                del seen[k]


def finish(res: dict, chat: str, cmd: str) -> dict:
    res = shared.with_catch_up(chat, res)
    key = chat_key(chat)
    specs = res.get("renders", [])
    if specs:
        theme = chat_theme(chat)  # this chat's dark-mode preference, for solo and shared pictures alike
        specs = [dict(sp, theme=theme) if sp.get("kind") in ("board", "winner", "cancelled") else sp for sp in specs]
    if specs:
        from . import render  # PIL/numpy only when there is a picture to draw
        images = [str(render.render(key, spec)) for spec in specs]
    else:
        images = []
    files = [str(f) for f in (res.get("files") or [])]
    out = {k: v for k, v in res.items() if k not in ("renders", "files", "fingerprint", "_mark_invite_shown", "_listed_invite_ids")}
    out["command"] = cmd
    if (cmd in ("shared_new", "shared_new_confirm", "shared_join", "join_invite", "leave_and_join", "leave_and_open")
            and out.get("status") in ("shared_created", "shared_joined")
            and not out.get("duplicate")):
        line = shared.handle_nudge()  # no handle yet: one reminder a day (never in an event run)
        if line:
            out["message"] = (out.get("message", "") + "\n" + line).strip()
            out["handle_nudge"] = True
    if cmd != "event" and out.get("status") != "ignored":
        if shared.alerts_owner_check_due():  # declined "move alerts here" a day or more ago: ask again
            out["alerts_owner_check"] = True
        # alerts_broken / alerts_hint / handle_notice for the playbook (not in a routine run: it can't repair itself)
        out.update(shared.pending_notices())
    out["images"] = images
    out["image"] = images[0] if images else None
    out["files"] = files
    return out


def run(cmd: str, chat: str, player: str | None, word: str | None = None, now: float | None = None,
        msg_id: str | None = None, secret: str | None = None, seed: int | None = None) -> dict:
    if cmd == "guide":
        return finish(game.guide(), chat, "guide")
    if cmd == "video":
        return finish(game.video(), chat, "video")
    if cmd == "help":
        return finish(game.help_text(), chat, "help")
    in_room = shared.current_room(chat) is not None
    if cmd == "theme_set" or (cmd == "bare" and (word or "").lower() in THEME_WORD_LENGTH):
        prior = (shared.seen_get(chat, msg_id) if in_room else _solo_seen(chat, msg_id)) if msg_id else None
        if prior is not None:
            return finish(dict(prior, duplicate=True), chat, cmd)
        theme, err = _theme_request(cmd, word, chat)
        if err is not None:
            return finish(err, chat, cmd)
        if theme is not None:
            res = set_theme(chat, theme)
            if msg_id:
                if in_room:
                    shared.seen_put(chat, msg_id, res)
                else:
                    _solo_seen_put(chat, msg_id, res)
            return finish(res, chat, cmd)
        # otherwise fall through: bare "dark" / "light" is a guess in an active round of its own length
    if cmd == "join_invite":
        if in_room:
            cmd, word = "bare", "JOIN"  # in a room, a lone "join" is just a word, as before
        else:
            prior = shared.seen_get(chat, msg_id) if msg_id else None
            if prior is not None:
                return finish(dict(prior, duplicate=True), chat, cmd)
            if not player:
                raise SystemExit("--player is required")
            try:
                res = shared.join_invite(chat, player)
            except shared.ServerError:
                res = {"status": "error", "renders": [],
                       "message": "Couldn't reach the Nota server. Try again in a moment."}
            if res["status"] == "no_invites" and _solo_active(chat):
                cmd, word = "bare", "JOIN"  # no invite waiting: mid solo game it's a guess, as before
            else:
                if msg_id and res.get("status") != "error":
                    shared.seen_put(chat, msg_id, res)
                return finish(res, chat, cmd)
    if cmd == "invites" and not in_room:
        try:
            res = shared.invites(chat)
        except shared.ServerError:
            res = {"status": "error", "renders": [],
                   "message": "Couldn't reach the Nota server. Try again in a moment."}
        out = finish(res, chat, cmd)
        if res.get("_listed_invite_ids") and out.get("status") == "invites":
            shared.mark_listed_invites_shown(res["_listed_invite_ids"])
        return out
    if cmd == "not_now":
        return finish(shared.not_now(chat), chat, cmd)  # the invite card's second button: harmless anywhere
    if cmd == "invite" and not in_room:
        return finish(shared.invite(chat, []), chat, cmd)
    if cmd == "invite_friend":
        return finish(shared.invite_a_friend(chat), chat, cmd)
    if cmd == "how_open_room":
        if in_room or _solo_active(chat):
            return finish({"status": "ignored", "message": "", "renders": []}, chat, cmd)
        return finish(shared.how_open_room(), chat, cmd)
    if cmd == "keep" and not in_room:
        return finish({"status": "ignored", "message": "", "renders": []}, chat, cmd)  # nothing to keep outside a room
    if cmd in SHARED_ONLY and not in_room:
        cmd, word = "bare", COMMAND_WORDS[cmd]  # plain word in solo play, exactly as before
    if in_room or cmd in ("shared_new", "shared_new_confirm", "shared_join", "leave_and_join", "leave_and_open"):
        prior = shared.seen_get(chat, msg_id) if msg_id else None
        if prior is not None:
            return finish(dict(prior, duplicate=True), chat, cmd)
        try:
            res = run_shared(cmd, chat, player, word)
        except shared.ServerError:
            res = {"status": "error", "renders": [],
                   "message": "Couldn't reach the Nota server. Try again in a moment."}
        if res.get("status") == "ignored":
            return finish(res, chat, cmd)
        if cmd in ("shared_join", "leave_and_join") and res.get("status") == "shared_joined":
            shared.dismiss_joined(res.get("room") or shared.current_room(chat) or "")
        if msg_id and res.get("status") != "error":
            shared.seen_put(chat, msg_id, res)
        return finish(res, chat, cmd)
    t = now_ts(now)
    rng = random.Random(seed) if seed is not None else None
    if cmd == "probe" or cmd == "call":  # old names for guess
        cmd = "guess"
    if cmd == "rules":
        res = game.rules_text()
    elif cmd == "help":
        res = game.help_text()
    else:
        with locked_chat(chat) as st:
            seen = st.setdefault("seen", {})
            if msg_id and msg_id in seen:
                res = dict(seen[msg_id], duplicate=True)
            else:
                if cmd == "bare":
                    chatter = not rules.is_word(word or "") and (word or "").lower() in CHATTER
                    if chatter:
                        return {"status": "ignored", "message": "", "images": [], "image": None, "files": []}
                    if not game.active_game(st):
                        if st.get("game") or st.get("history"):
                            res = game.no_game()
                            if msg_id:
                                seen[msg_id] = res
                            return finish(res, chat, "bare")
                        return {"status": "ignored", "message": "", "images": [], "image": None, "files": []}
                    cmd = "guess"
                if cmd in ("new", "guess", "vote", "bare") and not player:
                    raise SystemExit(f"--player is required for {cmd}")
                if cmd == "new":
                    res = game.new_game(st, player, t, rng, secret, length=word)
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
    return finish(res, chat, cmd)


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
        if name == "new":
            sp.add_argument("--length", type=int, help="secret word length, 3-10")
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
    sub.add_parser("commands")
    sub.add_parser("guide", help="the how-to-play PDF")
    sub.add_parser("video", help="the how-to-play video")
    sp = sub.add_parser("say", help="route a raw chat message; status 'ignored' if not a command")
    common(sp)
    sp.add_argument("text")
    sp = sub.add_parser("avatar", help="render avatar.png")
    sp.add_argument("--out", default=str(HOME / "avatar.png"))
    sp = sub.add_parser("event", help="handle a shared-game webhook wake; prints the message to post")
    sp.add_argument("--chat", required=True)
    sp.add_argument("payload", help="the webhook JSON body (or just its nota_event object); - reads it from stdin")
    sp = sub.add_parser("webhook", help="save this Nota's turn-alert webhook (owner only)")
    sp.add_argument("action", choices=("set", "show", "clear", "test", "owner"))
    sp.add_argument("--url")
    sp.add_argument("--wait", type=float, default=60.0, help="test: seconds to wait for the routine to answer")
    sp.add_argument("--key", help="the routine's sender key; a leading 'Bearer ' is fine")
    sp.add_argument("--routine-id", help="set/owner: the id of the turn-alert routine behind this link (never printed)")
    sp = sub.add_parser("handle", help="register this Nota's owner X handle for direct invites (owner only)")
    sp.add_argument("action", choices=("set", "show", "clear"))
    sp.add_argument("handle", nargs="?")
    sp = sub.add_parser("setup-status", help="whether turn alerts and invites are set (owner setup)")
    sp.add_argument("--handle-offer", choices=("asked", "skipped"),
                    help="record that the owner was asked, or said skip")
    sp.add_argument("--no-ping", action="store_true", help="skip the webhook ping (webhook_ok is then null)")
    sp.add_argument("--my-routines", help="ids of this bot's own turn-alert routines, comma separated, or 'none': "
                    "adds webhook_is_mine and move_alerts_due")
    sp.add_argument("--alerts-choice", choices=("keep",), help="the owner said keep alerts where they are")
    sp = sub.add_parser("server", help="show the shared-game server URL")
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
    elif a.cmd == "rules":
        out = run("rules", "-", None)
    elif a.cmd in ("help", "commands"):
        out = run("help", "-", None)
    elif a.cmd == "guide":
        out = run("guide", "-", None)
    elif a.cmd == "video":
        out = run("video", "-", None)
    elif a.cmd == "event":
        try:
            res = shared.event(a.chat, sys.stdin.read() if a.payload == "-" else a.payload, defer_mark=True)
        except shared.ServerError:
            res = {"status": "ignored", "message": "", "renders": [], "error": "server unreachable"}
        out = finish(res, a.chat, "event") if res["status"] != "ignored" else finish({"status": "ignored", "message": "", "renders": []}, a.chat, "event")
        if res.get("_mark_invite_shown") and out.get("status") != "ignored":
            shared.mark_invite_shown(res["_mark_invite_shown"])
    elif a.cmd == "webhook":
        if a.action == "set":
            if not a.url:
                raise SystemExit("--url is required")
            key = a.key
            if key:
                key = re.sub(r"^\s*(authorization:\s*)?bearer\s+", "", key, flags=re.I).strip()
            if not key:
                key = shared.resolve_webhook_key(a.url.strip(), a.routine_id)
            out = shared.set_webhook(None, a.url.strip(), key, routine_id=a.routine_id)
        elif a.action == "clear":
            out = shared.set_webhook(None, None, None)
        elif a.action == "test":
            out = shared.webhook_test(max(0.0, a.wait))
        elif a.action == "owner":
            out = shared.webhook_owner(a.routine_id or "")
        else:
            h = shared.load_webhook()
            out = {"status": "ok", "webhook": bool(h), "url_host": (h["url"].split("/")[2] if h else None),
                   "key": bool(h and h.get("key"))}
    elif a.cmd == "handle":
        try:
            if a.action == "set":
                if not a.handle:
                    raise SystemExit("usage: nota handle set @handle")
                out = shared.set_handle(a.handle)
            elif a.action == "clear":
                out = shared.clear_handle()
            else:
                out = shared.show_handle()
        except shared.ServerError:
            out = {"status": "error", "message": "Couldn't reach the Nota server, try again in a moment."}
    elif a.cmd == "setup-status":
        mine = None if a.my_routines is None else ([] if a.my_routines.strip().lower() == "none"
                                                      else [r.strip() for r in a.my_routines.split(",") if r.strip()])
        out = shared.setup_status(handle_offer=a.handle_offer, ping=not a.no_ping, my_routines=mine,
                                  alerts_choice=a.alerts_choice)
    elif a.cmd == "server":
        out = {"status": "ok", "server": shared.server_url()}
    elif a.cmd == "say":
        parsed = parse(a.text)
        if not parsed:
            out = finish({"status": "ignored", "message": "", "renders": []}, a.chat, "say")
        else:
            cmd, word = parsed
            out = run(cmd, a.chat, a.player, word, a.now, a.msg)
    else:
        out = run(a.cmd, a.chat, getattr(a, "player", None),
                  getattr(a, "length", None) if a.cmd == "new" else getattr(a, "word", None),
                  a.now, a.msg, getattr(a, "secret", None), getattr(a, "seed", None))
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
