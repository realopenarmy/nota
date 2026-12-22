"""Tests for the 2026-12-20 batch: board-first catch-up, stale webhook dedup, bare close, round-1 banter hint."""
import json

import pytest

from nota import cli, shared

HINT = "Add banter after your guess, like PLANT beat that."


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


def row(player="@ben", word="APPLE", a=1, b=0, kind="call", **kw):
    return {"player": player, "word": word, "a": a, "b": b, "kind": kind, "color": "#14AAA4", **kw}


def turn(player="@ana", you=True, seq=2):
    return {"player": player, "you": you, "seq": seq, "started": 0, "deadline": 75_000, "skip_at": 75_000, "nudged": True}


def join_room(fake, st=None, chat="main", player="@ana"):
    fake.replies["join"] = (200, {"ok": True, "status": "joined", "code": "K7P3", "token": "t" * 48, "state": st or state()})
    return cli.say("join K7P3", chat, player)


def set_state(fake, st):
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": st})


_n = [0]


def ev(type_, **kw):
    _n[0] += 1
    return json.dumps({"nota_event": {"v": 1, "id": f"K7P3-1-{_n[0]}", "type": type_, "room": "K7P3", **kw}})


# ---------- 1. board-first catch-up ----------

def test_catch_up_message_is_empty_without_banter():
    st = state(rows=[row()], turn=turn())
    assert shared._catch_up_message(st) == ""


def test_catch_up_message_carries_only_banter():
    st = state(rows=[row(note="beat that")], turn=turn())
    assert shared._catch_up_message(st) == "@ben: beat that"


def test_catch_up_message_never_uses_the_old_verbose_line():
    for st in (state(rows=[row()], turn=turn()), state(rows=[row(note="hi")], turn=turn()), state()):
        msg = shared._catch_up_message(st)
        assert "calls" not in msg and "Not it" not in msg and "Your turn" not in msg


def test_catch_up_over_and_lobby_keep_their_text():
    last = {"status": "won", "word": "PLANT", "winner": "@ben", "points": 1, "guesses": 3, "players": 3, "round": 1}
    over = state(status="over", turn=None, last=last, rows=[row("@ben", "PLANT", 5, 5)])
    assert shared._catch_up_message(over) == shared._over_text(over)
    lobby = state(status="lobby", turn=None, length=None)
    assert shared._catch_up_message(lobby) == shared._status_text(lobby)


def test_not_your_turn_reply_stays_clean_and_gets_the_board(fake):
    join_room(fake)
    moved = state(rows=[row()], turn=turn("@ben", False, 2))
    set_state(fake, moved)
    fake.replies["guess"] = (200, {"ok": True, "status": "not_your_turn", "turn": "@ben", "state": moved})
    r = cli.say("PLANT", "main", "@ana")
    assert r["status"] == "not_your_turn"
    assert r["message"].startswith("Not your turn, @ana. @ben's")
    assert "calls" not in r["message"] and "Not it" not in r["message"]
    assert "@ben \u00b7" not in r["message"] and "APPLE" not in r["message"]
    assert r["images"]  # the latest board still arrives


def test_missed_board_catch_up_is_just_the_board(fake):
    join_room(fake)
    set_state(fake, state(rows=[row()], turn=turn()))
    r = cli.say("hey, did it start?", "main", "@ana")
    assert r["status"] == "catch_up" and r["images"]
    assert r["message"] == ""


def test_missed_board_catch_up_shows_banter(fake):
    join_room(fake)
    set_state(fake, state(rows=[row(note="beat that")], turn=turn()))
    r = cli.say("hey, did it start?", "main", "@ana")
    assert r["status"] == "catch_up" and r["message"] == "@ben: beat that"


@pytest.mark.parametrize("status,payload", [
    ("rejected", {"message": "Not a word."}),
    ("repeat", {"word": "APPLE", "a": 1, "b": 0, "by": "@ben"}),
])
def test_other_replies_do_not_get_the_last_move_appended(fake, status, payload):
    join_room(fake)
    moved = state(rows=[row()], turn=turn())
    set_state(fake, moved)
    fake.replies["guess"] = (200, {"ok": True, "status": status, **payload, "state": moved})
    r = cli.say("PLANT", "main", "@ana")
    assert r["status"] == status
    assert "calls" not in r["message"] and "Not it" not in r["message"]
    assert "@ben \u00b7" not in r["message"]


# ---------- 2. stale / out-of-order wakes ----------

def test_duplicate_your_turn_for_a_state_already_shown_is_ignored(fake):
    join_room(fake)  # the join saved this exact state as shown
    r = shared.event("main", ev("your_turn"))
    assert r["status"] == "ignored" and r.get("stale") is True and r["message"] == ""
    assert not r["renders"]


