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
from .store import chat_banter, chat_key, locked_chat
from . import updates

COMMANDS = ("new", "guess", "vote", "board", "scores", "rules", "help")
SAY_PATTERNS = [
    (re.compile(r"^\s*(?:new\s+shared(?:\s+game)?|shared\s+game)(?:\s+(\d+))?\s+confirm\s*[.!]*\s*$", re.I), "shared_new_confirm"),
    (re.compile(r"^\s*(?:new\s+shared(?:\s+game)?|shared\s+game)(?:\s+(\d+))?\s*[.!]*\s*$", re.I), "shared_new"),
    (re.compile(r"^\s*join\s+(?:game|room|invite)\s*[.!]*\s*$", re.I), "join_invite_direct"),
    (re.compile(r"^\s*join\s*[.!]*\s*$", re.I), "join_invite"),
    (re.compile(r"^\s*join\s+(?:room\s+|game\s+)?([A-Za-z0-9]{4})\s*[.!]*\s*$", re.I), "shared_join"),
    (re.compile(r"^\s*invite\s+(@\w{1,15}(?:(?:\s*,\s*|\s+and\s+|\s+)@\w{1,15}){0,4})\s*[.!]*\s*$", re.I), "invite"),
    # the "Invite a friend" button (bare "invite" stays a word: it can be a guess)
    (re.compile(r"^\s*invite\s+a\s+friend\s*[?.!]*\s*$", re.I), "invite_friend"),
    (re.compile(r"^\s*how\s+to\s+invite\s*[?.!]*\s*$", re.I), "how_invite"),  # the How to invite button
    (re.compile(r"^\s*(?:how\s+(?:do|can)\s+(?:i|we)\s+(?:open|make|create|start)\s+(?:a\s+)?(?:shared\s+)?(?:game\s+)?room"
                r"|how\s+(?:do|can)\s+(?:i|we)\s+(?:open|make|create)\s+a\s+shared\s+game"
                r"|how\s+to\s+(?:open|make|create)\s+(?:a\s+)?room)\s*[?.!]*\s*$", re.I), "how_open_room"),
    (re.compile(r"^\s*(?:watch\s+(?:the\s+)?video|show\s+(?:me\s+)?(?:the\s+)?video)\s*[?.!]*\s*$", re.I), "video"),
    (re.compile(r"^\s*video\s*[?.!]*\s*$", re.I), "video_bare"),
    (re.compile(r"^\s*my\s+invites\s*[?.!]*\s*$", re.I), "invites"),
    (re.compile(r"^\s*invites\s*[?.!]*\s*$", re.I), "invites_bare"),
    (re.compile(r"^\s*(?:not\s+now|no\s+thanks)\s*[.!]*\s*$", re.I), "not_now"),
    # family-friendly mode: "family on" / "family off" anywhere in a room; bare "family" only outside a round
    (re.compile(r"^\s*family\s+(on|off)\s*[.!]*\s*$", re.I), "family_set"),
    # dark mode (off by default, per chat): "dark mode" / "light mode" always switch it; bare "dark" / "light"
    # switch it too, except during an active round of that word's length (4 for dark, 5 for light), where they
    # are guesses
    (re.compile(r"^\s*(dark|light)[\s-]+mode\s*[.!]*\s*$", re.I), "theme_set"),
    # banter (on by default, per chat): "banter off" / "banter on" and natural variants
    (re.compile(r"^\s*banter\s+(on|off)\s*[.!]*\s*$", re.I), "banter_set"),
    (re.compile(r"^\s*turn\s+(on|off)\s+banter\s*[.!]*\s*$", re.I), "banter_set"),
    (re.compile(r"^\s*turn\s+banter\s+(on|off)\s*[.!]*\s*$", re.I), "banter_set"),
    (re.compile(r"^\s*(enable|unmute)\s+banter\s*[.!]*\s*$", re.I), "banter_on"),
    (re.compile(r"^\s*(?:(?:disable|mute)\s+banter|no\s+banter)\s*[.!]*\s*$", re.I), "banter_off"),
    (re.compile(r"^\s*leave\s+(?:game|room)\s*[.!]*\s*$", re.I), "leave"),
    (re.compile(r"^\s*leave\s*[.!]*\s*$", re.I), "leave_bare"),
    # one-tap buttons: "Leave OLD and join NEW" (invite while in another room), "Leave and open my own room"
    (re.compile(r"^\s*leave\s+and\s+join\s+(?:room\s+)?([A-Za-z0-9]{4})\s*[.!]*\s*$", re.I), "leave_and_join"),
    (re.compile(r"^\s*leave\s+and\s+(?:open|new)\s+(?:my\s+own\s+)?(?:shared\s+)?(?:room|game)?"
                r"(?:\s+(\d+))?\s*[.!]*\s*$", re.I), "leave_and_open"),
    (re.compile(r"^\s*new\s+game(?:\s+(\d+))?\s*[.!]*\s*$", re.I), "new"),
    (re.compile(r"^\s*new\s+(\d+)\s*[.!]*\s*$", re.I), "new"),
    (re.compile(r"^\s*new\s*[.!]*\s*$", re.I), "new_bare"),
    (re.compile(r"^\s*vote\s+cancel\s*[.!]*\s*$", re.I), "vote"),
    (re.compile(r"^\s*vote\s*[.!]*\s*$", re.I), "vote_bare"),
    (re.compile(r"^\s*cancel\s*[.!]*\s*$", re.I), "cancel_bare"),
    (re.compile(r"^\s*close\s*[.!]*\s*$", re.I), "close_bare"),
    (re.compile(r"^\s*keep\s+playing\s*[.!]*\s*$", re.I), "keep"),
    (re.compile(r"^\s*show\s+(?:the\s+)?board\s*[?.!]*\s*$", re.I), "board"),
    (re.compile(r"^\s*board\s*[?.!]*\s*$", re.I), "board_bare"),
    (re.compile(r"^\s*(?:show\s+(?:the\s+)?scores?|leaderboard)\s*[?.!]*\s*$", re.I), "scores"),
    (re.compile(r"^\s*scores\s*[?.!]*\s*$", re.I), "scores_bare"),
    (re.compile(r"^\s*score\s*[?.!]*\s*$", re.I), "score_bare"),
    (re.compile(r"^\s*(?:show\s+help|commands|\?)\s*[?.!]*\s*$", re.I), "help"),
    (re.compile(r"^\s*help\s*[?.!]*\s*$", re.I), "help_bare"),
    (re.compile(r"^\s*show\s+(?:the\s+)?rules\s*[?.!]*\s*$", re.I), "rules"),
    (re.compile(r"^\s*rules\s*[?.!]*\s*$", re.I), "rules_bare"),
    (re.compile(r"^\s*how[\s-]+to[\s-]+play\s*[?.!]*\s*$", re.I), "guide"),
    (re.compile(r"^\s*guide\s*[?.!]*\s*$", re.I), "guide_bare"),
]
# explicit "guess WORD [note]", "probe WORD [note]", "call WORD [note]"
PREFIXED = re.compile(r"^\s*(?:guess|probe|call)\s+([A-Za-z]+)[.!?,]*(?:\s+(.+?))?\s*$", re.I)
# a message that is exactly one word (trailing punctuation allowed) is a guess
BARE = re.compile(r"^\s*([A-Za-z]+)\s*[.!?,]*\s*$")
# active-round shared guess with a short table-talk note: "PLANT beat that" or 'PLANT "beat that"'
GUESS_NOTE = re.compile(r"^\s*([A-Za-z]+)\s+(.+?)\s*$")
# guess-plus-banter typed with punctuation glued to the guess: "Haha, fair enough", "Plant: beat that"
BAD_BANTER_FORMAT = re.compile(r"^\s*([A-Za-z]+)[,:;.\-!?]+\s+(.+?)\s*$")
# conversational declines between rounds / in lobby (do not auto-start a round as a guess)
DECLINE_WORDS = frozenset({"no", "nope", "nah", "done", "stop", "pass", "later"})
# bare single-word commands that become normal guesses during an active round when they fit the board length
SOFT_CMD_WORDS = {
    "new_bare": ("new", "new"),
    "start": ("start", "start"),
    "join_invite": ("join", "join_invite"),
    "stay": ("stay", "stay"),
    "solo_bare": ("solo", "solo"),
    "rematch": ("rematch", "rematch"),
    "video_bare": ("video", "video"),
    "guide_bare": ("guide", "guide"),
    "invites_bare": ("invites", "invites"),
    "vote_bare": ("vote", "vote"),
    "score_bare": ("score", "scores"),
}
# bare mid-round commands that ask with 2 buttons during ANY active round (regardless of board length)
DISAMBIGUATE_CMDS = {
    "board_bare": ("board", "Did you mean to guess BOARD, or show the board?", "Guess BOARD", "guess board", "Show the board", "show board"),
    "rules_bare": ("rules", "Did you mean to guess RULES, or show the rules?", "Guess RULES", "guess rules", "Show the rules", "show rules"),
    "help_bare": ("help", "Did you mean to guess HELP, or show help?", "Guess HELP", "guess help", "Show help", "show help"),
    "scores_bare": ("scores", "Did you mean to guess SCORES, or show scores?", "Guess SCORES", "guess scores", "Show scores", "show scores"),
    "leave_bare": ("leave", "Did you mean to guess LEAVE, or leave the room?", "Guess LEAVE", "guess leave", "Leave the room", "leave room"),
    "cancel_bare": ("cancel", "Did you mean to guess CANCEL, or vote to cancel?", "Guess CANCEL", "guess cancel", "Vote to cancel", "vote cancel"),
}


