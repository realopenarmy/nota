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
    state["last_mode"] = "solo"
    n = len(word)
    art = "an" if n in (8, 11, 18) else "a"
    hint = f" {HELP_HINT}" if state.get("game_seq") == 1 else ""
    msg = f"{prefix} {n} letters. Any word ≤{n} letters = clue; {art} {n}-letter word = your call.{hint}"
    return {"status": "started", "message": msg, "length": n, "renders": [board_spec(state, game)]}


def no_game() -> dict:
    return {"status": "no_game", "message": "No game right now. Type new game, vs bot, or new shared game to start.", "renders": []}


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
        return {"status": "no_game", "message": f"No game right now.{tail} Type new game, vs bot, or new shared game to start.",
                "renders": []}
    spec = bot_board_spec(state, g, your_turn=True) if is_bot_game(g) else board_spec(state, g)
    return {"status": "board", "message": f"{status_line(g)}.", "renders": [spec]}


def scores(state: dict) -> dict:
    lb = state["leaderboard"]
    bs = state.get("bot_scores") or {}
    bot_total = bs.get("wins", 0) + bs.get("losses", 0)
    if not lb and not bot_total:
        return {"status": "scores", "message": "No scores yet. Win a game to get on the board.",
                "leaderboard": [], "bot_scores": {"wins": 0, "losses": 0, "by_tier": {}}, "renders": []}
    parts: list[str] = []
    lb_out: list[dict] = []
    if lb:
        # 1 point per win: rank by wins and show points = wins, so points saved under the old
        # 3-per-letter + 10 scoring don't linger. Old state files load unchanged.
        rows = sorted(lb.items(), key=lambda kv: (-kv[1]["wins"], kv[0].lower()))
        lines = [f"{i}. {p}  {v['wins']} {'pt' if v['wins'] == 1 else 'pts'} \u00b7 {v['wins']} win{'s' if v['wins'] != 1 else ''}"
                 for i, (p, v) in enumerate(rows, 1)]
        parts.append("Scores\n" + "\n".join(lines))
        lb_out = [{"player": p, "points": v["wins"], "wins": v["wins"]} for p, v in rows]
    if bot_total:
        w, l = bs.get("wins", 0), bs.get("losses", 0)
        tier_bits = []
        for tkey, tlabel in (("casual", "Casual"), ("sharp", "Sharp"), ("ruthless", "Ruthless")):
            tr = (bs.get("by_tier") or {}).get(tkey)
            if tr and (tr.get("wins", 0) + tr.get("losses", 0)) > 0:
                tier_bits.append(f"{tlabel} {tr.get('wins', 0)}-{tr.get('losses', 0)}")
        detail = f" ({', '.join(tier_bits)})" if tier_bits else ""
        parts.append(f"vs. Grok Bot: {w}-{l}{detail}")
    return {
        "status": "scores",
        "message": "\n".join(parts),
        "leaderboard": lb_out,
        "bot_scores": {"wins": bs.get("wins", 0), "losses": bs.get("losses", 0), "by_tier": bs.get("by_tier", {})},
        "renders": [],
    }


RULES_TEXT = """Nota rules
new game (or new game 5, 3–10 letters) starts a game. Type any real word for a clue A\u2013B (A = letters in common, B = in the same slot). A full-length word is a call; first right call wins 1 point.
vote cancel ends the word if more than half of the active players (last 10 min) vote. Type new game to play again.
Also: board, scores, guide, help."""

HELP_HINT = "Type help for commands."

