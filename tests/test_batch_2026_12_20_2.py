"""Tests for the 2026-12-20.2 batch: start game in solo, solo leave words, bare invite, in-chat update notice."""
import json

import pytest

from nota import cli, shared, updates
from nota.paths import state_dir
from nota.store import chat_key

NOT_IN_ROOM = "You're not in a room. Type new game or new shared game."
NO_GAME = "No game is running. Type new game or new shared game."
INVITE_HINT = "To invite someone, type invite @handle. To check invites waiting for you, type invites."


def say(text, chat="main", player="Ana", now=None, msg=None):
    return cli.say(text, chat, player, now, msg)


def new_solo(length=5, secret=None, chat="main"):
    return cli.run("new", chat, "Ana", str(length), secret=secret)


def board_line(chat="main"):
    return cli.run("board", chat, None)["message"]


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

    def actions(self):
        return [p.rstrip("/").split("/")[-1] for p, _ in self.calls]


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


def join_room(fake, st=None, chat="main", player="@ana"):
    fake.replies["join"] = (200, {"ok": True, "status": "joined", "code": "K7P3", "token": "t" * 48,
                                  "state": st or state()})
    return cli.say("join K7P3", chat, player)


# ---------- 1. start game outside a room ----------

@pytest.mark.parametrize("text,length", [("start game", None), ("Start game!", None), ("start game 6", 6),
                                         ("start 6", 6), ("Start Game 4", 4)])
def test_start_game_outside_a_room_starts_a_solo_game(text, length):
    r = say(text)
    assert r["status"] == "started", r
    if length:
        assert r["length"] == length
    assert r["message"].startswith("No shared room open, so I started a solo game. Type new shared game to play with friends.")


def test_start_game_outside_a_room_matches_new_game():
    a = say("start game 6", chat="a")
    b = say("new game 6", chat="b")
    assert a["status"] == b["status"] == "started" and a["length"] == b["length"] == 6


@pytest.mark.parametrize("text", ["start game", "start game 6", "start 6"])
def test_start_game_during_a_solo_game_reports_the_running_game(text):
    new_solo(5, "PLANT")
    r = say(text)
    assert r["status"] == "game_active"
    assert r["message"] == "A game is going (5 letters, 0 guesses so far). Keep guessing, or type vote cancel."
    assert board_line().startswith("5 letters, 0 guesses")


def test_start_game_after_a_solo_game_ended_starts_a_new_one():
    new_solo(5, "PLANT")
    say("vote cancel")
    assert say("start game")["status"] == "started"


@pytest.mark.parametrize("text", ["start", "start fast"])
def test_bare_start_outside_a_room_is_unchanged(text):
    assert say(text)["status"] == "ignored"
    new_solo(5, "PLANT")
    assert say(text)["status"] in ("probed", "wrong_call")  # a 5-letter solo game: START is a guess


@pytest.mark.parametrize("text", ["start", "start game", "start 6"])
def test_start_inside_a_shared_room_is_unchanged(fake, text):
    join_room(fake, state(status="lobby", turn=None))
    fake.replies["start"] = (200, {"ok": True, "status": "started", "state": state(length=6)})
    r = say(text)
    assert r.get("room") == "K7P3" and shared.current_room("main") == "K7P3", r
    assert r["status"] not in ("error",), r


# ---------- 2. solo leave words ----------

def test_bare_leave_during_a_solo_game_asks_guess_or_end():
    new_solo(5, "PLANT")
    r = say("Leave")
    assert r["status"] == "disambiguate"
    assert r["message"] == "Did you mean to guess LEAVE, or end this solo game?"
    assert r["buttons"] == [{"label": "Guess LEAVE", "value": "guess leave"},
                            {"label": "End game", "value": "vote cancel"}]
    assert board_line().startswith("5 letters, 0 guesses")
    g = say("guess leave")
    assert g["command"] == "guess" and "LEAVE" in g["message"]
    e = say("vote cancel")
    assert e["status"] == "cancelled" and "PLANT" in e["message"]


@pytest.mark.parametrize("text", ["leave", "Leave!"])
def test_bare_leave_with_no_game_says_not_in_a_room(text):
    r = say(text)
    assert r["status"] == "not_in_room" and r["message"] == NOT_IN_ROOM
    new_solo(5, "PLANT")
    say("vote cancel")
    r = say(text)
    assert r["status"] == "not_in_room" and r["message"] == NOT_IN_ROOM


@pytest.mark.parametrize("text", ["leave game", "Leave game!", "quit game", "exit game", "quit the game",
                                  "Exit this game"])
def test_game_exit_phrases_during_a_solo_game_ask_before_ending(text):
    new_solo(5, "PLANT")
    r = say(text)
    assert r["status"] == "disambiguate", r
    assert r["message"] == "End this solo round and reveal the word?"
    assert r["buttons"] == [{"label": "End game", "value": "vote cancel"},
                            {"label": "Keep playing", "value": "keep playing"}]
    assert board_line().startswith("5 letters, 0 guesses")  # nothing guessed, nothing ended