def test_your_turn_posts_once_then_repeat_wake_is_ignored(fake):
    join_room(fake)
    st = state(rows=[row(), row("@cy", "PLANT", 0, 0, "call"), row("@ana", "BRAIN", 1, 1)], turn=turn("@ana", True, 5))
    set_state(fake, st)
    first = shared.event("main", ev("your_turn"))
    assert first["status"] == "your_turn" and first["renders"][0]["your_turn"] is True
    assert shared._shown("main") == shared._fingerprint(st)
    again = shared.event("main", ev("your_turn"))
    assert again["status"] == "ignored" and again["stale"] is True


def test_late_your_turn_after_the_turn_passed_has_no_badge(fake):
    join_room(fake)
    st = state(rows=[row(), row("@ana", "BRAIN", 1, 1)], turn=turn("@ben", False, 4))
    set_state(fake, st)
    r = shared.event("main", ev("your_turn"))
    assert r["status"] == "catch_up"
    assert r["renders"][0]["your_turn"] is False
    assert "Your turn" not in r["message"]
    again = shared.event("main", ev("your_turn"))
    assert again["status"] == "ignored" and again["stale"] is True


def test_late_your_turn_after_skip_for_a_waiting_player_is_dropped_quietly(fake):
    join_room(fake)
    set_state(fake, state(rows=[row()], turn=turn("@cy", False, 4)))
    r = shared.event("main", ev("your_turn", after_skip="@ben"))
    assert r["status"] == "ignored" and r["message"] == "" and r["stale"] is True and not r["renders"]


def test_late_your_turn_when_the_round_is_over_shows_game_over_once(fake):
    join_room(fake)
    last = {"status": "won", "word": "PLANT", "winner": "@ben", "points": 1, "guesses": 3, "players": 3, "round": 1}
    over = state(status="over", turn=None, last=last, rows=[row("@ben", "PLANT", 5, 5)], host="@ben")
    set_state(fake, over)
    r = shared.event("main", ev("your_turn"))
    assert r["status"] == "catch_up" and r["message"] == shared._over_text(over)
    assert r["renders"] and all(x.get("kind") != "board" for x in r["renders"])
    assert shared.event("main", ev("your_turn"))["status"] == "ignored"


def test_board_updated_for_a_state_already_shown_is_ignored(fake):
    join_room(fake)
    st = state(rows=[row()], turn=turn("@ben", False, 3), you="@cy")
    set_state(fake, st)
    first = shared.event("main", ev("board_updated"))
    assert first["status"] == "board_updated"
    again = shared.event("main", ev("board_updated"))
    assert again["status"] == "ignored" and again["stale"] is True


def test_board_updated_after_catch_up_is_ignored(fake):
    join_room(fake)
    set_state(fake, state(rows=[row()], turn=turn("@cy", False, 3)))
    assert cli.say("hey, did it start?", "main", "@ana")["status"] == "catch_up"  # the chat saw it by typing
    assert shared.event("main", ev("board_updated"))["status"] == "ignored"


def test_turn_skipped_is_quiet_when_the_round_already_ended(fake):
    join_room(fake)
    last = {"status": "timeout", "word": "ROOM", "winner": None, "points": 0, "guesses": 4, "players": 3, "round": 1}
    set_state(fake, state(status="over", turn=None, last=last, rows=[row()]))
    r = shared.event("main", ev("turn_skipped", skipped="@ana", next="@ben"))
    assert r["status"] == "ignored" and r["stale"] is True and r["message"] == ""


def test_turn_skipped_is_quiet_when_it_is_your_turn_again(fake):
    join_room(fake)
    set_state(fake, state(rows=[row()], turn=turn("@ana", True, 6)))
    r = shared.event("main", ev("turn_skipped", skipped="@ana", next="@ben"))
    assert r["status"] == "ignored" and r["stale"] is True


def test_turn_skipped_is_quiet_when_the_turn_moved_past_next(fake):
    join_room(fake)
    set_state(fake, state(rows=[row()], turn=turn("@cy", False, 6)))
    r = shared.event("main", ev("turn_skipped", skipped="@ana", next="@ben"))
    assert r["status"] == "ignored" and r["stale"] is True


def test_turn_skipped_still_reports_a_live_skip(fake):
    join_room(fake)
    set_state(fake, state(rows=[row()], turn=turn("@ben", False, 4)))
    r = shared.event("main", ev("turn_skipped", skipped="@ana", next="@ben"))
    assert r["status"] == "turn_skipped"
    assert r["message"] == "Time's up. Your turn was skipped. @ben's turn now."


