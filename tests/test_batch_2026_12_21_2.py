"""Tests for the Dec 21 YHAM playtest batch: banter hint once, stop/quit/leave mid-round, banter-off notice,
everyday words, "Everyone else left", timeout vs "Not your turn", update notice timing, quiet timeouts."""
from __future__ import annotations

import json
import time

import pytest

from nota import cli, rules, shared, updates
from nota.store import banter_hint_seen

HINT = shared.BANTER_HINT


class FakeServer:
    def __init__(self):
        self.calls: list[tuple[str, dict]] = []
        self.replies: dict[str, tuple[int, dict]] = {}

    def __call__(self, path, body, retry=True, server=None, extra_headers=None):
        self.calls.append((path, dict(body)))
        key = path.rstrip("/").split("/")[-1]
        if key in self.replies:
            r = self.replies[key]
            return r(path, body) if callable(r) else r
        return 200, {"ok": True, "status": key, "state": state()}

    def actions(self):
        return [p.rstrip("/").split("/")[-1] for p, _ in self.calls]


@pytest.fixture
def fake(monkeypatch):
    f = FakeServer()
    monkeypatch.setattr(shared, "call", f)
    return f


def turn(player="@ana", you=True, seq=1):
    return {"player": player, "you": you, "seq": seq, "deadline": 60_000, "skip_at": 60_000, "nudged": True}


def state(**kw):
    st = {
        "code": "K7P3", "status": "active", "round": 1, "length": 5, "you": "@ana", "host": "@ana",
        "players": [{"name": "@ana", "color": "#FF573E", "is_host": True, "you": True, "turn": True},
                    {"name": "@ben", "color": "#14AAA4", "is_host": False, "you": False, "turn": False}],
        "rows": [], "turn": turn(), "votes": {"count": 0, "needed": 2, "voters": []}, "last": None, "scores": [],
        "limits": {"turn_s": 60, "grace_s": 0, "idle_s": 86400, "max_players": 8}, "now": 0,
    }
    st.update(kw)
    return st


def row(player="@ben", word="CRANE", a=2, b=1, note=None):
    r = {"player": player, "word": word, "a": a, "b": b, "kind": "call", "color": "#14AAA4"}
    if note:
        r["note"] = note
    return r


def set_state(fake, st):
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": st})


def join_room(fake, st=None, chat="main", player="@ana"):
    st = st or state()
    fake.replies["join"] = (200, {"ok": True, "status": "joined", "code": "K7P3", "token": "t" * 48, "state": st})
    r = cli.say("join K7P3", chat, player)
    set_state(fake, st)
    return r


def ev(t, **kw):
    return json.dumps({"nota_event": {"v": 1, "id": f"ev-{t}-{kw.get('seq', 1)}", "type": t, "room": "K7P3", **kw}})


def say(text, chat="main", player="@ana"):
    return cli.say(text, chat, player)


def calls_to(fake, action):
    return [b for p, b in fake.calls if p.endswith("/" + action)]


# ---------- 1. banter hint: once per player, never after banter on/off ----------

def test_player_two_sees_the_hint_once_on_the_first_your_turn_not_on_game_started(fake):
    join_room(fake, st=state(status="lobby", turn=None, length=None, you="@ben", host="@ana"))
    set_state(fake, state(you="@ben", rows=[], turn=turn("@ana", False, 1)))
    gs = shared.event("main", ev("game_started"))
    assert gs["status"] == "game_started" and HINT not in gs["message"]
    set_state(fake, state(you="@ben", rows=[row("@ana", "SHORT")], turn=turn("@ben", True, 2)))
    first = shared.event("main", ev("your_turn", seq=2))
    assert first["status"] == "your_turn" and first["message"] == HINT
    set_state(fake, state(you="@ben", rows=[row("@ana", "SHORT"), row("@ben", "PLANT")], turn=turn("@ben", True, 4)))
    again = shared.event("main", ev("your_turn", seq=3))
    assert again["message"] == ""  # never twice


def test_host_who_starts_sees_the_hint_once_and_not_again_on_the_next_turn(fake):
    join_room(fake, st=state(status="lobby", length=None, turn=None))
    fake.replies["start"] = (200, {"ok": True, "status": "started", "state": state()})
    r = say("start")
    assert r["status"] == "started" and HINT in r["message"]
    set_state(fake, state(rows=[row("@ana", "SHORT"), row("@ben", "PLANT")], turn=turn("@ana", True, 3)))
    assert shared.event("main", ev("your_turn", seq=5))["message"] == ""


