"""Shared-game client: routing, solo safety, webhook config and event handling (server faked)."""
import json
import os
import stat
import time

import pytest

from nota import cli, game, shared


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


@pytest.fixture
def fake(monkeypatch):
    f = FakeServer()
    monkeypatch.setattr(shared, "_http", f)
    return f


def join_room(fake):
    fake.replies["create"] = (201, {"ok": True, "status": "created", "code": "K7P3", "token": "t" * 48,
                                    "state": state(status="lobby", turn=None, length=None)})
    return say("new shared game")


def test_parse_shared_commands():
    assert cli.parse("new shared game") == ("shared_new", None)
    assert cli.parse("Shared game!") == ("shared_new", None)
    assert cli.parse("new shared game 7") == ("shared_new", "7")
    assert cli.parse("join k7p3") == ("shared_join", "k7p3")
    assert cli.parse("join room K7P3") == ("shared_join", "K7P3")
    assert cli.parse("start") == ("start", None)
    assert cli.parse("start 5") == ("start", "5")
    assert cli.parse("start game 8") == ("start", "8")
    assert cli.parse("Start 10!") == ("start", "10")
    assert cli.parse("start fast") == ("start", "fast")
    assert cli.parse("start 5 fast") == ("start", "5 fast")
    assert cli.parse("start fast 5") == ("start", "5 fast")
    assert cli.parse("fast start 5") == ("start", "5 fast")
    assert cli.parse("fast start") == ("start", "fast")
    assert cli.parse("start 5 normal") == ("start", "5 normal")
    assert cli.parse("Start game 5 FAST!") == ("start", "5 fast")
    assert cli.parse("start 5 6") is None
    assert shared.parse_start_spec("5 fast") == ("5", "fast")
    assert shared.parse_start_spec("fast") == (None, "fast")
    assert shared.parse_start_spec("5") == ("5", None)
    assert shared.parse_start_spec(None) == (None, None)
    assert cli.parse("leave game") == ("leave_game", None)  # same as leave inside a room
    assert cli.parse("shared")[0] == "bare"  # a lone word stays a word


def test_solo_start_and_leave_are_still_words(fake):
    cli.run("new", "main", "Ana", secret="START")
    r = say("start")
    assert r["status"] == "won" and r["word"] == "START"
    cli.run("new", "main", "Ana", secret="PLANT")
    assert say("leave")["status"] == "disambiguate"
    r = say("guess leave")
    assert r["status"] in ("probed", "wrong_call")
    assert fake.calls == []  # never touched the server


def test_new_room_message_explains_how_to_start(fake):
    r = join_room(fake)
    off = "" if shared.load_webhook() else " Turn alerts are off, type board to check."
    assert r["message"].split("\n")[0] == ("Room K7P3 is open. Once a friend joins, type start (or start 5) "
                                          "or just play your first word." + off
                                          + " Type family for a family-friendly game.")
    assert r["question"] == "Room K7P3 is open." + off
    assert r["buttons"] == [{"label": "Invite a friend", "value": "invite a friend"}]


def test_new_room_with_a_length_message_explains_how_to_start(fake):
    fake.replies["create"] = (201, {"ok": True, "status": "created", "code": "K7P3", "token": "t" * 48,
                                    "state": state(status="lobby", turn=None, length=5)})
    r = say("new shared game 5")
    off = "" if shared.load_webhook() else " Turn alerts are off, type board to check."
    assert r["status"] == "shared_created"
    assert r["message"].split("\n")[0] == ("Room K7P3 is open. 5 letters. Once a friend joins, type start "
                                          "or just play your first word." + off
                                          + " Type family for a family-friendly game.")
    assert r["question"] == "Room K7P3 is open." + off
    assert r["buttons"] == [{"label": "Invite a friend", "value": "invite a friend"}]


def test_create_saves_membership_and_routes_words(fake):
    r = join_room(fake)
    assert r["status"] == "shared_created" and r["message"].startswith("Room K7P3 is open.")
    assert "Invite with" not in r["message"] and "Type help" not in r["message"]
    assert r["buttons"] == [{"label": "Invite a friend", "value": "invite a friend"}]
    assert shared.current_room("main") == "K7P3"
    fake.replies["guess"] = (200, {"ok": True, "status": "not_your_turn", "turn": "Ben",
                                   "state": state(turn={**state()["turn"], "player": "Ben", "you": False})})
    r = say("cat")
    assert r["status"] == "not_your_turn" and "Ben's" in r["message"]
    # the game has moved on from the lobby they last saw, so the current board is attached
    assert r["images"]
    assert any(c[0] == "/rooms/K7P3/guess" and c[1].get("word") == "cat" for c in fake.calls)


def test_solo_state_untouched_while_in_room(fake):
    cli.run("new", "main", "Ana", secret="PLANT")
    join_room(fake)
    r = say("new game")
    assert r["status"] == "in_room"
    fake.replies["leave"] = (200, {"ok": True, "status": "left"})
    assert say("leave")["status"] == "disambiguate"
    assert say("leave room")["status"] == "left"
    assert shared.current_room("main") is None
    r = cli.run("board", "main", None)
    assert r["status"] == "board"  # the solo game is still there


def test_message_id_dedupes_shared_moves(fake):
    join_room(fake)
    fake.replies["guess"] = (200, {"ok": True, "status": "probed", "word": "ANT", "a": 3, "b": 0, "state": state()})
    a = say("ant", msg="m1")
    n = len(fake.calls)
    b = say("ant", msg="m1")
    assert len(fake.calls) == n and b["duplicate"] and b["message"] == a["message"]


def test_host_alone_word_asks_for_a_friend(fake):
    join_room(fake)
    lobby = state(status="lobby", turn=None, length=None, rows=[],
                  players=[{"name": "Ana", "color": "#FF573E", "turn": False}])
    fake.replies["guess"] = (200, {"ok": True, "status": "waiting_for_friend",
                                   "message": "Waiting for a friend to join: invite @handle or share code K7P3.",
                                   "state": lobby})
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": lobby})
    r = say("table")
    assert r["status"] == "waiting_for_friend"
    assert r["message"] == "Waiting for a friend to join: invite @handle or share code K7P3."
    assert say("lol")["status"] == "ignored"


def test_non_host_lobby_word_waits_for_host(fake):
    join_room(fake)
    lobby = state(status="lobby", turn=None, length=None, rows=[], you="Ben", host="Ana")
    fake.replies["guess"] = (200, {"ok": True, "status": "waiting_for_host",
                                   "message": "Waiting for Ana to play the first word.", "state": lobby})
    r = say("table")
    assert r["status"] == "waiting_for_host"
    assert r["message"] == "Waiting for Ana to start the game."


def test_invalid_first_word_does_not_start(fake):
    join_room(fake)
    lobby = state(status="lobby", turn=None, length=5, rows=[])
    fake.replies["guess"] = (200, {"ok": True, "status": "rejected",
                                   "message": "XQZT isn't in my word list.", "state": lobby})
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": lobby})
    r = say("xqzt")
    assert r["status"] == "rejected" and r["message"] == "XQZT isn't in my word list."
    assert not r.get("images")


def test_host_word_starts_round_and_counts_as_guess(fake):
    join_room(fake)
    st = state(
        status="active", length=5, round=1, now=0,
        rows=[{"player": "Ana", "word": "CRANE", "a": 1, "b": 0, "kind": "call", "color": "#FF573E"}],
        turn={**state()["turn"], "player": "Ben", "you": False, "seq": 2, "started": 0, "deadline": 300_000},
    )
    fake.replies["guess"] = (200, {"ok": True, "status": "wrong_call", "opened": True,
                                   "word": "CRANE", "a": 1, "b": 0, "next": "Ben", "state": st})
    r = say("crane")
    assert r["status"] == "wrong_call"
    assert r["message"] == shared.BANTER_HINT  # round 1 only: how table talk works
    assert r["images"]
    assert any(c[0] == "/rooms/K7P3/guess" and c[1].get("word") == "crane" for c in fake.calls)


def test_host_word_between_rounds_starts_next(fake):
    join_room(fake)
    st = state(
        status="active", length=5, round=2, now=0,
        rows=[{"player": "Ana", "word": "CAT", "a": 0, "b": 0, "kind": "probe", "color": "#FF573E"}],
        turn={**state()["turn"], "player": "Ana", "you": True, "seq": 1, "started": 0, "deadline": 300_000},
    )
    st["turn"] = {**st["turn"], "player": "Ben", "you": False}
    fake.replies["guess"] = (200, {"ok": True, "status": "wrong_call", "kind": "probe", "opened": True,
                                   "word": "CAT", "a": 0, "b": 0, "next": "Ben", "state": st})
    r = say("cat")
    assert r["status"] == "probed"
    assert r["message"] == ""
    assert r["images"]


def test_opening_clue_on_an_older_server_still_says_still_your_turn(fake):
    join_room(fake)
    st = state(
        status="active", length=5, round=2, now=0,
        rows=[{"player": "Ana", "word": "CAT", "a": 0, "b": 0, "kind": "probe", "color": "#FF573E"}],
        turn={**state()["turn"], "player": "Ana", "you": True, "seq": 1, "started": 0, "deadline": 300_000},
    )
    fake.replies["guess"] = (200, {"ok": True, "status": "probed", "opened": True,
                                   "word": "CAT", "a": 0, "b": 0, "state": st})
    r = say("cat")
    assert r["message"] == "" and r["images"]


def test_a_clue_word_passes_the_turn(fake):
    join_room(fake)
    st = state(turn={**state()["turn"], "player": "Ben", "you": False})
    fake.replies["guess"] = (200, {"ok": True, "status": "wrong_call", "kind": "probe", "word": "ANT",
                                   "a": 3, "b": 0, "next": "Ben", "state": st})
    r = say("ant")
    assert r["status"] == "probed"
    assert r["message"] == "" and r["images"]
    assert "Still your turn" not in r["message"]


def test_a_wrong_call_still_reads_the_same(fake):
    join_room(fake)
    st = state(turn={**state()["turn"], "player": "Ben", "you": False})
    fake.replies["guess"] = (200, {"ok": True, "status": "wrong_call", "kind": "call", "word": "APPLE",
                                   "a": 1, "b": 0, "next": "Ben", "state": st})
    r = say("apple")
    assert r["status"] == "wrong_call"
    assert r["message"] == "" and r["images"]


def test_a_wrong_call_from_an_older_server_without_kind_is_still_a_call(fake):
    join_room(fake)
    st = state(turn={**state()["turn"], "player": "Ben", "you": False})
    fake.replies["guess"] = (200, {"ok": True, "status": "wrong_call", "word": "APPLE", "a": 1, "b": 0, "next": "Ben", "state": st})
    r = say("apple")
    assert r["status"] == "wrong_call" and r["message"] == "" and r["images"]


def test_your_turn_text_says_one_guess_per_turn(fake):
    st = state()
    assert shared._turn_line(st).startswith("Your turn, Ana (")
    assert "One guess per turn" not in shared._turn_line(st)
    assert "Any word ≤" not in shared._turn_line(st)
    assert "one guess" in game.HELP_TEXT.lower() and "one guess" in shared.SHARED_RULES.lower()
    assert "Still your turn" not in game.HELP_TEXT + shared.SHARED_RULES


def test_solo_has_no_turns_so_many_guesses_in_a_row_are_fine(fake):
    cli.run("new", "main", "Ana", secret="PLANT")
    assert say("ant")["status"] == "probed"
    assert say("cat")["status"] == "probed"
    assert say("plane")["status"] in ("probed", "wrong_call")
    assert say("table")["status"] in ("probed", "wrong_call")


def test_fast_in_lobby_sets_pace_without_starting(fake):
    join_room(fake)
    lobby = state(status="lobby", turn=None, length=5,
                  limits={**state()["limits"], "turn_s": 120})
    fake.replies["pace"] = (200, {"ok": True, "status": "pace_set", "pace": "fast", "state": lobby})
    r = say("fast")
    assert r["status"] == "pace_set"
    assert r["message"] == "Turns are 1 minute for every game now. " + shared.HOST_START
    path, body = fake.calls[-1]
    assert path == "/rooms/K7P3/pace" and body["pace"] == "fast"
    assert not any(p.endswith("/start") or p.endswith("/guess") for p, _ in fake.calls)


def test_missed_turn_shows_up_when_they_type_anything(fake):
    join_room(fake)
    moved = state(rows=[{"player": "host", "word": "APPLE", "a": 1, "b": 0, "kind": "call", "color": "#FF573E"}],
                  turn={**state()["turn"], "player": "Ben", "you": True, "seq": 2})
    moved["you"] = "Ben"
    moved["players"] = [{"name": "host", "color": "#FF573E", "turn": False},
                        {"name": "Ben", "color": "#14AAA4", "turn": True}]
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": moved})
    r = say("lol")
    assert r["status"] == "catch_up" and r["images"]
    assert r["message"] == ""  # board-first: no "calls WORD ... Not it" line, no turn line
    r = say("lol")
    assert r["status"] == "ignored" and not r.get("images")


