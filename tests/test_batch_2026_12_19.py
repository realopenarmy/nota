"""Tests for the 2026-12-19 batch: board-first turns, YOUR TURN badge, turn-attached chat,
1-min turn timer display, command-vs-guess + 2-button disambiguation, and Not now / decline words."""
import json

import pytest

from nota import cli, render, shared



class FakeServer:
    def __init__(self):
        self.calls = []
        self.replies = {}

    def __call__(self, path, body, retry=True, server=None, extra_headers=None):
        self.calls.append((path, dict(body)))
        key = path.rstrip("/").split("/")[-1]
        if key in self.replies:
            r = self.replies[key]
            return r(path, body) if callable(r) else r
        if key == "state":
            return 200, {"ok": True, "status": "state", "state": state()}
        return 200, {"ok": True, "status": key, "state": state()}


@pytest.fixture
def fake(monkeypatch):
    f = FakeServer()
    monkeypatch.setattr(shared, "call", f)
    return f


def state(**kw):
    st = {
        "code": "K7P3", "status": "active", "round": 1, "host": "@ana", "you": "@ana", "length": 5,
        "players": [
            {"name": "@ana", "color": "#FF573E", "turn": True},
            {"name": "@ben", "color": "#14AAA4", "turn": False},
            {"name": "@cy", "color": "#7B6CFF", "turn": False},
        ],
        "rows": [],
        "turn": {"player": "@ana", "you": True, "seq": 1, "started": 0, "deadline": 75_000,
                 "skip_at": 75_000, "nudged": True},
        "votes": {"count": 0, "needed": 2, "voters": []},
        "last": None, "scores": [],
        "limits": {"turn_s": 60, "grace_s": 0, "idle_s": 86400, "max_players": 8},
        "now": 0,
    }
    st.update(kw)
    return st


def join_room(fake, chat="main", player="@ana", st=None):
    fake.replies["join"] = (200, {"ok": True, "status": "joined", "code": "K7P3", "token": "t" * 48, "state": st or state()})
    return cli.say("join K7P3", chat, player)


# ---------- 1. Board-first turns, YOUR TURN badge, turn-attached chat ----------

def test_guess_with_note_strips_quotes_caps_140_and_relays_cleanly(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state()})
    after = state(
        rows=[{"player": "@ana", "word": "PLANT", "a": 3, "b": 1, "kind": "call", "color": "#FF573E",
               "note": "beat that"}],
        turn={"player": "@ben", "you": False, "seq": 2, "started": 0, "deadline": 75_000, "skip_at": 75_000, "nudged": True},
    )
    fake.replies["guess"] = (200, {"ok": True, "status": "wrong_call", "kind": "call", "word": "PLANT",
                                   "a": 3, "b": 1, "next": "@ben", "note": "beat that", "state": after})

    # Quoted note
    r = cli.say('PLANT "beat that"', "main", "@ana")
    assert r["status"] == "wrong_call"
    assert r["message"] == ""  # guesser gets empty message + board
    assert r["images"]
    guess_calls = [(p, b) for p, b in fake.calls if p.endswith("/guess")]
    assert guess_calls[-1][1] == {"token": "t" * 48, "word": "PLANT", "note": "beat that"}

    # Unquoted note + 140-char cap
    long_note = "z" * 180
    cli.say(f"PLANT {long_note}", "main", "@ana")
    guess_calls = [(p, b) for p, b in fake.calls if p.endswith("/guess")]
    assert len(guess_calls[-1][1]["note"]) == 140

    # Other players receive ONLY "@sender: <note>" (no quotes, no extra clue/turn text) + board
    ben_state = {**after, "you": "@ben", "turn": {**after["turn"], "you": True, "seq": 3}}
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": ben_state})
    ev_yt = json.dumps({"nota_event": {"v": 1, "id": "yt-note-1", "type": "your_turn", "room": "K7P3"}})
    r_yt = shared.event("main", ev_yt)
    assert r_yt["status"] == "your_turn"
    assert r_yt["message"] == "@ana: beat that"
    assert r_yt["renders"][0]["your_turn"] is True

    cy_state = {**after, "you": "@cy", "turn": {**after["turn"], "you": False, "seq": 4}}
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": cy_state})
    ev_bu = json.dumps({"nota_event": {"v": 1, "id": "bu-note-1", "type": "board_updated", "room": "K7P3"}})
    r_bu = shared.event("main", ev_bu)
    assert r_bu["status"] == "board_updated"
    assert r_bu["message"] == "@ana: beat that"
    assert r_bu["renders"][0]["your_turn"] is False