def test_host_who_opens_with_a_word_sees_the_hint_once(fake):
    join_room(fake)
    st = state(rows=[row("@ana", "SHORT")], turn=turn("@ben", False, 2))
    fake.replies["guess"] = (200, {"ok": True, "status": "wrong_call", "opened": True, "word": "SHORT", "a": 1, "b": 0,
                                   "next": "@ben", "state": st})
    assert say("short")["message"] == HINT
    set_state(fake, state(rows=[row("@ana", "SHORT"), row("@ben", "PLANT")], turn=turn("@ana", True, 3)))
    assert shared.event("main", ev("your_turn", seq=7))["message"] == ""


@pytest.mark.parametrize("cmd", ["banter off", "banter on"])
def test_using_banter_on_or_off_means_they_never_see_the_hint(fake, cmd):
    join_room(fake, st=state(status="lobby", turn=None, length=None))
    assert not banter_hint_seen("main")
    say(cmd)
    if cmd == "banter off":
        say("banter on")  # banter is back on, but they already know how it works
    assert banter_hint_seen("main")
    set_state(fake, state(rows=[row("@ben", "CRANE")], turn=turn("@ana", True, 2)))
    assert shared.event("main", ev("your_turn"))["message"] == ""
    set_state(fake, state(status="lobby", turn=None, length=None))
    fake.replies["start"] = (200, {"ok": True, "status": "started", "state": state()})
    assert HINT not in say("start")["message"]


def test_a_banter_note_on_the_board_does_not_use_up_the_hint(fake):
    join_room(fake, st=state(status="lobby", turn=None, length=None))
    set_state(fake, state(rows=[row("@ben", "CRANE", note="go go")], turn=turn("@ana", True, 2)))
    assert shared.event("main", ev("your_turn", seq=1))["message"] == "@ben: go go"
    set_state(fake, state(rows=[row("@ben", "CRANE", note="go go"), row("@ana", "PLANT"), row("@ben", "STONE")],
                          turn=turn("@ana", True, 5)))
    assert shared.event("main", ev("your_turn", seq=2))["message"] == HINT


# ---------- 2. stop / quit / leave mid-round ----------

CANCEL_PHRASES = ["stop the game", "stop game", "end game", "end the game", "quit game", "quit the game",
                  "cancel game", "cancel the game", "Stop the game!", "END GAME"]


@pytest.mark.parametrize("text", CANCEL_PHRASES)
@pytest.mark.parametrize("on_turn", [True, False])
def test_cancel_phrases_vote_to_cancel_on_or_off_turn_and_never_guess(fake, text, on_turn):
    st = state(turn=turn("@ana" if on_turn else "@ben", on_turn, 2))
    join_room(fake, st=st)
    fake.replies["vote"] = (200, {"ok": True, "status": "vote_recorded", "votes": 1, "needed": 2, "players": 2,
                                  "already": False, "state": st})
    r = say(text)
    assert r["status"] == "vote_recorded", r
    assert calls_to(fake, "vote") and not calls_to(fake, "guess")
    assert shared.current_room("main") == "K7P3"  # the room stays open


def test_cancel_phrase_between_rounds_does_not_close_the_room(fake):
    join_room(fake, st=state(status="lobby", turn=None, length=None))
    r = say("stop the game")
    assert r["status"] == "no_game" and not calls_to(fake, "vote") and not calls_to(fake, "leave")


@pytest.mark.parametrize("text", ["stop the game", "end game", "quit game", "cancel the game"])
def test_cancel_phrases_in_solo_ask_before_ending(text):
    cli.run("new", "main", "Ana", secret="PLANT")
    r = cli.say(text, "main", "Ana")
    assert r["status"] == "disambiguate" and r["message"] == "End this solo round and reveal the word?"
    assert r["buttons"][0] == {"label": "End game", "value": "vote cancel"}
    assert cli.say("vote cancel", "main", "Ana")["status"] == "cancelled"


@pytest.mark.parametrize("word", ["stop", "quit"])
def test_bare_stop_or_quit_asks_when_the_guess_is_legal(fake, word):
    join_room(fake, st=state(length=5))
    r = say(word)
    assert r["status"] == "disambiguate"
    assert r["buttons"] == [{"label": f"Guess {word.upper()}", "value": f"guess {word}"},
                            {"label": "Vote to cancel", "value": "vote cancel"}]
    assert not calls_to(fake, "guess") and not calls_to(fake, "vote")


