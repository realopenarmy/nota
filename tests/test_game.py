from nota import game
from nota.store import empty_chat

T0 = 1_000_000.0


def started(secret="PLANET"):
    st = empty_chat("c")
    r = game.new_game(st, "@mina", T0, secret=secret)
    assert r["status"] == "started" and r["length"] == len(secret)
    assert secret not in r["message"]
    return st


def test_new_game_gating():
    st = started()
    r = game.new_game(st, "@alex", T0 + 5)
    assert r["status"] == "game_active"
    assert "6 letters, 0 guesses so far" in r["message"]
    game.guess(st, "@alex", "stone", T0 + 6)
    assert "1 guess so far" in game.new_game(st, "@sam", T0 + 7)["message"]
    assert st["game"]["secret"] == "PLANET"  # unchanged
    game.guess(st, "@sam", "planet", T0 + 8)
    r = game.new_game(st, "@sam", T0 + 9, secret="CAT")
    assert r["status"] == "started" and st["game"]["secret"] == "CAT" and st["game"]["id"] == "g2"


def test_probe_validation():
    st = started()
    assert game.guess(st, "@a", "PLANETS", T0)["message"] == "PLANETS is too long. The board has 6 letters."
    assert game.guess(st, "@a", "xqzt", T0)["message"] == "XQZT isn't in my word list."
    assert game.guess(st, "@a", "st0ne", T0)["status"] == "rejected"
    assert game.guess(st, "@a", "", T0)["status"] == "rejected"
    r = game.guess(st, "@a", "a", T0)
    assert r["status"] == "probed" and (r["a"], r["b"]) == (1, 0)
    assert st["game"]["probes"][-1]["word"] == "A"
    assert game.guess(st, "@b", "A", T0)["status"] == "repeat"
    assert len(st["game"]["probes"]) == 1


def test_full_length_word_is_a_call_and_wrong_calls_are_free():
    st = started()
    r = game.guess(st, "@a", "planxx", T0)
    assert r["status"] == "rejected" and "isn't in my word list" in r["message"]
    r = game.guess(st, "@a", "planer", T0)
    assert r["status"] == "wrong_call" and (r["a"], r["b"]) == (5, 5)
    assert st["game"]["probes"][-1]["kind"] == "call"
    assert game.guess(st, "@a", "plan", T0)["status"] == "probed"  # shorter: plain clue
    assert st["game"]["probes"][-1]["kind"] == "probe"
    assert st["game"]["status"] == "active"
    assert st["leaderboard"] == {}


def test_no_cap_on_guesses():
    st = started()
    words = ["stone", "plan", "table", "plate", "cane", "lane", "tan", "net", "ale", "pen", "tale", "lean",
             "lent", "plane", "planer", "plants", "planes"]
    for i, w in enumerate(words):
        assert game.guess(st, "@a", w, T0 + i)["status"] in ("probed", "wrong_call")
    assert st["game"]["status"] == "active" and len(st["game"]["probes"]) == len(words)
    assert game.guess(st, "@a", "planet", T0 + 99)["status"] == "won"


def test_no_prompt_mentions_probe_keyword():
    st = empty_chat("c")
    texts = [game.rules_text()["message"], game.new_game(st, "@a", T0, secret="CAT")["message"],
             game.new_game(st, "@a", T0)["message"], game.board(st)["message"]]
    game.guess(st, "@a", "cat", T0)
    texts += [game.new_game(st, "@a", T0, secret="PLANET")["message"], game.guess(st, "@a", "zz", T0)["message"]]
    assert not any("probe WORD" in t or "call WORD" in t or "Probe " in t for t in texts)
    assert "Any word" in game.new_game(empty_chat("d"), "@a", T0, secret="CAT")["message"]


def test_win_scoring_and_leaderboard():
    st = started()
    game.guess(st, "@mina", "stone", T0)
    r = game.guess(st, "@alex", "PLANET", T0 + 1)
    assert r["status"] == "won" and r["points"] == 1 and r["word"] == "PLANET"
    assert r["message"].startswith("@alex called it: PLANET! +1 pt. ")
    assert st["leaderboard"]["@alex"] == {"points": 1, "wins": 1}
    game.new_game(st, "@alex", T0 + 2, secret="CAT")
    game.guess(st, "@alex", "cat", T0 + 3)
    assert st["leaderboard"]["@alex"] == {"points": 2, "wins": 2}
    s = game.scores(st)
    assert s["leaderboard"][0]["player"] == "@alex" and "2 pts \u00b7 2 wins" in s["message"]
    assert game.guess(st, "@alex", "dog", T0 + 4)["status"] == "no_game"


def test_old_saved_scores_rank_by_wins_and_show_points_equal_to_wins():
    st = started()
    # saved before 2026-12-12.2: points were 3 per letter + 10
    st["leaderboard"] = {"@ana": {"points": 28, "wins": 1}, "@ben": {"points": 47, "wins": 2}, "@cy": {"points": 19, "wins": 1}}
    s = game.scores(st)
    assert s["message"] == "Scores\n1. @ben  2 pts \u00b7 2 wins\n2. @ana  1 pt \u00b7 1 win\n3. @cy  1 pt \u00b7 1 win"
    assert s["leaderboard"][0] == {"player": "@ben", "points": 2, "wins": 2}
    assert st["leaderboard"]["@ana"]["points"] == 28  # the saved file itself is left as it was




def test_full_length_probe_of_secret_wins():
    st = started()
    r = game.guess(st, "@sam", "planet", T0)
    assert r["status"] == "won" and r["winner"] == "@sam"