@pytest.mark.parametrize("text", ["leave game", "quit game", "exit game"])
def test_game_exit_end_game_button_reveals_the_word(text):
    new_solo(5, "PLANT")
    say(text)
    r = say("vote cancel")  # End game, before any guess: the player who started can still end it
    assert r["status"] == "cancelled" and "PLANT" in r["message"]


@pytest.mark.parametrize("text", ["leave game", "quit game", "exit game"])
def test_game_exit_keep_playing_button_keeps_the_solo_game(text):
    new_solo(5, "PLANT")
    say(text)
    r = say("keep playing")
    assert r["status"] == "keep_playing" and r["message"] == "OK, keep playing. Type a word to guess."
    assert board_line().startswith("5 letters, 0 guesses")
    assert say("plane")["status"] in ("probed", "wrong_call")


def test_keep_playing_with_no_solo_game_stays_quiet():
    assert say("keep playing")["status"] == "ignored"


@pytest.mark.parametrize("text", ["leave game", "quit game", "exit game"])
def test_game_exit_phrases_with_no_game_say_no_game(text):
    r = say(text)
    assert r["status"] == "no_game" and r["message"] == NO_GAME


@pytest.mark.parametrize("text", ["leave room", "Leave room!", "quit room", "exit room", "quit the room"])
def test_room_exit_phrases_outside_a_room_say_not_in_a_room(text):
    r = say(text)
    assert r["status"] == "not_in_room" and r["message"] == NOT_IN_ROOM
    new_solo(5, "PLANT")
    r = say(text)
    assert r["status"] == "not_in_room" and r["message"] == NOT_IN_ROOM
    assert board_line().startswith("5 letters, 0 guesses")


def test_bare_leave_inside_a_shared_round_still_asks_about_the_room(fake):
    join_room(fake)
    r = say("leave")
    assert r["status"] == "disambiguate"
    assert r["message"] == "Did you mean to guess LEAVE, end this round, or leave the room?"
    assert r["buttons"][2] == {"label": "Leave the room", "value": "leave room"}


@pytest.mark.parametrize("text", ["leave game", "leave room", "exit game", "exit room"])
def test_leave_phrases_inside_a_shared_room_still_leave(fake, text):
    join_room(fake)
    fake.replies["leave"] = (200, {"ok": True, "status": "left"})
    r = say(text)
    assert r["status"] == "left" and r["message"].startswith("You left K7P3."), r
    assert shared.current_room("main") is None


# ---------- 3. bare invite ----------

@pytest.mark.parametrize("setup", ["none", "solo5", "ended"])
def test_bare_invite_explains_how_to_invite(setup):
    if setup == "solo5":
        new_solo(5, "PLANT")
    elif setup == "ended":
        new_solo(5, "PLANT")
        say("vote cancel")
    for text in ("invite", "Invite", "Invite!"):
        r = say(text)
        assert r["status"] == "invite_help" and r["message"] == INVITE_HINT, (setup, text, r)
    if setup == "solo5":
        assert board_line().startswith("5 letters, 0 guesses")


def test_bare_invite_on_a_6_letter_solo_board_asks_first():
    new_solo(6, "PLANET")
    r = say("Invite")
    assert r["status"] == "disambiguate"
    assert r["message"] == "Did you mean to guess INVITE, or invite someone?"
    assert r["buttons"] == [{"label": "Guess INVITE", "value": "guess invite"},
                            {"label": "How to invite", "value": "how to invite"}]
    h = say("how to invite")
    assert h["status"] == "invite_help" and h["message"] == INVITE_HINT
    assert board_line().startswith("6 letters, 0 guesses")
    g = say("guess invite")
    assert g["command"] == "guess" and "INVITE" in g["message"]


def test_bare_invite_in_a_shared_room(fake):
    join_room(fake, state(length=5))
    assert say("invite")["message"] == INVITE_HINT
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(length=7)})
    assert say("invite")["status"] == "disambiguate"
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="lobby", length=None,
                                                                                turn=None)})
    assert say("invite")["message"] == INVITE_HINT


def test_invite_commands_are_unchanged(fake):
    assert cli.parse("invite @ben") == ("invite", "@ben")
    assert cli.parse("invite a friend") == ("invite_friend", None)
    assert say("invite a friend")["message"] == "No room yet."
    assert say("invites")["status"] in ("invites", "no_invites")


# ---------- 4. in-chat update notice ----------

T0 = 1_800_000_000.0
LINE = "Update available (2099-01-01.1). Type update Nota to get it."