@pytest.mark.parametrize("word", ["stop", "quit"])
def test_bare_stop_or_quit_cancels_directly_when_the_guess_is_not_legal(fake, word):
    for chat, st in (("short", state(length=3)), ("tried", state(length=6, rows=[row("@ben", word.upper(), 1, 0)]))):
        join_room(fake, st=st, chat=chat)
        fake.replies["vote"] = (200, {"ok": True, "status": "vote_recorded", "votes": 1, "needed": 2, "players": 2,
                                      "already": False, "state": st})
        fake.calls.clear()
        r = say(word, chat=chat)
        assert r["status"] == "vote_recorded", (chat, r)
        assert calls_to(fake, "vote") and not calls_to(fake, "guess")


def test_bare_stop_and_quit_keep_their_old_meaning_outside_a_round(fake):
    join_room(fake, st=state(status="over", turn=None, last={"status": "won", "winner": "@ben", "word": "PLANT",
                                                             "guesses": 3, "round": 1, "players": 2}))
    assert say("quit")["status"] == "did_you_mean_leave"
    assert say("stop")["status"] in ("ignored", "not_now")  # a decline between rounds, never a cancel vote
    assert not calls_to(fake, "vote")


def test_guess_button_for_stop_plays_the_word(fake):
    join_room(fake, st=state(length=5))
    fake.replies["guess"] = (200, {"ok": True, "status": "wrong_call", "kind": "probe", "word": "STOP", "a": 1, "b": 0,
                                   "next": "@ben", "state": state(turn=turn("@ben", False, 2))})
    say("guess stop")
    assert calls_to(fake, "guess")[0]["word"] == "stop"


def test_bare_leave_mid_round_offers_end_round_leave_and_guess(fake):
    join_room(fake, st=state(length=5))
    r = say("leave")
    assert r["status"] == "disambiguate"
    assert [b["label"] for b in r["buttons"]] == ["Guess LEAVE", "End this round (stay in room)", "Leave the room"]
    assert [b["value"] for b in r["buttons"]] == ["guess leave", "vote cancel", "leave room"]


def test_bare_leave_hides_guess_leave_when_tried_or_too_long(fake):
    for chat, st in (("tried", state(length=6, rows=[row("@ben", "LEAVE", 3, 0)])), ("short", state(length=4))):
        join_room(fake, st=st, chat=chat)
        r = say("leave", chat=chat)
        assert [b["label"] for b in r["buttons"]] == ["End this round (stay in room)", "Leave the room"], chat


def test_end_this_round_button_votes_and_stays_in_the_room_and_leave_still_leaves(fake):
    st = state(length=5)
    join_room(fake, st=st)
    fake.replies["vote"] = (200, {"ok": True, "status": "vote_recorded", "votes": 1, "needed": 2, "players": 2,
                                  "already": False, "state": st})
    r = say("vote cancel")  # the End this round button
    assert r["status"] == "vote_recorded" and shared.current_room("main") == "K7P3"
    fake.replies["leave"] = (200, {"ok": True, "status": "left"})
    r = say("leave room")  # the Leave the room button
    assert r["status"] == "left" and shared.current_room("main") is None


def test_leave_in_solo_is_unchanged():
    cli.run("new", "main", "Ana", secret="PLANT")
    r = cli.say("leave", "main", "Ana")
    assert [b["label"] for b in r["buttons"]] == ["Guess LEAVE", "End game"]


# ---------- 3. banter off: one short line, never silent ----------

NOTICE = "Banter is off. Send one word to guess, or type banter on."


def test_banter_off_multi_word_gets_a_notice_every_time_and_no_board(fake):
    join_room(fake, st=state(rows=[row("@ben", "CRANE")], turn=turn("@ana", True, 2)))
    say("banter off")
    for i in range(3):
        r = cli.say("Yours haha", "main", "@ana", None, f"m{i}")
        assert r["status"] == "banter_off" and r["message"] == NOTICE
        assert r["images"] == [] and r["image"] is None
    assert not calls_to(fake, "guess")


def test_banter_off_notice_is_not_sent_for_chatter_or_when_no_round_is_on(fake):
    join_room(fake)
    say("banter off")
    assert say("lol that was good")["message"] != NOTICE
    set_state(fake, state(status="lobby", turn=None, length=None))
    r = say("thanks so much")
    assert r["message"] != NOTICE and r["status"] != "banter_off"


