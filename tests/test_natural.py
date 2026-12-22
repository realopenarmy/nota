"""Natural commands, between-rounds quit, multiplayer alias, start new game, plain-English invites, Rematch."""
import json

import pytest

from nota import cli, shared


def say(text, chat="main", player="Ana", msg=None):
    parsed = cli.parse(text)
    if not parsed:
        return {"status": "ignored"}
    cmd, word = parsed
    return cli.run(cmd, chat, player, word, msg_id=msg)


def state(**kw):
    st = {"code": "K7P3", "status": "active", "round": 1, "host": "Ana", "you": "Ana", "length": 5,
          "players": [{"name": "Ana", "color": "#FF573E", "turn": True}, {"name": "Ben", "color": "#14AAA4", "turn": False}],
          "rows": [], "turn": {"player": "Ana", "you": True, "seq": 1, "started": 0, "deadline": 300_000,
                               "skip_at": 360_000, "nudged": False},
          "votes": {"count": 0, "needed": 2, "voters": []}, "last": None, "scores": [],
          "limits": {"turn_s": 300, "grace_s": 60, "idle_s": 86400, "max_players": 8}, "now": 1_000}
    st.update(kw)
    return st


LOBBY = dict(status="lobby", turn=None, length=None)
OVER = dict(status="over", turn=None, length=4,
            last={"status": "won", "word": "QUIT", "winner": "Ben", "points": 1, "guesses": 7, "votes": 0,
                  "players": 2, "round": 1})


class FakeServer:
    def __init__(self):
        self.calls = []
        self.replies = {}

    def __call__(self, path, body, retry=True, server=None, extra_headers=None):
        self.calls.append((path, body))
        action = path.rsplit("/", 1)[-1] if path != "/rooms" else "create"
        r = self.replies.get(action)
        if callable(r):
            r = r(body)
        if r is None:
            r = (200, {"ok": True, "status": "state", "state": state()})
        return r

    def actions(self):
        return [p.rsplit("/", 1)[-1] if p != "/rooms" else "create" for p, _ in self.calls]


@pytest.fixture
def fake(monkeypatch):
    f = FakeServer()
    monkeypatch.setattr(shared, "_http", f)
    return f


def open_room(fake, **kw):
    fake.replies["create"] = (201, {"ok": True, "status": "created", "code": "K7P3", "token": "t" * 48,
                                    "state": state(**{**LOBBY, **kw})})
    r = say("new shared game")
    assert r["status"] == "shared_created"
    fake.calls.clear()
    return r


def room_state(fake, **kw):
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(**kw)})


def sent_invites(*handles, status="sent"):
    return (200, {"ok": True, "status": "invited",
                  "results": [{"handle": h, "status": status} for h in handles], "state": state(**LOBBY)})


# ---------- parsing ----------

@pytest.mark.parametrize("text", ["close room", "cancel invite", "close game", "cancel my invite"])
def test_leave_phrases_parse_as_leave_phrase(text):
    assert cli.parse(text) == ("leave_phrase", None)


@pytest.mark.parametrize("text", ["quit room", "Quit room!", "exit room", "quit the room", "exit this room"])
def test_room_exit_phrases_parse_as_leave_room(text):
    # batch-2026-12-20.2: room-exit phrases are told apart so solo play can say "You're not in a room."
    assert cli.parse(text) == ("leave_room", None)


@pytest.mark.parametrize("text,expected", [
    ("new multiplayer game", ("shared_new", None)),
    ("multiplayer game", ("shared_new", None)),
    ("start multiplayer game", ("shared_new", None)),
    ("Start a multiplayer game 5!", ("shared_new", "5")),
    ("new multiplayer 6", ("shared_new", "6")),
    ("new multiplayer game 5 confirm", ("shared_new_confirm", "5")),
    ("multiplayer", ("shared_new", None)),
])
def test_multiplayer_is_an_alias_for_shared(text, expected):
    assert cli.parse(text) == expected


@pytest.mark.parametrize("text,length", [("start new game", None), ("Start a new game!", None),
                                         ("start new game 6", "6"), ("begin a new game?", None)])
def test_start_new_game_parses_as_the_question(text, length):
    assert cli.parse(text) == ("ask_new_game", length)