def _clean_note(raw: str | None) -> str | None:
    if not raw:
        return None
    s = re.sub(r"\s+", " ", raw).strip()
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")
                        or (s[0] == "\u201c" and s[-1] == "\u201d") or (s[0] == "\u2018" and s[-1] == "\u2019")):
        s = s[1:-1].strip()
    s = s[:140].strip()
    return s or None


def parse_guess_note(text: str) -> tuple[str, str] | None:
    """Parse 'WORD note...' for active shared-round table talk. Returns (word, clean_note) or None."""
    m = GUESS_NOTE.match(text)
    if not m:
        return None
    note = _clean_note(m.group(2))
    if not note:
        return None
    return m.group(1), note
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


_LEN = r"(?:\s+(\d+))?"
_CONF = r"(\s+confirm)?"
# natural ways to leave a shared room
LEAVE_PHRASE_RE = re.compile(r"^\s*(?:(?:quit|exit|close)\s+(?:the\s+|this\s+)?(?:room|game)|cancel\s+(?:the\s+|my\s+)?invite)"
                            r"\s*[.!]*\s*$", re.I)
# "multiplayer" as another word for "shared": new multiplayer game, multiplayer game, start multiplayer game
MULTIPLAYER_RE = re.compile(r"^\s*(?:(?:start|open|new)\s+(?:a\s+)?)?multiplayer(?:\s+game)?" + _LEN + _CONF
                           + r"\s*[.!]*\s*$", re.I)
# "start new game": ask solo or with a friend instead of silently starting solo
START_NEW_RE = re.compile(r"^\s*(?:start|begin)\s+(?:a\s+)?new\s+game" + _LEN + r"\s*[?.!]*\s*$", re.I)
_MODE = r"(?:shared|multiplayer|friend|friends)"
_HANDLES = r"(@\w{1,15}(?:(?:\s*,\s*|\s+and\s+|\s+)@\w{1,15}){0,4})"
# plain English: open a room and invite in one go
SHARED_INVITE_RES = [
    re.compile(r"^\s*(?:(?:start|open|create|make|new)\s+(?:a\s+|the\s+)?)?" + _MODE + r"(?:\s+game)?" + _LEN
               + r"\s*(?:,|and|then|&)?\s*invite\s+" + _HANDLES + r"\s*[.!]*\s*$", re.I),
    re.compile(r"^\s*(?:(?:start|play|begin|new|open)\s+)?(?:a\s+)?(?:new\s+)?(?:(?:shared|multiplayer)\s+)?game\s+with\s+"
               + _HANDLES + _LEN + r"\s*[.!]*\s*$", re.I),
    re.compile(r"^\s*(?:(?:let's|lets|let\s+us|i\s+want\s+to|i'd\s+like\s+to|can\s+we|wanna)\s+)?play\s+with\s+"
               + _HANDLES + _LEN + r"\s*[?.!]*\s*$", re.I),
]
# "new game with a friend" / "play with friends": open a room
PLAY_FRIEND_RE = re.compile(r"^\s*(?:(?:start|play|new|open)\s+)?(?:a\s+)?(?:new\s+)?game\s+with\s+(?:a\s+)?friends?"
                            + _LEN + r"\s*[?.!]*\s*$", re.I)
REMATCH_RE = re.compile(r"^\s*(?:re-?match|another\s+round)\s*[.!]*\s*$", re.I)
_BOT_TIER = r"(?:casual|sharp|ruthless)"
_BOT_TAIL = r"(?:\s+(?:(" + _BOT_TIER + r")(?:\s+(\d+))?|(\d+)(?:\s+(" + _BOT_TIER + r"))?))?"
VS_BOT_RE = re.compile(
    r"^\s*(?:(?:play|start|new|begin)\s+)?(?:vs\.?|against|with)\s+(?:grok\s+)?bot" + _BOT_TAIL + r"\s*[.!?]*\s*$",
    re.I,
)
LEAVE_PLAY_BOT_RE = re.compile(
    r"^\s*leave\s+(?:the\s+|this\s+)?(?:room\s+)?and\s+(?:(?:play|start)\s+)?(?:vs\.?|against)\s+(?:grok\s+)?bot"
    + _BOT_TAIL + r"\s*[.!?]*\s*$",
    re.I,
)


def _bot_spec_from_match(m: re.Match) -> str:
    tier = (m.group(1) or m.group(4) or "").lower() or None
    length = m.group(2) or m.group(3) or None
    return json.dumps({"difficulty": tier, "length": length})


