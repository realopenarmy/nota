"""Tests for Nota Play vs Bot (vs. Bot) mode."""
from __future__ import annotations

import inspect
import random
from pathlib import Path

import pytest

from nota import bot, cli, game, render, rules
from nota.store import locked_chat


# ---------- 1. Fair-play secret isolation & solver guarantees ----------

def test_bot_module_has_no_store_access_and_narrow_signature():
    src = Path(bot.__file__).read_text()
    assert "from . import store" not in src
    assert "import store" not in src
    sig = inspect.signature(bot.choose_bot_guess)
    params = list(sig.parameters.keys())
    assert "secret" not in params
    assert "state" not in params
    assert "game" not in params
    assert params[:4] == ["secret_length", "rows", "difficulty", "rng"]


@pytest.mark.parametrize("tier", bot.DIFFICULTIES)
def test_fair_play_secret_swap_produces_identical_guess(tier):
    """Identical public board behind two different consistent secrets MUST produce the exact same guess."""
    # Both WATER and LATER give identical clues against PLANT? Let's find two consistent 5-letter secrets.
    s1, s2 = "WATER", "LATER"
    probe = "STONE"
    c1 = rules.clue(s1, probe)
    c2 = rules.clue(s2, probe)
    assert c1 == c2, f"Expected same clue for {s1} and {s2} vs {probe}"

    rows = [(probe, c1[0], c1[1])]
    g1 = bot.choose_bot_guess(5, rows, tier, random.Random(12345))
    g2 = bot.choose_bot_guess(5, rows, tier, random.Random(12345))
    assert g1 == g2

    # End-to-end through game.bot_guess with swapped secrets in two separate chats
    r1 = cli.run("vs_bot", "fp-chat-1", "@alex", '{"difficulty": "' + tier + '", "length": "5"}',
                 now=1000.0, secret=s1, seed=99)
    r2 = cli.run("vs_bot", "fp-chat-2", "@alex", '{"difficulty": "' + tier + '", "length": "5"}',
                 now=1000.0, secret=s2, seed=99)
    assert r1["status"] == "started" and r2["status"] == "started"

    t1 = cli.run("guess", "fp-chat-1", "@alex", probe, now=1005.0, seed=777, bot_delay=0.0)
    t2 = cli.run("guess", "fp-chat-2", "@alex", probe, now=1005.0, seed=777, bot_delay=0.0)
    assert t1["bot_guess"] == t2["bot_guess"]


@pytest.mark.parametrize("tier", bot.DIFFICULTIES)
def test_common_words_only_and_never_repeats(tier):
    common = set(rules.secret_words())
    secret = "GARDEN"
    rows: list[tuple[str, int, int]] = [("PLANT", *rules.clue(secret, "PLANT"))]
    rng = random.Random(42)
    tried = {"PLANT"}
    for _ in range(5):
        g = bot.choose_bot_guess(len(secret), rows, tier, rng)
        assert g in common
        assert len(g) <= len(secret)
        assert g not in tried
        tried.add(g)
        if g == secret:
            break
        rows.append((g, *rules.clue(secret, g)))


def test_shorter_probes_allowed_on_all_three_tiers():
    """All three tiers can legally play words shorter than the secret length from words_secret.txt."""
    common = set(rules.secret_words())
    for tier in bot.DIFFICULTIES:
        saw_shorter = False
        rng = random.Random(2026)
        for trial in range(40):
            secret_len = 6
            # Provide 1-2 rows so all tiers evaluate mid-game boards
            s = rng.choice([w for w in rules.secret_words() if len(w) == secret_len])
            opener = rng.choice([w for w in rules.secret_words() if len(w) == secret_len and w != s])
            rows = [(opener, *rules.clue(s, opener))]
            g = bot.choose_bot_guess(secret_len, rows, tier, rng)
            assert g in common and len(g) <= secret_len
            if len(g) < secret_len:
                saw_shorter = True
                break
        if tier == "sharp":
            # Sharp prefers full-length words often, so check over a slightly wider board sample
            if not saw_shorter:
                for trial in range(120):
                    s = rng.choice([w for w in rules.secret_words() if len(w) == 7])
                    opener = rng.choice([w for w in rules.secret_words() if len(w) == 7 and w != s])
                    rows = [(opener, *rules.clue(s, opener))]
                    g = bot.choose_bot_guess(7, rows, tier, rng)
                    assert g in common and len(g) <= 7
                    if len(g) < 7:
                        saw_shorter = True
                        break
        assert saw_shorter, f"Expected {tier} to occasionally use shorter probes"


