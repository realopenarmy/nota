"""Game state machine. Every function takes the chat state dict and `now` (epoch seconds),
mutates the state, and returns a result dict: status, message, renders (image specs)."""
from __future__ import annotations

import random

from . import rules

PALETTE = [
    "#FF573E",  # coral
    "#14AAA4",  # teal
    "#7B6CFF",  # violet
    "#E8A548",  # amber
    "#3D8BFF",  # blue
    "#E0559A",  # pink
    "#3FAE5A",  # green
    "#9C6B3F",  # walnut
    "#00A3D9",  # sky
    "#B44FD1",  # plum
]
RECENT_SECRETS = 200
SEEN_CAP = 300


def pair(a: int, b: int) -> str:
    return f"{a}\u2013{b}"


# ---------- helpers ----------

def color_for(state: dict, player: str) -> str:
    colors = state.setdefault("colors", {})
    if player not in colors:
        used = set(colors.values())
        free = [c for c in PALETTE if c not in used]
        colors[player] = free[0] if free else PALETTE[len(colors) % len(PALETTE)]
    return colors[player]


def active_game(state: dict) -> dict | None:
    g = state.get("game")
    return g if g and g["status"] == "active" else None


def participants(game: dict) -> set[str]:
    return {p["player"] for p in game["probes"]}


def active_players(game: dict, now: float) -> set[str]:
    """Players who guessed or voted in this game within the window."""
    return {p for p, t in game["activity"].items() if now - t <= rules.ACTIVE_WINDOW_S}


def vote_tally(game: dict, now: float) -> tuple[int, int, int]:
    """(valid votes, votes needed, active players). Votes from inactive players drop off."""
    act = active_players(game, now)
    votes = sum(1 for p in game["votes"] if p in act)
    return votes, len(act) // 2 + 1, len(act)


def board_spec(state: dict, game: dict) -> dict:
    return {
        "kind": "board",
        "game": game["id"],
        "length": len(game["secret"]),
        "rows": [
            {"player": p["player"], "word": p["word"], "a": p["a"], "b": p["b"], "kind": p["kind"],
             "color": state["colors"].get(p["player"], PALETTE[0])}
            for p in game["probes"]
        ],
    }


def status_line(game: dict) -> str:
    n = len(game["probes"])
    return f"{len(game['secret'])} letters, {n} guess{'es' if n != 1 else ''} so far"


# ---------- commands ----------

def new_game(state: dict, player: str, now: float, rng: random.Random | None = None,
             secret: str | None = None, length: int | str | None = None,
             prefix: str = "New game!") -> dict:
    g = active_game(state)
    if g:
        return {"status": "game_active",
                "message": f"A game is going ({status_line(g)}). Keep guessing, or type vote cancel.",
                "renders": [board_spec(state, g)]}
    n, err = rules.requested_length(length)
    if err:
        return {"status": "rejected", "message": err, "renders": []}
    return _start(state, player, now, rng, secret, prefix=prefix, length=n)


def _start(state, player, now, rng, secret, prefix, length: int | None = None) -> dict:
    recent = {h["secret"] for h in state["history"][-RECENT_SECRETS:]}
    word = rules.normalize(secret) if secret else rules.pick_secret(rng, recent, length=length)
    state["game_seq"] = state.get("game_seq", 0) + 1
    game = {"id": f"g{state['game_seq']}", "secret": word, "status": "active", "started_at": now,
            "started_by": player, "probes": [], "activity": {}, "votes": {}}
    state["game"] = game
    n = len(word)
    art = "an" if n in (8, 11, 18) else "a"
    hint = f" {HELP_HINT}" if state.get("game_seq") == 1 else ""
    msg = f"{prefix} {n} letters. Any word ≤{n} letters = clue; {art} {n}-letter word = your call.{hint}"
    return {"status": "started", "message": msg, "length": n, "renders": [board_spec(state, game)]}


def no_game() -> dict:
    return {"status": "no_game", "message": "No game right now. Type new game to start one.", "renders": []}