def test_every_board_path_saves_what_the_chat_saw(fake):
    join_room(fake)
    st = state(rows=[row()], turn=turn("@ben", False, 3))
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": st})
    r = cli.say("show board", "main", "@ana")
    assert r["status"] == "board" and r["images"]
    fp = shared._fingerprint(st)
    assert shared._shown("main") == fp


# ---------- 3. bare close ----------

def test_parse_bare_close():
    assert cli.parse("close") == ("close_bare", None)
    assert cli.parse("Close!") == ("close_bare", None)
    assert cli.parse("close room") == ("leave_phrase", None)
    assert cli.parse("guess close") == ("guess", "close")


def test_bare_close_mid_round_asks_with_two_buttons(fake):
    join_room(fake)
    r = cli.say("Close", "main", "@ana")
    assert r["status"] == "disambiguate"
    assert r["question"] == "Did you mean to guess CLOSE, or leave the room?"
    assert r["buttons"] == [{"label": "Guess CLOSE", "value": "guess close"},
                            {"label": "Leave room", "value": "leave room"}]
    assert not any(p.endswith("/guess") or p.endswith("/leave") or p.endswith("/vote") for p, _ in fake.calls)


def test_bare_close_mid_round_works_for_any_board_length(fake):
    for n in (3, 4, 7, 10):
        fake.calls.clear()
        join_room(fake, st=state(length=n))
        r = cli.say("close", "main", "@ana")
        assert r["status"] == "disambiguate", n
        cli.say("leave room", "main", "@ana")


def test_bare_close_alone_in_the_room_offers_close_room(fake):
    solo = state(players=[{"name": "@ana", "color": "#FF573E", "turn": True}])
    join_room(fake, st=solo)
    set_state(fake, solo)
    r = cli.say("close", "main", "@ana")
    assert r["status"] == "disambiguate"
    assert r["question"] == "Did you mean to guess CLOSE, or close the room?"
    assert r["buttons"] == [{"label": "Guess CLOSE", "value": "guess close"},
                            {"label": "Close room", "value": "close room"}]


def test_close_buttons_do_their_jobs(fake):
    join_room(fake)
    fake.replies["guess"] = (200, {"ok": True, "status": "wrong_call", "kind": "call", "word": "CLOSE", "a": 1, "b": 0,
                                   "next": "@ben", "state": state(rows=[row("@ana", "CLOSE")], turn=turn("@ben", False, 2))})
    cli.say("guess close", "main", "@ana")
    assert fake.calls[-1][0].endswith("/guess") and fake.calls[-1][1]["word"] == "close"
    r = cli.say("leave room", "main", "@ana")
    assert r["status"] == "left"


def test_bare_close_in_the_lobby_by_the_host_votes_which_closes_the_room(fake):
    lobby = state(status="lobby", turn=None, length=None)
    join_room(fake, st=lobby)
    set_state(fake, lobby)
    fake.replies["vote"] = (200, {"ok": True, "status": "room_closed", "code": "K7P3", "last": {}, "word": None})
    r = cli.say("close", "main", "@ana")
    assert fake.calls[-1][0].endswith("/vote")
    assert r["status"] == "room_closed"
    assert shared.current_room("main") is None


def test_bare_close_between_rounds_by_a_non_host_leaves(fake):
    last = {"status": "won", "word": "PLANT", "winner": "@ben", "points": 1, "guesses": 3, "players": 3, "round": 1}
    over = state(status="over", turn=None, last=last, host="@ben", you="@ana", rows=[row("@ben", "PLANT", 5, 5)])
    join_room(fake, st=over)
    set_state(fake, over)
    fake.replies["vote"] = (200, {"ok": True, "status": "left", "code": "K7P3"})
    r = cli.say("close", "main", "@ana")
    assert fake.calls[-1][0].endswith("/vote")
    assert r["status"] == "left"


def test_bare_close_outside_a_room_is_a_solo_guess(fake):
    cli.run("new", "solo1", "@ana", secret="PLANT")
    r = cli.say("close", "solo1", "@ana")
    assert r["status"] in ("wrong_call", "probed", "probe", "ok") or r.get("command") in ("bare", "close_bare")
    assert r["status"] != "disambiguate"
    assert "CLOSE" in json.dumps(r).upper()


def test_bare_close_outside_a_room_with_no_game_never_touches_the_server(fake):
    r = cli.say("close", "nobody", "@ana")
    assert r["status"] != "disambiguate"
    assert fake.calls == []


# ---------- 4. round 1 banter hint ----------

