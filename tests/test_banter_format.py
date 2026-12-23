"""Guess-plus-banter typed in an unacceptable format during an active round gets a one-line nudge, never dead air."""
from test_batch_2026_12_20 import fake, join_room, row, set_state, state, turn  # noqa: F401  (fake is a fixture)

from nota import cli

ONE = "Send one word to guess."
SPACE = "Use a space after your guess for banter (like PLANT beat that), or send one word to guess."
OFF = "Banter is off. Send one word to guess, or type banter on."


# ---------- solo ----------

def test_solo_punctuated_guess_note_nudges_but_plain_multiword_stays_quiet():
    chat = "solo-fmt"
    cli.run("new", chat, "@ana", secret="PLANT")
    r = cli.say("Haha, fair enough", chat, "@ana")
    assert r["status"] == "one_word_only" and r["message"] == ONE
    r = cli.say("Plant: beat that", chat, "@ana")
    assert r["status"] == "one_word_only" and r["message"] == ONE
    # plain "WORD note" in solo stays quiet (solo can run in group chats)
    assert cli.say("Haha fair enough", chat, "@ana")["status"] == "ignored"
    assert cli.say("hello there friend", chat, "@ana")["status"] == "ignored"
    # questions are chat
    assert cli.say("Haha, did it start?", chat, "@ana")["status"] == "ignored"
    # the round was not touched
    assert cli.run("board", chat, None)["message"].startswith("5 letters, 0 guesses")


def test_solo_idle_punctuated_message_stays_quiet():
    assert cli.say("Haha, fair enough", "solo-idle", "@ana")["status"] == "ignored"
    assert cli.say("Haha fair enough", "solo-idle", "@ana")["status"] == "ignored"


# ---------- vs. Bot ----------

def test_vs_bot_punctuated_and_plain_guess_note_nudge():
    chat = "bot-fmt"
    cli.run("vs_bot", chat, "host", '{"difficulty": "casual", "length": "5"}', secret="QUEEN", seed=1)
    for text in ("Haha, fair enough", "Plant: beat that", "Haha fair enough"):
        r = cli.say(text, chat, "host")
        assert r["status"] == "one_word_only" and r["message"] == ONE, text
        assert chr(0x2014) not in r["message"]
    assert cli.say("Haha, did it start?", chat, "host")["status"] == "ignored"
    assert cli.run("board", chat, None)["message"].startswith("5 letters, 0 guesses")
    # a real guess still works afterwards
    g = cli.run("guess", chat, "host", "HAHA", bot_delay=0.0)
    assert g["status"] in ("wrong_call", "probed", "won")


def test_vs_bot_after_round_over_stays_quiet():
    chat = "bot-over"
    cli.run("vs_bot", chat, "host", '{"difficulty": "casual", "length": "5"}', secret="QUEEN", seed=1)
    cli.run("guess", chat, "host", "QUEEN", bot_delay=0.0)
    assert cli.say("Haha, fair enough", chat, "host")["status"] == "ignored"
    assert cli.say("Haha fair enough", chat, "host")["status"] == "ignored"


# ---------- shared rooms ----------

def _active_room(fake, chat="main"):
    join_room(fake, chat=chat)
    set_state(fake, state())
    cli.say("board", chat, "@ana")  # the chat has seen the current board: nothing to catch up


def test_shared_punctuated_guess_note_nudges_with_space_hint(fake):
    _active_room(fake)
    r = cli.say("Haha, fair enough", "main", "@ana")
    assert r["status"] == "bad_banter_format" and r["message"] == SPACE
    r = cli.say("Plant: beat that", "main", "@ana")
    assert r["status"] == "bad_banter_format" and r["message"] == SPACE
    assert not [c for c in fake.calls if c[0].endswith("/guess")]


def test_shared_plain_guess_note_still_plays_with_banter(fake):
    _active_room(fake)
    fake.replies["guess"] = (200, {"ok": True, "status": "probed", "word": "HAHA", "a": 0, "b": 0,
                                   "kind": "call", "next": "@ben", "state": state(rows=[row("@ana", "HAHA", 0, 0)])})
    r = cli.say("Haha fair enough", "main", "@ana")
    assert r["status"] != "ignored"
    calls = [c for c in fake.calls if c[0].endswith("/guess")]
    assert calls and calls[-1][1].get("note") == "fair enough"


def test_shared_punctuated_guess_note_with_banter_off(fake):
    _active_room(fake)
    cli.say("banter off", "main", "@ana")
    r = cli.say("Haha, fair enough", "main", "@ana")
    assert r["status"] == "banter_off" and r["message"] == OFF


def test_shared_question_and_missed_board_still_catch_up(fake):
    join_room(fake)
    set_state(fake, state(rows=[row()], turn=turn()))
    r = cli.say("hey, did it start?", "main", "@ana")
    assert r["status"] == "catch_up" and r["images"]
    set_state(fake, state(rows=[row(), row("@cy", "CRANE", 2, 1)], turn=turn(seq=3)))
    r = cli.say("Haha, fair enough", "main", "@ana")
    assert r["status"] == "catch_up" and r["images"]


def test_shared_lobby_punctuated_message_stays_quiet(fake):
    lobby = state(status="lobby", turn=None, length=None)
    join_room(fake, st=lobby)
    set_state(fake, lobby)
    assert cli.say("Haha, fair enough", "main", "@ana")["status"] == "ignored"