def test_unparsed_chat_catches_up_a_missed_board(fake, capsys):
    join_room(fake)
    moved = state(rows=[{"player": "host", "word": "APPLE", "a": 1, "b": 0, "kind": "call", "color": "#FF573E"}],
                  turn={**state()["turn"], "player": "Ben", "you": True, "seq": 2})
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": moved})
    assert cli.main(["say", "--chat", "main", "--player", "Ben", "hey, did it start?"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "catch_up" and out["images"]
    assert out["message"] == ""  # board-first catch-up


def test_old_membership_without_chat_is_backfilled(fake):
    join_room(fake)
    with shared.membership("main") as rec:
        rec.pop("chat", None)
    assert shared.current_room("main") == "K7P3"
    lobby = state(status="lobby", turn=None, length=None)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": lobby})
    say("lol")
    with shared.membership("main") as rec:
        assert rec.get("chat") == "main"



def test_server_down_is_a_snag_not_a_crash(fake):
    join_room(fake)

    def boom(body):
        raise shared.ServerError("down")
    fake.replies["guess"] = boom
    r = say("ant")
    assert r["status"] == "error" and "Couldn't reach" in r["message"]


def test_room_gone_clears_membership(fake):
    join_room(fake)
    fake.replies["state"] = (404, {"ok": False, "status": "no_room"})
    r = say("board")
    assert r["status"] == "room_closed" and shared.current_room("main") is None


def test_webhook_config_strips_bearer_and_is_private(fake, tmp_path):
    out = cli.main(["webhook", "set", "--url", "https://api2.cursor.sh/automations/webhook/abc",
                    "--key", "Authorization: Bearer crsr_secret123"])
    assert out == 0
    h = shared.load_webhook()
    assert h == {"url": "https://api2.cursor.sh/automations/webhook/abc", "key": "crsr_secret123"}
    assert stat.S_IMODE(os.stat(shared.webhook_file()).st_mode) == 0o600
    join_room(fake)
    assert fake.calls[-1][1]["webhook"].endswith("/abc") and fake.calls[-1][1]["key"] == "crsr_secret123"


def test_webhook_show_never_prints_the_key(capsys):
    shared.save_webhook("https://hooks.example/x", "crsr_secret123")
    cli.main(["webhook", "show"])
    out = capsys.readouterr().out
    assert "crsr_secret123" not in out and json.loads(out)["key"] is True


def test_server_url_precedence(monkeypatch):
    monkeypatch.delenv("NOTA_SERVER", raising=False)
    assert shared.server_url() == shared.DEFAULT_SERVER
    (shared.shared_dir() / "server.txt").write_text("https://other.example/\n")
    assert shared.server_url() == "https://other.example"
    monkeypatch.setenv("NOTA_SERVER", "http://127.0.0.1:8787")
    assert shared.server_url() == "http://127.0.0.1:8787"


def ev(type_, **kw):
    return json.dumps({"context": "x", "nota_event": {"v": 1, "id": f"K7P3-1-{type_}", "type": type_, "room": "K7P3", **kw}})


def test_event_your_turn_reads_fresh_state(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state",
                                   "state": state(rows=[{"player": "Ben", "word": "APPLE", "a": 1, "b": 0, "kind": "call", "color": "#14AAA4"}])})
    r = shared.event("main", ev("your_turn"))
    assert r["status"] == "your_turn" and r["message"] == shared.BANTER_HINT and r["renders"]  # first look, round 1
    assert r["renders"][0]["your_turn"] is True
    assert fake.calls[-1][0] == "/rooms/K7P3/state"
    assert shared.event("main", ev("your_turn"))["status"] == "ignored"  # same id again


def test_event_stale_or_foreign_is_ignored(fake):
    assert shared.event("main", ev("your_turn"))["status"] == "ignored"  # not in a room
    join_room(fake)
    moved = state(turn={**state()["turn"], "player": "Ben", "you": False},
                  rows=[{"player": "Ana", "word": "APPLE", "a": 1, "b": 0, "kind": "call", "color": "#FF573E"}])
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": moved})
    late = shared.event("main", ev("your_turn"))
    assert late["status"] == "catch_up" and late["renders"] and late["message"] == ""
    other = json.dumps({"nota_event": {"v": 1, "id": "Z-1", "type": "your_turn", "room": "ZZZZ"}})
    assert shared.event("main", other)["status"] == "ignored"
    assert shared.event("main", "not json")["status"] == "ignored"
    assert shared.event("main", json.dumps({"nota_event": {"type": "hack", "room": "K7P3", "id": "1"}}))["status"] == "ignored"


def test_event_game_over_uses_server_result(fake):
    join_room(fake)
    last = {"status": "won", "word": "PLANT", "winner": "Ben", "points": 25, "guesses": 7, "votes": 0,
            "players": 2, "round": 1, "endedAt": 1}
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="over", turn=None, last=last)})
    r = shared.event("main", ev("game_over", word="FAKE", winner="Mallory"))
    assert "Ben called it: PLANT! +1 pt. 7 guesses." in r["message"]
    assert "Mallory" not in r["message"]
    assert r["renders"][0]["points"] == 1  # old stored 25 is shown as 1
    assert shared.HOST_START in r["message"]
    assert "Friends can join K7P3 or invite @handle." in r["message"]
    assert r["renders"][0]["kind"] == "winner"


def test_cli_event_output_shape(fake, capsys):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="lobby", turn=None, length=None)})
    cli.main(["event", "--chat", "main", ev("one_minute_left")])
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "ignored" and out["message"] == "" and out["images"] == []  # not nudged yet
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(turn={**state()["turn"], "nudged": True})})
    cli.main(["event", "--chat", "main", json.dumps({"nota_event": {"v": 1, "id": "n2", "type": "one_minute_left", "room": "K7P3"}})])
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "one_minute_left" and "1 min left" in out["message"]


def test_shared_board_renders_players_strip(fake):
    join_room(fake)
    st = state(rows=[{"player": "Ana", "word": "ANT", "a": 3, "b": 0, "kind": "probe", "color": "#FF573E"}])
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": st})
    assert say("board")["status"] == "disambiguate"
    r = say("show board")
    assert r["status"] == "board" and len(r["images"]) == 1 and os.path.exists(r["images"][0])
    assert "K7P3 · round 1 · 5 letters" in r["message"] and "Your turn, Ana" in r["message"]


def test_cli_event_reads_stdin(fake, capsys, monkeypatch):
    import io
    join_room(fake)
    monkeypatch.setattr("sys.stdin", io.StringIO(ev("player_joined", joined="O'Brien")))
    cli.main(["event", "--chat", "main", "-"])
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "player_joined" and "O'Brien joined" in out["message"]


def test_over_text_invites_friends_and_mentions_start_n():
    last = {"status": "cancelled", "word": "STONE", "votes": 2, "players": 2, "guesses": 3,
            "round": 1, "endedAt": 1}
    st = state(status="over", turn=None, last=last, host="Ana", code="K7P3")
    msg = shared._over_text(st)
    assert msg == ("Vote passed (2 of 2). The word was STONE. "
                   + shared.HOST_START + " "
                   "Friends can join K7P3 or invite @handle.")
    last = {"status": "won", "word": "PLANT", "winner": "Ben", "points": 25, "guesses": 7,
            "votes": 0, "players": 2, "round": 1, "endedAt": 1}
    st = state(status="over", turn=None, last=last, host="Ana", code="K7P3")
    msg = shared._over_text(st)
    assert msg.endswith(shared.HOST_START + " "
                        "Friends can join K7P3 or invite @handle.")


def test_start_n_is_sent_and_out_of_range_is_rejected(fake):
    join_room(fake)
    r = say("start 99")
    assert r["status"] == "rejected"
    assert r["message"] == "Pick a length from 3 to 10, or type new game for a random one."
    assert not any(path.endswith("/start") for path, _ in fake.calls)

    fake.replies["start"] = (200, {"ok": True, "status": "started",
                                   "state": state(status="active", length=5, round=1)})
    r = say("start 5")
    assert r["status"] == "started" and "5 letters" in r["message"]
    path, body = fake.calls[-1]
    assert path == "/rooms/K7P3/start" and body["length"] == 5

    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="lobby", turn=None, length=None)})
    fake.replies["start"] = (200, {"ok": True, "status": "started",
                                   "state": state(status="active", length=6, round=2)})
    r = say("start")
    assert r["status"] == "started"
    path, body = fake.calls[-1]
    assert path == "/rooms/K7P3/start" and "length" not in body and "pace" not in body

    fake.replies["start"] = (200, {"ok": True, "status": "started",
                                   "state": state(status="active", length=5, round=2,
                                                  limits={**state()["limits"], "turn_s": 120})})
    r = say("start 5 fast")
    assert r["status"] == "started" and "2 min turns" in r["message"] and "5 letters" in r["message"]
    path, body = fake.calls[-1]
    assert path == "/rooms/K7P3/start" and body["length"] == 5 and body["pace"] == "fast"
    assert "K7P3 · round 2 · 5 letters · 2 min turns." in r["message"]

    r = say("start fast")
    path, body = fake.calls[-1]
    assert "length" not in body and body["pace"] == "fast"


# ---------- direct invites ----------

def test_parse_invite_commands():
    assert cli.parse("invite @ben") == ("invite", "@ben")
    assert cli.parse("Invite @ben, @cy and @dee!") == ("invite", "@ben, @cy and @dee")
    assert cli.invite_handles("@ben, @cy and @dee") == ["@ben", "@cy", "@dee"]
    assert cli.parse("invite you all") is None  # chatter without @ stays quiet
    assert cli.parse("join") == ("join_invite", None)
    assert cli.parse("join game") == ("join_invite_direct", None)
    assert cli.parse("join K7P3") == ("shared_join", "K7P3")
    assert cli.parse("invites") == ("invites_bare", None)


def claim_ok(body):
    return (200, {"ok": True, "status": "claimed", "handle": "ben", "webhook": bool(body.get("webhook"))})


def test_handle_set_keeps_a_private_key_and_reclaims_with_it(fake, capsys):
    fake.replies["claim"] = claim_ok
    r = shared.set_handle("@Ben")
    assert r["status"] == "ok" and r["handle"] == "@ben"
    path, body = fake.calls[-1]
    assert path == "/handles/ben/claim" and len(body["owner_key"]) >= 32
    f = shared.handle_file()
    assert stat.S_IMODE(os.stat(f).st_mode) == 0o600
    key = body["owner_key"]
    shared.set_webhook(None, "https://example.com/hook", "k" * 20)
    path, body = fake.calls[-1]
    assert path == "/handles/ben/claim" and body["owner_key"] == key and body["webhook"] == "https://example.com/hook"
    cli.main(["handle", "show"])
    out = capsys.readouterr().out
    assert '"@ben"' in out and key not in out


def test_handle_taken_is_reported_and_not_saved(fake):
    fake.replies["claim"] = (409, {"ok": False, "status": "taken", "message": "@ben is already claimed by another Nota."})
    r = shared.set_handle("ben")
    assert r["status"] == "taken" and "already claimed" in r["message"]
    assert shared.load_handle() is None
    assert shared.set_handle("not a handle!")["status"] == "rejected"


def test_invite_outside_a_room_needs_a_room(fake):
    r = say("invite @ben")
    assert r["status"] == "rejected" and r["message"] == "No room yet."
    assert r["buttons"] == [{"label": "Open a room", "value": "new shared game"}]
    assert fake.calls == []


def test_invite_sent_and_not_set_up_messages(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(players=[{"name": "Ana", "color": "#FF573E", "turn": True}])})  # Ben is not in the room
    fake.replies["invite"] = (200, {"ok": True, "status": "invited", "bad": [],
                                    "results": [{"handle": "ben", "status": "sent"}, {"handle": "cy", "status": "not_set_up"}],
                                    "state": state(status="lobby", turn=None)})
    r = say("invite @ben @cy")
    assert fake.calls[-1] == ("/rooms/K7P3/invite", {"token": "t" * 48, "handles": ["@ben", "@cy"]})
    assert r["status"] == "invited"
    assert r["message"] == ("Invite sent to @ben. @cy hasn't turned on invites by handle yet (their Nota may not have "
                            "their X handle). Send them the code K7P3. If they have Nota, they can tell it their X handle.")


def test_invite_queued_and_busy_give_the_code(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(players=[{"name": "Ana", "color": "#FF573E", "turn": True}])})  # Ben is not in the room
    fake.replies["invite"] = (200, {"ok": True, "status": "invited", "bad": [],
                                    "results": [{"handle": "ben", "status": "queued"}, {"handle": "cy", "status": "busy"}],
                                    "state": state(status="lobby", turn=None)})
    r = say("invite @ben @cy")
    assert r["status"] == "invited"
    assert r["message"] == ("Invite queued for @ben. They can type invites or join K7P3. "
                            "Couldn't reach @cy's Nota just now. Send them the code K7P3.")
    assert r["queued"] == 1 and r["sent"] == 0