def test_game_over_includes_winning_note_and_three_buttons(fake):
    join_room(fake)
    over = state(
        status="over", turn=None, you="@ana", host="@ana",
        rows=[{"player": "@ben", "word": "PLANT", "a": 5, "b": 5, "kind": "call", "color": "#14AAA4",
               "note": "gg easy"}],
        last={"status": "won", "word": "PLANT", "winner": "@ben", "points": 1, "guesses": 4,
              "votes": 0, "players": 3, "round": 1, "endedAt": 100, "note": "gg easy"},
    )
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": over})
    ev = json.dumps({"nota_event": {"v": 1, "id": "go-note-1", "type": "game_over", "room": "K7P3"}})
    r = shared.event("main", ev)
    assert r["status"] == "game_over"
    assert r["message"].startswith("@ben: gg easy\n")
    assert [b["label"] for b in r["buttons"]] == ["Rematch", "New length", "Not now"]


def test_multiword_chatter_outside_active_shared_round_is_ignored(fake):
    # Outside a room
    assert cli.say("hello there friend", "solo1", "@ana")["status"] == "ignored"
    # Active solo round: multi-word chatter stays ignored
    cli.run("new", "solo1", "@ana", secret="PLANT")
    assert cli.say("hello there friend", "solo1", "@ana")["status"] == "ignored"
    # Shared lobby: multi-word chatter stays ignored
    lobby = state(status="lobby", turn=None, length=None)
    join_room(fake, chat="sh1", st=lobby)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": lobby})
    assert cli.say("hello there friend", "sh1", "@ana")["status"] == "ignored"


def test_your_turn_board_renders_differently_from_other_turn(tmp_path):
    rows = [{"player": "@ana", "word": "CRANE", "a": 2, "b": 1, "kind": "call", "color": "#FF573E"}]
    players = [{"name": "@ana", "color": "#FF573E", "turn": True}, {"name": "@ben", "color": "#14AAA4", "turn": False}]
    spec_yt = {"kind": "board", "game": "K7P3-r1", "length": 5, "room": "K7P3", "rows": rows, "players": players, "your_turn": True}
    spec_no = {**spec_yt, "your_turn": False}
    p_yt = tmp_path / "yt.png"
    p_no = tmp_path / "no.png"
    render.render_board(spec_yt, p_yt)
    render.render_board(spec_no, p_no)
    assert p_yt.read_bytes() != p_no.read_bytes()
    # Cache paths differ between your_turn=True and your_turn=False
    assert render.image_path("c", spec_yt) != render.image_path("c", spec_no)


# ---------- 2. 1-minute turn timer display & Item 4 (drop repetitive line) ----------

def test_one_minute_timer_display_caps_at_1_00_and_drops_one_guess_line():
    # 75s server-side (60s player time + 15s delivery buffer) displays 1:00
    st = state(now=0, turn={"player": "@ana", "you": True, "seq": 1, "started": 0, "deadline": 75_000, "skip_at": 75_000, "nudged": True})
    assert shared._left(st) == "1:00"
    assert shared._turn_line(st) == "Your turn, @ana (1:00)."
    assert "One guess per turn" not in shared._turn_line(st)
    # 30s left displays 0:30
    st2 = {**st, "now": 45_000}
    assert shared._left(st2) == "0:30"


# ---------- 3. Command-vs-guess collision fix + 2-button disambiguation ----------

