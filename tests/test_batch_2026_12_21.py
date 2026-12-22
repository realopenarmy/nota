"""Tests for the Dec 2026 banter, disambiguation, invite reminder, word-length, and solo-start batch."""
from __future__ import annotations

import json

import pytest

from nota import cli, game, render, shared
from nota.store import chat_banter


class FakeServer:
    def __init__(self):
        self.calls: list[tuple[str, dict]] = []
        self.replies: dict[str, tuple[int, dict]] = {}

    def __call__(self, path: str, body: dict, *, server=None, extra_headers=None, retry=True):
        self.calls.append((path, dict(body)))
        action = path.rsplit("/", 1)[-1]
        if action in self.replies:
            v = self.replies[action]
            return v(path, body) if callable(v) else v
        return 200, {"ok": True, "status": "ok"}


@pytest.fixture
def fake(monkeypatch):
    f = FakeServer()
    monkeypatch.setattr(shared, "call", f)
    return f


def state(**kw):
    st = {
        "code": "K7P3",
        "status": "active",
        "round": 1,
        "length": 5,
        "you": "@ana",
        "host": "@ana",
        "players": [
            {"name": "@ana", "color": "#FF573E", "is_host": True, "you": True, "turn": True},
            {"name": "@ben", "color": "#14AAA4", "is_host": False, "you": False, "turn": False},
        ],
        "rows": [],
        "turn": {"player": "@ana", "you": True, "seq": 1, "deadline": 60_000, "skip_at": 75_000, "nudged": True},
        "votes": {"count": 0, "needed": 2, "voters": []},
        "last": None,
        "scores": [],
        "limits": {"turn_s": 60, "grace_s": 0, "idle_s": 86400, "max_players": 8},
        "now": 0,
    }
    st.update(kw)
    return st


def row(player="@ben", word="CRANE", a=2, b=1, kind="call", note=None, color="#14AAA4"):
    r = {"player": player, "word": word, "a": a, "b": b, "kind": kind, "color": color}
    if note:
        r["note"] = note
    return r


def join_room(fake, st=None, chat="main", player="@ana"):
    fake.replies["join"] = (200, {"ok": True, "status": "joined", "code": "K7P3", "token": "t" * 48, "state": st or state()})
    return cli.say("join K7P3", chat, player)


def ev(t, **kw):
    return json.dumps({"nota_event": {"v": 1, "id": f"ev-{t}-{kw.get('seq', 1)}", "type": t, "room": "K7P3", **kw}})


# ---------- 1. Per-player banter off / banter on ----------

@pytest.mark.parametrize("phrase", [
    "banter off", "Banter off!", "turn off banter", "turn banter off",
    "disable banter", "no banter", "mute banter",
])
def test_banter_off_variants(phrase):
    chat = f"boff-{phrase}"
    assert chat_banter(chat) is True
    r = cli.say(phrase, chat, "@ana")
    assert r["status"] == "banter_set"
    assert r["banter"] is False
    assert chat_banter(chat) is False
    # Calling again says already off
    r2 = cli.say("banter off", chat, "@ana")
    assert r2["status"] == "banter_set" and "already off" in r2["message"].lower()


@pytest.mark.parametrize("phrase", [
    "banter on", "Banter on!", "turn on banter", "turn banter on",
    "enable banter", "unmute banter",
])
def test_banter_on_variants(phrase):
    chat = f"bon-{phrase}"
    cli.say("banter off", chat, "@ana")
    assert chat_banter(chat) is False
    r = cli.say(phrase, chat, "@ana")
    assert r["status"] == "banter_set"
    assert r["banter"] is True
    assert chat_banter(chat) is True