def test_invite_during_a_round_and_rate_limit(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(players=[{"name": "Ana", "color": "#FF573E", "turn": True}])})  # Ben is not in the room
    fake.replies["invite"] = (200, {"ok": True, "status": "game_active", "state": state()})
    r = say("invite @ben")
    assert r["status"] == "rejected" and "code K7P3" in r["message"]
    fake.replies["invite"] = (429, {"ok": False, "status": "invite_limit", "message": "Too many invites. Send the code K7P3, or try again in an hour."})
    r = say("invite @ben")
    assert r["status"] in ("rejected", "rate_limited") and "Too many invites" in r["message"]


def inv(room="K7P3", frm="Ana", length=5, id_="inv-K7P3-abc"):
    return {"id": id_, "room": room, "from": frm, "length": length, "at": 0, "exp": 9e15}


def with_handle(fake, invites):
    fake.replies["claim"] = claim_ok
    shared.set_handle("@ben")
    fake.replies["invites"] = (200, {"ok": True, "status": "invites", "handle": "ben", "invites": invites})


def test_invited_event_is_checked_against_the_server(fake):
    with_handle(fake, [inv()])
    body = {"context": "x", "nota_event": {"v": 1, "type": "invited", "handle": "ben", **inv()}}
    r = shared.event("main", json.dumps(body))
    assert r["status"] == "invited"
    assert r["message"] == "Ana invited you to a shared game (5 letters, room K7P3). Type join to play."
    assert shared.event("main", json.dumps(body))["status"] == "ignored"  # same id twice
    forged = {"nota_event": {"v": 1, "type": "invited", "handle": "ben", **inv(id_="inv-ZZZZ-1", room="ZZZZ", frm="Mallory")}}
    assert shared.event("main", json.dumps(forged))["status"] == "ignored"
    other = {"nota_event": {"v": 1, "type": "invited", "handle": "someone", **inv(id_="inv-K7P3-2")}}
    assert shared.event("main", json.dumps(other))["status"] == "ignored"


def test_invited_event_without_a_handle_is_ignored(fake):
    body = {"nota_event": {"v": 1, "type": "invited", "handle": "ben", **inv()}}
    assert shared.event("main", json.dumps(body))["status"] == "ignored"


def test_plain_join_takes_the_newest_invite(fake):
    with_handle(fake, [inv(room="NEWR", id_="inv-NEWR-1"), inv(room="OLDR", id_="inv-OLDR-1")])
    fake.replies["join"] = (201, {"ok": True, "status": "joined", "code": "NEWR", "token": "u" * 48,
                                  "state": state(code="NEWR", status="lobby", turn=None, you="Ben")})
    r = say("join", player="Ben")
    assert r["status"] == "shared_joined" and "NEWR" in r["message"]
    paths = [c[0] for c in fake.calls]
    assert "/rooms/NEWR/join" in paths and "/rooms/OLDR/join" not in paths
    assert paths[-1] == "/handles/ben/dismiss"
    assert shared.current_room("main") == "NEWR"


def test_plain_join_skips_closed_rooms(fake):
    with_handle(fake, [inv(room="GONE", id_="inv-GONE-1"), inv(room="OPEN", id_="inv-OPEN-1")])
    def join_reply(body, _n=[0]):
        _n[0] += 1
        if _n[0] == 1:
            return (404, {"ok": False, "status": "no_room", "message": "gone"})
        return (201, {"ok": True, "status": "joined", "code": "OPEN", "token": "u" * 48,
                      "state": state(code="OPEN", status="lobby", turn=None, you="Ben")})
    fake.replies["join"] = join_reply
    r = say("join", player="Ben")
    assert r["status"] == "shared_joined" and "OPEN" in r["message"]


def test_plain_join_without_invites(fake):
    r = say("join")
    assert r["status"] == "no_invites" and "join CODE" in r["message"]
    cli.run("new", "main", "Ana", secret="JOIN")
    r = say("join")
    assert r["status"] == "won" and r["word"] == "JOIN"  # mid solo game it's still a guess


def test_invites_lists_pending(fake):
    assert "aren't on yet" in say("invites")["message"]
    with_handle(fake, [inv(), inv(room="ABCD", frm="Cy", length=None, id_="inv-ABCD-1")])
    r = say("invites")
    assert r["status"] == "invites"
    assert "1. Ana \u00b7 room K7P3 \u00b7 5 letters" in r["message"]
    assert "2. Cy \u00b7 room ABCD \u00b7 random length" in r["message"]


def test_guide_in_a_shared_room_still_sends_the_pdf(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="lobby", turn=None, length=None)})
    r = say("guide")
    assert r["status"] == "guide"
    assert r["message"] == "Here's the how-to-play guide."
    assert r["files"] and r["files"][0].endswith("Nota-How-to-Play.pdf")
    assert not r["images"]
    assert not any("/guide" in c[0] for c in fake.calls)
    assert "guide" in say("rules")["message"] and "help" in say("rules")["message"]


def test_setup_status_reports_webhook_and_handle_and_the_offer(fake, capsys):
    r = shared.setup_status()
    assert r["status"] == "ok" and r["version"]
    assert r["webhook"] is False and r["handle"] is None
    assert r["ask_handle"] is True
    assert r["handle_prompt"] == shared.HANDLE_PROMPT
    assert r["routine_prompt"] == shared.TURN_ALERT_PROMPT
    assert "WakeParent" in r["routine_prompt"]
    assert "nota event --chat main" in r["routine_prompt"]
    assert r["handle_offer"] == "pending"
    assert r["already_registered"] is False
    assert "Turn alerts are off." in r["message"]
    # never leak a key in the default payload
    assert "owner_key" not in r and r.get("key") is False

    shared.set_webhook(None, "https://example.com/hook", "secret-key-value")
    r = shared.setup_status()
    assert r["webhook"] is True and r["url_host"] == "example.com" and r["key"] is True
    assert "secret-key-value" not in str(r)

    fake.replies["claim"] = claim_ok
    shared.set_handle("@Ben")
    r = shared.setup_status()
    assert r["handle"] == "@ben" and r["handle_offer"] == "set"
    assert r["ask_handle"] is False and r["handle_prompt"] is None
    assert r["already_registered"] is True
    assert "Invites are on for @ben." in r["message"]
    blob = str(r)
    assert "secret-key-value" not in blob and "owner_key" not in blob

    cli.main(["setup-status"])
    out = capsys.readouterr().out
    assert '"@ben"' in out and "secret-key-value" not in out


def test_setup_status_records_asked_and_skipped(fake):
    assert shared.setup_status(handle_offer="asked")["handle_offer"] == "asked"
    r = shared.setup_status()
    assert r["ask_handle"] is False and r["handle_prompt"] is None and r["handle_offer"] == "asked"
    r = shared.setup_status(handle_offer="skipped")
    assert r["handle_offer"] == "skipped" and r["ask_handle"] is False
    assert shared.setup_status(handle_offer="nope")["status"] == "rejected"


def test_parse_cancel_is_a_shared_command_but_a_solo_word():
    assert cli.parse("cancel") == ("cancel_bare", None)
    assert cli.parse("Cancel!") == ("cancel_bare", None)
    assert cli.parse("vote cancel") == ("vote", None)
    cli.run("new", "main", "Ana", secret="CANCEL")
    assert say("cancel")["status"] == "disambiguate"
    r = say("guess cancel")
    assert r["status"] == "won" and r["word"] == "CANCEL"


def test_vote_cancel_closes_a_lobby_or_over_room_for_the_host(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="lobby", turn=None, length=None)})
    fake.replies["vote"] = (200, {"ok": True, "status": "room_closed", "code": "K7P3", "closed_by": "Ana"})
    for text in ("vote cancel", "Vote cancel", "cancel"):
        # re-join after each close
        if shared.current_room("main") != "K7P3":
            join_room(fake)
        r = say(text)
        assert r["status"] == "room_closed", (text, r)
        assert r["message"] == "Room K7P3 is closed. Type new game or new shared game."
        assert not r["images"]
        assert shared.current_room("main") is None
        assert fake.calls[-1][0] == "/rooms/K7P3/vote"

    join_room(fake)
    last = {"status": "cancelled", "word": "STONE", "votes": 2, "players": 2, "guesses": 3,
            "round": 1, "endedAt": 1}
    fake.replies["vote"] = (200, {"ok": True, "status": "room_closed", "code": "K7P3",
                                  "closed_by": "Ana", "word": "STONE", "last": last})
    r = say("vote cancel")
    assert r["status"] == "room_closed"
    assert r["message"] == "The word was STONE. Room K7P3 is closed. Type new game or new shared game."
    assert shared.current_room("main") is None


def test_non_host_vote_in_lobby_leaves_instead_of_closing(fake):
    join_room(fake)
    fake.replies["vote"] = (200, {"ok": True, "status": "left", "room_closed": False})
    r = say("vote cancel")
    assert r["status"] == "left"
    assert "You left K7P3" in r["message"]
    assert shared.current_room("main") is None
    assert fake.calls[-1][0] == "/rooms/K7P3/vote"


def test_vote_mid_round_one_player_closes_the_room(fake):
    join_room(fake)
    last = {"status": "cancelled", "word": "PLANT", "votes": 1, "players": 1, "guesses": 2,
            "round": 1, "endedAt": 1}
    fake.replies["vote"] = (200, {"ok": True, "status": "room_closed", "code": "K7P3",
                                  "closed_by": "Ana", "word": "PLANT", "last": last})
    r = say("vote cancel")
    assert r["status"] == "room_closed"
    assert r["message"].startswith("The word was PLANT. Room K7P3 is closed.")
    assert shared.current_room("main") is None


def test_vote_mid_round_with_two_or_more_is_still_majority(fake):
    join_room(fake)
    fake.replies["vote"] = (200, {"ok": True, "status": "vote_recorded", "votes": 1, "needed": 2,
                                  "players": 2, "already": False, "state": state()})
    r = say("vote cancel")
    assert r["status"] == "vote_recorded" and "1 of 2" in r["message"]
    assert shared.current_room("main") == "K7P3"
    last = {"status": "cancelled", "word": "STONE", "votes": 2, "players": 2, "guesses": 3,
            "round": 1, "endedAt": 1}
    over = state(status="over", turn=None, last=last, host="Ana", code="K7P3")
    fake.replies["vote"] = (200, {"ok": True, "status": "cancelled", "state": over})
    r = say("vote cancel")
    assert r["status"] == "cancelled" and "STONE" in r["message"]
    assert shared.current_room("main") == "K7P3"  # room stays open after a majority cancel


def test_room_closed_event_clears_membership(fake):
    join_room(fake)
    body = {"context": "x", "nota_event": {"v": 1, "id": "A79X-1", "type": "room_closed",
                                          "room": "K7P3", "closed_by": "Ana"}}
    r = shared.event("main", __import__("json").dumps(body))
    assert r["status"] == "room_closed"
    assert r["message"] == "Room K7P3 is closed. Type new game or new shared game."
    assert shared.current_room("main") is None
    assert shared.event("main", __import__("json").dumps(body))["status"] == "ignored"


# ---------- invite card (2026-12-10.1) ----------

def test_invite_card_shows_the_handle_and_code_and_renders_a_png(fake):
    x = dict(inv(room="DXTU", frm="Cy", length=None, id_="inv-DXTU-abc12"), fromHandle="alice_test")
    with_handle(fake, [x])
    r = shared.event("main", json.dumps({"nota_event": {"v": 1, "type": "invited", "handle": "ben", **x}}))
    assert r["status"] == "invited" and r["room"] == "DXTU"
    assert r["message"] == "@alice_test invited you to a shared game (random length, room DXTU). Type join to play."
    assert "Cy" not in r["message"]
    assert r["buttons"] == [{"label": "Join game", "value": "join DXTU"}, {"label": "Not now", "value": "not now"}]
    spec = r["renders"][0]
    assert spec["kind"] == "invite" and spec["from"] == "@alice_test" and spec["room"] == "DXTU"
    assert spec["length_text"] == "Random length" and spec["left_text"].endswith("h left")
    out = cli.finish(r, "main", "event")
    assert len(out["images"]) == 1
    from pathlib import Path
    from PIL import Image
    png = Path(out["images"][0])
    assert png.suffix == ".png" and png.exists() and png.stat().st_size < 300_000
    assert Image.open(png).size == (1080, 1050)


def test_invite_card_falls_back_to_the_room_name_without_a_verified_handle(fake):
    with_handle(fake, [inv(room="DXTU", frm="Cy", id_="inv-DXTU-1")])
    r = shared.event("main", json.dumps({"nota_event": {"v": 1, "type": "invited", "handle": "ben",
                                                        **inv(room="DXTU", frm="Cy", id_="inv-DXTU-1")}}))
    assert r["message"].startswith("Cy invited you") and r["renders"][0]["from"] == "Cy"