def test_ruthless_calls_when_two_candidates_remain():
    """When exactly 2 candidates remain, Ruthless MUST call one rather than hand the win to the human."""
    # Find a board state with exactly 2 candidates for 5-letter words
    cands, _ = bot.public_candidates(5, [("PLANT", 2, 1), ("STARE", 3, 2)])
    # Construct a synthetic 2-candidate board using two words that share clues against a few probes
    words5 = [w for w in rules.secret_words() if len(w) == 5]
    # Use a deterministic search for a 2-candidate board
    rng = random.Random(7)
    rows = None
    two_cands = None
    for _ in range(200):
        s = rng.choice(words5)
        cur = []
        for _step in range(5):
            g = rng.choice(words5)
            if g == s:
                continue
            cur.append((g, *rules.clue(s, g)))
            cs, _ = bot.public_candidates(5, cur)
            if len(cs) == 2:
                rows = cur
                two_cands = {rules.secret_words()[int(i)] for i in cs}
                break
        if rows:
            break
    assert rows is not None and two_cands is not None
    pick = bot.choose_bot_guess(5, rows, "ruthless", random.Random(1))
    assert pick in two_cands


def test_family_mode_blocks_crude_words():
    blocked = rules.family_blocklist()
    assert len(blocked) > 0
    r = cli.say("family on", "fam-bot", "@alex", now=1000.0)
    assert r["status"] == "family_set" and r["family"] is True
    r = cli.run("vs_bot", "fam-bot", "@alex", '{"difficulty": "casual", "length": "4"}',
                now=1001.0, secret="WORD", seed=1)
    assert r["status"] == "started"
    # Pick a 4-letter word from the blocklist that is also a valid word
    bad = next((w for w in sorted(blocked) if len(w) == 4 and rules.is_word(w)), None)
    if bad:
        rej = cli.say(bad, "fam-bot", "@alex", now=1002.0)
        assert rej["status"] == "rejected"
        assert "Family mode" in rej["message"]
    # Bot guess with family=True never returns a blocked word
    g = bot.choose_bot_guess(4, [], "casual", random.Random(5), family=True)
    assert g not in blocked


# ---------- 2. Command parsing & 3-button difficulty prompt ----------

@pytest.mark.parametrize("phrase", [
    "vs bot",
    "vs. bot",
    "play vs bot",
    "play vs. bot",
    "vs grok bot",
    "play vs grok bot",
])
def test_bare_vs_bot_aliases_prompt_three_tiers(phrase):
    r = cli.say(phrase, f"chat-{phrase}", "@alex", now=1000.0)
    assert r["status"] == "choose_difficulty"
    labels = [b["label"] for b in r["buttons"]]
    values = [b["value"] for b in r["buttons"]]
    assert labels == ["Casual", "Sharp", "Ruthless"]
    assert values == ["vs bot casual", "vs bot sharp", "vs bot ruthless"]
    assert chr(0x2014) not in r["message"]


def test_vs_bot_with_length_preserves_length_in_buttons():
    r = cli.say("vs bot 5", "chat-len5", "@alex", now=1000.0)
    assert r["status"] == "choose_difficulty"
    assert [b["value"] for b in r["buttons"]] == [
        "vs bot casual 5",
        "vs bot sharp 5",
        "vs bot ruthless 5",
    ]


@pytest.mark.parametrize("phrase,exp_tier,exp_len", [
    ("vs bot casual", "casual", None),
    ("vs bot sharp", "sharp", None),
    ("vs bot ruthless", "ruthless", None),
    ("vs. bot sharp 5", "sharp", 5),
    ("vs bot 5 sharp", "sharp", 5),
    ("play vs grok bot ruthless 6", "ruthless", 6),
    ("play vs bot casual 4", "casual", 4),
])
def test_vs_bot_direct_start_with_tier_and_length(phrase, exp_tier, exp_len):
    chat = f"direct-{phrase}"
    r = cli.say(phrase, chat, "@alex", now=1000.0)
    assert r["status"] == "started"
    assert r["mode"] == "bot"
    assert r["difficulty"] == exp_tier
    if exp_len is not None:
        assert r["length"] == exp_len
    assert r["image"] and Path(r["image"]).is_file()
    assert chr(0x2014) not in r["message"]