def _check_word(word: str, n: int) -> str | None:
    if not word.isalpha() or not word.isascii():
        return "Letters only, one word."
    if len(word) > n:
        return f"{word} is too long. The board has {n} letters."
    if not rules.is_word(word):
        return f"{word} isn't in my word list."
    return None


def guess(state: dict, player: str, raw: str, now: float, kind: str | None = None) -> dict:
    """Any real word up to the board length gets a clue; a full-length word is a call.
    `kind` is accepted for old callers and ignored: the word's length decides."""
    g = active_game(state)
    if not g:
        return no_game()
    word = rules.normalize(raw)
    secret = g["secret"]
    err = _check_word(word, len(secret))
    if err:
        return {"status": "rejected", "message": err, "renders": []}

    color_for(state, player)
    g["activity"][player] = now
    a, b = rules.clue(secret, word)
    kind = "call" if len(word) == len(secret) else "probe"

    if word == secret:
        return _win(state, g, player, word, now)

    dup = next((p for p in g["probes"] if p["word"] == word), None)
    if dup:
        who = "you" if dup["player"] == player else dup["player"]
        return {"status": "repeat", "message": f"{word} was already tried by {who}: {pair(a, b)}.",
                "renders": []}

    g["probes"].append({"player": player, "word": word, "a": a, "b": b, "kind": kind, "t": now})
    if kind == "call":
        msg = f"{player} calls {word}: {pair(a, b)}. Not it."
        status = "wrong_call"
    else:
        msg = f"{player} \u00b7 {word} {pair(a, b)}"
        status = "probed"
    return {"status": status, "message": msg, "a": a, "b": b, "renders": [board_spec(state, g)]}


def _win(state, g, player, word, now) -> dict:
    n = len(word)
    points = rules.call_points(g["secret"], word)
    g["probes"].append({"player": player, "word": word, "a": n, "b": n, "kind": "call", "t": now})
    guesses = len(g["probes"])
    g.update(status="won", winner=player, points=points, ended_at=now)
    lb = state["leaderboard"].setdefault(player, {"points": 0, "wins": 0})
    lb["points"] += points
    lb["wins"] += 1
    _archive(state, g)
    players = len(participants(g))
    msg = (f"{player} called it: {word}! +{points} {'pt' if points == 1 else 'pts'}. "
           f"{guesses} guess{'es' if guesses != 1 else ''}. Type new game to play again.")
    spec = {"kind": "winner", "game": g["id"], "word": word, "player": player,
            "color": state["colors"][player], "points": points, "probes": guesses, "players": players}
    return {"status": "won", "message": msg, "word": word, "winner": player, "points": points,
            "renders": [spec]}


def _archive(state, g) -> None:
    state["history"].append({"id": g["id"], "secret": g["secret"], "status": g["status"],
                             "winner": g.get("winner"), "points": g.get("points", 0),
                             "probes": len(g["probes"]), "started_at": g["started_at"],
                             "ended_at": g.get("ended_at")})


def vote(state: dict, player: str, now: float, rng: random.Random | None = None,
         secret: str | None = None) -> dict:
    g = active_game(state)
    if not g:
        return no_game()
    if player not in participants(g) and g.get("started_by") != player:
        return {"status": "rejected",
                "message": "Only players in this game can vote. Make a guess first.", "renders": []}
    g["activity"][player] = now
    already = player in g["votes"]
    g["votes"][player] = now
    votes, needed, act = vote_tally(g, now)
    if votes < needed:
        lead = f"{player} already voted" if already else f"{player} votes to cancel"
        return {"status": "vote_recorded", "votes": votes, "needed": needed, "active": act,
                "message": f"{lead}: {votes} of {needed} needed ({act} active player{'s' if act != 1 else ''}).",
                "renders": []}
    word = g["secret"]
    g.update(status="cancelled", ended_at=now)
    _archive(state, g)
    probes = len(g["probes"])
    card = {"kind": "cancelled", "game": g["id"], "word": word, "votes": votes, "active": act,
            "probes": probes, "note": "Type new game to play again.",
            "hint": "type new game to play again"}
    msg = f"Vote passed ({votes} of {act}). The word was {word}. Type new game to play again."
    return {"status": "cancelled", "message": msg, "word": word, "votes": votes, "needed": needed,
            "active": act, "renders": [card]}