def test_invite_sends_this_notas_handle_as_proof(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(players=[{"name": "Ana", "color": "#FF573E", "turn": True}])})  # Ben is not in the room
    fake.replies["claim"] = claim_ok
    shared.set_handle("@alice_test")
    fake.replies["invite"] = (200, {"ok": True, "status": "invited", "bad": [],
                                    "results": [{"handle": "ben", "status": "sent"}]})
    say("invite @ben")
    path, body = next(c for c in fake.calls if c[0] == "/rooms/K7P3/invite")
    assert body["from_handle"] == "alice_test" and len(body["owner_key"]) >= 32


def test_invites_list_shows_the_handle_and_time_left(fake):
    with_handle(fake, [dict(inv(room="DXTU", frm="Cy", length=None), fromHandle="alice_test")])
    r = say("invites")
    assert "1. @alice_test · room DXTU · random length · " in r["message"] and "h left" in r["message"]


def test_not_now_is_harmless(fake):
    assert cli.parse("Not now") == ("not_now", None)
    assert say("not now")["status"] == "ignored"  # no handle, no invite: quiet
    with_handle(fake, [inv(room="DXTU")])
    r = say("not now")
    assert r["status"] == "not_now" and "stays open" in r["message"]
    assert not any(c[0].endswith("/dismiss") for c in fake.calls)


def test_join_code_from_the_button_dismisses_that_invite(fake):
    with_handle(fake, [inv(room="DXTU", id_="inv-DXTU-1")])
    fake.replies["join"] = (201, {"ok": True, "status": "joined", "code": "DXTU", "token": "u" * 48,
                                  "state": state(code="DXTU", status="lobby", turn=None, you="Ben")})
    r = say("join DXTU", player="Ben")
    assert r["status"] == "shared_joined"
    assert ("/handles/ben/dismiss", {"owner_key": shared.load_handle()["owner_key"], "room": "DXTU"}) in fake.calls



# ---------- webhook ping (2026-12-11.1) ----------

def ping_reply(result, ok, http=None):
    return (200, {"ok": True, "status": "ping", "result": result, "webhook_ok": ok, "http": http, "at": 1})


def test_ping_event_is_silent(fake):
    for raw in ('{"context": "x", "nota_event": {"v": 1, "type": "ping", "id": "ping-h-1", "room": "PING", "handle": "ben"}}',
                '{"type": "ping", "id": "ping-K7P3-1", "room": "K7P3"}'):
        r = shared.event("main", raw)
        assert r["status"] == "ignored" and r["message"] == ""
    assert fake.calls == []


def test_setup_status_pings_the_handle_hook_and_flags_a_dead_link(fake):
    fake.replies["claim"] = claim_ok
    shared.set_handle("@Ben")
    shared.set_webhook(None, "https://example.com/hook", "secret-key-value")
    fake.replies["ping"] = ping_reply("rejected", False, 401)
    r = shared.setup_status()
    assert fake.calls[-1] == ("/handles/ben/ping", {"owner_key": shared.load_handle()["owner_key"]})
    assert r["webhook"] is True and r["webhook_ok"] is False
    assert r["webhook_check"] == "rejected" and r["webhook_http"] == 401 and r["webhook_checked_via"] == "handle"
    assert "refused (HTTP 401)" in r["webhook_hint"] and "nota webhook set" in r["webhook_hint"]
    assert r["message"].startswith("Turn alerts look broken.")
    assert "secret-key-value" not in str(r)

    fake.replies["ping"] = ping_reply("ok", True, 200)
    r = shared.setup_status()
    assert r["webhook_ok"] is True and r["webhook_hint"] is None and r["message"].startswith("Turn alerts are on.")

    fake.replies["ping"] = ping_reply("pending", None)
    r = shared.setup_status()
    assert r["webhook_ok"] is None and r["webhook_check"] == "pending" and r["webhook_hint"] is None

    n = len(fake.calls)
    r = shared.setup_status(ping=False)
    assert len(fake.calls) == n and r["webhook_ok"] is None and r["webhook_check"] == "not_checked"


def test_setup_status_pings_a_room_hook_without_a_handle_and_tolerates_an_old_server(fake):
    join_room(fake)
    shared.set_webhook(None, "https://example.com/hook", "k" * 20)
    fake.replies["ping"] = ping_reply("ok", True, 200)
    r = shared.setup_status()
    assert fake.calls[-1] == ("/rooms/K7P3/ping", {"token": "t" * 48})
    assert r["webhook_ok"] is True and r["webhook_checked_via"] == "room"
    fake.replies["ping"] = (404, {"ok": False, "status": "not_found", "message": "Not found."})
    r = shared.setup_status()
    assert r["webhook_ok"] is None and r["webhook_check"] == "not_checked" and r["status"] == "ok"


def test_setup_status_without_a_webhook_does_not_ping(fake):
    r = shared.setup_status()
    assert r["webhook_ok"] is None and not any(p.endswith("/ping") for p, _ in fake.calls)


def test_webhook_test_waits_for_the_answer(fake, monkeypatch, capsys):
    monkeypatch.setattr(shared, "PING_POLL_S", 0.0)
    fake.replies["claim"] = claim_ok
    shared.set_handle("@Ben")
    shared.set_webhook(None, "https://example.com/hook", "secret-key-value")
    answers = iter([ping_reply("pending", None), ping_reply("pending", None), ping_reply("ok", True, 200)])
    fake.replies["ping"] = lambda body: next(answers)
    r = shared.webhook_test(30)
    assert r["webhook_ok"] is True and r["message"] == "Turn alerts work."
    fake.replies["ping"] = ping_reply("rejected", False, 404)
    cli.main(["webhook", "test", "--wait", "0"])
    out = capsys.readouterr().out
    assert '"webhook_ok": false' in out and "HTTP 404" in out and "secret-key-value" not in out


def test_invite_rejected_wake_says_alerts_look_broken(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(players=[{"name": "Ana", "color": "#FF573E", "turn": True}])})  # Ben is not in the room
    fake.replies["invite"] = (200, {"ok": True, "status": "invited", "bad": [],
                                    "results": [{"handle": "ben", "status": "queued", "wake": "rejected"},
                                                {"handle": "cy", "status": "queued", "wake": "no_answer"}],
                                    "state": state(status="lobby", turn=None)})
    r = say("invite @ben @cy")
    assert r["message"] == ("Invite queued for @cy. They can type invites or join K7P3. "
                            "@ben didn't get the invite. Send them code K7P3.")
    assert r["queued"] == 1 and r["rejected"] == 1
    fake.replies["invite"] = (200, {"ok": True, "status": "invited", "bad": [],
                                    "results": [{"handle": "ben", "status": "queued", "wake": "rejected"},
                                                {"handle": "cy", "status": "queued", "wake": "rejected"}],
                                    "state": state(status="lobby", turn=None)})
    r = say("invite @ben @cy")
    assert r["message"].startswith("@ben and @cy didn't get the invite. Send them code K7P3.")




# ---------- self-repair flag and handle re-claim (2026-12-11.2) ----------

BROKEN = {"scope": "player", "since": 1_797_000_000_000, "at": 1_797_000_100_000, "count": 2, "http": 401}


def test_alerts_flag_from_a_room_answer_surfaces_once_then_clears(fake, monkeypatch):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "alerts_broken": BROKEN, "state": state()})
    r = say("board")
    assert r["alerts_broken"]["http"] == 401 and r["alerts_broken"]["count"] == 2
    assert "refused (HTTP 401) 2 times" in r["alerts_hint"] and "Self-repair" in r["alerts_hint"]
    r = say("board")
    assert "alerts_broken" not in r  # once per run of failures...
    monkeypatch.setattr(shared, "ALERTS_RESURFACE_S", 0)
    assert "alerts_broken" in say("board")  # ...and again after ALERTS_RESURFACE_S
    # an answer without the flag from the same room clears it
    fake.replies["state"] = None
    say("board")
    assert shared.load_alerts().get("flag") is None
    assert "alerts_broken" not in say("board")


def test_alerts_flag_is_cleared_by_webhook_set_and_a_good_ping(fake):
    fake.replies["claim"] = claim_ok
    shared.set_handle("@Ben")
    fake.replies["invites"] = (200, {"ok": True, "status": "invites", "handle": "ben", "invites": [],
                                     "alerts_broken": {**BROKEN, "scope": "handle"}})
    r = say("invites")
    assert r["alerts_broken"]["scope"] == "handle"
    shared.set_webhook(None, "https://example.com/hook", "k" * 20)
    assert shared.load_alerts().get("flag") is None
    say("invites")
    assert shared.load_alerts()["flag"]["info"]["http"] == 401
    fake.replies["ping"] = ping_reply("ok", True, 200)
    r = shared.setup_status()
    assert r["webhook_ok"] is True and r["alerts_broken"] is None and shared.load_alerts().get("flag") is None


def test_setup_status_reports_alerts_broken(fake):
    fake.replies["claim"] = claim_ok
    shared.set_handle("@Ben")
    shared.set_webhook(None, "https://example.com/hook", "secret-key-value")
    fake.replies["ping"] = ping_reply("rejected", False, 404)
    r = shared.setup_status()
    assert r["alerts_broken"]["http"] == 404 and r["alerts_broken"]["check"] == "rejected"
    assert "secret-key-value" not in json.dumps(r)
    # ping not answered yet, but the server flagged the hook: still reported
    fake.replies["ping"] = (200, {"ok": True, "status": "ping", "result": "pending", "webhook_ok": None, "http": None,
                                  "alerts_broken": {**BROKEN, "scope": "handle"}})
    r = shared.setup_status()
    assert r["webhook_ok"] is None and r["alerts_broken"]["count"] == 2 and "Self-repair" in r["webhook_hint"]


def test_event_output_never_carries_the_flag(fake, capsys):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "alerts_broken": BROKEN, "state": state()})
    cli.main(["event", "--chat", "main", json.dumps({"type": "your_turn", "id": "K7P3-x-9", "room": "K7P3"})])
    assert "alerts_broken" not in capsys.readouterr().out


def test_released_handle_is_claimed_again_and_explained(fake):
    fake.replies["claim"] = claim_ok
    shared.set_handle("@Ben")
    key = shared.load_handle()["owner_key"]
    answers = iter([(401, {"ok": False, "status": "bad_key", "message": "This Nota doesn't hold that handle."}),
                    (200, {"ok": True, "status": "invites", "handle": "ben", "invites": []})])
    ok_reply = (200, {"ok": True, "status": "invites", "handle": "ben", "invites": []})
    fake.replies["invites"] = lambda body: next(answers, ok_reply)
    fake.replies["claim"] = (200, {"ok": True, "status": "claimed", "handle": "ben", "webhook": False})
    r = say("invites")
    paths = [p for p, _ in fake.calls[-3:]]
    assert paths == ["/handles/ben/invites", "/handles/ben/claim", "/handles/ben/invites"]
    assert fake.calls[-2][1]["owner_key"] == key
    assert "was released" in r["handle_notice"] and "claimed it again" in r["handle_notice"]
    assert "handle_notice" not in say("invites")
    assert shared.load_handle()["handle"] == "ben"


def test_released_handle_taken_by_another_nota_turns_invites_off(fake):
    fake.replies["claim"] = claim_ok
    shared.set_handle("@Ben")
    fake.replies["invites"] = (401, {"ok": False, "status": "bad_key", "message": "This Nota doesn't hold that handle."})
    fake.replies["claim"] = (409, {"ok": False, "status": "taken", "message": "@ben is already claimed by another Nota."})
    r = say("invites")
    assert "another Nota has claimed it" in r["handle_notice"]
    assert shared.load_handle() is None
    st = shared.setup_status()
    assert st["handle"] is None and st["ask_handle"] is False



# ---------- 2026-12-11.3: the handle is asked for, not forgotten ----------

def test_setup_status_flags_a_missing_handle_even_after_asked(fake):
    r = shared.setup_status()
    assert r["handle_missing"] is True and r["ask_handle"] is True
    assert "tell me your X handle" in r["message"]
    r = shared.setup_status(handle_offer="asked")
    assert r["ask_handle"] is False and r["handle_missing"] is True
    r = shared.setup_status(handle_offer="skipped")
    assert r["handle_missing"] is False and "tell me your X handle" not in r["message"]


def test_setup_status_handle_missing_clears_when_set(fake):
    fake.replies["claim"] = claim_ok
    shared.set_handle("@Ben")
    assert shared.setup_status()["handle_missing"] is False