# ---------- 3. Turn flow, wins, rematch, stop/quit/leave, scores ----------

def test_human_goes_first_and_wins_with_rematch_and_scores():
    chat = "bot-human-win"
    start = cli.run("vs_bot", chat, "@alex", '{"difficulty": "ruthless", "length": "5"}',
                    now=1000.0, secret="WATER", seed=10)
    assert start["status"] == "started"
    assert "You go first" in start["message"]
    assert start["image"] and "-yt" in start["image"]

    # First guess (not winning): bot replies in same turn
    turn1 = cli.run("guess", chat, "@alex", "PLANT", now=1005.0, seed=11, bot_delay=0.0)
    assert turn1["mode"] == "bot"
    assert turn1["status"] in ("wrong_call", "probed", "won")
    if turn1["status"] != "won":
        assert turn1["bot_guess"]
        assert turn1["image"] and Path(turn1["image"]).is_file()
        assert "-yt" in turn1["image"]

        # Human wins on turn 2
        win = cli.run("guess", chat, "@alex", "WATER", now=1010.0, seed=12, bot_delay=0.0)
        assert win["status"] == "won"
        assert win["winner"] == "@alex"
        assert [b["label"] for b in win["buttons"]] == ["Rematch (Ruthless)", "Change level", "Not now"]
        assert "Ruthless" in win["message"]  # special respect when beating Ruthless
        assert chr(0x2014) not in win["message"]
        assert win["image"] and Path(win["image"]).is_file()

        # Scores track vs. Grok Bot record
        sc = cli.say("scores", chat, "@alex", now=1015.0)
        assert sc["status"] == "scores"
        assert "vs. Grok Bot: 1-0" in sc["message"]
        assert "Ruthless 1-0" in sc["message"]

        # Rematch starts another Ruthless 5-letter game
        rm = cli.say("rematch", chat, "@alex", now=1020.0)
        assert rm["status"] == "started"
        assert rm["mode"] == "bot"
        assert rm["difficulty"] == "ruthless"
        assert rm["length"] == 5


def test_bot_win_flow_and_not_now():
    chat = "bot-wins"
    # Start a 5-letter Sharp game with secret WATER
    cli.run("vs_bot", chat, "@alex", '{"difficulty": "sharp", "length": "5"}',
            now=1000.0, secret="WATER", seed=1)
    # Seed the board with probes that leave WATER as the ONLY consistent candidate
    with locked_chat(chat) as st:
        g = st["game"]
        for w in ("LATER", "WAFER", "WAGER", "WAVER"):
            a, b = rules.clue("WATER", w)
            g["probes"].append({"player": "@alex", "word": w, "a": a, "b": b, "kind": "call", "t": 1001.0})
    # Human plays a non-winning probe -> Grok Bot sees 1 candidate (WATER) and wins!
    res = cli.run("guess", chat, "@alex", "CAT", now=1005.0, seed=2, bot_delay=0.0)
    assert res["status"] == "won"
    assert res["winner"] == bot.BOT_NAME
    assert res["word"] == "WATER"
    assert [b["label"] for b in res["buttons"]] == ["Rematch (Sharp)", "Change level", "Not now"]
    assert res["image"] and Path(res["image"]).is_file()

    # Check scores show 0-1
    sc = cli.say("scores", chat, "@alex", now=1006.0)
    assert "vs. Grok Bot: 0-1" in sc["message"]

    # Clicking "Not now" replies cleanly
    nn = cli.say("not now", chat, "@alex", now=1007.0)
    assert nn["status"] == "not_now"
    assert "vs bot" in nn["message"]


def test_another_round_alias_works_for_bot_rematch():
    chat = "bot-another-round"
    cli.run("vs_bot", chat, "@alex", '{"difficulty": "casual", "length": "4"}',
            now=1000.0, secret="WORD", seed=1)
    cli.run("guess", chat, "@alex", "WORD", now=1005.0, seed=2, bot_delay=0.0)
    rm = cli.say("another round", chat, "@alex", now=1010.0)
    assert rm["status"] == "started"
    assert rm["mode"] == "bot"
    assert rm["difficulty"] == "casual"
    assert rm["length"] == 4