def test_banter_off_ignores_multi_word_messages_but_allows_single_word_and_guess_prefix(fake):
    st10 = state(length=10)
    join_room(fake, st=st10, chat="c-off")
    join_room(fake, st=st10, chat="c-on")
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": st10})
    fake.replies["guess"] = (200, {"ok": True, "status": "probed", "word": "DOWN", "a": 2, "b": 0, "kind": "probe",
                                   "next": "@ben", "state": st10})

    cli.say("banter off", "c-off", "@ana")

    # With banter off: "Down for that" is ignored and does NOT burn a turn
    before = len([c for c in fake.calls if c[0].endswith("/guess")])
    r = cli.say("Down for that", "c-off", "@ana")
    assert r["status"] == "banter_off" and r["message"] == "Banter is off. Send one word to guess, or type banter on."
    after = len([c for c in fake.calls if c[0].endswith("/guess")])
    assert after == before

    # Single word still plays normally with banter off
    r_single = cli.say("down", "c-off", "@ana")
    assert r_single["status"] == "probed"

    # Explicit "guess down" still plays normally with banter off (and strips extra note)
    r_explicit = cli.say("guess down extra words", "c-off", "@ana")
    assert r_explicit["status"] == "probed"
    guess_calls = [b for p, b in fake.calls if p.endswith("/guess")]
    assert "note" not in guess_calls[-1]

    # Separate chat with banter on still parses "Down for that" as guess + note
    r_on = cli.say("Down for that", "c-on", "@ana")
    assert r_on["status"] == "probed"
    guess_calls = [b for p, b in fake.calls if p.endswith("/guess")]
    assert guess_calls[-1]["word"].upper() == "DOWN"
    assert guess_calls[-1]["note"] == "for that"


def test_banter_off_hides_incoming_banter_and_round1_hint(fake):
    join_room(fake, st=state(status="lobby", turn=None, length=None), chat="quiet")
    cli.say("banter off", "quiet", "@ana")

    # game_started with host banter -> shows room/length line, hides banter and hint
    st_gs = state(you="@ana", length=10, rows=[row("@ben", "CRANE", note="go fast")],
                  turn={"player": "@ana", "you": True, "seq": 2, "deadline": 60_000, "skip_at": 75_000, "nudged": True})
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": st_gs})
    r_gs = shared.event("quiet", ev("game_started", seq=1))
    assert "go fast" not in r_gs["message"]
    assert shared.BANTER_HINT not in r_gs["message"]
    assert "10 letters" in r_gs["message"]

    # your_turn with banter -> clean board, no banter text, no hint
    st_yt = state(you="@ana", rows=[row("@ben", "CRANE", note="beat that")],
                  turn={"player": "@ana", "you": True, "seq": 3, "deadline": 60_000, "skip_at": 75_000, "nudged": True})
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": st_yt})
    r_yt = shared.event("quiet", ev("your_turn", seq=2))
    assert r_yt["message"] == ""

    # board_updated with banter -> clean board, no banter text
    st_bu = state(you="@ana", rows=[row("@ben", "CRANE", note="nice try"), row("@ben", "PLANT", note="watch this")],
                  turn={"player": "@ben", "you": False, "seq": 4, "deadline": 60_000, "skip_at": 75_000, "nudged": True})
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": st_bu})
    r_bu = shared.event("quiet", ev("board_updated", seq=3))
    assert r_bu["message"] == ""

    # game_over with winning banter -> hides banter, keeps win line
    st_go = state(status="over", you="@ana", rows=[row("@ben", "PLANET", a=6, b=6, note="ez win")],
                  last={"status": "won", "word": "PLANET", "winner": "@ben", "points": 1, "guesses": 1, "players": 2, "round": 1, "note": "ez win"},
                  turn=None)
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": st_go})
    r_go = shared.event("quiet", ev("game_over", seq=4))
    assert "ez win" not in r_go["message"]
    assert "PLANET" in r_go["message"]


# ---------- 2. Skip pointless "Guess WORD" prompts ----------