def board(state: dict) -> dict:
    g = active_game(state)
    if not g:
        last = state["history"][-1] if state["history"] else None
        tail = ""
        if last:
            how = f"won by {last['winner']}" if last["status"] == "won" else "cancelled by vote"
            tail = f" Last word was {last['secret']}, {how}."
        return {"status": "no_game", "message": f"No game right now.{tail} Type new game to start one.",
                "renders": []}
    return {"status": "board", "message": f"{status_line(g)}.", "renders": [board_spec(state, g)]}


def scores(state: dict) -> dict:
    lb = state["leaderboard"]
    if not lb:
        return {"status": "scores", "message": "No scores yet. Win a game to get on the board.",
                "leaderboard": [], "renders": []}
    # 1 point per win: rank by wins and show points = wins, so points saved under the old
    # 3-per-letter + 10 scoring don't linger. Old state files load unchanged.
    rows = sorted(lb.items(), key=lambda kv: (-kv[1]["wins"], kv[0].lower()))
    lines = [f"{i}. {p}  {v['wins']} {'pt' if v['wins'] == 1 else 'pts'} \u00b7 {v['wins']} win{'s' if v['wins'] != 1 else ''}"
             for i, (p, v) in enumerate(rows, 1)]
    return {"status": "scores", "message": "Scores\n" + "\n".join(lines),
            "leaderboard": [{"player": p, "points": v["wins"], "wins": v["wins"]} for p, v in rows], "renders": []}


RULES_TEXT = """Nota rules
new game (or new game 5, 3–10 letters) starts a game. Type any real word for a clue A\u2013B (A = letters in common, B = in the same slot). A full-length word is a call; first right call wins 1 point.
vote cancel ends the word if more than half of the active players (last 10 min) vote. Type new game to play again.
Also: board, scores, guide, help."""

HELP_HINT = "Type help for commands."

HELP_TEXT = (
    "In a shared room you get one guess per turn, then the turn passes: any word up to the board's length is a clue, a full-length word is your call. In a solo game guess as often as you like.\n"
    "new game 5: start a solo game (3–10 letters)\n"
    "start 5: or play a word once a friend joins (1-min turns)\n"
    "invite @handle · join CODE · invites: invite, join, or list invites\n"
    "board · banter off / banter on · dark mode · guide · vote cancel / cancel · report a problem · help\n"
    "Type help, ?, or commands any time, it never uses a turn."
)


def rules_text() -> dict:
    return {"status": "rules", "message": RULES_TEXT, "renders": []}


def help_text() -> dict:
    return {"status": "help", "message": HELP_TEXT, "renders": []}


GUIDE_MESSAGE = "Here's the how-to-play guide."
GUIDE_MISSING = "The guide isn't on this box. Type rules for a short version."


VIDEO_MESSAGE = "Here's the how-to-play video."
VIDEO_MISSING = "The video isn't on this box. Type guide for the guide."


def video() -> dict:
    """The explainer video, attached as a file (not an image)."""
    from .paths import HOME
    mp4 = HOME / "Nota-explainer.mp4"
    if not mp4.is_file():
        return {"status": "error", "message": VIDEO_MISSING, "renders": [], "files": []}
    return {"status": "video", "message": VIDEO_MESSAGE, "renders": [], "files": [str(mp4.resolve())]}


def guide() -> dict:
    """The player-facing PDF, attached as a file (not an image)."""
    from .paths import HOME
    pdf = HOME / "Nota-How-to-Play.pdf"
    if not pdf.is_file():
        return {"status": "error", "message": GUIDE_MISSING, "renders": [], "files": []}
    return {"status": "guide", "message": GUIDE_MESSAGE, "renders": [], "files": [str(pdf.resolve())]}