def test_banter_off_still_allows_commands_and_single_words(fake):
    join_room(fake)
    say("banter off")
    fake.replies["vote"] = (200, {"ok": True, "status": "vote_recorded", "votes": 1, "needed": 2, "players": 2,
                                  "already": False, "state": state()})
    assert say("stop the game")["status"] == "vote_recorded"
    assert say("banter on")["status"] == "banter_set"
    fake.replies["guess"] = (200, {"ok": True, "status": "wrong_call", "kind": "probe", "word": "DOWN", "a": 1, "b": 0,
                                   "next": "@ben", "state": state(turn=turn("@ben", False, 2))})
    assert say("Down for that")["status"] == "probed" and calls_to(fake, "guess")[-1]["note"] == "for that"


# ---------- 4. everyday words ----------

ADDED = ("adulting app apps bestie besties blog blogged blogger bloggers blogging blogs boba earbud earbuds ebook ebooks "
         "email emails emoji emojis firewall freeware gyoza hangry hashtag hashtags healthcare homepage inbox internet "
         "intranet login manga matcha meme memes metadata newbie offline onesie onesies online paintball plugin plugins "
         "podcast podcasts ramen repost reposted reposting reposts ringtone ringtones screenshot selfie selfies "
         "slideshow spam spyware techno texted texting toolbar unfollow unfollowed unfollows upvote upvoted upvotes "
         "upvoting username vlog vlogger vloggers vlogs webcam webcast webmaster webpage website websites widescreen "
         "wifi wiki workflow").split()


def test_everyday_words_are_valid_guesses():
    assert len(ADDED) == 86
    assert all(rules.is_word(w) for w in ADDED), [w for w in ADDED if not rules.is_word(w)]
    assert rules.is_word("RAMEN") and rules.is_word("Sushi") and rules.is_word("latte")


def test_word_files_stay_sorted_unique_and_the_extras_are_never_secrets():
    valid = (rules.DATA / "words_valid.txt").read_text().split()
    assert valid == sorted(set(valid))
    extra = [w for w in (rules.DATA / "words_extra.txt").read_text().splitlines() if w and not w.startswith("#")]
    assert extra == sorted(extra) and set(extra) == set(ADDED) and set(extra) <= set(valid)
    assert not set(w.upper() for w in extra) & set(rules.secret_words())
    assert all(3 <= len(w) <= 10 and w.isalpha() and w.islower() for w in extra)


# ---------- 5. everyone else left ----------

def abandoned(**kw):
    last = {"status": "abandoned", "word": "MODEM", "round": 1, "guesses": 2, "players": 1}
    return state(status="over", turn=None, players=[{"name": "@ben", "color": "#14AAA4", "is_host": True, "you": True}],
                 you="@ben", host="@ben", last=last, **kw)


def test_everyone_else_left_offers_play_solo_and_leave_not_another_round(fake):
    join_room(fake, st=state(you="@ben", host="@ana"), player="@ben")
    set_state(fake, abandoned())
    r = shared.event("main", ev("game_over"))
    assert r["status"] == "game_over"
    assert r["message"] == "Everyone else left. The word was MODEM. Invite @handle to play here, or leave."
    assert r["question"] != "Another round?" and "Another round" not in r["message"]
    assert [b["label"] for b in r["buttons"]] == ["Play solo", "Leave room"]
    assert [b["value"] for b in r["buttons"]] == ["leave and play solo", "leave room"]


def test_a_normal_round_end_still_asks_another_round(fake):
    join_room(fake)
    over = state(status="over", turn=None, last={"status": "won", "winner": "@ben", "word": "PLANT", "guesses": 3,
                                                  "round": 1, "players": 2})
    set_state(fake, over)
    r = shared.event("main", ev("game_over"))
    assert r["question"] == "Another round?"


def test_play_solo_button_leaves_the_room_and_starts_a_solo_game(fake):
    join_room(fake, st=abandoned(), player="@ben")
    fake.replies["leave"] = (200, {"ok": True, "status": "left"})
    r = cli.say("leave and play solo", "main", "@ben")
    assert r["status"] == "started" and r["message"].startswith("Left K7P3.") and r.get("left_room") == "K7P3"
    assert shared.current_room("main") is None