def test_stop_quit_leave_and_cancel_in_bot_game():
    chat = "bot-stop"
    cli.run("vs_bot", chat, "@alex", '{"difficulty": "sharp", "length": "5"}',
            now=1000.0, secret="WATER", seed=1)
    # "stop the game" confirms ending the vs. Bot round
    s = cli.say("stop the game", chat, "@alex", now=1002.0)
    assert s["status"] == "disambiguate"
    assert "vs. Bot" in s["message"]
    assert any(b["value"] == "vote cancel" for b in s["buttons"])

    # "vote cancel" cancels and reveals the secret
    c = cli.say("vote cancel", chat, "@alex", now=1003.0)
    assert c["status"] == "cancelled"
    assert c["word"] == "WATER"
    assert [b["label"] for b in c["buttons"]] == ["Rematch (Sharp)", "Change level", "Not now"]


# ---------- 4. Key-moment banter & banter off suppression ----------

def test_banter_off_suppresses_all_bot_banter():
    chat = "bot-banter-off"
    cli.say("banter off", chat, "@alex", now=1000.0)

    # Opening: no banter line (only the 1-line header)
    start = cli.run("vs_bot", chat, "@alex", '{"difficulty": "sharp", "length": "5"}',
                    now=1001.0, secret="WATER", seed=1)
    assert "\n" not in start["message"]

    # 0-0 miss (would normally trigger zero_zero banter): suppressed!
    turn = cli.run("guess", chat, "@alex", "BUMPY", now=1002.0, seed=2, bot_delay=0.0)
    assert turn["banter_moment"] is None
    assert turn["message"] == ""

    # Win: no banter line (only the 1-line win header)
    win = cli.run("guess", chat, "@alex", "WATER", now=1003.0, seed=3, bot_delay=0.0)
    assert win["status"] == "won"
    assert "\n" not in win["message"]


def test_banter_key_moments_and_zero_em_dashes():
    # Verify all banter lines across all tiers/moments are short and have zero em dashes
    for tier, moments in bot._BANTER.items():
        for moment, lines in moments.items():
            assert len(lines) >= 1
            for line in lines:
                assert len(line) < 100, f"Banter too long ({len(line)}): {line}"
                assert chr(0x2014) not in line, f"Em dash found in {tier}/{moment}: {line}"

    # Verify detect_turn_moment fires only on key moments
    assert bot.detect_turn_moment(5, (0, 0), (1, 0)) == "zero_zero"
    assert bot.detect_turn_moment(5, (1, 0), (0, 0)) == "zero_zero"
    assert bot.detect_turn_moment(5, (3, 1), (1, 0)) == "big_clue"
    assert bot.detect_turn_moment(5, (2, 2), (1, 0)) == "big_clue"
    assert bot.detect_turn_moment(5, (1, 0), (2, 0)) is None


# ---------- 5. Light & Dark board rendering with Grok Bot label & YOUR TURN ----------

def test_light_and_dark_bot_board_rendering():
    chat = "bot-render"
    cli.run("vs_bot", chat, "@alex", '{"difficulty": "sharp", "length": "5"}',
            now=1000.0, secret="WATER", seed=1)
    t1 = cli.run("guess", chat, "@alex", "PLANT", now=1002.0, seed=2, bot_delay=0.0)
    light_img = Path(t1["image"])
    assert light_img.is_file()
    assert "-yt" in light_img.name
    assert "-dark" not in light_img.name

    # Switch to dark mode mid-round -> re-renders bot board in dark theme
    dm = cli.say("dark mode", chat, "@alex", now=1003.0)
    assert dm["status"] == "theme_set"
    assert dm["theme"] == "dark"
    dark_img = Path(dm["image"])
    assert dark_img.is_file()
    assert "-dark" in dark_img.name
    assert "-yt" in dark_img.name

    # Board spec contains Grok Bot header and both players
    with locked_chat(chat) as st:
        spec = game.bot_board_spec(st, st["game"], your_turn=True)
    assert spec["header_label"] == "vs. Grok Bot · Sharp"
    assert [p["name"] for p in spec["players"]] == ["@alex", "Grok Bot"]
    assert spec["your_turn"] is True


# ---------- 6. Switching from a shared room asks before leaving ----------

def test_vs_bot_in_shared_room_asks_before_leaving(monkeypatch):
    from nota import shared
    monkeypatch.setattr(shared, "current_room", lambda chat: "ABCD")
    r = cli.say("vs bot sharp 5", "room-chat", "@alex", now=1000.0)
    assert r["status"] == "confirm_leave"
    assert r["room"] == "ABCD"
    assert any(b["value"] == "leave and vs bot sharp 5" for b in r["buttons"])