def _bot_think_delay(explicit: float | None = None) -> float:
    if explicit is not None:
        return max(0.0, float(explicit))
    env = os.environ.get("NOTA_BOT_DELAY")
    if env is not None and env.strip() != "":
        try:
            return max(0.0, float(env))
        except ValueError:
            pass
    if os.environ.get("PYTEST_CURRENT_TEST"):
        return 0.0
    return 1.2
NEW_LENGTH_RE = re.compile(r"^\s*(?:new|another|different|change)\s+length\s*[?.!]*\s*$", re.I)
STAY_DIRECT_RE = re.compile(r"^\s*stay\s+(?:here|in\s+(?:the\s+)?room)\s*[.!]*\s*$", re.I)
STAY_RE = re.compile(r"^\s*stay\s*[.!]*\s*$", re.I)
QUIT_WORDS = ("quit", "exit")
# solo phrasings: "play solo", "solo game", "new solo game 5", "start new game solo", "start new game. solo"
SOLO_PHRASE_RE = re.compile(r"^\s*(?:(?:play|start|begin|new)\s+(?:a\s+)?(?:new\s+)?solo(?:\s+game)?|solo\s+game"
                           r"|(?:start|begin)\s+(?:a\s+)?new\s+game\s*[.!,:;-]?\s*solo(?:\s+game)?)"
                           r"(?:\s+(\d+))?\s*[.!?]*\s*$", re.I)
# bare "solo" is also a 4-letter word: decided later (solo_bare)
BARE_SOLO_RE = re.compile(r"^\s*solo\s*[.!?,]*\s*$", re.I)
LEAVE_PLAY_SOLO_RE = re.compile(r"^\s*leave\s+(?:the\s+|this\s+)?(?:room\s+)?and\s+(?:play|start)\s+(?:a\s+)?solo"
                               r"(?:\s+game)?" + _LEN + r"\s*[.!]*\s*$", re.I)


# "stop the game", "end game", "quit the game", "cancel game": end the current round (a cancel vote), never a guess
STOP_GAME_RE = re.compile(r"^\s*(?:stop|end|quit|cancel)\s+(?:the\s+|this\s+)?(?:game|round)\s*[.!]*\s*$", re.I)
STOP_WORDS = ("stop", "quit")  # bare, mid-round: guess it, or cancel the round (asks when both make sense)
BANTER_OFF_NOTICE = "Banter is off. Send one word to guess, or type banter on."


def _pre_parse(text: str) -> tuple[str, str | None] | None:
    m = LEAVE_PLAY_BOT_RE.match(text)
    if m:
        return "leave_play_bot", _bot_spec_from_match(m)
    m = VS_BOT_RE.match(text)
    if m:
        return "vs_bot", _bot_spec_from_match(m)
    if STOP_GAME_RE.match(text):
        return "cancel_game", None
    if LEAVE_PHRASE_RE.match(text):
        return "leave_phrase", None
    m = LEAVE_PLAY_SOLO_RE.match(text)
    if m:
        return "leave_play_solo", m.group(1)
    m = SOLO_PHRASE_RE.match(text)
    if m:
        return "solo", m.group(1)
    if BARE_SOLO_RE.match(text):
        return "solo_bare", None
    m = MULTIPLAYER_RE.match(text)
    if m:
        return ("shared_new_confirm" if m.group(2) else "shared_new"), m.group(1)
    m = START_NEW_RE.match(text)
    if m:
        return "ask_new_game", m.group(1)
    m = PLAY_FRIEND_RE.match(text)
    if m:
        return "shared_new", m.group(1)
    for i, rx in enumerate(SHARED_INVITE_RES):
        m = rx.match(text)
        if m:
            length, handles = (m.group(1), m.group(2)) if i == 0 else (m.group(2), m.group(1))
            return "shared_invite", json.dumps({"length": length, "handles": invite_handles(handles)})
    if REMATCH_RE.match(text):
        return "rematch", None
    if NEW_LENGTH_RE.match(text):
        return "new_length", None
    if STAY_DIRECT_RE.match(text):
        return "stay_direct", None
    if STAY_RE.match(text):
        return "stay", None
    return None


def parse(text: str) -> tuple[str, str | None] | None:
    """Route chat text. Returns (command, word) or None when it is not for Nota.
    command "guess" is an explicit `probe`/`call` prefix; "bare" is a lone word that
    only counts when a game is running (see run)."""
    pre = _pre_parse(text)
    if pre:
        return _tag_leave(text, pre[0]), pre[1]
    m = START_RE.match(text)
    if m:
        extra = _start_spec(m)
        if extra is not False:
            if extra is None and re.search(r"\bgame\b", text, re.I):
                return "start_direct", None
            return "start", extra
    for rx, cmd in SAY_PATTERNS:
        m = rx.match(text)
        if m:
            extra = m.group(1) if cmd in ("shared_new", "shared_new_confirm", "shared_join", "new", "invite",
                                          "leave_and_join", "leave_and_open", "family_set", "theme_set", "banter_set") else None
            return _tag_leave(text, cmd), extra
    m = PREFIXED.match(text)
    if m:
        note = _clean_note(m.group(2))
        if note:
            return "explicit_guess_note", f"{m.group(1)} {note}"
        return "guess", m.group(1)
    m = BARE.match(text)
    if m:
        if m.group(1).lower() == "invite":
            return "invite_bare", m.group(1)  # bare "invite": explain how to invite (or ask, on a 6+ letter board)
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
    if cmd in ("start", "start_direct"):
        return shared.start(chat, word)
    if cmd == "family_set":
        return shared.set_family(chat, (word or "").lower() == "on")
    if cmd == "invite":
        return shared.invite(chat, invite_handles(word))
    if cmd == "invites":
        return shared.invites(chat)
    if cmd in ("leave", "leave_phrase", "leave_direct"):
        return shared.leave(chat)
    if cmd in ("stay", "stay_direct"):
        return shared.stay(chat)
    if cmd in ("solo", "solo_bare"):
        if cmd == "solo_bare":
            rec, body, alt = shared._act(chat, "state")
            if body is None:
                return alt
            st = body["state"]
            if st.get("status") == "active" and st.get("length") == 4:
                return shared.guess(chat, "solo", bare=True)  # a 4-letter round: "solo" is a guess
        return solo_confirm(chat, word)
    if cmd == "leave_play_solo":
        return leave_and_play_solo(chat, player, word, None, None)
    if cmd == "rematch":
        return shared.rematch(chat)
    if cmd == "new_length":
        return shared.new_length(chat)
    if cmd == "shared_invite":
        if not player:
            raise SystemExit("--player is required")
        return shared.shared_invite(chat, player, word)
    if cmd == "ask_new_game":
        room = shared.current_room(chat)
        rec, body, alt = shared._act(chat, "state")
        fp = {"fingerprint": shared._fingerprint(body["state"])} if body is not None else {}
        if body is not None and body["state"].get("status") == "active":
            return shared._res("in_room", f"You're in {room}, and a round is on. Type board to see it, "
                                          "or leave to play solo.", room=room, **fp)
        n = f" {word}" if word else ""
        host = body is None or body["state"].get("host") == body["state"].get("you")
        if host:
            return shared._res("in_room", f"You're in {room}. Type start for another round, or leave to play solo.",
                               room=room, question="Another round here?", **fp,
                               buttons=[{"label": "Start a round", "value": f"start{n}"},
                                        {"label": "Leave", "value": "leave"}])
        return shared._res("in_room", f"You're in {room}. {shared._start_hint(body['state'])} Or type leave to play solo.",
                           room=room, question="Leave to play solo?", **fp,
                           buttons=[{"label": "Leave", "value": "leave"}, {"label": "Stay", "value": "stay"}])
    if cmd == "new":
        return shared.new_in_room(chat)
    if cmd in ("vote", "cancel", "vote_cancel"):
        return shared.vote(chat)
    if cmd == "keep":
        return shared.keep_playing(chat)
    if cmd in ("board", "show_board"):
        return shared.status(chat)
    if cmd in ("scores", "show_scores"):
        return shared.scores(chat)
    if cmd in ("rules", "show_rules"):
        return {"status": "rules", "message": shared.SHARED_RULES, "renders": []}
    if cmd in ("help", "show_help"):
        return game.help_text()
    if cmd == "guide":
        return game.guide()
    if cmd == "video":
        return game.video()
    if cmd in ("guess_note", "explicit_guess_note"):
        w, _, note = (word or "").partition(" ")
        if cmd == "guess_note":
            if not rules.is_word(w) and w.lower() in CHATTER:
                return {"status": "ignored", "message": "", "renders": []}
            rec, body, alt = shared._act(chat, "state")
            if body is None:
                return alt
            if body["state"].get("status") != "active":
                return {"status": "ignored", "message": "", "renders": []}
        if not chat_banter(chat):
            note = None
        return shared.guess(chat, w, bare=(cmd == "guess_note"), note=note or None)
    if cmd in ("bare", "guess"):
        w = word or ""
        if cmd == "bare" and w.lower() in DECLINE_WORDS and shared.current_room(chat):
            rec, body, alt = shared._act(chat, "state")
            if body is not None and body["state"].get("status") in ("over", "lobby"):
                return shared.not_now(chat)
        if cmd == "bare" and not rules.is_word(w) and w.lower() in CHATTER:
            return {"status": "ignored", "message": "", "renders": []}
        if cmd == "bare" and w.lower() in QUIT_WORDS and shared.current_room(chat):
            res = shared.quit_word(chat, w, bare=True)
            if res is not None:
                return res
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


