"""Pure game math: clues, scoring, word lists. No I/O besides reading word lists."""
from __future__ import annotations

import random
from collections import Counter
from functools import lru_cache

from .paths import DATA

ACTIVE_WINDOW_S = 600  # 10 minutes
WHOLE_WORD_BONUS = 10
LENGTH_WEIGHTS = {3: 0.35, 4: 1.0, 5: 1.0, 6: 1.0, 7: 1.0, 8: 0.9, 9: 0.45, 10: 0.3}


def clue(secret: str, guess: str) -> tuple[int, int]:
    """A = letters in common (multiset intersection), B = same letter in the same slot from the left."""
    s, g = secret.upper(), guess.upper()
    a = sum((Counter(s) & Counter(g)).values())
    b = sum(1 for x, y in zip(s, g) if x == y)
    return a, b


def call_points(secret: str, guess: str) -> int:
    """1 point per win (2026-12-12.2); 0 for anything but the secret. Length no longer matters."""
    return 1 if guess.upper() == secret.upper() else 0


@lru_cache(maxsize=1)
def _valid_blob() -> bytes:
    """words_valid.txt as one lowercase blob, newline-delimited and newline-wrapped.
    Membership is a substring search (about 1 ms) instead of building a 172k-entry set (about 50 ms)."""
    return b"\n" + (DATA / "words_valid.txt").read_bytes().strip() + b"\n"


def valid_words() -> frozenset[str]:
    """Full set, for tools and tests. Not used on the hot path."""
    return frozenset(w.upper() for w in _valid_blob().decode().split())


@lru_cache(maxsize=1)
def secret_words() -> tuple[str, ...]:
    return tuple(w.strip().upper() for w in (DATA / "words_secret.txt").read_text().split())


def is_word(word: str) -> bool:
    w = word.lower()
    return w.isascii() and w.isalpha() and (b"\n" + w.encode() + b"\n") in _valid_blob()


def normalize(word: str) -> str:
    return "".join(word.split()).upper()


@lru_cache(maxsize=1)
def secret_lengths() -> tuple[int, ...]:
    """Lengths the secret list actually has, sorted."""
    return tuple(sorted({len(w) for w in secret_words()}))


def length_bounds() -> tuple[int, int]:
    ls = secret_lengths()
    return ls[0], ls[-1]


def length_error() -> str:
    lo, hi = length_bounds()
    return f"Pick a length from {lo} to {hi}, or type new game for a random one."


def requested_length(raw: int | str | None) -> tuple[int | None, str | None]:
    """Parse an optional length. Returns (n, None), (None, None) if omitted, or (None, error)."""
    if raw is None or raw == "":
        return None, None
    try:
        n = int(raw)
    except (TypeError, ValueError):
        return None, length_error()
    if n not in secret_lengths():
        return None, length_error()
    return n, None


def pick_secret(rng: random.Random | None = None, avoid: set[str] | frozenset[str] = frozenset(),
                length: int | None = None) -> str:
    rng = rng or random.SystemRandom()
    def pool_for(avoid_set):
        return [w for w in secret_words() if w not in avoid_set and (length is None or len(w) == length)]
    pool = pool_for(avoid) or pool_for(frozenset()) or list(secret_words())
    weights = [LENGTH_WEIGHTS.get(len(w), 0.2) for w in pool]
    return rng.choices(pool, weights=weights, k=1)[0]


@lru_cache(maxsize=1)
def family_blocklist() -> frozenset[str]:
    """Uppercase words filtered out when family-friendly mode is on."""
    p = DATA / "family_blocklist.txt"
    if not p.is_file():
        return frozenset()
    return frozenset(
        line.strip().upper()
        for line in p.read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    )