def test_webhook_set_asks_for_the_handle_as_the_last_step(fake, capsys):
    assert cli.main(["webhook", "set", "--url", "https://hooks.example/x", "--key", "crsr_secret123"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["handle_missing"] is True
    assert out["message"] == "Turn alerts are on. Next: your X handle."
    assert "crsr_secret123" not in json.dumps(out)
    assert shared.load_setup()["handle_offer"] == "asked"
    assert shared.setup_status()["handle_missing"] is True


def test_webhook_set_is_plain_once_the_handle_is_set_or_skipped(fake):
    fake.replies["claim"] = claim_ok
    shared.set_handle("@Ben")
    r = shared.set_webhook(None, "https://hooks.example/x", "k")
    assert r["message"] == "Turn alerts are on." and r["handle_missing"] is False


def test_webhook_set_after_skip_does_not_ask_again(fake):
    shared.setup_status(handle_offer="skipped")
    r = shared.set_webhook(None, "https://hooks.example/x", "k")
    assert r["message"] == "Turn alerts are on." and r["handle_missing"] is False
    assert shared.load_setup()["handle_offer"] == "skipped"


def test_webhook_clear_has_no_handle_question(fake):
    r = shared.set_webhook(None, None, None)
    assert "message" not in r


def join_ok(fake, code="K7P3"):
    fake.replies["join"] = (201, {"ok": True, "status": "joined", "code": code, "token": "u" * 48,
                                  "state": state(code=code, status="lobby", turn=None, you="Ben")})


def test_nudge_on_new_shared_game_and_join_once_a_day(fake, monkeypatch):
    clock = [1_000_000.0]
    monkeypatch.setattr(shared.time, "time", lambda: clock[0])
    join_ok(fake)
    r = join_room(fake)
    assert r["message"].endswith(shared.HANDLE_NUDGE) and r["handle_nudge"] is True
    # the same day: quiet, whether they open or join another room (new chats stand in for later games)
    r = say("join K7P3", chat="c2", player="Ben")
    assert r["status"] == "shared_joined" and shared.HANDLE_NUDGE not in r["message"] and "handle_nudge" not in r
    clock[0] += 23 * 3600
    assert shared.HANDLE_NUDGE not in say("join K7P3", chat="c3", player="Ben")["message"]
    clock[0] += 2 * 3600
    r = say("join K7P3", chat="c4", player="Ben")
    assert r["message"].endswith(shared.HANDLE_NUDGE)


def test_nudge_stays_quiet_after_skip(fake):
    shared.setup_status(handle_offer="skipped")
    join_ok(fake)
    assert shared.HANDLE_NUDGE not in join_room(fake)["message"]
    assert "handle_nudge" not in say("join K7P3", chat="other", player="Ben")


def test_nudge_stays_quiet_with_a_handle(fake):
    fake.replies["claim"] = claim_ok
    shared.set_handle("@Ben")
    assert shared.HANDLE_NUDGE not in join_room(fake)["message"]


def test_nudge_is_never_added_to_events_or_other_replies(fake):
    join_room(fake)  # uses today's nudge
    shared.save_webhook("https://hooks.example/x", "k")
    for text in ("board", "scores", "help", "invites"):
        r = say(text)
        assert shared.HANDLE_NUDGE not in r.get("message", "")
    # an event run is never nudged, even when a nudge is due
    d = shared.load_setup()
    d.pop("handle_nudge_at", None)
    shared._save_setup(d)
    r = cli.finish({"status": "shared_joined", "message": "x", "renders": []}, "main", "event")
    assert shared.HANDLE_NUDGE not in r["message"] and "handle_nudge" not in r
    assert "handle_nudge_at" not in shared.load_setup()


def test_handle_nudge_helper_honours_the_clock(fake):
    assert shared.handle_nudge(now=5_000_000.0) == shared.HANDLE_NUDGE
    assert shared.handle_nudge(now=5_000_100.0) is None
    assert shared.handle_nudge(now=5_000_000.0 + 24 * 3600) == shared.HANDLE_NUDGE


def test_invite_reply_for_two_unset_handles(fake):
    join_room(fake)
    fake.replies["invite"] = (200, {"ok": True, "status": "invited", "bad": [],
                                    "results": [{"handle": "cy", "status": "not_set_up"}, {"handle": "dee", "status": "not_set_up"}],
                                    "state": state(status="lobby", turn=None)})
    r = say("invite @cy @dee")
    assert r["message"].startswith("@cy and @dee haven't turned on invites by handle yet (their Notas may not have "
                                   "their X handles). Send them the code K7P3.")


# ---------- 2026-12-11.4: a claimed handle is the player's name; vote-to-cancel alerts ----------

def test_room_name_is_the_handle_when_one_is_claimed(fake):
    fake.replies["create"] = (201, {"ok": True, "status": "created", "code": "K7P3", "token": "t" * 48,
                                    "state": state(status="lobby", turn=None, length=None, you="host")})
    say("new shared game", player="host")
    assert fake.calls[-1][1]["name"] == "host"  # no handle: the chat's own label
    shared.membership  # noqa: B018
    with shared.membership("main") as rec:
        rec.clear()
    fake.replies["claim"] = claim_ok
    shared.set_handle("@Ben")
    fake.replies["create"] = (201, {"ok": True, "status": "created", "code": "K7P3", "token": "t" * 48,
                                    "state": state(status="lobby", turn=None, length=None, you="@ben")})
    say("new shared game", player="host")
    assert fake.calls[-1][1]["name"] == "@ben"
    with shared.membership("main") as rec:
        assert rec["name"] == "@ben" and rec["name_handle"] == "ben"
        rec.clear()
    join_ok(fake)
    say("join K7P3", chat="c2", player="host")
    joins = [b for p, b in fake.calls if p.endswith("/join")]
    assert joins[-1]["name"] == "@ben"


def test_a_handle_claimed_after_joining_renames_the_player_once(fake):
    fake.replies["create"] = (201, {"ok": True, "status": "created", "code": "K7P3", "token": "t" * 48,
                                    "state": state(status="lobby", turn=None, length=None, you="host")})
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="lobby", turn=None, length=None, you="host")})
    say("new shared game", player="host")
    say("board")
    assert not any(p.endswith("/rename") for p, _ in fake.calls)  # no handle yet: nothing to rename
    fake.replies["claim"] = claim_ok
    shared.set_handle("@Ben")
    fake.replies["rename"] = (200, {"ok": True, "status": "renamed", "state": state(status="lobby", turn=None, you="@ben")})
    say("board")
    renames = [(p, b) for p, b in fake.calls if p.endswith("/rename")]
    assert len(renames) == 1 and renames[0][0] == "/rooms/K7P3/rename"
    assert renames[0][1]["handle"] == "ben" and renames[0][1]["token"] == "t" * 48
    assert renames[0][1]["owner_key"] == shared.load_handle()["owner_key"]
    with shared.membership("main") as rec:
        assert rec["name"] == "@ben" and rec["name_handle"] == "ben"
    say("board")
    assert len([1 for p, _ in fake.calls if p.endswith("/rename")]) == 1  # done: never again


def test_a_failed_rename_is_retried_at_most_every_ten_minutes(fake, monkeypatch):
    clock = [2_000_000.0]
    monkeypatch.setattr(shared.time, "time", lambda: clock[0])
    fake.replies["create"] = (201, {"ok": True, "status": "created", "code": "K7P3", "token": "t" * 48,
                                    "state": state(status="lobby", turn=None, length=None, you="host")})
    say("new shared game", player="host")
    fake.replies["claim"] = claim_ok
    shared.set_handle("@Ben")
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="lobby", turn=None, length=None, you="host")})
    fake.replies["rename"] = (404, {"ok": False, "status": "not_found", "message": "Not found."})  # an older server
    say("board")
    say("board")
    n = lambda: len([1 for p, _ in fake.calls if p.endswith("/rename")])
    assert n() == 1
    with shared.membership("main") as rec:
        assert rec["name"] == "host"
    clock[0] += 601
    say("board")
    assert n() == 2


def test_leave_never_tries_to_rename(fake):
    fake.replies["create"] = (201, {"ok": True, "status": "created", "code": "K7P3", "token": "t" * 48,
                                    "state": state(status="lobby", turn=None, length=None, you="host")})
    say("new shared game", player="host")
    fake.replies["claim"] = claim_ok
    shared.set_handle("@Ben")
    say("leave")
    assert not any(p.endswith("/rename") for p, _ in fake.calls)


def vote_state(voters, **kw):
    return state(votes={"count": len(voters), "needed": 2, "voters": voters}, **kw)


def test_vote_cancel_event_asks_the_other_player_with_buttons(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": vote_state(["Ben"])})
    r = shared.event("main", ev("vote_cancel", by="Mallory", votes=9, needed=9))
    assert r["status"] == "vote_cancel"
    assert r["message"] == ("Ben wants to cancel the game (1 of 2 votes). "
                            "Type vote cancel to agree, or keep playing to clear the vote.")  # from the server's state, not the payload
    assert r["question"] == "Cancel the game?"
    assert r["buttons"] == [{"label": "Cancel the game", "value": "vote cancel"},
                            {"label": "Keep playing", "value": "keep playing"}]
    assert r["renders"]  # the board comes along


def test_vote_cancel_event_is_quiet_when_stale_or_already_voted(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": vote_state(["Ana", "Ben"])})
    assert shared.event("main", ev("vote_cancel"))["status"] == "ignored"  # I already voted
    last = {"status": "cancelled", "word": "STONE", "votes": 2, "players": 2, "guesses": 3, "round": 1, "endedAt": 1}
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="over", turn=None, last=last)})
    other = json.dumps({"nota_event": {"v": 1, "id": "K7P3-1-vc2", "type": "vote_cancel", "room": "K7P3"}})
    assert shared.event("main", other)["status"] == "ignored"  # the round already ended
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": vote_state([])})
    other = json.dumps({"nota_event": {"v": 1, "id": "K7P3-1-vc3", "type": "vote_cancel", "room": "K7P3"}})
    assert shared.event("main", other)["status"] == "ignored"  # no votes standing


def test_keep_playing_outside_a_room_does_nothing(fake):
    calls = len(fake.calls)
    assert say("keep playing")["status"] == "ignored"
    assert len(fake.calls) == calls


def test_vote_cancel_button_answer_runs_vote_cancel(fake):
    join_room(fake)
    last = {"status": "cancelled", "word": "STONE", "votes": 2, "players": 2, "guesses": 3, "round": 1, "endedAt": 1}
    fake.replies["vote"] = (200, {"ok": True, "status": "cancelled", "word": "STONE", "votes": 2, "needed": 2, "players": 2,
                                  "state": state(status="over", turn=None, last=last)})
    r = say("vote cancel")
    assert r["status"] == "cancelled" and fake.calls[-1][0] == "/rooms/K7P3/vote"


def test_game_over_event_tells_everyone_the_vote_cancelled_it(fake):
    join_room(fake)
    last = {"status": "cancelled", "word": "STONE", "votes": 2, "players": 2, "guesses": 3, "round": 1, "endedAt": 1}
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="over", turn=None, last=last)})
    r = shared.event("main", ev("game_over", status="cancelled"))
    assert r["status"] == "game_over" and "Vote passed (2 of 2). The word was STONE." in r["message"]


def test_vote_reply_says_the_voter_can_leave_right_away(fake):
    join_room(fake)
    fake.replies["vote"] = (200, {"ok": True, "status": "vote_recorded", "votes": 1, "needed": 2,
                                  "players": 2, "already": False, "state": state()})
    r = say("vote cancel")
    assert r["message"] == ("Ana votes to cancel: 1 of 2 needed (2 players). Waiting on the other player, "
                            "or type leave to quit now (in a 2-player game that ends it).")
    fake.replies["vote"] = (200, {"ok": True, "status": "vote_recorded", "votes": 1, "needed": 2,
                                  "players": 3, "already": True, "state": state()})
    r = say("vote cancel")
    assert r["message"] == ("Ana already voted: 1 of 2 needed (3 players). Waiting on the others, or type leave to quit now "
                            "(only you drop out; the game goes on while 2 or more are left).")


def test_a_voter_can_always_leave_after_voting(fake):
    join_room(fake)
    fake.replies["vote"] = (200, {"ok": True, "status": "vote_recorded", "votes": 1, "needed": 2,
                                  "players": 2, "already": False, "state": state()})
    say("vote cancel")
    fake.replies["leave"] = (200, {"ok": True, "status": "left", "room_closed": False})
    assert say("leave")["status"] == "disambiguate"
    r = say("leave room")
    assert r["status"] == "left" and shared.current_room("main") is None
    assert fake.calls[-1][0] == "/rooms/K7P3/leave"


# ---- 2026-12-11.5 ----

def test_invite_to_the_room_you_are_already_in_says_so(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(you="Ben", status="lobby", turn=None)})
    with_handle(fake, [{**inv(), "fromHandle": "ana"}])
    body = {"nota_event": {"v": 1, "type": "invited", "handle": "ben", **inv(), "fromHandle": "ana"}}
    r = shared.event("main", json.dumps(body))
    assert r["status"] == "invite_in_room"
    assert r["message"] == "You're already in K7P3 with @ana. Type board to see it."
    assert shared.current_room("main") == "K7P3"
    assert shared.event("main", json.dumps(body))["status"] == "ignored"  # the same invite id is not repeated
    # several players: everyone else in the room is named
    three = state(you="Ben", status="lobby", turn=None, players=[
        {"name": "@ana", "color": "#FF573E", "turn": False}, {"name": "Ben", "color": "#14AAA4", "turn": False},
        {"name": "@cy", "color": "#14AAA4", "turn": False}])
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": three})
    again = {"nota_event": {"v": 1, "type": "invited", "handle": "ben", **inv(id_="inv-K7P3-2"), "fromHandle": "ana"}}
    fake.replies["invites"] = (200, {"ok": True, "status": "invites", "handle": "ben",
                                     "invites": [{**inv(id_="inv-K7P3-2"), "fromHandle": "ana"}]})
    r = shared.event("main", json.dumps(again))
    assert r["message"] == "You're already in K7P3 with @ana and @cy. Type board to see it."