def solo_confirm(chat: str, length: str | None = None) -> dict:
    """A solo command while in a shared room: ask before leaving; never leave silently."""
    room = shared.current_room(chat)
    rec, body, alt = shared._act(chat, "state")
    fp = {"fingerprint": shared._fingerprint(body["state"])} if body is not None else {}
    n = f" {length}" if length else ""
    q = f"Leave {room} to play solo?"
    return shared._res("confirm_solo", f"You're still in {room}. {q}", room=room, question=q, **fp,
                       buttons=[{"label": f"Leave {room} & play solo", "value": f"leave and play solo{n}"},
                                {"label": f"Stay in {room}", "value": "stay"}])



def leave_and_play_solo(chat: str, player: str | None, length: str | None, now: float | None,
                        msg_id: str | None) -> dict:
    """'leave and play solo [N]': leave the shared room, then start a solo game and return its board."""
    old = shared.current_room(chat)
    if old:
        r = shared.leave(chat)
        if r.get("status") != "left":
            return r
    res = _solo_new(chat, player, length, now, None)
    if old:
        res = dict(res)
        res["message"] = f"Left {old}. {res.get('message', '')}".strip()
        res["left_room"] = old
    return res


def _bot_confirm_from_room(chat: str, spec_raw: str | None) -> dict:
    """A vs. Bot command while in a shared room: ask before leaving; never leave silently."""
    room = shared.current_room(chat) or ""
    spec = json.loads(spec_raw) if spec_raw else {}
    bits = []
    if spec.get("difficulty"):
        bits.append(spec["difficulty"])
    if spec.get("length"):
        bits.append(str(spec["length"]))
    tail = (" " + " ".join(bits)) if bits else ""
    q = f"You're in room {room}. Leave the room to play vs. Grok Bot?"
    return {
        "status": "confirm_leave",
        "room": room,
        "message": q,
        "question": q,
        "buttons": [
            {"label": "Leave room & play vs. Bot", "value": f"leave and vs bot{tail}"},
            {"label": "Stay", "value": "stay"},
        ],
        "renders": [],
    }


def _leave_and_play_bot(chat: str, player: str | None, spec_raw: str | None, now: float | None,
                        msg_id: str | None, secret: str | None = None, seed: int | None = None) -> dict:
    if shared.current_room(chat):
        try:
            left = shared.leave(chat)
        except shared.ServerError:
            return {"status": "error", "renders": [],
                    "message": "Couldn't reach the Nota server. Try again in a moment."}
        if left.get("status") == "error":
            return left
    return _bot_new(chat, player, spec_raw, now, msg_id, secret=secret, seed=seed)


def _bot_new(chat: str, player: str | None, spec_raw: str | None, now: float | None, msg_id: str | None,
             secret: str | None = None, seed: int | None = None) -> dict:
    """Start a vs. Bot game, or prompt for Casual / Sharp / Ruthless if no tier was given."""
    spec = json.loads(spec_raw) if spec_raw else {}
    tier = spec.get("difficulty")
    length = spec.get("length")
    if length is not None:
        _, err = rules.requested_length(length)
        if err:
            return {"status": "rejected", "message": err, "renders": []}
    if not tier:
        with locked_chat(chat) as st:
            g = game.active_game(st)
            if g:
                bspec = game.bot_board_spec(st, g, your_turn=True) if game.is_bot_game(g) else game.board_spec(st, g)
                return {"status": "game_active",
                        "message": f"A game is going ({game.status_line(g)}). Keep guessing, or type stop the game.",
                        "renders": [bspec]}
        suffix = f" {length}" if length else ""
        q = f"Pick Grok Bot's level ({length} letters):" if length else "Pick Grok Bot's level:"
        return {
            "status": "choose_difficulty",
            "message": q,
            "question": q,
            "buttons": [
                {"label": "Casual", "value": f"vs bot casual{suffix}"},
                {"label": "Sharp", "value": f"vs bot sharp{suffix}"},
                {"label": "Ruthless", "value": f"vs bot ruthless{suffix}"},
            ],
            "renders": [],
        }
    if not player:
        raise SystemExit("--player is required for vs_bot")
    t = now_ts(now)
    rng = random.Random(seed) if seed is not None else None
    banter_on = chat_banter(chat)
    with locked_chat(chat) as st:
        seen = st.setdefault("seen", {})
        if msg_id and msg_id in seen:
            return dict(seen[msg_id], duplicate=True)
        res = game.new_bot_game(st, player, t, difficulty=tier, rng=rng, secret=secret, length=length,
                                banter=banter_on)
        if msg_id:
            seen[msg_id] = res
        return res