def test_colors_are_stable_and_distinct():
    st = started()
    for p in ("@a", "@b", "@c"):
        game.guess(st, p, "a" if p == "@a" else ("at" if p == "@b" else "an"), T0)
    c = dict(st["colors"])
    assert len(set(c.values())) == 3
    game.guess(st, "@a", "ate", T0)
    assert st["colors"] == c


def test_vote_requires_participation():
    st = started()
    r = game.vote(st, "@lurker", T0)
    assert r["status"] == "rejected" and st["game"]["votes"] == {}


def test_vote_majority_of_active_players():
    st = started()
    for p, w in (("@a", "stone"), ("@b", "plan"), ("@c", "table")):
        game.guess(st, p, w, T0)
    r = game.vote(st, "@a", T0 + 10)
    assert r["status"] == "vote_recorded" and (r["votes"], r["needed"], r["active"]) == (1, 2, 3)
    r = game.vote(st, "@a", T0 + 11)
    assert r["status"] == "vote_recorded" and r["votes"] == 1 and "already voted" in r["message"]
    r = game.vote(st, "@b", T0 + 20, secret="CAT")
    assert r["status"] == "cancelled" and r["word"] == "PLANET"
    assert st["game"]["secret"] == "PLANET" and st["game"]["status"] == "cancelled"
    assert st["history"][-1]["status"] == "cancelled"
    assert st["leaderboard"] == {}
    assert [s["kind"] for s in r["renders"]] == ["cancelled"]
    assert "Type new game to play again." in r["message"]
    assert game.active_game(st) is None


def test_inactive_players_drop_out_of_vote():
    st = started()
    for p, w in (("@a", "stone"), ("@b", "plan"), ("@c", "table"), ("@d", "cane")):
        game.guess(st, p, w, T0)
    # @c and @d go quiet. 11 minutes later @a and @b keep playing.
    game.guess(st, "@a", "plate", T0 + 660)
    r = game.vote(st, "@b", T0 + 661)
    assert r["status"] == "vote_recorded" and (r["votes"], r["needed"], r["active"]) == (1, 2, 2)
    r = game.vote(st, "@a", T0 + 662)
    assert r["status"] == "cancelled"


def test_window_boundary_and_returning_player():
    st = started()
    game.guess(st, "@a", "stone", T0)
    game.guess(st, "@b", "plan", T0)
    # exactly 600 s later @a is still active (inclusive), @b too
    assert game.active_players(st["game"], T0 + 600) == {"@a", "@b"}
    assert game.active_players(st["game"], T0 + 601) == set()
    # @b comes back: guessing makes them active again
    game.guess(st, "@b", "table", T0 + 900)
    assert game.active_players(st["game"], T0 + 900) == {"@b"}


def test_votes_from_inactive_voters_drop_off():
    st = started()
    for p, w in (("@a", "stone"), ("@b", "plan"), ("@c", "table")):
        game.guess(st, p, w, T0)
    game.vote(st, "@a", T0 + 1)
    # @a goes quiet; 11 min later @b and @c are active; @a's vote no longer counts
    game.guess(st, "@c", "cane", T0 + 650)
    r = game.vote(st, "@b", T0 + 660)
    assert r["status"] == "vote_recorded" and (r["votes"], r["needed"], r["active"]) == (1, 2, 2)


def test_solo_vote_cancels_immediately():
    st = started()
    game.guess(st, "@a", "stone", T0)
    assert game.vote(st, "@a", T0 + 5)["status"] == "cancelled"


def test_board_and_no_game_messages():
    st = empty_chat("c")
    assert game.board(st)["status"] == "no_game"
    game.new_game(st, "@a", T0, secret="CAT")
    assert game.board(st)["message"] == "3 letters, 0 guesses so far."
    game.guess(st, "@a", "cat", T0)
    assert "Last word was CAT, won by @a" in game.board(st)["message"]


def test_secret_never_leaks_while_active():
    st = started()
    msgs = [game.guess(st, "@a", w, T0)["message"] for w in ("stone", "planer", "planets")]
    msgs += [game.board(st)["message"], game.new_game(st, "@a", T0)["message"], game.vote(st, "@zz", T0)["message"]]
    assert not any("PLANET " in m or m.endswith("PLANET") or "PLANET." in m for m in msgs)


def test_cancel_does_not_start_a_new_game():
    st = started()
    game.guess(st, "@a", "stone", T0)
    r = game.vote(st, "@a", T0 + 5)
    assert r["status"] == "cancelled"
    assert r["message"] == "Vote passed (1 of 1). The word was PLANET. Type new game to play again."
    assert r["renders"][0]["kind"] == "cancelled" and len(r["renders"]) == 1
    assert st["game"]["status"] == "cancelled"
    assert game.guess(st, "@a", "cane", T0 + 6)["status"] == "no_game"
    r = game.new_game(st, "@a", T0 + 7, secret="CAT")
    assert r["status"] == "started" and st["game"]["secret"] == "CAT"


def test_new_game_length():
    st = empty_chat("c")
    r = game.new_game(st, "@a", T0, length=5)
    assert r["status"] == "started" and r["length"] == 5 and len(st["game"]["secret"]) == 5
    st = empty_chat("d")
    r = game.new_game(st, "@a", T0, length=11)
    assert r["status"] == "rejected" and r["renders"] == []
    assert r["message"] == "Pick a length from 3 to 10, or type new game for a random one."
    r = game.new_game(st, "@a", T0, length=2)
    assert r["status"] == "rejected" and "3 to 10" in r["message"]
    r = game.new_game(st, "@a", T0, length="6")
    assert r["status"] == "started" and r["length"] == 6