def test_leave_room_button_leaves(fake):
    join_room(fake, st=abandoned(), player="@ben")
    fake.replies["leave"] = (200, {"ok": True, "status": "left"})
    r = cli.say("leave room", "main", "@ben")
    assert r["status"] == "left" and shared.current_room("main") is None


def test_status_check_after_everyone_left_has_the_same_buttons(fake):
    join_room(fake, st=abandoned(), player="@ben")
    r = cli.say("board", "main", "@ben")
    assert [b["label"] for b in (r.get("buttons") or [])] == ["Play solo", "Leave room"]


# ---------- 6. timeout then "Not your turn" ----------

def not_your_turn_reply(st):
    return (200, {"ok": True, "status": "not_your_turn", "turn": "@ana", "state": st})


def test_not_your_turn_right_after_a_timeout_is_suppressed(fake):
    st = state(you="@ben", host="@ana", rows=[row("@ana", "SHORT")], turn=turn("@ana", False, 3))
    join_room(fake, st=st, player="@ben")
    set_state(fake, st)
    assert shared.event("main", ev("turn_skipped", next="@ana"))["status"] == "turn_skipped"
    fake.replies["guess"] = not_your_turn_reply(st)
    r = cli.say("Yours haha", "main", "@ben")
    r = cli.say("ramen", "main", "@ben")
    assert r["status"] == "ignored" and r["message"] == "" and r["images"] == []
    assert calls_to(fake, "guess")


def test_not_your_turn_after_the_quiet_window_is_normal(fake, monkeypatch):
    st = state(you="@ben", host="@ana", rows=[row("@ana", "SHORT")], turn=turn("@ana", False, 3))
    join_room(fake, st=st, player="@ben")
    shared.event("main", ev("turn_skipped", next="@ana"))
    fake.replies["guess"] = not_your_turn_reply(st)
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + shared.TIMEOUT_QUIET_S + 1)
    r = cli.say("ramen", "main", "@ben")
    assert r["status"] == "not_your_turn" and r["message"].startswith("Not your turn, @ben.")


def test_not_your_turn_without_a_timeout_is_normal(fake):
    st = state(you="@ben", host="@ana", turn=turn("@ana", False, 3))
    join_room(fake, st=st, player="@ben")
    fake.replies["guess"] = not_your_turn_reply(st)
    assert cli.say("ramen", "main", "@ben")["status"] == "not_your_turn"


def test_a_timeout_in_an_older_round_does_not_suppress(fake):
    st = state(you="@ben", host="@ana", round=1, turn=turn("@ana", False, 3))
    join_room(fake, st=st, player="@ben")
    shared.event("main", ev("turn_skipped", next="@ana"))
    st2 = state(you="@ben", host="@ana", round=2, turn=turn("@ana", False, 1))
    fake.replies["guess"] = not_your_turn_reply(st2)
    set_state(fake, st2)
    assert cli.say("ramen", "main", "@ben")["status"] == "not_your_turn"


# ---------- 7. update notice timing ----------

@pytest.fixture
def remote(monkeypatch):
    monkeypatch.delenv("NOTA_UPDATE_CHECK", raising=False)
    monkeypatch.setenv("NOTA_UPDATE_VERSION", "2099-01-01.1")


LINE = "Update available (2099-01-01.1). Type update Nota to get it."


def test_update_notice_never_rides_on_invite_open_or_join(remote, fake):
    fake.replies["rooms"] = (201, {"ok": True, "status": "created", "code": "K7P3", "token": "t" * 48,
                                   "state": state(status="lobby", turn=None, length=None)})
    for text in ("new shared game", "join K7P3"):
        fake.replies["join"] = (200, {"ok": True, "status": "joined", "code": "K7P3", "token": "t" * 48, "state": state()})
        r = cli.say(text, f"c-{text[:3]}", "@ana")
        assert "Update available" not in r["message"], text
    r = cli.say("invite @ben", "c-new", "@ana")
    assert "Update available" not in r["message"]


def test_update_notice_not_on_shared_start_or_rematch(remote, fake):
    join_room(fake, st=state(status="lobby", turn=None, length=None))
    fake.replies["start"] = (200, {"ok": True, "status": "started", "state": state()})
    assert "Update available" not in say("start")["message"]
    assert "Update available" not in say("start 5")["message"]