def _solo_new(chat: str, player: str | None, length: str | None, now: float | None, msg_id: str | None) -> dict:
    """Start a solo game, exactly like 'new game [N]' (an active solo game is reported, not replaced)."""
    if not player:
        raise SystemExit("--player is required for new")
    t = now_ts(now)
    with locked_chat(chat) as st:
        seen = st.setdefault("seen", {})
        if msg_id and msg_id in seen:
            return dict(seen[msg_id], duplicate=True)
        res = game.new_game(st, player, t, None, None, length=length)
        if msg_id:
            seen[msg_id] = res
        return res


def _solo_state(chat: str) -> tuple[bool, bool, int | None]:
    """(a solo game is active, any solo game was ever played, length of the last solo word)."""
    with locked_chat(chat) as st:
        g = st.get("game") or {}
        hist = st.get("history") or []
        last = g.get("secret") or (hist[-1].get("secret") if hist else None)
        return bool(game.active_game(st)), bool(g or hist), (len(last) if last else None)


def _solo_rematch(chat: str, player: str | None, now: float | None, msg_id: str | None,
                  secret: str | None = None, seed: int | None = None) -> dict:
    """'rematch' (the Rematch button) in solo play: a new game with the same length as the last one.
    During a solo game it is a guess, as before; before any game it stays quiet, like any lone word."""
    active, played, length = _solo_state(chat)
    if active:
        res = run("bare", chat, player, "rematch", now, msg_id)
        return _solo_buttons(res, chat)
    if not played:
        return {"status": "ignored", "message": "", "renders": []}
    if not player:
        raise SystemExit("--player is required for rematch")
    t = now_ts(now)
    rng = random.Random(seed) if seed is not None else None
    banter_on = chat_banter(chat)
    with locked_chat(chat) as st:
        seen = st.setdefault("seen", {})
        if msg_id and msg_id in seen:
            return dict(seen[msg_id], duplicate=True)
        if st.get("last_mode") == "bot":
            tier = st.get("last_bot_difficulty", "sharp")
            bot_len = st.get("last_bot_length", length)
            res = game.new_bot_game(st, player, t, difficulty=tier, rng=rng, secret=secret, length=bot_len,
                                    banter=banter_on)
        else:
            res = game.new_game(st, player, t, rng, secret, length=length)
        if msg_id:
            seen[msg_id] = res
        return res


SOLO_REMATCH = [{"label": "Rematch", "value": "rematch"}]


def _solo_buttons(res: dict, chat: str) -> dict:
    """After a solo win or cancel, add a one-tap Rematch button."""
    if res.get("status") in ("won", "cancelled") and "buttons" not in res and not shared.current_room(chat):
        res["question"] = "Play again?"
        res["buttons"] = list(SOLO_REMATCH)
    return res


def _solo_active(chat: str) -> bool:
    with locked_chat(chat) as st:
        return bool(game.active_game(st))


# ---------- dark mode (per chat, off by default) ----------

THEME_WORD_LENGTH = {"dark": 4, "light": 5}  # bare word is a guess only in an active round of this length


def chat_theme(chat: str) -> str:
    with locked_chat(chat) as st:
        return "dark" if st.get("theme") == "dark" else "light"


def _active_board_info(chat: str, bubble_gone: bool = False) -> tuple[dict | None, dict | None]:
    """Active round info ({mode, length, tried, players}) for this chat (solo or shared), or None outside a round.
    Returns (info, error/gone result) when a shared room's state can't be read."""
    if shared.current_room(chat):
        try:
            rec, body, alt = shared._act(chat, "state", sync_name=False)
        except shared.ServerError:
            return None, {"status": "error", "renders": [],
                          "message": "Couldn't reach the Nota server. Try again in a moment."}
        if body is None:
            return None, (alt if bubble_gone and alt.get("status") == "room_closed" else None)
        st = body["state"]
        if st.get("status") == "active" and st.get("length"):
            tried = {(r.get("word") or "").upper() for r in (st.get("rows") or []) if r.get("word")}
            return {"mode": "shared", "length": int(st["length"]), "tried": tried,
                    "players": len(st.get("players") or [])}, None
        return None, None
    with locked_chat(chat) as st:
        g = game.active_game(st)
        if g:
            tried = {(p.get("word") or "").upper() for p in (g.get("probes") or []) if p.get("word")}
            mode = "bot" if game.is_bot_game(g) else "solo"
            return {"mode": mode, "length": len(g["secret"]), "tried": tried, "players": 1}, None
        return None, None


def _active_round_length(chat: str, bubble_gone: bool = False) -> tuple[int | None, dict | None]:
    """Length of the active round this chat is playing (solo or shared), or None outside a round."""
    info, err = _active_board_info(chat, bubble_gone=bubble_gone)
    return (info["length"] if info else None), err


def _word_can_be_guessed(word: str, info: dict) -> bool:
    """True when word fits on the current board and has not already been tried."""
    w = word.upper()
    return len(w) <= info["length"] and w not in info["tried"]


def set_banter(chat: str, on: bool) -> dict:
    on = bool(on)
    with locked_chat(chat) as st:
        st["banter_hint_seen"] = True  # they know how banter works now: no banter hint, ever
        before = st.get("banter") is not False
        if on:
            st.pop("banter", None)
        else:
            st["banter"] = False
    if before == on:
        msg = "Banter is already on." if on else "Banter is already off. Type banter on to bring it back."
    elif on:
        msg = "Banter is on. Add a short note after your guess, like PLANT beat that."
    else:
        msg = "Banter is off. Incoming banter is hidden and multi-word messages won't be played as guesses. Type banter on to bring it back."
    return {"status": "banter_set", "message": msg, "banter": on, "renders": []}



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
        if length is not None and len(w) <= length:
            return None, None  # active round where this word fits: it's a guess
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
        if (cmd not in ("invites", "join_invite", "join_invite_direct", "shared_join", "leave_and_join", "shared_new", "shared_new_confirm")
                and out.get("status") not in ("error", "rate_limited", "invites", "invited")
                and not out.get("duplicate")):
            rem = shared.pending_invite_reminder(chat)
            if rem:
                out["message"] = (out.get("message", "") + "\n" + rem).strip()
                out["pending_invite_reminder"] = True
    out["images"] = images
    out["image"] = images[0] if images else None
    out["files"] = files
    return out


NOT_IN_ROOM = "You're not in a room. Type new game or new shared game."
INVITE_HINT = "To invite someone, type invite @handle. To check invites waiting for you, type invites."


def _prompt(q: str, l1: str, v1: str, l2: str, v2: str) -> dict:
    return {"status": "disambiguate", "message": q, "question": q, "renders": [],
            "buttons": [{"label": l1, "value": v1}, {"label": l2, "value": v2}]}