@pytest.mark.parametrize("text,length,handles", [
    ("start a shared game and invite @dee", None, ["@dee"]),
    ("new shared game and invite @dee", None, ["@dee"]),
    ("new shared game 5 and invite @dee", "5", ["@dee"]),
    ("shared game, invite @dee and @cy", None, ["@dee", "@cy"]),
    ("new game with @dee", None, ["@dee"]),
    ("play with @dee", None, ["@dee"]),
    ("Play with @dee?", None, ["@dee"]),
    ("let's play with @dee 5", "5", ["@dee"]),
    ("start a multiplayer game and invite @amy, @bo", None, ["@amy", "@bo"]),
])
def test_plain_english_shared_invite_parses(text, length, handles):
    cmd, spec = cli.parse(text)
    assert cmd == "shared_invite"
    assert json.loads(spec) == {"length": length, "handles": handles}


def test_existing_commands_are_unchanged():
    assert cli.parse("new game") == ("new", None)
    assert cli.parse("new shared game") == ("shared_new", None)
    assert cli.parse("start") == ("start", None)
    assert cli.parse("start game") == ("start_direct", None)
    assert cli.parse("leave") == ("leave_bare", None)
    assert cli.parse("invite @dee") == ("invite", "@dee")
    assert cli.parse("quit") == ("bare", "quit")
    assert cli.parse("exit") == ("bare", "exit")
    assert cli.parse("game with friends") == ("shared_new", None)
    assert cli.parse("close the door please") is None
    assert cli.parse("play with ben") is None


# ---------- leave phrases ----------

def test_leave_phrases_leave_the_room(fake):
    for text in ("quit room", "exit room", "close room", "cancel invite"):
        open_room(fake)
        fake.replies["leave"] = (200, {"ok": True, "status": "left"})
        r = say(text)
        assert r["status"] == "left" and r["message"].startswith("You left K7P3."), text
        assert "leave" in fake.actions()
        assert shared.current_room("main") is None


def test_leave_phrases_outside_a_room_are_quiet_and_never_guesses(fake):
    cli.run("new", "main", "Ana", secret="PLANET")
    for text in ("close room", "cancel invite"):
        r = say(text)
        assert r["status"] == "ignored" and r["message"] == "", text
    for text in ("quit room", "exit room"):
        # batch-2026-12-20.2: room-exit phrases outside a room say so instead of staying quiet
        r = say(text)
        assert r["status"] == "not_in_room" and r["message"] == "You're not in a room. Type new game or new shared game.", text
    assert cli.run("board", "main", None)["message"].startswith("6 letters, 0 guesses so far")
    assert fake.calls == []


# ---------- quit / exit between rounds ----------

@pytest.mark.parametrize("where", [LOBBY, OVER])
@pytest.mark.parametrize("word", ["quit", "Exit!"])
def test_quit_in_lobby_or_between_rounds_asks_did_you_mean_leave(fake, where, word):
    open_room(fake)
    room_state(fake, **where)
    r = say(word)
    assert r["status"] == "did_you_mean_leave"
    assert r["message"] == "Did you mean leave? You're in K7P3."
    assert r["question"] == "Did you mean leave?"
    assert r["buttons"] == [{"label": "Leave", "value": "leave"}, {"label": "Stay", "value": "stay"}]
    assert "guess" not in fake.actions()


def test_leave_and_stay_buttons_under_did_you_mean_leave(fake):
    open_room(fake)
    room_state(fake, **OVER)
    r = say("stay")
    assert r["status"] == "stay" and r["message"].startswith("OK, you're still in K7P3.")
    assert shared.current_room("main") == "K7P3"
    fake.replies["leave"] = (200, {"ok": True, "status": "left"})
    assert say("leave")["status"] == "left"


def test_quit_during_an_active_round_asks_and_guess_quit_is_still_a_guess(fake):
    open_room(fake)
    room_state(fake, status="active", length=4)
    fake.replies["guess"] = (200, {"ok": True, "status": "wrong_call", "kind": "call", "word": "QUIT",
                                   "a": 1, "b": 0, "next": "Ben", "state": state(length=4)})
    r = say("quit")
    assert r["status"] == "disambiguate" and r["buttons"][0]["value"] == "guess quit"
    assert not any(p.endswith("/guess") for p, b in fake.calls)
    r = say("guess quit")
    assert r["status"] != "did_you_mean_leave"
    assert any(p.endswith("/guess") and b.get("word") == "quit" for p, b in fake.calls)