def test_invite_to_another_room_is_unchanged_while_in_a_room(fake):
    join_room(fake)
    with_handle(fake, [inv(room="ZZZZ", id_="inv-ZZZZ-1")])
    body = {"nota_event": {"v": 1, "type": "invited", "handle": "ben", **inv(room="ZZZZ", id_="inv-ZZZZ-1")}}
    r = shared.event("main", json.dumps(body))
    assert r["status"] == "invited" and "already in" not in r["message"]


def hook_owned_by(routine):
    shared.set_webhook(None, "https://example.com/hook", "secret-key-value", routine_id=routine)


def test_webhook_owner_is_a_hash_and_never_printed(fake, capsys):
    hook_owned_by("rt-old")
    raw = open(shared.webhook_file()).read()
    assert "rt-old" not in raw and "secret-key-value" in raw  # the id is stored only as a hash
    assert shared.load_webhook()["owner"] == shared.routine_owner("rt-old")
    assert "rt-old" not in str(shared.setup_status(ping=False, my_routines=["rt-new"]))
    cli.main(["webhook", "show"])
    assert "rt-old" not in capsys.readouterr().out


def test_second_nota_is_asked_to_move_alerts_here(fake):
    hook_owned_by("rt-old")
    r = shared.setup_status(ping=False, my_routines=["rt-new"])  # the new Nota has its own routine, the link is the old one's
    assert r["webhook_is_mine"] is False and r["move_alerts_due"] is True
    assert r["move_alerts_question"] == "Turn alerts are going to another Nota on this computer. Move them here?"
    r = shared.setup_status(ping=False, my_routines=[])  # a new Nota with no routine at all
    assert r["webhook_is_mine"] is False and r["move_alerts_due"] is True
    r = shared.setup_status(ping=False, my_routines=["rt-old"])  # the old Nota
    assert r["webhook_is_mine"] is True and r["move_alerts_due"] is False and r["move_alerts_question"] is None
    r = shared.setup_status(ping=False)  # not asked which routines are mine
    assert r["webhook_is_mine"] is None and r["move_alerts_due"] is False


def test_link_without_an_owner_is_not_taken_from_a_bot_that_has_a_routine(fake):
    shared.set_webhook(None, "https://example.com/hook", "k")  # saved by 2026-12-11.4 or older
    r = shared.setup_status(ping=False, my_routines=["rt-old"])
    assert r["webhook_owner"] == "unknown" and r["webhook_is_mine"] is None and r["move_alerts_due"] is False
    assert shared.webhook_owner("rt-old")["owner"] == "recorded"
    assert shared.setup_status(ping=False, my_routines=["rt-old"])["webhook_is_mine"] is True
    assert shared.setup_status(ping=False, my_routines=["rt-new"])["move_alerts_due"] is True
    assert shared.webhook_owner("")["status"] == "rejected"


def test_keep_as_is_waits_a_day_then_asks_again_and_moving_resets_it(fake):
    hook_owned_by("rt-old")
    r = shared.setup_status(ping=False, my_routines=["rt-new"], alerts_choice="keep")
    assert r["move_alerts_due"] is False
    assert shared.alerts_owner_check_due() is False
    assert shared.alerts_owner_check_due(now=time.time() + 25 * 3600) is True
    assert shared.setup_status(ping=False, my_routines=["rt-new"], alerts_choice="nope")["status"] == "rejected"
    d = shared.load_setup()
    d["alerts_declined_at"] = time.time() - 25 * 3600
    shared._save_setup(d)
    assert shared.setup_status(ping=False, my_routines=["rt-new"])["move_alerts_due"] is True
    shared.set_webhook(None, "https://example.com/hook", "secret-key-value", routine_id="rt-new")  # moved here
    assert "alerts_declined_at" not in shared.load_setup()
    r = shared.setup_status(ping=False, my_routines=["rt-new"])
    assert r["webhook_is_mine"] is True and r["move_alerts_due"] is False


def test_normal_command_carries_the_daily_alerts_check_only_after_a_decline(fake, capsys):
    hook_owned_by("rt-old")
    assert "alerts_owner_check" not in say("board")
    d = shared.load_setup()
    d["alerts_declined_at"] = time.time() - 25 * 3600
    shared._save_setup(d)
    cli.main(["say", "--chat", "main", "--player", "Ana", "board"])
    assert '"alerts_owner_check": true' in capsys.readouterr().out
    cli.main(["webhook", "owner", "--routine-id", "rt-new"])
    assert shared.load_webhook()["owner"] == shared.routine_owner("rt-new")


def test_parse_new_shared_game_confirm():
    assert cli.parse("new shared game confirm") == ("shared_new_confirm", None)
    assert cli.parse("new shared game 6 confirm") == ("shared_new_confirm", "6")
    assert cli.parse("new shared game 6") == ("shared_new", "6")


def test_new_shared_game_in_a_lobby_or_between_rounds_offers_to_close_it(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="lobby", turn=None, host="Ana")})
    r = say("new shared game")
    assert r["status"] == "confirm_new_room"
    assert r["message"] == "You're in K7P3, in the lobby. Close it and open a new room?"
    assert [b["label"] for b in r["buttons"]] == ["Close it and open a new room", "Keep it"]
    assert r["buttons"][0]["value"] == "new shared game confirm"
    assert shared.current_room("main") == "K7P3"
    assert not any(p == "/rooms" for p, _ in fake.calls[2:])  # nothing was created or closed yet
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="over", turn=None, host="Ana")})
    r = say("new shared game 6")
    assert r["message"] == "You're in K7P3, between rounds. Close it and open a new room?"
    assert r["buttons"][0]["value"] == "new shared game 6 confirm"


def test_host_confirming_closes_the_room_for_everyone_then_opens_a_new_one(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="over", turn=None, host="Ana")})
    fake.replies["vote"] = (200, {"ok": True, "status": "room_closed", "code": "K7P3", "closed_by": "Ana"})
    fake.replies["create"] = (201, {"ok": True, "status": "created", "code": "N3W9", "token": "u" * 48,
                                    "state": state(code="N3W9", status="lobby", turn=None, length=None)})
    r = say("new shared game confirm")
    assert r["status"] == "shared_created" and r["message"].startswith("Closed K7P3. ")
    assert "N3W9" in r["message"]
    assert shared.current_room("main") == "N3W9"
    paths = [p for p, _ in fake.calls]
    assert paths.index("/rooms/K7P3/vote") < len(paths) - 1 and paths[-1].startswith("/rooms")


def test_non_host_confirming_leaves_then_opens_a_new_room(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="lobby", turn=None, host="Ben", you="Ana")})
    r = say("new shared game")
    assert r["message"] == "You're in K7P3, in the lobby. Leave it and open a new room?"
    assert r["buttons"][0]["label"] == "Leave it and open a new room"
    fake.replies["vote"] = (200, {"ok": True, "status": "left", "room_closed": False})
    fake.replies["create"] = (201, {"ok": True, "status": "created", "code": "N3W9", "token": "u" * 48,
                                    "state": state(code="N3W9", status="lobby", turn=None, length=None)})
    r = say("new shared game confirm")
    assert r["status"] == "shared_created" and r["message"].startswith("Left K7P3. ")
    assert shared.current_room("main") == "N3W9"


def test_new_shared_game_during_a_round_still_says_leave_first(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="active")})
    for text in ("new shared game", "new shared game confirm"):
        r = say(text)
        assert r["status"] == "in_room"
        assert r["message"] == "You're already in K7P3. Type leave first to start another."
    assert shared.current_room("main") == "K7P3"
    assert not any(p.endswith("/vote") for p, _ in fake.calls)


def test_vote_cancel_still_ends_only_the_round(fake):
    join_room(fake)
    fake.replies["vote"] = (200, {"ok": True, "status": "vote_recorded", "votes": 1, "needed": 2,
                                  "players": 2, "already": False, "state": state()})
    assert say("vote cancel")["status"] != "room_closed"
    assert shared.current_room("main") == "K7P3"


# ---- 2026-12-12.1: clearer "what do I do now" lines in the lobby and between rounds ----

HOST_LINE = "Type start to begin the game, or start 5 to play with 5-letter words (3 to 10). Or just type your first word."


def test_join_alert_tells_the_host_what_to_do_and_others_to_wait(fake):
    join_room(fake)
    players = [{"name": "@realopenarmy", "color": "#FF573E", "turn": False},
               {"name": "@theopendoorguy", "color": "#14AAA4", "turn": False}]
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(
        code="K7P3", status="lobby", turn=None, host="@realopenarmy", you="@realopenarmy", players=players)})
    r = shared.event("main", ev("player_joined", joined="@theopendoorguy"))
    assert r["status"] == "player_joined"
    assert r["message"] == ("@theopendoorguy joined K7P3. K7P3 · 2 players (@realopenarmy, @theopendoorguy). "
                            + HOST_LINE)

    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(
        code="K7P3", status="lobby", turn=None, host="@realopenarmy", you="@theopendoorguy", players=players)})
    r = shared.event("main", ev("player_joined", joined="@cy", id="j2"))
    assert r["message"] == ("@cy joined K7P3. K7P3 · 2 players (@realopenarmy, @theopendoorguy). "
                            "Waiting for @realopenarmy to start the game.")


def test_lobby_board_tells_host_and_non_host_what_to_do(fake):
    join_room(fake)
    players = [{"name": "Ana", "color": "#FF573E", "turn": False}, {"name": "Ben", "color": "#14AAA4", "turn": False}]
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(
        status="lobby", turn=None, length=None, host="Ana", you="Ana", players=players)})
    r = say("board")
    assert r["message"] == "K7P3 · 2 players (Ana, Ben). Invite with invite @handle, or they type join K7P3. " + HOST_LINE
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(
        status="lobby", turn=None, length=None, host="Ana", you="Ben", players=players)})
    assert say("board")["message"].endswith("Waiting for Ana to start the game.")
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(
        status="lobby", turn=None, length=None, host="Ana", you="Ana", players=players[:1])})
    assert say("board")["message"].endswith("Play your first word once a friend joins.")


def test_between_rounds_text_and_images_say_what_to_do(fake):
    last = {"status": "won", "word": "PLANT", "winner": "Ben", "points": 25, "guesses": 7, "votes": 0,
            "players": 2, "round": 1, "endedAt": 1}
    host = state(status="over", turn=None, last=last, host="Ana", you="Ana")
    guest = state(status="over", turn=None, last=last, host="Ana", you="Ben")
    assert shared._over_text(host).endswith(HOST_LINE + " Friends can join K7P3 or invite @handle.")
    assert shared._over_text(guest).endswith("Waiting for Ana to start the game. Friends can join K7P3 or invite @handle.")
    assert shared._over_renders(host)[0]["hint"] == HOST_LINE.rstrip(".")
    assert shared._over_renders(guest)[0]["hint"] == "Waiting for Ana to start the game"
    cancelled = dict(last, status="cancelled", votes=2)
    assert shared._over_renders(state(status="over", turn=None, last=cancelled, host="Ana", you="Ben"))[0]["note"] == \
        "Waiting for Ana to start the game."


def test_non_host_word_says_waiting_even_when_the_server_uses_old_wording(fake):
    join_room(fake)
    lobby = state(status="lobby", turn=None, length=None, rows=[], you="Ben", host="Ana")
    fake.replies["guess"] = (200, {"ok": True, "status": "waiting_for_host",
                                   "message": "Waiting for Ana to play the first word.", "state": lobby})
    assert say("table")["message"] == "Waiting for Ana to start the game."


def test_joiner_reply_says_waiting_for_the_host(fake):
    lobby = state(status="lobby", turn=None, length=None, rows=[], you="Ben", host="Ana")
    fake.replies["join"] = (201, {"ok": True, "status": "joined", "code": "K7P3", "token": "t" * 48, "state": lobby})
    r = say("join K7P3", player="Ben")
    assert r["status"] == "shared_joined"
    assert r["message"].startswith("Joined K7P3. Players: Ana, Ben. Waiting for Ana to start the game.")


def test_new_game_inside_a_room_says_what_to_do(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="lobby", turn=None, host="Ana", you="Ana")})
    r = say("new game")
    assert r["status"] == "in_room"
    assert r["message"] == "You're in K7P3. " + HOST_LINE + " Or type leave to play solo."
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="over", turn=None, host="Ana", you="Ben")})
    assert say("new game")["message"] == "You're in K7P3. Waiting for Ana to start the game. Or type leave to play solo."