def _solo_leave(cmd: str, chat: str) -> dict:
    """Leave words outside a shared room. Inside a room they never reach here."""
    info, _ = _active_board_info(chat)
    label = "vs. Bot" if (info and info.get("mode") == "bot") else "solo"
    if cmd == "leave_bare":
        if info:
            if _word_can_be_guessed("leave", info):
                return _prompt(f"Did you mean to guess LEAVE, or end this {label} game?",
                               "Guess LEAVE", "guess leave", "End game", "vote cancel")
            return _prompt(f"End this {label} round and reveal the word?",
                           "End game", "vote cancel", "Keep playing", "keep playing")
        return {"status": "not_in_room", "message": NOT_IN_ROOM, "renders": []}
    if cmd == "leave_game":
        if info:
            return _prompt(f"End this {label} round and reveal the word?",
                           "End game", "vote cancel", "Keep playing", "keep playing")
        return {"status": "no_game", "message": "No game is running. Type new game or new shared game.", "renders": []}
    return {"status": "not_in_room", "message": NOT_IN_ROOM, "renders": []}


def _invite_hint() -> dict:
    return {"status": "invite_help", "message": INVITE_HINT, "renders": []}


def _bare_invite(chat: str) -> dict:
    """Bare "invite": if INVITE fits and was not yet tried, ask; otherwise say how to invite."""
    info, err = _active_board_info(chat, bubble_gone=True)
    if err is not None:
        return err
    if info is not None and _word_can_be_guessed("invite", info):
        return _prompt("Did you mean to guess INVITE, or invite someone?",
                       "Guess INVITE", "guess invite", "How to invite", "how to invite")
    return _invite_hint()


def _close_bare_prompt(players: int, can_guess: bool = True) -> dict:
    """Bare "close" during an active shared round: offer Guess CLOSE only when legal, else clean confirm."""
    if not can_guess:
        if players <= 1:
            return _prompt("Close this room?", "Close room", "close room", "Stay", "stay in room")
        return _prompt("Leave this room?", "Leave room", "leave room", "Stay", "stay in room")
    if players <= 1:
        q, l2, v2 = "Did you mean to guess CLOSE, or close the room?", "Close room", "close room"
    else:
        q, l2, v2 = "Did you mean to guess CLOSE, or leave the room?", "Leave room", "leave room"
    return {"status": "disambiguate", "message": q, "question": q, "renders": [],
            "buttons": [{"label": "Guess CLOSE", "value": "guess close"}, {"label": l2, "value": v2}]}


END_ROUND_BUTTON = {"label": "End this round (stay in room)", "value": "vote cancel"}
LEAVE_ROOM_BUTTON = {"label": "Leave the room", "value": "leave room"}


def _leave_prompt(can_guess: bool) -> dict:
    """Bare "leave" mid-round in a shared room: end the round and stay, or leave; Guess LEAVE only when legal."""
    if can_guess:
        q = "Did you mean to guess LEAVE, end this round, or leave the room?"
        buttons = [{"label": "Guess LEAVE", "value": "guess leave"}, dict(END_ROUND_BUTTON), dict(LEAVE_ROOM_BUTTON)]
    else:
        q = "End this round and stay, or leave the room?"
        buttons = [dict(END_ROUND_BUTTON), dict(LEAVE_ROOM_BUTTON)]
    return {"status": "disambiguate", "message": q, "question": q, "renders": [], "buttons": buttons}


def _banter_off_reply(chat: str, in_room: bool, msg_id: str | None) -> dict:
    """A multi-word message while banter is off, during a shared round: say so (never silent, never a board)."""
    quiet = {"status": "ignored", "message": "", "renders": []}
    if not in_room:
        return quiet
    prior = shared.seen_get(chat, msg_id) if msg_id else None
    if prior is not None:
        return dict(prior, duplicate=True)
    try:
        _, body, alt = shared._act(chat, "state", sync_name=False)
    except shared.ServerError:
        return quiet
    if body is None or body["state"].get("status") != "active":
        return quiet
    res = {"status": "banter_off", "message": BANTER_OFF_NOTICE, "renders": []}
    if msg_id:
        shared.seen_put(chat, msg_id, res)
    return res


def _destructive_confirm(cmd: str, in_room: bool) -> dict:
    """Clean 2-button confirm for destructive mid-round commands when guessing the word is invalid."""
    if cmd == "leave_bare":
        return _prompt("Leave this room?", "Leave room", "leave room", "Stay", "stay in room")
    if cmd == "cancel_bare":
        if in_room:
            return _prompt("Vote to cancel this round?", "Vote cancel", "vote cancel", "Keep playing", "keep playing")
        return _prompt("End this solo round and reveal the word?", "End game", "vote cancel", "Keep playing", "keep playing")
    return _disambiguate(cmd)


def _disambiguate(cmd: str) -> dict:
    _, q, l1, v1, l2, v2 = DISAMBIGUATE_CMDS[cmd]
    return {
        "status": "disambiguate",
        "message": q,
        "question": q,
        "buttons": [{"label": l1, "value": v1}, {"label": l2, "value": v2}],
        "renders": [],
    }