HELP_TEXT = (
    "In a shared room you get one guess per turn, then the turn passes: any word up to the board's length is a clue, a full-length word is your call. In a solo game guess as often as you like.\n"
    "new game 5: start a solo game (3–10 letters)\n"
    "vs bot [casual|sharp|ruthless] [5]: play against Grok Bot\n"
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


# ---------- vs. Bot mode ----------

def bot_rematch_buttons(difficulty: str | None) -> list[dict]:
    """End of a vs. Bot round: rematch the same level (named), change level, or stop."""
    from . import bot as bot_mod
    tier_label = bot_mod.DIFFICULTY_LABELS.get(difficulty or "sharp", "Sharp")
    return [
        {"label": f"Rematch ({tier_label})", "value": "rematch"},
        {"label": "Change level", "value": "vs bot"},
        {"label": "Not now", "value": "not now"},
    ]


def _bot_human_label(player: str | None) -> str:
    raw = (player or "").strip()
    if not raw or raw.lower() in ("host", "player", "you", "me", "user"):
        return "You"
    return raw


def is_bot_game(g: dict | None) -> bool:
    return bool(g and g.get("mode") == "bot")


def bot_board_spec(state: dict, game: dict, your_turn: bool = True) -> dict:
    from . import bot as bot_mod
    human = _bot_human_label(game.get("human") or game.get("started_by"))
    bot_name = game.get("bot") or bot_mod.BOT_NAME
    color_for(state, human)
    color_for(state, bot_name)
    tier_label = bot_mod.DIFFICULTY_LABELS.get(game.get("difficulty", "sharp"), "Sharp")
    return {
        "kind": "board",
        "game": game["id"],
        "length": len(game["secret"]),
        "header_label": f"vs. {bot_name} \u00b7 {tier_label}",
        "players": [
            {"name": human, "color": state["colors"][human], "turn": your_turn},
            {"name": bot_name, "color": state["colors"][bot_name], "turn": not your_turn},
        ],
        "your_turn": your_turn,
        "hint": "type any word  \u00b7  stop the game",
        "rows": [
            {"player": p["player"], "word": p["word"], "a": p["a"], "b": p["b"], "kind": p["kind"],
             "color": state["colors"].get(p["player"], PALETTE[0])}
            for p in game["probes"]
        ],
    }


def _record_bot_result(state: dict, difficulty: str, human_won: bool) -> None:
    bs = state.setdefault("bot_scores", {"wins": 0, "losses": 0, "by_tier": {}})
    key = "wins" if human_won else "losses"
    bs[key] = bs.get(key, 0) + 1
    by_tier = bs.setdefault("by_tier", {})
    trec = by_tier.setdefault(difficulty, {"wins": 0, "losses": 0})
    trec[key] = trec.get(key, 0) + 1


def new_bot_game(state: dict, player: str, now: float, difficulty: str = "sharp",
                 rng: random.Random | None = None, secret: str | None = None,
                 length: int | str | None = None, banter: bool = True) -> dict:
    from . import bot as bot_mod
    g = active_game(state)
    if g:
        spec = bot_board_spec(state, g, your_turn=True) if is_bot_game(g) else board_spec(state, g)
        return {"status": "game_active",
                "message": f"A game is going ({status_line(g)}). Keep guessing, or type stop the game.",
                "renders": [spec]}
    n, err = rules.requested_length(length)
    if err:
        return {"status": "rejected", "message": err, "renders": []}
    try:
        tier = bot_mod.normalize_difficulty(difficulty)
    except ValueError as e:
        return {"status": "rejected", "message": str(e), "renders": []}

    family_on = bool(state.get("family"))
    recent = {h["secret"] for h in state["history"][-RECENT_SECRETS:]}
    avoid = recent | rules.family_blocklist() if family_on else recent
    bot_len = n if n is not None else (rng or random).choice((4, 5, 6))
    word = rules.normalize(secret) if secret else rules.pick_secret(rng, avoid, length=bot_len)
    state["game_seq"] = state.get("game_seq", 0) + 1
    human = _bot_human_label(player)
    bot_name = bot_mod.BOT_NAME
    color_for(state, human)
    color_for(state, bot_name)
    g = {
        "id": f"g{state['game_seq']}",
        "mode": "bot",
        "difficulty": tier,
        "secret": word,
        "status": "active",
        "started_at": now,
        "started_by": human,
        "human": human,
        "bot": bot_name,
        "family": family_on,
        "probes": [],
        "activity": {human: now},
        "votes": {},
    }
    state["game"] = g
    state["last_mode"] = "bot"
    state["last_bot_difficulty"] = tier
    state["last_bot_length"] = n
    tier_label = bot_mod.DIFFICULTY_LABELS[tier]
    header = f"vs. {bot_name} ({tier_label}) \u00b7 {len(word)} letters. You go first."
    if banter:
        line = bot_mod.bot_banter(tier, "opening", rng=rng)
        if line:
            g["last_banter"] = line
        msg = f"{header}\n{line}" if line else header
    else:
        msg = header
    return {
        "status": "started",
        "mode": "bot",
        "difficulty": tier,
        "length": len(word),
        "message": msg,
        "renders": [bot_board_spec(state, g, your_turn=True)],
    }


def bot_guess(state: dict, player: str, raw: str, now: float,
              rng: random.Random | None = None, banter: bool = True,
              think_delay: float = 0.0) -> dict:
    import time as _time
    from . import bot as bot_mod

    g = active_game(state)
    if not g or not is_bot_game(g):
        return no_game()
    word = rules.normalize(raw)
    secret = g["secret"]
    err = _check_word(word, len(secret))
    if err:
        return {"status": "rejected", "message": err, "renders": []}
    if g.get("family") and word in rules.family_blocklist():
        return {"status": "rejected", "message": "Family mode is on, so that word isn't allowed.", "renders": []}

    human = _bot_human_label(g.get("human") or player)
    dup = next((p for p in g["probes"] if p["word"] == word), None)
    if dup:
        a, b = rules.clue(secret, word)
        who = "you" if dup["player"] in (player, human) else dup["player"]
        return {"status": "repeat", "message": f"{word} was already tried by {who}: {pair(a, b)}.", "renders": []}
    bot_name = g.get("bot") or bot_mod.BOT_NAME
    tier = g.get("difficulty", "sharp")
    color_for(state, human)
    color_for(state, bot_name)
    g["activity"][human] = now

    a, b = rules.clue(secret, word)
    kind = "call" if len(word) == len(secret) else "probe"
    g["probes"].append({"player": human, "word": word, "a": a, "b": b, "kind": kind, "t": now})

    # 1. Human solves it immediately
    if word == secret:
        guesses = len(g["probes"])
        g.update(status="won", winner=human, points=1, ended_at=now)
        _record_bot_result(state, tier, human_won=True)
        _archive(state, g)
        head = f"You called it: {word}! ({guesses} guess{'es' if guesses != 1 else ''})"
        if banter:
            line = bot_mod.bot_banter(tier, "human_win", rng=rng, avoid=g.get("last_banter"))
            if line:
                g["last_banter"] = line
            msg = f"{head}\n{line}" if line else head
        else:
            msg = head
        return {
            "status": "won",
            "mode": "bot",
            "difficulty": tier,
            "word": word,
            "winner": human,
            "message": msg,
            "buttons": bot_rematch_buttons(tier),
            "renders": [bot_board_spec(state, g, your_turn=False)],
        }

    # 2. Grok Bot thinks briefly, then plays using ONLY public board rows
    if think_delay > 0:
        _time.sleep(think_delay)
    public_rows = [(p["word"], p["a"], p["b"]) for p in g["probes"]]
    bot_word = bot_mod.choose_bot_guess(
        len(secret),
        public_rows,
        tier,
        rng=rng,
        family=bool(g.get("family")),
    )
    ba, bb = rules.clue(secret, bot_word)
    bkind = "call" if len(bot_word) == len(secret) else "probe"
    g["probes"].append({"player": bot_name, "word": bot_word, "a": ba, "b": bb, "kind": bkind, "t": now})

    # 3. Grok Bot solves it
    if bot_word == secret:
        guesses = len(g["probes"])
        g.update(status="won", winner=bot_name, points=1, ended_at=now)
        _record_bot_result(state, tier, human_won=False)
        _archive(state, g)
        head = f"{bot_name} called it: {bot_word}! ({guesses} guess{'es' if guesses != 1 else ''})"
        if banter:
            line = bot_mod.bot_banter(tier, "bot_win", rng=rng, avoid=g.get("last_banter"))
            if line:
                g["last_banter"] = line
            msg = f"{head}\n{line}" if line else head
        else:
            msg = head
        return {
            "status": "won",
            "mode": "bot",
            "difficulty": tier,
            "word": bot_word,
            "winner": bot_name,
            "bot_guess": bot_word,
            "message": msg,
            "buttons": bot_rematch_buttons(tier),
            "renders": [bot_board_spec(state, g, your_turn=False)],
        }

    # 4. Round continues: human's turn again, key-moment banter only
    moment = bot_mod.detect_turn_moment(len(secret), (a, b), (ba, bb))
    if banter and moment:
        msg = bot_mod.bot_banter(tier, moment, rng=rng, avoid=g.get("last_banter"))
        if msg:
            g["last_banter"] = msg
    else:
        msg = ""
    return {
        "status": "wrong_call" if kind == "call" else "probed",
        "mode": "bot",
        "difficulty": tier,
        "a": a,
        "b": b,
        "bot_guess": bot_word,
        "bot_a": ba,
        "bot_b": bb,
        "banter_moment": moment if (banter and moment) else None,
        "message": msg,
        "renders": [bot_board_spec(state, g, your_turn=True)],
    }


def cancel_bot_game(state: dict, player: str, now: float) -> dict:
    g = active_game(state)
    if not g or not is_bot_game(g):
        return no_game()
    word = g["secret"]
    g.update(status="cancelled", ended_at=now)
    _archive(state, g)
    probes = len(g["probes"])
    card = {
        "kind": "cancelled",
        "game": g["id"],
        "word": word,
        "votes": 1,
        "active": 1,
        "probes": probes,
        "note": "Type rematch or vs bot to play again.",
        "hint": "type rematch or vs bot to play again",
    }
    return {
        "status": "cancelled",
        "mode": "bot",
        "difficulty": g.get("difficulty", "sharp"),
        "word": word,
        "message": f"Round ended. The word was {word}.",
        "buttons": bot_rematch_buttons(g.get("difficulty", "sharp")),
        "renders": [card],
    }


def set_family(state: dict, on: bool) -> dict:
    state["family"] = bool(on)
    g = active_game(state)
    if g and is_bot_game(g):
        g["family"] = bool(on)
    msg = "Family mode is on for this chat." if on else "Family mode is off for this chat."
    return {"status": "family_set", "family": bool(on), "message": msg, "renders": []}