def test_update_notice_still_fires_on_solo_start_and_round_end(remote):
    r = cli.say("new game 5", "solo", "Ana", 1_800_000_000.0)
    assert r["message"].endswith("\n" + LINE)
    r = cli.say("vote cancel", "solo", "Ana", 1_800_000_010.0)
    assert r["status"] == "cancelled" and "Update available" not in r["message"]  # already told once
    r = cli.say("play solo", "solo2", "Ana", 1_800_000_020.0)
    assert r["status"] == "started"


def test_update_notice_on_shared_round_end(remote, fake):
    join_room(fake)
    st = state(status="over", turn=None, last={"status": "won", "winner": "@ana", "word": "PLANT", "guesses": 3,
                                                "round": 1, "players": 2})
    fake.replies["guess"] = (200, {"ok": True, "status": "won", "word": "PLANT", "state": st})
    r = say("plant")
    assert r["status"] == "won" and r["message"].endswith("\n" + LINE)


def test_update_eligibility_rules():
    assert updates.eligible("new", {"status": "started", "message": "x"})
    assert not updates.eligible("start", {"status": "started", "room": "K7P3", "message": "x"})
    assert not updates.eligible("shared_join", {"status": "shared_joined", "message": "x"})
    assert not updates.eligible("shared_new", {"status": "shared_created", "message": "x"})
    assert updates.eligible("start", {"status": "started", "message": "x"})  # start N outside a room is solo
    assert updates.eligible("x", {"status": "game_over", "message": "x"})


# ---------- 8. timeouts: only the timed-out player is told ----------

def test_timed_out_player_gets_the_time_is_up_notice(fake):
    st = state(you="@ben", host="@ana", turn=turn("@ana", False, 3))
    join_room(fake, st=st, player="@ben")
    r = shared.event("main", ev("turn_skipped", skipped="@ben", next="@ana"))
    assert r["status"] == "turn_skipped" and r["message"].startswith("Time's up. Your turn was skipped.")
    assert r["renders"] == []


def test_next_player_gets_only_the_board_with_the_your_turn_badge(fake):
    join_room(fake, st=state(status="lobby", turn=None, length=None))
    set_state(fake, state(rows=[row("@ben", "CRANE")], turn=turn("@ana", True, 3)))
    r = shared.event("main", ev("your_turn", after_skip="@ben"))
    assert r["status"] == "your_turn" and r["renders"] and r["renders"][0]["your_turn"] is True
    assert "ran out of time" not in r["message"] and r["message"] in ("", HINT)


def test_next_player_does_not_get_the_old_banter_line_again(fake):
    join_room(fake, st=state(status="lobby", turn=None, length=None))
    set_state(fake, state(rows=[row("@ben", "CRANE", note="go go")], turn=turn("@ana", True, 3)))
    shared.event("main", ev("your_turn", seq=1))  # the first YOUR TURN board (shows the banter line)
    st2 = state(rows=[row("@ben", "CRANE", note="go go")], turn=turn("@ana", True, 5))
    set_state(fake, st2)
    r = shared.event("main", ev("your_turn", seq=2, after_skip="@ben"))
    assert "go go" not in r["message"] and r["renders"]


def three_player_state(you, mover, seq=4):
    players = [{"name": n, "color": "#14AAA4", "is_host": n == "@ana", "you": n == you, "turn": n == mover}
               for n in ("@ana", "@ben", "@cy")]
    return state(you=you, players=players, turn=turn(mover, mover == you, seq))


def test_third_waiting_player_hears_nothing_when_someone_times_out(fake):
    # @ben timed out; the server wakes @ben (turn_skipped) and @cy, now on turn (your_turn after_skip). @ana, the
    # waiting 3rd player, gets no wake at all. A stale your_turn wake that reaches @ana adds no text.
    join_room(fake, st=state(status="lobby", turn=None, length=None), player="@ana")
    set_state(fake, three_player_state("@ana", "@cy"))
    r = shared.event("main", ev("your_turn", after_skip="@ben"))
    assert r["status"] == "ignored" and r["message"] == "" and not r["renders"]  # no text, no duplicate board


def test_events_after_a_timeout_never_name_who_ran_out_of_time(fake):
    join_room(fake, st=state(status="lobby", turn=None, length=None), player="@cy")
    set_state(fake, three_player_state("@cy", "@cy"))
    r = shared.event("main", ev("your_turn", after_skip="@ben"))
    assert r["status"] == "your_turn" and "ben" not in r["message"].lower() and r["renders"]