@pytest.mark.parametrize("word", [
    "new", "start", "join", "stay", "solo", "dark", "light", "fast", "normal",
    "family", "rematch", "video", "guide", "invites", "vote", "score",
])
def test_soft_bare_words_are_guesses_mid_round_when_they_fit_board(word):
    # 8-letter solo round: every one of the 16 soft words (lengths 3..7) fits <= 8
    chat = f"soft-{word}"
    cli.run("new", chat, "@ana", secret="ELEPHANT")
    r = cli.say(word, chat, "@ana")
    assert r["status"] in ("probed", "wrong_call", "won"), (word, r)


@pytest.mark.parametrize("cmd_word,expected_label2,expected_val2", [
    ("board", "Show the board", "show board"),
    ("rules", "Show the rules", "show rules"),
    ("help", "Show help", "show help"),
    ("scores", "Show scores", "show scores"),
    ("leave", "Leave the room", "leave room"),
    ("cancel", "Vote to cancel", "vote cancel"),
])
def test_six_mid_round_commands_disambiguate_when_word_fits_board(fake, cmd_word, expected_label2, expected_val2):
    # Shared 6-letter round: all 6 command words (lengths 4..6) fit and haven't been tried, so ask with 2 buttons
    st6 = state(length=6)
    join_room(fake, chat="dis6", st=st6)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": st6})
    r = cli.say(cmd_word, "dis6", "@ana")
    assert r["status"] == "disambiguate", (cmd_word, r)
    # in a room, bare leave also offers "End this round (stay in room)" (2026-12-21 playtest fix)
    assert len(r["buttons"]) == (3 if cmd_word == "leave" else 2)
    assert r["buttons"][0] == {"label": f"Guess {cmd_word.upper()}", "value": f"guess {cmd_word}"}
    assert r["buttons"][-1] == {"label": expected_label2, "value": expected_val2}

    # Tapping the second button executes directly without re-asking
    fake.replies["leave"] = (200, {"ok": True, "status": "left"})
    fake.replies["vote"] = (200, {"ok": True, "status": "vote_recorded", "votes": 1, "needed": 2, "players": 3, "already": False, "state": st6})
    r2 = cli.say(expected_val2, "dis6", "@ana")
    assert r2["status"] != "disambiguate", (expected_val2, r2)


def test_six_commands_run_directly_outside_active_round(fake):
    lobby = state(status="lobby", turn=None, length=None)
    join_room(fake, chat="lob1", st=lobby)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": lobby})
    assert cli.say("board", "lob1", "@ana")["status"] == "board"
    assert cli.say("rules", "lob1", "@ana")["status"] == "rules"
    assert cli.say("help", "lob1", "@ana")["status"] == "help"
    assert cli.say("scores", "lob1", "@ana")["status"] == "scores"
    fake.replies["leave"] = (200, {"ok": True, "status": "left"})
    assert cli.say("leave", "lob1", "@ana")["status"] == "left"


# ---------- 5. Not now + block conversational decline words between rounds ----------

@pytest.mark.parametrize("word", ["not now", "no", "nope", "nah", "no thanks", "done", "stop", "pass", "later"])
def test_decline_words_between_rounds_park_room_instead_of_starting(fake, word):
    over = state(status="over", turn=None, host="@ana", you="@ana")
    join_room(fake, chat="dec1", st=over)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": over})
    r = cli.say(word, "dec1", "@ana")
    assert r["status"] == "not_now", (word, r)
    assert "Type start whenever you want another round" in r["message"]
    assert not any(p.endswith("/guess") for p, _ in fake.calls)


def test_decline_words_for_non_host_between_rounds(fake):
    over = state(status="over", turn=None, host="@ana", you="@ben")
    join_room(fake, chat="dec2", player="@ben", st=over)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": over})
    r = cli.say("no", "dec2", "@ben")
    assert r["status"] == "not_now"
    assert "Type leave if you want to leave the room." in r["message"]
