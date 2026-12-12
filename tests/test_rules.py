import random

import pytest

from nota import rules


@pytest.mark.parametrize("secret,guess,expected", [
    ("WATER", "PLAY", (1, 0)),
    ("WATER", "WA", (2, 2)),
    ("BOOKS", "BOOST", (4, 3)),
    ("PLANET", "STONE", (3, 2)),
    ("PLANET", "PLAN", (4, 4)),
    ("PLANET", "TABLE", (4, 1)),
    ("PLANET", "PLATE", (5, 4)),
    ("PLANET", "CANE", (3, 0)),
    ("PLANET", "PLANET", (6, 6)),
    ("WATER", "TREAT", (4, 0)),    # GUIDE.md example
    ("LEVEL", "EEL", (3, 1)),      # E counted twice, L once; the 2nd E is in place
    ("APPLE", "PAPA", (3, 1)),     # repeats only count once per copy in both
    ("PLANET", "A", (1, 0)),
    ("planet", "plate", (5, 4)),   # case-insensitive
])
def test_clue(secret, guess, expected):
    assert rules.clue(secret, guess) == expected


def test_call_points():
    assert rules.call_points("PLANET", "PLANET") == 1  # 1 point per win, any length
    assert rules.call_points("CAT", "CAT") == 1
    assert rules.call_points("PLANET", "PLANER") == 0


def test_dictionary():
    assert rules.is_word("planet") and rules.is_word("A") and rules.is_word("I")
    assert not rules.is_word("xqzt")
    assert len(rules.valid_words()) > 150_000


def test_secret_list_is_clean_and_valid():
    words = rules.secret_words()
    assert len(words) > 3000
    valid = rules.valid_words()
    assert all(w in valid and 3 <= len(w) <= 10 and w.isalpha() for w in words)
    for bad in ("SEX", "KILL", "DRUG", "NAZI", "PORN"):
        assert bad not in words


def test_pick_secret_weighted_toward_mid_lengths():
    rng = random.Random(7)
    picks = [rules.pick_secret(rng) for _ in range(3000)]
    mid = sum(1 for w in picks if 4 <= len(w) <= 8)
    assert mid / len(picks) > 0.75
    assert all(w in rules.secret_words() for w in picks)


def test_pick_secret_avoids_recent():
    rng = random.Random(1)
    avoid = set(rules.secret_words()[:-1])
    assert rules.pick_secret(rng, avoid) == rules.secret_words()[-1]


def test_secret_lengths_are_3_to_10():
    assert rules.secret_lengths() == tuple(range(3, 11))
    assert rules.length_bounds() == (3, 10)
    assert rules.requested_length(None) == (None, None)
    assert rules.requested_length(5) == (5, None)
    n, err = rules.requested_length(11)
    assert n is None and "3 to 10" in err


def test_pick_secret_of_given_length():
    rng = random.Random(3)
    picks = [rules.pick_secret(rng, length=5) for _ in range(40)]
    assert all(len(w) == 5 and w in rules.secret_words() for w in picks)