def run(cmd: str, chat: str, player: str | None, word: str | None = None, now: float | None = None,
        msg_id: str | None = None, secret: str | None = None, seed: int | None = None,
        bot_delay: float | None = None) -> dict:
    in_room = shared.current_room(chat) is not None
    if cmd == "vs_bot":
        if in_room:
            return finish(_bot_confirm_from_room(chat, word), chat, cmd)
        return finish(_bot_new(chat, player, word, now, msg_id, secret=secret, seed=seed), chat, cmd)
    if cmd == "leave_play_bot":
        return finish(_leave_and_play_bot(chat, player, word, now, msg_id, secret=secret, seed=seed), chat, cmd)
    if in_room and cmd in ("leave_game", "leave_room"):
        cmd = "leave"  # inside a shared room every leave phrase leaves the room, as before
    if not in_room and cmd in ("leave_bare", "leave_game", "leave_room"):
        return finish(_solo_leave(cmd, chat), chat, cmd)
    if cmd == "invite_bare":
        return finish(_bare_invite(chat), chat, cmd)
    if cmd == "how_invite":
        return finish(_invite_hint(), chat, cmd)
    if cmd in ("banter_set", "banter_on", "banter_off"):
        prior = (shared.seen_get(chat, msg_id) if in_room else _solo_seen(chat, msg_id)) if msg_id else None
        if prior is not None:
            return finish(dict(prior, duplicate=True), chat, cmd)
        on = True if cmd == "banter_on" else False if cmd == "banter_off" else ((word or "").lower() == "on")
        res = set_banter(chat, on)
        if msg_id:
            if in_room:
                shared.seen_put(chat, msg_id, res)
            else:
                _solo_seen_put(chat, msg_id, res)
        return finish(res, chat, cmd)
    if cmd == "guess_note" and not chat_banter(chat):
        first = (word or "").partition(" ")[0]
        if not rules.is_word(first) and first.lower() in CHATTER:
            return finish({"status": "ignored", "message": "", "renders": []}, chat, cmd)
        return finish(_banter_off_reply(chat, in_room, msg_id), chat, cmd)
    if cmd == "cancel_game":
        if not in_room:  # solo: the same "End this solo round?" confirm as quit game / leave game
            return finish(_solo_leave("leave_game", chat), chat, cmd)
        try:
            _, body, alt = shared._act(chat, "state", sync_name=False)
        except shared.ServerError:
            return finish({"status": "error", "renders": [],
                           "message": "Couldn't reach the Nota server. Try again in a moment."}, chat, cmd)
        if body is None:
            return finish(alt, chat, cmd)
        if body["state"].get("status") != "active":
            return finish(shared._res("no_game", "No round is running. " + shared._start_hint(body["state"]),
                                      fingerprint=shared._fingerprint(body["state"])), chat, cmd)
        cmd = "vote"  # on or off turn, a cancel vote for this round (the room stays open)
    if cmd == "bare" and (word or "").lower() in STOP_WORDS:
        info, err = _active_board_info(chat, bubble_gone=True)
        if err is not None:
            return finish(err, chat, cmd)
        if info is not None:  # mid-round: a guess only if it is legal, otherwise it means "end the round"
            w = (word or "").lower()
            if _word_can_be_guessed(w, info):
                q = f"Did you mean to guess {w.upper()}, or cancel this round?"
                return finish(_prompt(q, f"Guess {w.upper()}", f"guess {w}", "Vote to cancel", "vote cancel"), chat, cmd)
            if in_room:
                cmd, word = "vote", None
            else:  # solo: a cancel ends the game at once, so confirm first
                lbl = "vs. Bot" if info.get("mode") == "bot" else "solo"
                return finish(_prompt(f"End this {lbl} round and reveal the word?",
                                      "End game", "vote cancel", "Keep playing", "keep playing"), chat, cmd)
    started_from_start = False
    if not in_room and (cmd == "start_direct" or (cmd == "start" and (word or "").isdigit())):
        cmd = "new"  # outside a room, "start game [N]" / "start N" starts a solo game, like "new game [N]"
        started_from_start = True
    if cmd == "close_bare" and word is None:
        if not in_room:
            cmd, word = "bare", "close"  # outside a room it is an ordinary word (a solo guess, or ignored)
        else:
            try:
                _, body, alt = shared._act(chat, "state", sync_name=False)
            except shared.ServerError:
                return finish({"status": "error", "renders": [],
                               "message": "Couldn't reach the Nota server. Try again in a moment."}, chat, cmd)
            if body is None:
                if alt.get("status") == "room_closed":
                    return finish(alt, chat, cmd)
                cmd = "cancel"
            elif body["state"].get("status") == "active":
                st = body["state"]
                tried = {(r.get("word") or "").upper() for r in (st.get("rows") or []) if r.get("word")}
                can_guess = len("CLOSE") <= int(st.get("length") or 0) and "CLOSE" not in tried
                return finish(_close_bare_prompt(len(st.get("players") or []), can_guess=can_guess), chat, cmd)
            else:
                cmd = "cancel"  # lobby or between rounds: the host closes the room, anyone else leaves
    # Soft single-word commands: treat as normal guesses mid-round whenever they fit the board length
    if cmd in SOFT_CMD_WORDS and word is None:
        bare_w, fallback_cmd = SOFT_CMD_WORDS[cmd]
        length, err = _active_round_length(chat, bubble_gone=True)
        if err is not None:
            return finish(err, chat, cmd)
        if length is not None and len(bare_w) <= length:
            cmd, word = "bare", bare_w
        else:
            cmd = fallback_cmd
    # Mid-round commands: offer "Guess WORD" only when the word fits the board and was not already tried
    elif cmd in DISAMBIGUATE_CMDS and word is None:
        info, err = _active_board_info(chat, bubble_gone=True)
        if err is not None:
            return finish(err, chat, cmd)
        if info is not None:
            bare_w = DISAMBIGUATE_CMDS[cmd][0]
            if cmd == "leave_bare" and in_room:
                return finish(_leave_prompt(_word_can_be_guessed(bare_w, info)), chat, cmd)
            if _word_can_be_guessed(bare_w, info):
                return finish(_disambiguate(cmd), chat, cmd)
            if cmd in ("leave_bare", "cancel_bare"):
                return finish(_destructive_confirm(cmd, in_room), chat, cmd)
        cmd = DISAMBIGUATE_CMDS[cmd][0]
    if cmd == "guide":
        return finish(game.guide(), chat, "guide")
    if cmd == "video":
        return finish(game.video(), chat, "video")
    if cmd in ("help", "show_help"):
        return finish(game.help_text(), chat, "help")
    if cmd == "solo_bare" and not in_room:
        active, _, last = _solo_state(chat)
        if active:
            with locked_chat(chat) as st:
                n = len(game.active_game(st)["secret"])
            if n == 4:
                cmd, word = "bare", "solo"  # a 4-letter solo game: "solo" is a guess
            else:
                cmd = "solo"
        else:
            cmd = "solo"
    if cmd == "solo" and not in_room:
        return finish(_solo_new(chat, player, word, now, msg_id), chat, cmd)
    if cmd == "leave_play_solo" and not in_room:
        return finish(leave_and_play_solo(chat, player, word, now, msg_id), chat, cmd)
    if cmd in ("leave_phrase", "leave_direct") and not in_room:
        return finish({"status": "ignored", "message": "", "renders": []}, chat, cmd)  # not in a room: chatter
    if cmd == "guess_note" and not in_room:
        nudge = _solo_guess_note_nudge(chat, word)
        return finish(nudge or {"status": "ignored", "message": "", "renders": []}, chat, cmd)
    if cmd == "ask_new_game" and not in_room:
        return finish(shared.ask_new_game(word), chat, cmd)
    if cmd in ("stay", "stay_direct") and not in_room:
        cmd, word = "bare", "stay"  # outside a room, an ordinary word
    if cmd == "new_length" and not in_room:
        if _solo_active(chat):
            return finish({"status": "game_active", "renders": [],
                           "message": "A game is going. Keep guessing, or type vote cancel."}, chat, "new_length")
        return finish({"status": "new_length", "renders": [],
                       "message": "Pick a length: type new game 5 for 5-letter words (3 to 10), or new game for a random one."},
                      chat, "new_length")
    if cmd == "rematch" and not in_room:
        return finish(_solo_rematch(chat, player, now, msg_id), chat, cmd)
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
    if cmd in ("join_invite", "join_invite_direct"):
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
        nn = shared.not_now(chat)
        if not in_room and nn.get("status") == "ignored":
            with locked_chat(chat) as st:
                if st.get("last_mode") == "bot" and not game.active_game(st):
                    nn = {"status": "not_now", "message": "No problem. Type vs bot, new game, or new shared game whenever you're ready.",
                          "renders": []}
        return finish(nn, chat, cmd)  # the invite card's second button: harmless anywhere
    if cmd == "invite" and not in_room:
        return finish(shared.invite(chat, []), chat, cmd)
    if cmd == "invite_friend":
        return finish(shared.invite_a_friend(chat), chat, cmd)
    if cmd == "how_open_room":
        if in_room or _solo_active(chat):
            return finish({"status": "ignored", "message": "", "renders": []}, chat, cmd)
        return finish(shared.how_open_room(), chat, cmd)
    if cmd == "keep" and not in_room:
        if _solo_active(chat):  # the Keep playing button on "End this solo round and reveal the word?"
            return finish({"status": "keep_playing", "message": "OK, keep playing. Type a word to guess.",
                           "renders": []}, chat, cmd)
        return finish({"status": "ignored", "message": "", "renders": []}, chat, cmd)  # nothing to keep outside a room
    if cmd in SHARED_ONLY and not in_room:
        cmd, word = "bare", COMMAND_WORDS[cmd]  # plain word in solo play, exactly as before
    if in_room or cmd in ("shared_new", "shared_new_confirm", "shared_join", "leave_and_join", "leave_and_open",
                          "shared_invite"):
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
    if cmd == "explicit_guess_note":
        w, _, _ = (word or "").partition(" ")
        cmd, word = "guess", w
    if cmd == "vote_cancel":
        cmd = "vote"
    elif cmd == "show_board":
        cmd = "board"
    elif cmd == "show_scores":
        cmd = "scores"
    elif cmd == "show_rules":
        cmd = "rules"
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
                    if (word or "").lower() == "family":
                        ag = game.active_game(st)
                        if not ag or len(ag["secret"]) < 6:
                            res = game.set_family(st, True)
                            if msg_id:
                                seen[msg_id] = res
                            return finish(res, chat, "family_set")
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
                if cmd == "family_set":
                    res = game.set_family(st, (word or "").lower() == "on")
                elif cmd == "new":
                    prefix = ("No shared room open, so I started a solo game. Type new shared game to play with friends."
                              if started_from_start else "New game!")
                    res = game.new_game(st, player, t, rng, secret, length=word, prefix=prefix)
                elif cmd == "guess":
                    if game.is_bot_game(game.active_game(st)):
                        banter_on = st.get("banter") is not False
                        delay = _bot_think_delay(bot_delay)
                        res = game.bot_guess(st, player, word or "", t, rng=rng, banter=banter_on, think_delay=delay)
                    else:
                        res = game.guess(st, player, word or "", t)
                elif cmd == "vote":
                    if game.is_bot_game(game.active_game(st)):
                        res = game.cancel_bot_game(st, player, t)
                    else:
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
    return finish(_solo_buttons(res, chat), chat, cmd)