def test_explicit_prefix_quit_between_rounds_goes_to_the_server(fake):
    open_room(fake)
    room_state(fake, **OVER)
    fake.replies["guess"] = (200, {"ok": True, "status": "no_game", "state": state(**OVER)})
    r = say("probe quit")
    assert r["status"] != "did_you_mean_leave"
    assert "guess" in fake.actions()


def test_quit_in_solo_play_asks_then_the_guess_button_still_plays_it(fake):
    cli.run("new", "main", "Ana", secret="QUIT")
    r = say("quit")
    assert r["status"] == "disambiguate" and r["buttons"][0] == {"label": "Guess QUIT", "value": "guess quit"}
    r = say("guess quit")
    assert r["status"] == "won" and r["word"] == "QUIT"
    assert fake.calls == []


def test_stay_outside_a_room_is_an_ordinary_word(fake):
    cli.run("new", "main", "Ana", secret="STAY")
    assert say("stay")["status"] == "won"


# ---------- multiplayer alias ----------

def test_multiplayer_opens_a_shared_room(fake):
    fake.replies["create"] = (201, {"ok": True, "status": "created", "code": "K7P3", "token": "t" * 48,
                                    "state": state(**LOBBY)})
    r = say("new multiplayer game")
    assert r["status"] == "shared_created" and r["message"].startswith("Room K7P3 is open.")
    assert shared.current_room("main") == "K7P3"


def test_start_multiplayer_game_with_a_length(fake):
    fake.replies["create"] = (201, {"ok": True, "status": "created", "code": "K7P3", "token": "t" * 48,
                                    "state": state(status="lobby", turn=None, length=5)})
    r = say("start multiplayer game 5")
    assert r["status"] == "shared_created"
    assert fake.calls[0][1].get("length") == 5


# ---------- start new game ----------

def test_start_new_game_asks_solo_or_friend(fake):
    r = say("start new game")
    assert r["status"] == "ask_new_game" and r["message"] == "Solo, or with a friend?"
    assert r["question"] == "Solo, or with a friend?"
    assert r["buttons"] == [{"label": "Play solo", "value": "new game"},
                            {"label": "Play with a friend", "value": "new shared game"}]
    assert fake.calls == []
    assert cli.run("board", "main", None)["status"] == "no_game"  # nothing started
    r = say("start new game 6")
    assert [b["value"] for b in r["buttons"]] == ["new game 6", "new shared game 6"]
    assert say("new game")["status"] == "started"  # the Play solo button


def test_start_new_game_in_a_room_points_at_the_room(fake):
    open_room(fake)
    room_state(fake, **OVER)
    r = say("start new game")
    assert r["status"] == "in_room" and r["message"].startswith("You're in K7P3.")
    assert [b["label"] for b in r["buttons"]] == ["Start a round", "Leave"]
    room_state(fake, **OVER, host="Ben")
    r = say("start new game")
    assert "Waiting for Ben" in r["message"]
    assert [b["label"] for b in r["buttons"]] == ["Leave", "Stay"]
    room_state(fake, status="active")
    r = say("start new game")
    assert r["message"] == "You're in K7P3, and a round is on. Type board to see it, or leave to play solo."
    assert "create" not in fake.actions()


# ---------- plain-English shared + invite ----------

def test_start_shared_game_and_invite_opens_a_room_and_invites(fake):
    fake.replies["create"] = (201, {"ok": True, "status": "created", "code": "K7P3", "token": "t" * 48,
                                    "state": state(**LOBBY)})
    fake.replies["invite"] = sent_invites("dee")
    r = say("start a shared game and invite @dee")
    assert r["status"] == "shared_created"
    assert r["message"].startswith("Room K7P3 is open.")
    assert r["message"].endswith("\nInvite sent to @dee.")
    assert fake.actions() == ["create", "state", "invite"]
    assert fake.calls[-1][1]["handles"] == ["@dee"]
    assert "buttons" not in r  # the friend is already invited
    assert shared.current_room("main") == "K7P3"