def test_vs_bot_host_player_displays_as_you():
    from nota import store
    res = cli.run("vs_bot", "host-label", "host", '{"difficulty": "sharp", "length": "5"}', msg_id="m1")
    assert res["status"] == "started"
    with store.locked_chat("host-label") as st:
        assert st["game"]["human"] == "You"
        spec = game.bot_board_spec(st, st["game"])
        assert spec["players"][0]["name"] == "You"
    res2 = cli.run("guess", "host-label", "host", "PLANT", msg_id="m2")
    assert res2["status"] in ("wrong_call", "won")
    with store.locked_chat("host-label") as st2:
        rows = st2["game"]["probes"] if st2.get("game") else st2["history"][-1]["probes"]
        assert rows[0]["player"] == "You"


def test_no_game_mentions_all_three_modes():
    msg = game.no_game()["message"].lower()
    assert "new game" in msg and "vs bot" in msg and "new shared game" in msg


def test_vs_bot_random_length_defaults_to_4_to_6_and_explicit_7_works():
    seen_lens = set()
    for i in range(25):
        res = cli.run("vs_bot", f"bot-len-{i}", "You", '{"difficulty": "sharp"}', msg_id=f"m{i}", seed=100 + i)
        assert res["status"] == "started"
        assert res["length"] in (4, 5, 6)
        seen_lens.add(res["length"])
    assert len(seen_lens) >= 2

    res7 = cli.run("vs_bot", "bot-len-explicit-7", "You", '{"difficulty": "sharp", "length": "7"}', msg_id="m7", seed=77)
    assert res7["status"] == "started"
    assert res7["length"] == 7


def test_vs_bot_7_letter_softening_keeps_ruthless_surgical_and_fair():
    # After STRONG (2-0) and READERS (5-4), only 1 common 7-letter word (REPAIRS) remains.
    rows = [("STRONG", 2, 0), ("READERS", 5, 4)]
    # Ruthless always calls immediately
    assert bot.choose_bot_guess(7, rows, "ruthless", random.Random(1)) == "REPAIRS"
    # Sharp softens early 7-letter snipes across seeds (sometimes probes, sometimes calls)
    sharp_picks = {bot.choose_bot_guess(7, rows, "sharp", random.Random(s)) for s in range(30)}
    assert "REPAIRS" in sharp_picks
    assert len(sharp_picks) > 1


# ---------- 6. Rematch / Change level, Casual memory blur, no back-to-back banter ----------



def _casual_win_buttons(chat, tier, secret="WATER"):
    cli.run("vs_bot", chat, "@alex", '{"difficulty": "%s", "length": "%d"}' % (tier, len(secret)),
            now=1000.0, secret=secret, seed=1)
    return cli.run("guess", chat, "@alex", secret, now=1005.0, seed=2, bot_delay=0.0)


def test_end_of_round_offers_rematch_tier_change_level_and_not_now():
    for tier, label in (("casual", "Casual"), ("sharp", "Sharp"), ("ruthless", "Ruthless")):
        win = _casual_win_buttons(f"btn-{tier}", tier)
        assert win["status"] == "won"
        assert win["buttons"] == [
            {"label": f"Rematch ({label})", "value": "rematch"},
            {"label": "Change level", "value": "vs bot"},
            {"label": "Not now", "value": "not now"},
        ]


def test_change_level_opens_tier_picker_after_round():
    chat = "btn-change"
    _casual_win_buttons(chat, "casual")
    pick = cli.say("vs bot", chat, "@alex", now=1010.0)
    assert pick["status"] == "choose_difficulty"
    assert pick["message"] == "Pick Grok Bot's level:"
    assert [b["label"] for b in pick["buttons"]] == ["Casual", "Sharp", "Ruthless"]
    nxt = cli.say("vs bot ruthless", chat, "@alex", now=1012.0)
    assert nxt["status"] == "started" and nxt["difficulty"] == "ruthless"


def test_not_now_after_bot_round_mentions_all_three_modes():
    chat = "btn-notnow"
    _casual_win_buttons(chat, "sharp")
    nn = cli.say("not now", chat, "@alex", now=1010.0)
    assert nn["status"] == "not_now"
    for phrase in ("vs bot", "new game", "new shared game"):
        assert phrase in nn["message"]
    assert chr(0x2014) not in nn["message"]