@pytest.mark.parametrize("cmd_word,expected_status", [
    ("board", "board"),
    ("rules", "rules"),
    ("help", "help"),
    ("scores", "scores"),
    ("invite", "invite_help"),
])
def test_safe_commands_run_directly_when_word_too_long_for_board(fake, cmd_word, expected_status):
    # 3-letter shared board: board(5), rules(5), help(4), scores(6), invite(6) are all too long -> run directly
    st3 = state(length=3)
    join_room(fake, st=st3, chat=f"safe-{cmd_word}")
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": st3})
    r = cli.say(cmd_word, f"safe-{cmd_word}", "@ana")
    assert r["status"] == expected_status, (cmd_word, r)


@pytest.mark.parametrize("cmd_word,expected_status", [
    ("board", "board"),
    ("rules", "rules"),
    ("help", "help"),
    ("scores", "scores"),
    ("invite", "invite_help"),
])
def test_safe_commands_run_directly_when_word_already_tried(fake, cmd_word, expected_status):
    st6 = state(length=6, rows=[row("@ben", cmd_word.upper(), a=1, b=0)])
    join_room(fake, st=st6, chat=f"tried-{cmd_word}")
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": st6})
    r = cli.say(cmd_word, f"tried-{cmd_word}", "@ana")
    assert r["status"] == expected_status, (cmd_word, r)


def test_destructive_commands_skip_guess_button_when_already_tried_or_too_long(fake):
    # Shared: LEAVE already tried on 6-letter board -> clean Leave room / Stay confirm (no Guess LEAVE)
    st_leave = state(length=6, rows=[row("@ben", "LEAVE", a=3, b=0)])
    join_room(fake, st=st_leave, chat="d-leave")
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": st_leave})
    r = cli.say("leave", "d-leave", "@ana")
    assert r["status"] == "disambiguate"
    assert all("Guess" not in b["label"] for b in r["buttons"])
    assert r["buttons"] == [{"label": "End this round (stay in room)", "value": "vote cancel"},
                            {"label": "Leave the room", "value": "leave room"}]

    # Shared: CANCEL on 4-letter board -> clean Vote cancel / Keep playing confirm (no Guess CANCEL)
    st_cancel = state(length=4)
    join_room(fake, st=st_cancel, chat="d-cancel")
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": st_cancel})
    r = cli.say("cancel", "d-cancel", "@ana")
    assert r["status"] == "disambiguate"
    assert all("Guess" not in b["label"] for b in r["buttons"])
    assert r["buttons"][0]["value"] == "vote cancel"
    assert r["buttons"][1]["value"] == "keep playing"

    # Shared: CLOSE already tried on 5-letter board -> clean Leave room / Stay confirm (no Guess CLOSE)
    st_close = state(length=5, rows=[row("@ben", "CLOSE", a=2, b=1)])
    join_room(fake, st=st_close, chat="d-close")
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": st_close})
    r = cli.say("close", "d-close", "@ana")
    assert r["status"] == "disambiguate"
    assert all("Guess" not in b["label"] for b in r["buttons"])
    assert r["buttons"][0]["value"] == "leave room"

    # Solo: LEAVE already tried -> clean End game / Keep playing confirm (no Guess LEAVE)
    cli.run("new", "solo-d", "@ana", secret="CRANE")
    cli.say("leave", "solo-d", "@ana")  # asks Guess LEAVE vs End game
    cli.say("guess leave", "solo-d", "@ana")  # actually guesses LEAVE
    r_solo = cli.say("leave", "solo-d", "@ana")
    assert r_solo["status"] == "disambiguate"
    assert all("Guess" not in b["label"] for b in r_solo["buttons"])
    assert r_solo["buttons"][0]["value"] == "vote cancel"
    assert r_solo["buttons"][1]["value"] == "keep playing"

    # Solo: CANCEL on 4-letter board -> clean End game / Keep playing confirm (no Guess CANCEL)
    cli.run("new", "solo-c4", "@ana", secret="WORD")
    r_sc = cli.say("cancel", "solo-c4", "@ana")
    assert r_sc["status"] == "disambiguate"
    assert all("Guess" not in b["label"] for b in r_sc["buttons"])
    assert r_sc["buttons"][0]["value"] == "vote cancel"