@pytest.mark.parametrize("text", ["play with @dee", "new game with @dee", "new shared game and invite @dee"])
def test_other_plain_english_invites(fake, text):
    fake.replies["create"] = (201, {"ok": True, "status": "created", "code": "K7P3", "token": "t" * 48,
                                    "state": state(**LOBBY)})
    fake.replies["invite"] = sent_invites("dee")
    r = say(text)
    assert r["status"] == "shared_created" and "Invite sent to @dee." in r["message"]


def test_plain_english_invite_keeps_the_length(fake):
    fake.replies["create"] = (201, {"ok": True, "status": "created", "code": "K7P3", "token": "t" * 48,
                                    "state": state(status="lobby", turn=None, length=5)})
    fake.replies["invite"] = sent_invites("dee")
    say("let's play with @dee 5")
    assert fake.calls[0][1].get("length") == 5


def test_plain_english_invite_that_did_not_arrive_keeps_the_invite_button(fake):
    fake.replies["create"] = (201, {"ok": True, "status": "created", "code": "K7P3", "token": "t" * 48,
                                    "state": state(**LOBBY)})
    fake.replies["invite"] = (200, {"ok": True, "status": "invited",
                                    "results": [{"handle": "dee", "status": "not_set_up"}], "state": state(**LOBBY)})
    r = say("play with @dee")
    assert "Send them the code K7P3." in r["message"]
    assert r["buttons"] == [{"label": "Invite a friend", "value": "invite a friend"}]


def test_plain_english_invite_while_in_a_lobby_invites_to_that_room(fake):
    open_room(fake)
    room_state(fake, **LOBBY)
    fake.replies["invite"] = sent_invites("cy")
    r = say("play with @cy")
    assert r["message"].startswith("You're in K7P3. Invite sent to @cy.")
    assert "create" not in fake.actions() and "leave" not in fake.actions()


def test_plain_english_invite_mid_round_says_leave_first(fake):
    open_room(fake)
    room_state(fake, status="active")
    r = say("start a shared game and invite @cy")
    assert r["status"] == "in_room" and r["message"] == "You're already in K7P3. Type leave first to start another."
    assert "invite" not in fake.actions()


# ---------- Rematch ----------

def last_solo_length():
    from nota.store import locked_chat
    with locked_chat("main") as st:
        return len(st["game"]["secret"])


def test_solo_win_and_cancel_offer_rematch_with_the_same_length(fake):
    cli.run("new", "main", "Ana", secret="PLANET")
    r = say("planet")
    assert r["status"] == "won"
    assert r["question"] == "Play again?" and r["buttons"] == [{"label": "Rematch", "value": "rematch"}]
    r = say("rematch")
    assert r["status"] == "started" and r["length"] == 6 and last_solo_length() == 6
    assert "buttons" not in r
    say("stone")
    r = say("vote cancel")
    assert r["status"] == "cancelled"
    assert r["buttons"] == [{"label": "Rematch", "value": "rematch"}]
    r = say("Rematch!")
    assert r["status"] == "started" and r["length"] == 6


def test_solo_rematch_is_idempotent_and_quiet_before_any_game():
    assert say("rematch")["status"] == "ignored"
    cli.run("new", "main", "Ana", secret="PLANET")
    say("planet")
    a = say("rematch", msg="m1")
    b = say("rematch", msg="m1")
    assert a["status"] == "started" and b.get("duplicate")


def test_solo_rematch_during_a_game_is_a_guess():
    cli.run("new", "main", "Ana", secret="PLANETS")
    r = say("rematch")
    assert r["status"] in ("probed", "wrong_call")
    say("vote cancel")
    cli.run("new", "main", "Ana", secret="REMATCH")
    assert say("rematch")["status"] == "won"


def test_shared_host_gets_rematch_and_new_length_between_rounds(fake):
    open_room(fake)
    room_state(fake, **OVER)
    r = say("board")
    assert r["question"] == "Another round?"
    assert r["buttons"] == [{"label": "Rematch", "value": "rematch"}, {"label": "New length", "value": "new length"}, {"label": "Not now", "value": "not now"}]
    fake.replies["start"] = (200, {"ok": True, "status": "started", "state": state(round=2, length=4)})
    r = say("rematch")
    body = next(b for p, b in fake.calls if p.endswith("/start"))
    assert "length" not in body  # same length as the last round
    assert r["status"] == "started" and "buttons" not in r