def test_start_command_adds_the_hint_on_round_1(fake):
    lobby = state(status="lobby", turn=None, length=None)
    join_room(fake, st=lobby)
    started = state(rows=[], turn=turn("@ana", True, 1))
    set_state(fake, lobby)
    fake.replies["start"] = (200, {"ok": True, "status": "started", "state": started})
    r = cli.say("start", "main", "@ana")
    assert r["status"] == "started"
    assert r["message"].endswith(HINT)
    assert r["message"].count(HINT) == 1


def test_start_command_has_no_hint_on_round_2(fake):
    lobby = state(status="lobby", turn=None, length=None)
    join_room(fake, st=lobby)
    set_state(fake, lobby)
    fake.replies["start"] = (200, {"ok": True, "status": "started", "state": state(round=2, rows=[])})
    r = cli.say("start", "main", "@ana")
    assert r["status"] == "started" and HINT not in r["message"]


def test_host_first_word_adds_the_hint_on_round_1_only(fake):
    lobby = state(status="lobby", turn=None, length=None)
    join_room(fake, st=lobby)
    opened = state(rows=[row("@ana", "CRANE")], turn=turn("@ben", False, 2))
    fake.replies["guess"] = (200, {"ok": True, "status": "wrong_call", "kind": "call", "opened": True, "word": "CRANE",
                                   "a": 1, "b": 0, "next": "@ben", "state": opened})
    r = cli.say("crane", "main", "@ana")
    assert r["message"] == HINT and r["images"]
    r2 = state(round=2, rows=[row("@ana", "CRANE")], turn=turn("@ben", False, 2))
    fake.replies["guess"] = (200, {"ok": True, "status": "wrong_call", "kind": "call", "opened": True, "word": "CRANE",
                                   "a": 1, "b": 0, "next": "@ben", "state": r2})
    r = cli.say("crane", "main", "@ana")
    assert r["message"] == ""


def test_a_normal_mid_round_guess_has_no_hint(fake):
    join_room(fake)
    st = state(rows=[row("@ana", "CRANE"), row("@ben", "PLANT", 3, 1)], turn=turn("@cy", False, 3))
    fake.replies["guess"] = (200, {"ok": True, "status": "wrong_call", "kind": "call", "word": "BRAIN", "a": 1, "b": 0,
                                   "next": "@cy", "state": st})
    r = cli.say("brain", "main", "@ana")
    assert r["message"] == ""


def test_game_started_event_has_no_hint_even_on_round_1(fake):
    join_room(fake, st=state(status="lobby", turn=None, length=None))
    set_state(fake, state(you="@cy", rows=[], turn=turn("@ana", False, 1)))
    r = shared.event("main", ev("game_started"))
    assert r["status"] == "game_started" and HINT not in r["message"]


def test_game_started_event_has_no_hint_on_round_2(fake):
    join_room(fake, st=state(status="lobby", turn=None, length=None))
    set_state(fake, state(round=2, you="@cy", rows=[], turn=turn("@ana", False, 1)))
    r = shared.event("main", ev("game_started"))
    assert r["status"] == "game_started" and HINT not in r["message"]


def test_game_started_after_a_first_word_has_no_hint_and_banter_stays_clean(fake):
    join_room(fake, st=state(status="lobby", turn=None, length=None))
    set_state(fake, state(you="@cy", rows=[row("@ana", "CRANE")], turn=turn("@ben", False, 2)))
    r = shared.event("main", ev("game_started"))
    assert HINT not in r["message"]
    set_state(fake, state(you="@cy", rows=[row("@ana", "CRANE", note="go go")], turn=turn("@ben", False, 3)))
    r = shared.event("main", ev("game_started"))
    assert r["message"] == "5 letters · @ana: go go"


def test_first_turn_player_gets_the_hint_on_your_turn_round_1(fake):
    join_room(fake, st=state(status="lobby", turn=None, length=None))
    set_state(fake, state(rows=[row("@ana", "CRANE")], turn=turn("@ana", True, 2), you="@ana"))
    r = shared.event("main", ev("your_turn"))
    assert r["status"] == "your_turn" and r["message"] == HINT


def test_later_turns_and_round_2_have_no_hint(fake):
    join_room(fake, st=state(status="lobby", turn=None, length=None))
    set_state(fake, state(rows=[row(), row("@cy", "PLANT")], turn=turn("@ana", True, 3)))
    assert shared.event("main", ev("your_turn"))["message"] == HINT  # the first YOUR TURN board: once
    set_state(fake, state(rows=[row(), row("@cy", "PLANT"), row("@ana", "BRAIN")], turn=turn("@ana", True, 5)))
    assert shared.event("main", ev("your_turn"))["message"] == ""
    set_state(fake, state(round=2, rows=[], turn=turn("@ana", True, 1)))
    assert HINT not in shared.event("main", ev("your_turn"))["message"]