@pytest.fixture
def remote(monkeypatch):
    calls = []
    orig = updates.fetch_remote_version

    def counting():
        calls.append(1)
        return orig()
    monkeypatch.setattr(updates, "fetch_remote_version", counting)

    def set_remote(value):
        monkeypatch.delenv("NOTA_UPDATE_CHECK", raising=False)
        monkeypatch.setenv("NOTA_UPDATE_VERSION", value)
    set_remote("2099-01-01.1")
    return type("R", (), {"set": staticmethod(set_remote), "calls": calls})


def cache():
    p = state_dir() / ".update_check.json"
    return json.loads(p.read_text()) if p.exists() else {}


def test_local_version_is_the_released_one():
    assert updates.parse_version(updates.local_version()) is not None


def test_version_compare():
    v = updates.parse_version
    assert v("2026-12-20.2") > v("2026-12-20.1")
    assert v("2099-01-02.1") > v("2026-12-20.9")
    assert v("2027-01-01.1") > v("2026-12-31.3")
    assert v("garbage") is None


def test_newer_version_is_mentioned_once_when_a_game_starts(remote):
    r = say("new game 5", now=T0)
    assert r["status"] == "started" and r["message"].endswith("\n" + LINE)
    assert r["update_available"] == "2099-01-01.1"
    say("vote cancel", now=T0 + 10)
    r2 = say("new game 5", now=T0 + 20)
    assert "Update available" not in r2["message"]  # never nag again for the same version
    assert len(remote.calls) == 1


def test_a_newer_release_later_is_mentioned_again(remote):
    say("new game 5", now=T0)
    remote.set("2099-01-02.1")
    r = say("vote cancel", now=T0 + 7 * 3600)  # the round end is a trigger too
    assert "Update available (2099-01-02.1)" in r["message"]
    assert "Update available" not in say("new game 5", now=T0 + 7 * 3600 + 5)["message"]


def test_round_end_gets_the_notice(remote):
    new_solo(5, "PLANT")
    r = say("vote cancel", now=T0)
    assert r["status"] == "cancelled" and r["message"].endswith("\n" + LINE)
    new_solo(5, "PLANT")
    r = say("plant", now=T0 + 5)
    assert r["status"] == "won" and "Update available" not in r["message"]


def test_never_on_mid_round_guesses_or_status_checks(remote):
    say("board", now=T0)
    assert remote.calls == []
    new_solo(5, "PLANT")
    for text in ("plane", "board", "scores", "help"):
        r = say(text, now=T0 + 1)
        assert "Update available" not in r.get("message", ""), text
    assert remote.calls == [] and cache() == {}


def test_same_or_older_remote_version_says_nothing(remote):
    remote.set(updates.local_version())
    assert "Update available" not in say("new game 5", now=T0)["message"]
    remote.set("2026-12-01.1")
    say("vote cancel", now=T0 + 7 * 3600)
    assert "Update available" not in say("new game 5", now=T0 + 7 * 3600 + 1)["message"]


def test_offline_fails_silently_and_waits_6_hours(remote):
    remote.set("offline")
    r = say("new game 5", now=T0)
    assert r["status"] == "started" and "Update available" not in r["message"]
    remote.set("2099-01-01.1")
    say("vote cancel", now=T0 + 60)
    assert "Update available" not in say("new game 5", now=T0 + 120)["message"]
    assert len(remote.calls) == 1  # within 6 hours: no new check
    r = say("vote cancel", now=T0 + 6 * 3600 + 1)  # after 6 hours the next trigger checks again
    assert r["message"].endswith("\n" + LINE) and len(remote.calls) == 2


def test_cooldown_uses_the_cached_remote_version(remote):
    say("new game 5", chat="a", now=T0)
    remote.set("offline")
    r = say("new game 5", chat="b", now=T0 + 60)  # another chat, cached newer version, no fetch
    assert r["message"].endswith("\n" + LINE) and len(remote.calls) == 1


def test_notice_is_per_chat(remote):
    assert LINE in say("new game 5", chat="a", now=T0)["message"]
    assert LINE in say("new game 5", chat="b", now=T0 + 1)["message"]
    assert cache()["notified"][chat_key("a")] == "2099-01-01.1"


def test_shared_join_and_start_never_get_the_notice(remote, fake):
    r = join_room(fake)
    assert "Update available" not in r["message"]  # never mid invite, room creation or join


def test_check_off_never_fetches(monkeypatch):
    monkeypatch.setenv("NOTA_UPDATE_CHECK", "off")
    monkeypatch.delenv("NOTA_UPDATE_VERSION", raising=False)
    assert "Update available" not in say("new game 5", now=T0)["message"]


def test_real_fetch_errors_are_silent(monkeypatch):
    monkeypatch.delenv("NOTA_UPDATE_CHECK", raising=False)
    monkeypatch.delenv("NOTA_UPDATE_VERSION", raising=False)

    def boom(*a, **k):
        raise OSError("offline")
    monkeypatch.setattr(updates.urllib.request, "urlopen", boom)
    assert updates.fetch_remote_version() is None
    r = say("new game 5", now=T0)
    assert r["status"] == "started" and "Update available" not in r["message"]