def test_shared_winner_reply_carries_rematch_for_the_host(fake):
    open_room(fake)
    room_state(fake, status="active", length=4)
    fake.replies["guess"] = (200, {"ok": True, "status": "won", "word": "QUIT", "a": 4, "b": 4,
                                   "state": state(**OVER)})
    r = say("guess quit")
    assert r["status"] == "won"
    assert [b["label"] for b in r["buttons"]] == ["Rematch", "New length", "Not now"]


def test_shared_game_over_event_carries_rematch_for_the_host_only(fake):
    open_room(fake)
    room_state(fake, **OVER)
    ev = json.dumps({"nota_event": {"id": "e1", "type": "game_over", "room": "K7P3"}})
    r = shared.event("main", ev)
    assert r["status"] == "game_over"
    assert [b["label"] for b in r["buttons"]] == ["Rematch", "New length", "Not now"]
    room_state(fake, **OVER, host="Ben", you="Ana")
    ev = json.dumps({"nota_event": {"id": "e2", "type": "game_over", "room": "K7P3"}})
    r = shared.event("main", ev)
    assert r["status"] == "game_over" and "buttons" not in r


def test_shared_non_host_rematch_waits_for_the_host(fake):
    open_room(fake)
    room_state(fake, **OVER, host="Ben")
    r = say("board")
    assert "buttons" not in r
    r = say("rematch")
    assert r["status"] == "waiting_for_host" and r["message"] == "Waiting for Ben to start the next round."
    assert "start" not in fake.actions()


def test_shared_new_length_explains_how_to_pick(fake):
    open_room(fake)
    room_state(fake, **OVER)
    r = say("new length")
    assert r["status"] == "new_length"
    assert r["message"] == "Pick a length: type start 5 for 5-letter words (3 to 10), or start 4 to keep 4 letters."
    assert "start" not in fake.actions()


def test_shared_rematch_during_a_round_is_a_guess(fake):
    open_room(fake)
    room_state(fake, status="active", length=7)
    fake.replies["guess"] = (200, {"ok": True, "status": "wrong_call", "kind": "call", "word": "REMATCH",
                                   "a": 1, "b": 0, "next": "Ben", "state": state(length=7)})
    say("rematch")
    assert any(p.endswith("/guess") and b.get("word") == "rematch" for p, b in fake.calls)
    assert "start" not in fake.actions()


def test_shared_lobby_has_no_rematch_button(fake):
    open_room(fake)
    room_state(fake, **LOBBY)
    assert "buttons" not in say("board")


def test_docs_describe_the_new_commands():
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    for name in ("PLAYBOOK.md", "GUIDE.md", "README.md"):
        text = (root / name).read_text()
        assert "Did you mean leave?" in text and "Rematch" in text and "multiplayer" in text, name


# ---------- solo phrasings & solo-from-room confirmation ----------

@pytest.mark.parametrize("text,length", [
    ("play solo", None), ("Play solo!", None), ("solo game", None), ("new solo game", None),
    ("new solo game 5", "5"), ("play solo 6", "6"), ("start new game solo", None),
    ("start new game. solo", None), ("Start new game. Solo 7", "7"), ("start a new solo game", None),
])
def test_solo_phrasings_parse(text, length):
    assert cli.parse(text) == ("solo", length)


def test_bare_solo_parses_as_solo_bare_and_button_value_parses():
    assert cli.parse("solo") == ("solo_bare", None)
    assert cli.parse("Solo!") == ("solo_bare", None)
    assert cli.parse("leave and play solo") == ("leave_play_solo", None)
    assert cli.parse("leave and play solo 5") == ("leave_play_solo", "5")
    assert cli.parse("soloist") == ("bare", "soloist")


def _solo_len():
    from nota.store import locked_chat
    with locked_chat("main") as st:
        return len(st["game"]["secret"])


@pytest.mark.parametrize("text,length", [("play solo", None), ("solo game", None), ("new solo game 5", 5),
                                         ("play solo 6", 6), ("start new game solo", None),
                                         ("start new game. solo", None), ("solo", None)])
def test_solo_phrasings_start_a_solo_game_outside_a_room(fake, text, length):
    r = say(text)
    assert r["status"] == "started" and r["images"]
    if length:
        assert r["length"] == length
    assert fake.calls == []