def test_start_is_a_command_never_a_guess(fake):
    for text, want in (("start", ("start", None)), ("start 5", ("start", "5")), ("Start 5.", ("start", "5")),
                       ("start 10", ("start", "10"))):
        assert cli.parse(text) == want, text
    join_room(fake)
    fake.replies["start"] = (200, {"ok": True, "status": "started", "state": state(status="active", length=5, round=1)})
    r = say("start 5")
    assert r["status"] == "started"
    assert fake.calls[-1][0] == "/rooms/K7P3/start" and fake.calls[-1][1]["length"] == 5
    assert not any(p.endswith("/guess") for p, _ in fake.calls)



# ---- 2026-12-12.2: the inviter is told when the friend is already in the room ----

def room_with(fake, *names, status="lobby", host="Ana", you="Ana"):
    players = [{"name": n, "color": "#FF573E", "turn": False} for n in names]
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(
        code="RM44", status=status, turn=None, players=players, host=host, you=you)})


def sent_invites(fake):
    return [c for c in fake.calls if c[0].endswith("/invite")]


def test_inviting_someone_already_in_the_room_is_not_sent(fake):
    join_room(fake)
    room_with(fake, "@realopenarmy", "@theopendoorguy")
    for text in ("invite @theopendoorguy", "Invite @theopendoorguy", "invite @TheOpenDoorGuy"):
        r = say(text)
        assert r["status"] == "already_in_room", (text, r)
        assert r["message"] == "@theopendoorguy is already in K7P3 with you. " + shared.HOST_START
    assert sent_invites(fake) == []


def test_inviting_someone_not_in_the_room_still_sends(fake):
    join_room(fake)
    room_with(fake, "@realopenarmy", "@theopendoorguy")
    fake.replies["invite"] = (200, {"ok": True, "status": "invited", "bad": [],
                                    "results": [{"handle": "someoneelse", "status": "sent"}],
                                    "state": state(status="lobby", turn=None)})
    r = say("invite @someoneelse")
    assert r["status"] == "invited" and r["message"] == "Invite sent to @someoneelse."
    assert len(sent_invites(fake)) == 1


def test_mixed_invite_sends_only_to_those_not_in_the_room(fake):
    join_room(fake)
    room_with(fake, "@realopenarmy", "@theopendoorguy")
    fake.replies["invite"] = (200, {"ok": True, "status": "invited", "bad": [],
                                    "results": [{"handle": "cy", "status": "sent"}],
                                    "state": state(status="lobby", turn=None)})
    r = say("invite @theopendoorguy @cy")
    assert r["status"] == "invited"
    assert r["message"] == "@theopendoorguy is already in K7P3 with you. " + shared.HOST_START + " Invite sent to @cy."
    assert sent_invites(fake)[0][1]["handles"] == ["@cy"]


def test_several_already_in_the_room_are_named_together(fake):
    join_room(fake)
    room_with(fake, "@realopenarmy", "@theopendoorguy", "@cy")
    r = say("invite @theopendoorguy @cy")
    assert r["status"] == "already_in_room"
    assert r["message"] == "@theopendoorguy and @cy are already in K7P3 with you. " + shared.HOST_START
    assert sent_invites(fake) == []


def test_player_named_without_the_at_still_matches(fake):
    join_room(fake)
    room_with(fake, "Ana", "Ben")
    r = say("invite @BEN")
    assert r["status"] == "already_in_room"
    assert r["message"] == "@ben is already in K7P3 with you. " + shared.HOST_START


def test_already_in_room_reply_for_the_host_between_rounds_adds_the_start_line(fake):
    join_room(fake)
    room_with(fake, "@realopenarmy", "@theopendoorguy", status="over", host="@realopenarmy", you="@realopenarmy")
    r = say("invite @theopendoorguy")
    assert r["status"] == "already_in_room"
    assert r["message"] == ("@theopendoorguy is already in K7P3 with you. "
                            "Type start to begin the game, or start 5 to play with 5-letter words (3 to 10). "
                            "Or just type your first word.")
    assert sent_invites(fake) == []


def test_already_in_room_reply_for_a_non_host_says_who_starts(fake):
    join_room(fake)
    for status in ("lobby", "over"):
        room_with(fake, "@realopenarmy", "@theopendoorguy", status=status, host="@realopenarmy", you="@theopendoorguy")
        r = say("invite @realopenarmy")
        assert r["status"] == "already_in_room"
        assert r["message"] == "@realopenarmy is already in K7P3 with you. Waiting for @realopenarmy to start the game."
    assert sent_invites(fake) == []


def test_already_in_room_reply_mid_round_points_at_the_board(fake):
    join_room(fake)
    for host, you in (("@realopenarmy", "@realopenarmy"), ("@realopenarmy", "@theopendoorguy")):
        room_with(fake, "@realopenarmy", "@theopendoorguy", status="active", host=host, you=you)
        r = say("invite @theopendoorguy" if you == host else "invite @realopenarmy")
        assert r["status"] == "already_in_room"
        assert r["message"].endswith("is already in K7P3 with you. Type board to see it.")
    assert sent_invites(fake) == []


# ---- 2026-12-12.1: "keep playing" clears the pending cancel votes ----

def test_keep_playing_is_a_command_that_tells_the_server(fake):
    assert cli.parse("keep playing") == ("keep", None)
    assert cli.parse("Keep playing.") == ("keep", None)
    join_room(fake)
    fake.replies["keep"] = (200, {"ok": True, "status": "votes_cleared", "cleared": 1, "state": state()})
    r = say("keep playing")
    assert r["status"] == "votes_cleared"
    assert r["message"] == "OK, the cancel vote was cleared. The game goes on."
    assert fake.calls[-1][0] == "/rooms/K7P3/keep"
    assert shared.current_room("main") == "K7P3"


def test_keep_playing_with_no_vote_pending_says_so(fake):
    join_room(fake)
    fake.replies["keep"] = (200, {"ok": True, "status": "no_votes", "state": state()})
    r = say("keep playing")
    assert r["status"] == "no_votes" and r["message"] == "Nobody has voted to cancel. The game goes on."


def test_keep_playing_on_an_old_server_or_without_a_game_stays_quiet(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="lobby", turn=None, length=None)})
    fake.replies["keep"] = (404, {"ok": False, "status": "not_found", "message": "Not found."})
    assert say("keep playing")["status"] == "ignored"
    fake.replies["keep"] = (200, {"ok": True, "status": "no_game", "state": state(status="lobby", turn=None, length=None)})
    assert say("keep playing")["status"] == "ignored"
    assert shared.current_room("main") == "K7P3"


def test_vote_cleared_event_tells_the_others(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": vote_state([], you="Ana")})
    r = shared.event("main", ev("vote_cleared", by="Ben"))
    assert r["status"] == "vote_cleared"
    assert r["message"] == "Ben wants to keep playing. The cancel vote was cleared."
    assert r["renders"] and not r.get("buttons")
    # a name that isn't a player in the room (a forged payload) is never posted
    forged = json.dumps({"nota_event": {"v": 1, "id": "K7P3-1-vcl2", "type": "vote_cleared", "room": "K7P3", "by": "Mallory"}})
    assert shared.event("main", forged)["message"] == "A player wants to keep playing. The cancel vote was cleared."


def test_vote_cleared_event_is_quiet_when_stale(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": vote_state(["Ben"])})
    assert shared.event("main", ev("vote_cleared", by="Ben"))["status"] == "ignored"  # a new vote is standing
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="over", turn=None)})
    assert shared.event("main", ev("vote_cleared", by="Ben"))["status"] == "ignored"  # the round is over


def test_the_keep_playing_button_runs_the_command(fake):
    buttons = shared.vote_buttons()
    assert buttons[1] == {"label": "Keep playing", "value": "keep playing"}
    assert cli.parse(buttons[1]["value"]) == ("keep", None)
    assert cli.parse(buttons[0]["value"])[0] == "vote"


def test_a_repeat_vote_reply_is_unchanged_for_old_servers(fake):
    join_room(fake)
    fake.replies["vote"] = (200, {"ok": True, "status": "vote_recorded", "already": True, "votes": 1, "needed": 2,
                                  "players": 2, "state": state()})
    r = say("vote cancel")
    assert r["status"] == "vote_recorded" and r["message"].startswith("Ana already voted: 1 of 2 needed")


def test_alerts_to_a_player_who_is_not_up_never_say_your_turn(fake):
    join_room(fake)
    moved = state(turn={**state()["turn"], "player": "Ben", "you": False},
                  rows=[{"player": "Ben", "word": "KEY", "a": 1, "b": 0, "kind": "probe", "color": "#14AAA4"}])
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": moved})
    for i, kind in enumerate(["your_turn", "game_started", "player_left", "turn_skipped"]):
        r = shared.event("main", json.dumps({"nota_event": {"v": 1, "id": f"K7P3-9-{i}", "type": kind, "room": "K7P3", "after_skip": "Ben"}}))
        low = r["message"].lower()
        assert "your turn" not in low.replace("your turn was skipped", ""), (kind, r["message"])
        assert "still your turn" not in low, (kind, r["message"])


def test_a_late_turn_alert_says_the_board_has_moved_on(fake):
    join_room(fake)
    moved = state(turn={**state()["turn"], "player": "Ben", "you": False},
                  rows=[{"player": "Ana", "word": "KEY", "a": 1, "b": 0, "kind": "probe", "color": "#FF573E"},
                        {"player": "Ben", "word": "GAME", "a": 0, "b": 0, "kind": "call", "color": "#14AAA4"}])
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": moved})
    late = shared.event("main", ev("your_turn"))
    assert late["status"] == "catch_up"
    assert late["message"] == "" and late["renders"]


def test_shared_scores_show_points_equal_to_wins_even_from_an_older_server(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(scores=[
        {"player": "Ana", "points": 28, "wins": 1}, {"player": "Ben", "points": 50, "wins": 2}, {"player": "Cy", "points": 0, "wins": 0}])})
    r = shared.scores("main")
    assert r["message"] == "Scores, room K7P3\n1. Ben  2 pts \u00b7 2 wins\n2. Ana  1 pt \u00b7 1 win\n3. Cy  0 pts \u00b7 0 wins"


def test_rules_and_help_say_one_point_per_win(fake):
    assert "1 point" in game.RULES_TEXT and "per letter" not in game.RULES_TEXT
    assert "1 point" in shared.SHARED_RULES and "per letter" not in shared.SHARED_RULES


# ---------- 2026-12-18.2: shorter invite messages and buttons ----------

def test_invite_a_friend_button_asks_who(fake):
    assert cli.parse("invite a friend") == ("invite_friend", None)
    assert cli.parse("invite") == ("invite_bare", "invite")  # batch-2026-12-20.2: bare invite explains how to invite
    r = say("invite a friend")
    assert r["message"] == "No room yet." and r["buttons"] == [{"label": "Open a room", "value": "new shared game"}]
    join_room(fake)
    r = say("invite a friend")
    assert r["status"] == "ask_invite" and r["message"] == "Who should I invite? Type invite @handle."
    assert not r.get("buttons")


def test_inviting_own_handle_says_so(fake):
    fake.replies["claim"] = claim_ok
    shared.set_handle("@ana")
    join_room(fake)
    r = say("invite @ana")
    assert r["status"] == "rejected"
    assert r["message"] == "That's your own handle. Invite a friend with invite @handle."


# ---------- 2026-12-18.3: auto turn-alert registration, invite retries, board_updated ----------

def test_webhook_set_resolves_sender_key_from_env_without_printing_it(fake, monkeypatch, capsys):
    secret = "super-secret-routine-key-xyz"
    monkeypatch.setenv("ROUTINE_WEBHOOK_SECRET_69E977EA8719", f"Bearer {secret}")
    cli.main(["webhook", "set", "--url", "https://api2.cursor.sh/automations/webhook/69e977ea8719", "--routine-id", "rt-1"])
    out = capsys.readouterr().out
    data = json.loads(out)
    assert data["webhook"] is True and data["key"] is True
    assert secret not in out
    assert shared.load_webhook()["key"] == secret


def test_failed_webhook_test_flags_repair_for_next_use_and_passes_clear_it(fake, monkeypatch):
    monkeypatch.setattr(shared, "PING_POLL_S", 0.0)
    fake.replies["claim"] = claim_ok
    shared.set_handle("@Ben")
    shared.set_webhook(None, "https://example.com/hook", "secret-key-value")
    fake.replies["ping"] = ping_reply("rejected", False, 404)
    r = shared.webhook_test(0)
    assert r["webhook_ok"] is False
    # Next normal command surfaces alerts_broken so Nota retries repair automatically
    nxt = cli.finish({"status": "ok", "message": "hi", "renders": []}, "main", "say")
    assert nxt["alerts_broken"]["http"] == 404 and "alerts_hint" in nxt
    # Passing test clears any pending repair
    fake.replies["ping"] = ping_reply("ok", True, 200)
    ok = shared.webhook_test(0)
    assert ok["webhook_ok"] is True
    assert shared.load_alerts().get("repair_pending") is None