def test_casual_memory_blur_only_uses_recent_rows_and_stays_fair():
    assert bot.CASUAL_MEMORY_ROWS == 4
    # Older rows that contradict the recent ones: Casual may forget them, Sharp/Ruthless never do.
    # Board: an old 0-0 row plus recent rows. Build a case where the full-history candidate set
    # differs from the last-4-rows set.
    secrets = [w for w in rules.secret_words() if len(w) == 5]
    found = None
    rng = random.Random(7)
    for _ in range(400):
        secret = rng.choice(secrets)
        rows = []
        for _k in range(7):
            g = rng.choice(secrets)
            if g == secret or any(g == r[0] for r in rows):
                continue
            a, b = rules.clue(secret, g)
            rows.append((g, a, b))
        if len(rows) < 6:
            continue
        full, tried = bot.public_candidates(5, rows)
        recent, _ = bot.public_candidates(5, rows[-4:])
        if len(recent) > len(full) + 3:
            found = (rows, full, recent, tried)
            break
    assert found, "expected a board where older clues matter"
    rows, full, recent, tried = found
    words = bot._word_tables()[0]
    full_words = {words[i] for i in full}
    blurred_words = {words[i] for i in recent} - tried
    extra = blurred_words - full_words
    assert extra  # Casual's blurred view includes words older clues ruled out
    # Casual never repeats a tried word, and its picks come from common words
    for s in range(60):
        pick = bot.choose_bot_guess(5, rows, "casual", random.Random(s))
        assert pick in rules.secret_words()
        assert pick not in tried


def test_casual_is_weaker_than_sharp_with_memory_blur():
    # Casual should not snipe the one consistent word as reliably as Sharp when older clues are forgotten.
    secrets = [w for w in rules.secret_words() if len(w) == 5]
    rng = random.Random(11)
    casual_hits = sharp_hits = boards = 0
    words = bot._word_tables()[0]
    for _ in range(3000):
        if boards >= 40:
            break
        secret = rng.choice(secrets)
        rows = []
        for _k in range(8):
            g = rng.choice(secrets)
            if g == secret or any(g == r[0] for r in rows):
                continue
            a, b = rules.clue(secret, g)
            rows.append((g, a, b))
        if len(rows) < 6:
            continue
        full, _ = bot.public_candidates(5, rows)
        if len(full) != 1 or words[full[0]] != secret:
            continue
        boards += 1
        casual_hits += sum(bot.choose_bot_guess(5, rows, "casual", random.Random(s)) == secret for s in range(10))
        sharp_hits += sum(bot.choose_bot_guess(5, rows, "sharp", random.Random(s)) == secret for s in range(10))
    assert boards >= 10
    assert casual_hits < sharp_hits


def test_bot_banter_never_repeats_last_line_back_to_back():
    for tier, moments in bot._BANTER.items():
        for moment, lines in moments.items():
            assert len(lines) >= 5, f"{tier}/{moment} should have varied lines"
            assert len(set(lines)) == len(lines)
            for last in lines:
                for s in range(40):
                    assert bot.bot_banter(tier, moment, random.Random(s), avoid=last) != last


def test_bot_game_tracks_last_banter_and_avoids_repeats_across_rounds():
    chat = "banter-track"
    start = cli.run("vs_bot", chat, "@alex", '{"difficulty": "casual", "length": "5"}',
                    now=1000.0, secret="QUEEN", seed=3)
    with locked_chat(chat) as st:
        opening = st.get("last_bot_banter")
    assert opening and opening in start["message"]
    # Mid-round turns never carry bot banter: just the clean board
    t = 1001.0
    for w in ("STOMP", "FUZZY", "BAKER", "CIVIC"):
        r = cli.run("guess", chat, "@alex", w, now=t, seed=int(t), bot_delay=0.0)
        t += 1
        if r["status"] == "won":
            break
        assert r["message"] == ""
        assert r["banter_moment"] is None
        assert r["image"]
    # End the round, then rematch: the new opening never repeats the previous banter line
    cli.say("vote cancel", chat, "@alex", now=t + 1)
    with locked_chat(chat) as st:
        prev = st.get("last_bot_banter")
    for i in range(12):
        nxt = cli.say("rematch", chat, "@alex", now=t + 10 + i)
        assert nxt["status"] == "started"
        with locked_chat(chat) as st:
            cur = st.get("last_bot_banter")
        assert cur and cur != prev
        prev = cur
        cli.say("vote cancel", chat, "@alex", now=t + 10.5 + i)
