"""Shared-game client: routing, solo safety, webhook config and event handling (server faked)."""
import json
import os
import stat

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
    monkeypatch.setattr(shared, "call", f)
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
    assert cli.parse("leave game") == ("leave", None)
    assert cli.parse("shared")[0] == "bare"  # a lone word stays a word


def test_solo_start_and_leave_are_still_words(fake):
    cli.run("new", "main", "Ana", secret="START")
    r = say("start")
    assert r["status"] == "won" and r["word"] == "START"
    cli.run("new", "main", "Ana", secret="PLANT")
    r = say("leave")
    assert r["status"] in ("probed", "wrong_call")
    assert fake.calls == []  # never touched the server


def test_create_saves_membership_and_routes_words(fake):
    r = join_room(fake)
    assert r["status"] == "shared_created" and "join K7P3" in r["message"]
    assert shared.current_room("main") == "K7P3"
    fake.replies["guess"] = (200, {"ok": True, "status": "not_your_turn", "turn": "Ben",
                                   "state": state(turn={**state()["turn"], "player": "Ben", "you": False})})
    r = say("cat")
    assert r["status"] == "not_your_turn" and "It's Ben's" in r["message"] and r["images"] == []
    assert fake.calls[-1][0] == "/rooms/K7P3/guess" and fake.calls[-1][1]["word"] == "cat"


def test_solo_state_untouched_while_in_room(fake):
    cli.run("new", "main", "Ana", secret="PLANT")
    join_room(fake)
    r = say("new game")
    assert r["status"] == "in_room"
    fake.replies["leave"] = (200, {"ok": True, "status": "left"})
    assert say("leave")["status"] == "left"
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


def test_bare_word_before_start_is_quiet(fake):
    join_room(fake)
    fake.replies["guess"] = (200, {"ok": True, "status": "no_game", "state": state(status="lobby", turn=None)})
    assert say("table")["status"] == "ignored"
    assert say("lol")["status"] == "ignored"


def test_server_down_is_a_snag_not_a_crash(fake):
    join_room(fake)

    def boom(body):
        raise shared.ServerError("down")
    fake.replies["guess"] = boom
    r = say("ant")
    assert r["status"] == "error" and "snag" in r["message"]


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
    r = shared.event("main", ev("your_turn"))
    assert r["status"] == "your_turn" and "Your turn, Ana" in r["message"] and r["renders"]
    assert fake.calls[-1][0] == "/rooms/K7P3/state"
    assert shared.event("main", ev("your_turn"))["status"] == "ignored"  # same id again


def test_event_stale_or_foreign_is_ignored(fake):
    assert shared.event("main", ev("your_turn"))["status"] == "ignored"  # not in a room
    join_room(fake)
    fake.replies["state"] = (200, {"ok": True, "status": "state",
                                   "state": state(turn={**state()["turn"], "player": "Ben", "you": False})})
    assert shared.event("main", ev("your_turn"))["status"] == "ignored"  # no longer my turn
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
    assert "Ben called it: PLANT! +25" in r["message"] and "Mallory" not in r["message"]
    assert "Ana types start for another round (or start 5 for a 5-letter word)." in r["message"]
    assert "Friends can join with join K7P3." in r["message"]
    assert r["renders"][0]["kind"] == "winner"


def test_cli_event_output_shape(fake, capsys):
    join_room(fake)
    cli.main(["event", "--chat", "main", ev("one_minute_left")])
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "ignored" and out["message"] == "" and out["images"] == []  # not nudged yet
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(turn={**state()["turn"], "nudged": True})})
    cli.main(["event", "--chat", "main", json.dumps({"nota_event": {"v": 1, "id": "n2", "type": "one_minute_left", "room": "K7P3"}})])
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "one_minute_left" and "1 minute left" in out["message"]


def test_shared_board_renders_players_strip(fake):
    join_room(fake)
    st = state(rows=[{"player": "Ana", "word": "ANT", "a": 3, "b": 0, "kind": "probe", "color": "#FF573E"}])
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": st})
    r = say("board")
    assert r["status"] == "board" and len(r["images"]) == 1 and os.path.exists(r["images"][0])
    assert "Order: Ana \u2192 Ben" in r["message"]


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
                   "Ana types start for another round (or start 5 for a 5-letter word). "
                   "Friends can join with join K7P3.")
    last = {"status": "won", "word": "PLANT", "winner": "Ben", "points": 25, "guesses": 7,
            "votes": 0, "players": 2, "round": 1, "endedAt": 1}
    st = state(status="over", turn=None, last=last, host="Ana", code="K7P3")
    msg = shared._over_text(st)
    assert msg.endswith("Ana types start for another round (or start 5 for a 5-letter word). "
                        "Friends can join with join K7P3.")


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

    fake.replies["start"] = (200, {"ok": True, "status": "started",
                                   "state": state(status="active", length=6, round=2)})
    r = say("start")
    assert r["status"] == "started"
    path, body = fake.calls[-1]
    assert path == "/rooms/K7P3/start" and "length" not in body