def test_solo_phrasing_during_an_active_solo_game_behaves_like_new_game(fake):
    cli.run("new", "main", "Ana", secret="PLANET")
    a = say("play solo")
    b = say("new game")
    assert a["status"] == b["status"] == "game_active"
    assert a["message"] == b["message"]
    assert _solo_len() == 6


def test_bare_solo_in_an_active_4_letter_solo_game_is_a_guess(fake):
    cli.run("new", "main", "Ana", secret="SOLO")
    r = say("solo")
    assert r["status"] == "won" and r["word"] == "SOLO"


def test_bare_solo_in_a_4_letter_solo_game_wrong_guess(fake):
    cli.run("new", "main", "Ana", secret="PLAN")
    r = say("solo")
    assert r["status"] == "wrong_call"


def test_bare_solo_after_a_solo_game_starts_a_new_one(fake):
    cli.run("new", "main", "Ana", secret="PLANET")
    say("planet")
    r = say("solo")
    assert r["status"] == "started"


@pytest.mark.parametrize("where", [LOBBY, OVER, dict(status="active", length=6)])
@pytest.mark.parametrize("text", ["solo", "play solo", "solo game", "new solo game", "start new game solo",
                                  "start new game. solo"])
def test_solo_commands_in_a_room_ask_before_leaving(fake, where, text):
    if text == "solo" and where.get("status") == "active":
        return  # bare "solo" (4) fits a 6-letter active board, so it is a guess mid-round
    open_room(fake)
    room_state(fake, **where)
    r = say(text)
    assert r["status"] == "confirm_solo"
    assert r["message"] == "You're still in K7P3. Leave K7P3 to play solo?"
    assert r["question"] == "Leave K7P3 to play solo?"
    assert r["buttons"] == [{"label": "Leave K7P3 & play solo", "value": "leave and play solo"},
                            {"label": "Stay in K7P3", "value": "stay"}]
    assert "leave" not in fake.actions() and "guess" not in fake.actions()
    assert shared.current_room("main") == "K7P3"


def test_solo_confirm_keeps_the_named_length(fake):
    open_room(fake)
    room_state(fake, **LOBBY)
    r = say("new solo game 5")
    assert r["buttons"][0]["value"] == "leave and play solo 5"


def test_bare_solo_in_an_active_4_letter_shared_round_is_a_guess(fake):
    open_room(fake)
    room_state(fake, status="active", length=4)
    fake.replies["guess"] = (200, {"ok": True, "status": "wrong_call", "kind": "call", "word": "SOLO",
                                   "a": 1, "b": 0, "next": "Ben", "state": state(length=4)})
    r = say("solo")
    assert r["status"] != "confirm_solo"
    assert any(p.endswith("/guess") and b.get("word") == "solo" for p, b in fake.calls)
    # explicit phrasing still asks, even in a 4-letter round
    fake.calls.clear()
    assert say("play solo")["status"] == "confirm_solo"


def test_stay_button_keeps_the_room(fake):
    open_room(fake)
    room_state(fake, **OVER)
    say("play solo")
    r = say("stay")
    assert r["status"] == "stay" and shared.current_room("main") == "K7P3"


@pytest.mark.parametrize("text,length", [("leave and play solo", None), ("leave and play solo 5", 5)])
def test_leave_and_play_solo_leaves_then_starts_a_solo_game(fake, text, length):
    open_room(fake)
    room_state(fake, **OVER)
    fake.replies["leave"] = (200, {"ok": True, "status": "left"})
    r = say(text)
    assert "leave" in fake.actions()
    assert shared.current_room("main") is None
    assert r["status"] == "started" and r["message"].startswith("Left K7P3. New game!")
    assert r["images"]
    if length:
        assert r["length"] == length


def test_leave_and_play_solo_outside_a_room_just_starts_solo(fake):
    r = say("leave and play solo")
    assert r["status"] == "started" and not r["message"].startswith("Left")
    assert fake.calls == []


def test_leave_and_play_solo_when_leaving_fails_keeps_the_room(fake, monkeypatch):
    open_room(fake)
    def boom(*a, **k):
        raise shared.ServerError("down")
    fake.replies["leave"] = boom
    r = say("leave and play solo")
    assert r["status"] == "error"
    assert shared.current_room("main") == "K7P3"