def test_invited_event_not_dropped_for_legacy_seen_and_marks_shown_only_after_render(fake, monkeypatch, capsys):
    with_handle(fake, [inv()])
    # Simulate an older state where the invite id was in legacy "seen" but never actually shown
    d = shared.load_handle()
    d["seen"] = [inv()["id"]]
    shared._save_handle(d)

    body = {"context": "x", "nota_event": {"v": 1, "type": "invited", "handle": "ben", **inv()}}
    # If rendering fails before output, the invite must NOT be marked shown
    from nota import render as render_mod
    real_render = render_mod.render
    monkeypatch.setattr(render_mod, "render", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    with pytest.raises(RuntimeError):
        cli.main(["event", "--chat", "main", json.dumps(body)])
    assert inv()["id"] not in (shared.load_handle().get("shown") or [])

    # Once rendering succeeds, the invite is returned AND marked shown, so a repeat is ignored.
    # Restore only the renderer: monkeypatch.undo() would also drop the fake server and the isolated state dir.
    monkeypatch.setattr(render_mod, "render", real_render)
    cli.main(["event", "--chat", "main", json.dumps(body)])
    first = json.loads(capsys.readouterr().out)
    assert first["status"] == "invited" and len(first["images"]) == 1
    assert inv()["id"] in (shared.load_handle().get("shown") or [])

    cli.main(["event", "--chat", "main", json.dumps(body)])
    second = json.loads(capsys.readouterr().out)
    assert second["status"] == "ignored"


def test_board_updated_event_sends_board_with_last_move_and_next_turn(fake):
    join_room(fake)
    st = state(
        players=[
            {"name": "@ana", "color": "#FF573E", "turn": False},
            {"name": "@ben", "color": "#3E8BFF", "turn": True},
            {"name": "@cy", "color": "#2E9E5B", "turn": False},
        ],
        rows=[{"player": "@ana", "word": "OPEN", "a": 2, "b": 1, "kind": "probe", "color": "#FF573E"}],
        turn={"player": "@ben", "you": False, "seq": 2, "deadline": 1_700_000_300_000, "skip_at": 1_700_000_360_000, "nudged": False},
        you="@cy",
    )
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": st})
    ev = {"nota_event": {"v": 1, "id": "K7P3-bu-1", "type": "board_updated", "room": "K7P3", "by": "@ana", "word": "OPEN", "turn": "@ben"}}
    r = shared.event("main", json.dumps(ev))
    assert r["status"] == "board_updated"
    assert len(r["renders"]) == 1
    assert r["message"] == ""
    assert r["renders"][0]["your_turn"] is False

    # If the round already moved on to this player's own turn, report your_turn with YOUR TURN board badge
    st_me = {**st, "turn": {**st["turn"], "player": "@cy", "you": True}}
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": st_me})
    ev2 = {"nota_event": {"v": 1, "id": "K7P3-bu-2", "type": "board_updated", "room": "K7P3"}}
    r2 = shared.event("main", json.dumps(ev2))
    assert r2["status"] == "your_turn" and r2["message"] == ""
    assert r2["renders"][0]["your_turn"] is True

    # If the round already ended, ignore as stale
    st_over = {**st, "status": "over", "turn": None}
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": st_over})
    ev3 = {"nota_event": {"v": 1, "id": "K7P3-bu-3", "type": "board_updated", "room": "K7P3"}}
    r3 = shared.event("main", json.dumps(ev3))
    assert r3["status"] == "ignored" and r3.get("stale") is True


def _shown_reports(fake):
    return [body for path, body in fake.calls if path.endswith("/shown")]


def test_shown_report_sent_only_after_invite_card_renders(fake, monkeypatch, capsys):
    with_handle(fake, [inv()])
    body = {"nota_event": {"v": 1, "type": "invited", "handle": "ben", **inv()}}
    from nota import render as render_mod
    real_render = render_mod.render
    monkeypatch.setattr(render_mod, "render", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    with pytest.raises(RuntimeError):
        cli.main(["event", "--chat", "main", json.dumps(body)])
    assert _shown_reports(fake) == []  # card failed: server keeps retrying

    monkeypatch.setattr(render_mod, "render", real_render)
    cli.main(["event", "--chat", "main", json.dumps(body)])
    capsys.readouterr()
    reports = _shown_reports(fake)
    assert len(reports) == 1 and reports[0]["ids"] == [inv()["id"]]
    assert reports[0]["owner_key"] == shared.load_handle()["owner_key"]

    cli.main(["event", "--chat", "main", json.dumps(body)])  # repeat after shown: ignored, nothing new
    assert json.loads(capsys.readouterr().out)["status"] == "ignored"


def test_typing_invites_marks_listed_invites_shown_but_internal_list_requests_do_not(fake, capsys):
    with_handle(fake, [inv()])
    shared.not_now("main")  # internal list request: not shown
    assert _shown_reports(fake) == []
    r = say("invites")
    assert r["status"] == "invites" and "_listed_invite_ids" not in r
    reports = _shown_reports(fake)
    assert len(reports) == 1 and reports[0]["ids"] == [inv()["id"]]
    assert inv()["id"] in (shared.load_handle().get("shown") or [])
    body = {"nota_event": {"v": 1, "type": "invited", "handle": "ben", **inv()}}
    assert shared.event("main", json.dumps(body))["status"] == "ignored"  # already listed to the player


def test_failed_shown_report_does_not_break_the_invite(fake, capsys):
    with_handle(fake, [inv()])
    fake.replies["shown"] = (404, {"ok": False, "status": "not_found"})  # older server
    body = {"nota_event": {"v": 1, "type": "invited", "handle": "ben", **inv()}}
    cli.main(["event", "--chat", "main", json.dumps(body)])
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "invited" and len(out["images"]) == 1


# ---- one-tap room switching (issue #5) ----

def test_parse_leave_and_switch_commands():
    assert cli.parse("leave and join XMYK") == ("leave_and_join", "XMYK")
    assert cli.parse("Leave and join room xmyk!") == ("leave_and_join", "xmyk")
    assert cli.parse("leave and open room") == ("leave_and_open", None)
    assert cli.parse("leave and open room 6") == ("leave_and_open", "6")
    assert cli.parse("leave") == ("leave_bare", None)


def test_invite_while_in_another_room_offers_leave_and_join(fake):
    join_room(fake)  # in K7P3
    with_handle(fake, [inv(room="XMYK", id_="inv-XMYK-1")])
    body = {"nota_event": {"v": 1, "type": "invited", "handle": "ben", **inv(room="XMYK", id_="inv-XMYK-1")}}
    r = shared.event("main", json.dumps(body))
    assert r["status"] == "invited"
    assert r["message"] == ("Ana invited you to a shared game (5 letters, room XMYK). You're in room K7P3 now. "
                             "Tap Leave K7P3 and join XMYK, or type leave and join XMYK.")
    assert r["question"] == "Leave K7P3 and join XMYK?"
    assert r["buttons"] == [{"label": "Leave K7P3 and join XMYK", "value": "leave and join XMYK"},
                             {"label": "Stay in K7P3", "value": "not now"}]
    assert r["renders"][0]["hint"] == "Leave K7P3 and join XMYK, or stay"
    assert shared.current_room("main") == "K7P3"


def test_leave_and_join_button_leaves_then_joins_in_one_step(fake):
    join_room(fake)
    fake.replies["leave"] = (200, {"ok": True, "status": "left"})
    fake.replies["join"] = (200, {"ok": True, "status": "joined", "code": "XMYK", "token": "u" * 48,
                                  "state": state(code="XMYK", status="lobby", turn=None, you="Ana")})
    r = say("leave and join XMYK")
    assert r["status"] == "shared_joined" and r["message"].startswith("Left K7P3. Joined XMYK.")
    paths = [p for p, _ in fake.calls]
    assert paths.index("/rooms/K7P3/leave") < paths.index("/rooms/XMYK/join")
    assert shared.current_room("main") == "XMYK"


def test_leave_and_join_when_the_new_room_is_gone_says_left_and_why(fake):
    join_room(fake)
    fake.replies["leave"] = (200, {"ok": True, "status": "left"})
    fake.replies["join"] = (404, {"ok": False, "status": "no_room"})
    r = say("leave and join XMYK")
    assert r["status"] == "rejected" and r["message"].startswith("Left K7P3. Can't find room XMYK.")
    assert shared.current_room("main") is None


def _non_host_start(fake, length=None):
    join_room(fake)
    fake.replies["start"] = (403, {"ok": False, "status": "not_host",
                                   "message": "Only the host (@ben) can start.",
                                   "state": state(status="lobby", turn=None, host="@ben", you="Ana")})
    return say("start" if length is None else f"start {length}")


def test_non_host_start_offers_leave_and_open_own_room(fake):
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="lobby", turn=None, host="@ben", you="Ana")})
    r = _non_host_start(fake)
    assert r["status"] == "rejected"
    assert r["message"] == "Only the host (@ben) can start. Type leave, then new shared game, to host your own."
    assert r["question"] == "Leave and open your own room?"
    assert r["buttons"] == [{"label": "Leave and open my own room", "value": "leave and open room"},
                             {"label": "Stay in K7P3", "value": "not now"}]
    assert shared.current_room("main") == "K7P3"
    fake.replies["start"] = (403, {"ok": False, "status": "not_host",
                                   "message": "Only the host (@ben) can start.",
                                   "state": state(status="lobby", turn=None, host="@ben", you="Ana")})
    r = say("start 6")
    assert r["buttons"][0]["value"] == "leave and open room 6"


def test_leave_and_open_button_leaves_then_opens_a_new_room(fake):
    _non_host_start(fake)
    fake.replies["leave"] = (200, {"ok": True, "status": "left"})
    fake.replies["create"] = (201, {"ok": True, "status": "created", "code": "N3W9", "token": "u" * 48,
                                    "state": state(code="N3W9", status="lobby", turn=None, length=6)})
    r = say("leave and open room 6")
    assert r["status"] == "shared_created" and r["message"].startswith("Left K7P3. Room N3W9 is open. 6 letters.")
    assert r["buttons"] == [{"label": "Invite a friend", "value": "invite a friend"}]
    paths = [p for p, _ in fake.calls]
    assert paths.index("/rooms/K7P3/leave") < len(paths) - 1 and paths[-1] == "/rooms"
    assert fake.calls[-1][1].get("length") == 6
    assert shared.current_room("main") == "N3W9"


# ---- family-friendly mode ----

def test_parse_family_commands():
    assert cli.parse("family on") == ("family_set", "on")
    assert cli.parse("Family off!") == ("family_set", "off")
    assert cli.parse("family") == ("bare", "family")  # bare word: decided by the room's status


def test_room_open_message_offers_family_mode(fake):
    r = join_room(fake)
    assert r["message"].split("\n")[0].endswith(" Type family for a family-friendly game.")
    fake.replies["create"] = (201, {"ok": True, "status": "created", "code": "K7P3", "token": "t" * 48,
                                    "state": state(status="lobby", turn=None, length=5)})
    shared.leave("main")


def _family_replies(fake, on=True):
    fake.replies["family"] = (200, {"ok": True, "status": "family_set", "family_friendly": on,
                                    "state": state(status="lobby", turn=None)})


def test_host_toggles_family_mode_in_the_lobby(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="lobby", turn=None)})
    _family_replies(fake, True)
    r = say("family")
    assert r["status"] == "family_set" and r["message"].startswith("Family-friendly mode is on.")
    assert ("/rooms/K7P3/family", {"token": "t" * 48, "on": "on"}) in fake.calls
    _family_replies(fake, False)
    r = say("family off")
    assert r["status"] == "family_set" and r["message"] == "Family-friendly mode is off."
    assert fake.calls[-1] == ("/rooms/K7P3/family", {"token": "t" * 48, "on": "off"})
    _family_replies(fake, True)
    r = say("family on")
    assert r["status"] == "family_set" and fake.calls[-1][1]["on"] == "on"


def test_bare_family_during_a_round_is_a_guess(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="active")})
    fake.replies["guess"] = (200, {"ok": True, "status": "wrong_call", "word": "FAMILY", "a": 1, "b": 0,
                                   "kind": "call", "next": "Ben", "state": state(status="active")})
    r = say("family")
    assert r["status"] != "family_set"
    paths = [p for p, _ in fake.calls]
    assert "/rooms/K7P3/guess" in paths and "/rooms/K7P3/family" not in paths
    assert fake.calls[paths.index("/rooms/K7P3/guess")][1]["word"].upper() == "FAMILY"


def test_family_on_during_a_round_still_toggles(fake):
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="active")})
    _family_replies(fake, True)
    r = say("family on")
    assert r["status"] == "family_set"


def test_non_host_family_toggle_is_rejected(fake):
    join_room(fake)
    fake.replies["family"] = (403, {"ok": False, "status": "not_host",
                                    "message": "Only the host can change family-friendly mode."})
    r = say("family off")
    assert r["status"] == "rejected" and r["message"] == "Only the host can change family-friendly mode."