# outside a shared room: explicit ways to quit the solo game, or to leave a room
LEAVE_GAME_RE = re.compile(r"^\s*(?:leave|quit|exit)\s+(?:the\s+|this\s+)?game\s*[.!]*\s*$", re.I)
LEAVE_ROOM_RE = re.compile(r"^\s*(?:leave|quit|exit)\s+(?:the\s+|this\s+)?room\s*[.!]*\s*$", re.I)


def _tag_leave(text: str, cmd: str) -> str:
    """'leave game' and 'leave room' both parse as "leave"; tell them apart outside a room."""
    if cmd in ("leave", "leave_phrase"):
        if LEAVE_GAME_RE.match(text):
            return "leave_game"
        if LEAVE_ROOM_RE.match(text):
            return "leave_room"
    return cmd


ONE_WORD_NUDGE = "Send one word to guess."
SPACE_BANTER_NUDGE = "Use a space after your guess for banter (like PLANT beat that), or send one word to guess."


def _looks_like_guess(first: str, length: int | None) -> bool:
    """The first word could be a guess on this board: a listed word that fits the board length."""
    return bool(length) and rules.is_word(first) and len(first) <= int(length)


def _solo_guess_note_nudge(chat: str, word: str | None) -> dict | None:
    """'WORD note' during an active vs. Bot round (always 1-on-1): nudge instead of dead air.
    Plain solo stays quiet: solo can run in group chats where multi-word messages are just talk."""
    first = (word or "").partition(" ")[0]
    with locked_chat(chat) as st:
        g = game.active_game(st)
        if not game.is_bot_game(g):
            return None
        length = len(g["secret"])
    if not _looks_like_guess(first, length):
        return None
    return {"status": "one_word_only", "message": ONE_WORD_NUDGE, "renders": []}


def _bad_banter_format(text: str, chat: str) -> dict | None:
    """'WORD, note' during an active round. Returns a one-line nudge, or None to stay quiet (ignored)."""
    m = BAD_BANTER_FORMAT.match(text or "")
    if not m or (text or "").rstrip().endswith("?"):
        return None  # questions like "hey, did it start?" are chat, not guess-plus-banter
    first = m.group(1)
    if shared.current_room(chat) is not None:
        try:
            _, body, _alt = shared._act(chat, "state", sync_name=False)
        except shared.ServerError:
            return None
        if body is None or body["state"].get("status") != "active":
            return None
        if not _looks_like_guess(first, body["state"].get("length")):
            return None
        try:
            if shared._shown(chat) != shared._fingerprint(body["state"]):
                return None  # a missed board is waiting: stay quiet so the catch-up board is shown instead
        except Exception:
            pass
        if not chat_banter(chat):
            return {"status": "banter_off", "message": BANTER_OFF_NOTICE, "renders": []}
        return {"status": "bad_banter_format", "message": SPACE_BANTER_NUDGE, "renders": []}
    first_word = first
    with locked_chat(chat) as st:
        g = game.active_game(st)
        length = len(g["secret"]) if g else None
    if not _looks_like_guess(first_word, length):
        return None
    return {"status": "one_word_only", "message": ONE_WORD_NUDGE, "renders": []}


def say(text: str, chat: str, player: str | None, now: float | None = None, msg_id: str | None = None) -> dict:
    """Route one chat message through Nota (commands, guesses, or active-round guess + note)."""
    parsed = parse(text)
    if parsed:
        cmd, word = parsed
        out = run(cmd, chat, player, word, now, msg_id)
    else:
        gn = parse_guess_note(text)  # with banter off, run() answers it with a one-line notice
        if gn:
            cmd = "guess_note"
            out = run("guess_note", chat, player, f"{gn[0]} {gn[1]}", now, msg_id)
        else:
            cmd = "say"
            nudge = _bad_banter_format(text, chat)
            out = finish(nudge or {"status": "ignored", "message": "", "renders": []}, chat, "say")
    # update notice: only on this player's own chat message, and only when a game starts, is joined, or ends
    return updates.maybe_notify(chat, cmd, out, now)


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
        out = say(a.text, a.chat, a.player, a.now, a.msg)
    else:
        direct_map = {"board": "show_board", "scores": "show_scores", "rules": "show_rules",
                      "help": "show_help", "vote": "vote_cancel"}
        out = run(direct_map.get(a.cmd, a.cmd), a.chat, getattr(a, "player", None),
                  getattr(a, "length", None) if a.cmd == "new" else getattr(a, "word", None),
                  a.now, a.msg, getattr(a, "secret", None), getattr(a, "seed", None))
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