# ---------- 3. Pending-invite one-line reminder (client) ----------

def test_pending_invite_reminder_shown_once_per_invite_id(fake):
    fake.replies["claim"] = (200, {"ok": True, "status": "claimed", "handle": "ana"})
    shared.set_handle("@ana")
    fake.replies["invites"] = (200, {"ok": True, "invites": []})
    cli.run("new", "rem-chat", "@ana", secret="CRANE")

    # Invite arrives while playing; next reply carries the one-line reminder once
    fake.replies["invites"] = (200, {"ok": True, "invites": [
        {"id": "inv-ABCD-1", "room": "ABCD", "from": "@ben", "length": 5, "at": 1, "exp": 9_999_999_999},
    ]})
    r1 = cli.say("plant", "rem-chat", "@ana")
    assert r1.get("pending_invite_reminder") is True
    assert "You have a room invite waiting: type invites to see it." in r1["message"]

    # Second guess does NOT nag again for the same invite ID
    r2 = cli.say("stone", "rem-chat", "@ana")
    assert not r2.get("pending_invite_reminder")
    assert "invite waiting" not in r2["message"]

    # A brand new invite ID triggers one reminder again
    fake.replies["invites"] = (200, {"ok": True, "invites": [
        {"id": "inv-ABCD-1", "room": "ABCD", "from": "@ben", "length": 5, "at": 1, "exp": 9_999_999_999},
        {"id": "inv-WXYZ-2", "room": "WXYZ", "from": "@cy", "length": 6, "at": 2, "exp": 9_999_999_999},
    ]})
    r3 = cli.say("table", "rem-chat", "@ana")
    assert r3.get("pending_invite_reminder") is True
    assert "You have a room invite waiting: type invites to see it." in r3["message"]


# ---------- 4a. Word-length clarity (header + round-start line) ----------

def test_game_started_keeps_word_length_with_host_banter(fake):
    join_room(fake, st=state(status="lobby", turn=None, length=None), chat="len-chat")
    st10 = state(you="@cy", length=10, rows=[row("@stockincubator", "LETS", a=1, b=0, note="go fast")],
                 turn={"player": "@cy", "you": True, "seq": 2, "deadline": 60_000, "skip_at": 75_000, "nudged": True})
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": st10})
    r = shared.event("len-chat", ev("game_started", seq=1))
    assert r["message"] == "10 letters · @stockincubator: go fast"


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_render_board_bold_word_length_header(tmp_path, theme):
    spec = {
        "kind": "board", "game": "g1", "length": 10, "room": "VE9H", "theme": theme, "your_turn": True,
        "players": [{"name": "@ana", "color": "#FF573E", "turn": True}, {"name": "@ben", "color": "#14AAA4", "turn": False}],
        "rows": [{"player": "@ben", "word": "LETS", "a": 1, "b": 0, "kind": "probe", "color": "#14AAA4"}],
    }
    out = render.render_board(spec, tmp_path / f"board-{theme}.jpg")
    assert out.is_file() and out.stat().st_size > 10_000


# ---------- 5. Clearer solo-start wording ----------

def test_start_game_outside_room_uses_clearer_opener_while_new_game_stays_classic():
    r_start = cli.say("start game 5", "solo-start", "@ana")
    assert r_start["status"] == "started"
    assert r_start["message"].startswith(
        "No shared room open, so I started a solo game. Type new shared game to play with friends."
    )

    r_new = cli.say("new game 5", "solo-new", "@ana")
    assert r_new["status"] == "started"
    assert r_new["message"].startswith("New game!")


# ---------- Standing rule: zero em dashes ----------

def test_no_em_dashes_in_help_text():
    assert "\u2014" not in game.HELP_TEXT
