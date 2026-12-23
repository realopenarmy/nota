"""Fair-play Grok Bot opponent for Nota vs. Bot mode.

Strict fair-play boundary:
- This module NEVER imports store, paths, shared, render, or cli.
- choose_bot_guess accepts ONLY secret_length, public board rows (word, a, b),
  difficulty, and rng (plus optional family flag). It never sees the secret word
  or any chat/game state dict.
- All three tiers pick ONLY from the 5,069 common words in data/words_secret.txt.
- Shorter probes (any legal length <= secret_length) are allowed on all three tiers.
- Skill is purely information strategy (clue partitioning and shared-board parity),
  not vocabulary size.
"""
from __future__ import annotations

import random
from functools import lru_cache
from typing import Sequence

import numpy as np

from . import rules

BOT_NAME = "Grok Bot"
# Casual remembers only this many of the most recent board rows when narrowing candidates.
CASUAL_MEMORY_ROWS = 4
DIFFICULTIES = ("casual", "sharp", "ruthless")
DIFFICULTY_LABELS = {
    "casual": "Casual",
    "sharp": "Sharp",
    "ruthless": "Ruthless",
}

PublicRow = tuple[str, int, int]


def normalize_difficulty(raw: str | None) -> str:
    key = (raw or "sharp").strip().lower()
    if key not in DIFFICULTY_LABELS:
        raise ValueError(f"Unknown difficulty: {raw!r}. Choose Casual, Sharp, or Ruthless.")
    return key


@lru_cache(maxsize=1)
def _word_tables() -> tuple[tuple[str, ...], dict[str, int], np.ndarray, np.ndarray, np.ndarray]:
    """Precompute numpy lookup tables over words_secret.txt for sub-50ms clue scoring."""
    words = rules.secret_words()
    idx = {w: i for i, w in enumerate(words)}
    n = len(words)
    lengths = np.array([len(w) for w in words], dtype=np.int16)
    arr = np.full((n, 10), -1, dtype=np.int8)
    cnt = np.zeros((n, 26), dtype=np.uint8)
    for i, w in enumerate(words):
        for j, ch in enumerate(w):
            c = ord(ch) - 65
            arr[i, j] = c
            cnt[i, c] += 1
    return words, idx, lengths, arr, cnt


@lru_cache(maxsize=1)
def _family_blocked_indices() -> np.ndarray:
    words, idx, *_ = _word_tables()
    blocked = rules.family_blocklist()
    return np.array([idx[w] for w in blocked if w in idx], dtype=np.int64)


def _unpack_row(row: PublicRow | dict) -> tuple[str, int, int]:
    if isinstance(row, dict):
        return str(row["word"]).upper(), int(row["a"]), int(row["b"])
    w, a, b = row
    return str(w).upper(), int(a), int(b)


def _codes_vs(gi: int, cand_idx: np.ndarray, arr: np.ndarray, cnt: np.ndarray) -> np.ndarray:
    a = np.minimum(cnt[gi][None, :], cnt[cand_idx]).sum(axis=1, dtype=np.int16)
    b = ((arr[gi][None, :] == arr[cand_idx]) & (arr[gi][None, :] >= 0)).sum(axis=1, dtype=np.int16)
    return a * 11 + b


def _clue_matrix(pool_idx: np.ndarray, cand_idx: np.ndarray, arr: np.ndarray, cnt: np.ndarray) -> np.ndarray:
    a = np.minimum(cnt[pool_idx][:, None, :], cnt[cand_idx][None, :, :]).sum(axis=2, dtype=np.int16)
    b = ((arr[pool_idx][:, None, :] == arr[cand_idx][None, :, :]) & (arr[pool_idx][:, None, :] >= 0)).sum(
        axis=2, dtype=np.int16
    )
    return a * 11 + b


def public_candidates(
    secret_length: int,
    rows: Sequence[PublicRow | dict],
    *,
    family: bool = False,
) -> tuple[np.ndarray, set[str]]:
    """Rebuild the consistent candidate indices from public board rows alone."""
    words, idx, lengths, arr, cnt = _word_tables()
    cands = np.where(lengths == secret_length)[0]
    if family:
        blocked = _family_blocked_indices()
        if len(blocked) > 0:
            filtered = np.setdiff1d(cands, blocked, assume_unique=True)
            if len(filtered) > 0:
                cands = filtered
    tried: set[str] = set()
    for row in rows:
        w, a, b = _unpack_row(row)
        tried.add(w)
        if len(cands) == 0:
            continue
        gi = idx.get(w)
        if gi is not None:
            code = a * 11 + b
            cs = _codes_vs(gi, cands, arr, cnt)
            cands = cands[(cs == code) & (cands != gi)]
        else:
            keep = [int(c) for c in cands if words[c] != w and rules.clue(words[c], w) == (a, b)]
            cands = np.array(keep, dtype=np.int64)
    return cands, tried


def _score_ruthless(m: np.ndarray, is_cand: np.ndarray, nc: int) -> np.ndarray:
    """Shared-board parity-aware scoring for Ruthless.

    Because the board is shared and the human moves next, handing the opponent a
    size-1 bucket is a gift win. Ruthless maximizes immediate win probability plus
    expected survival/finish value across bucket sizes, with a small entropy tie-breaker.
    """
    p_count = m.shape[0]
    inv_nc = 1.0 / nc
    scores = np.empty(p_count, dtype=np.float64)
    for i in range(p_count):
        bc = np.bincount(m[i])
        nz = bc[bc > 0]
        if len(nz) == 1 and not is_cand[i]:
            scores[i] = -1.0
            continue
        p = nz * inv_nc
        ent = float(-(p * np.log2(p)).sum())
        v = 0.0
        win_counted = False
        for k in nz:
            if k == 1:
                if is_cand[i] and not win_counted:
                    v += 1.0
                    win_counted = True
                else:
                    v += -0.18
            elif k == 2:
                v += 2 * 0.44
            elif k == 3:
                v += 3 * 0.74
            elif k <= 8:
                v += k * 0.86
            elif k <= 18:
                v += k * 0.75
            elif k <= 35:
                v += k * 0.60
            else:
                v += k * 0.45
        scores[i] = v * inv_nc + 0.025 * ent
    return scores


def choose_bot_guess(
    secret_length: int,
    rows: Sequence[PublicRow | dict],
    difficulty: str = "sharp",
    rng: random.Random | None = None,
    *,
    family: bool = False,
) -> str:
    """Choose Grok Bot's next guess using ONLY public board information.

    Never receives the secret word or game state. Always returns an uppercase word
    from words_secret.txt with len(word) <= secret_length that has not been tried.
    """
    tier = normalize_difficulty(difficulty)
    r = rng if rng is not None else random.Random()
    words, idx, lengths, arr, cnt = _word_tables()
    cands, tried = public_candidates(secret_length, rows, family=family)
    if tier == "casual" and len(rows) > CASUAL_MEMORY_ROWS:
        # Human-like memory blur: Casual only holds on to the most recent rows, so older
        # clues can slip. It still never repeats a word already on the board.
        blurred, _ = public_candidates(secret_length, list(rows)[-CASUAL_MEMORY_ROWS:], family=family)
        words_all = _word_tables()[0]
        blurred = np.array([c for c in blurred if words_all[c] not in tried], dtype=np.int64)
        if len(blurred) > 0:
            cands = blurred
    nc = len(cands)

    all_len_ok = np.where(lengths <= secret_length)[0]
    if family:
        blocked = _family_blocked_indices()
        if len(blocked) > 0:
            all_len_ok = np.setdiff1d(all_len_ok, blocked, assume_unique=True)
    if tried:
        tried_idx = np.array([idx[w] for w in tried if w in idx], dtype=np.int64)
        if len(tried_idx) > 0:
            pool = np.setdiff1d(all_len_ok, tried_idx, assume_unique=True)
        else:
            pool = all_len_ok
    else:
        pool = all_len_ok

    if len(pool) == 0:
        # Degenerate fallback if every common word <= secret_length was already tried
        pool = np.where(lengths <= secret_length)[0]

    if nc == 0:
        # Fallback if board rows were somehow inconsistent with words_secret.txt
        same_len = pool[lengths[pool] == secret_length]
        fallback = same_len if len(same_len) > 0 else pool
        return words[int(r.choice(fallback.tolist()))]

    shorter = pool[lengths[pool] < secret_length]

    if tier == "casual":
        # Friendly warm-up (~30% bot win rate when human goes first):
        # Picks common words (full-length or shorter probes), plays loosely and leaves
        # natural openings in the endgame so the human feels rewarded for reading the board.
        if nc == 1:
            probe_chance = 0.70 if (secret_length >= 7 and len(rows) <= 3) else 0.45
            if len(shorter) > 0 and r.random() < probe_chance:
                return words[int(r.choice(shorter.tolist()))]
            return words[int(cands[0])]
        if nc <= 4:
            if len(shorter) > 0 and r.random() < 0.72:
                return words[int(r.choice(shorter.tolist()))]
            return words[int(r.choice(cands.tolist()))]
        if len(shorter) > 0 and r.random() < 0.42:
            return words[int(r.choice(shorter.tolist()))]
        return words[int(r.choice(cands.tolist()))]

    if nc == 1:
        # On 7+ letter boards, the common-word pool is sparse enough that a lucky
        # early clue can collapse to 1 common word while dozens of valid English
        # words still fit. Let Sharp take one natural probe on early turns instead
        # of feeling like a database; Ruthless always calls immediately.
        if tier == "sharp" and secret_length >= 7 and len(rows) <= 3 and len(shorter) > 0:
            if r.random() < 0.55:
                return words[int(r.choice(shorter.tolist()))]
        return words[int(cands[0])]

    if tier == "sharp":
        # Strong club player (~50% bot win rate when human goes first):
        # Calls a candidate once 5 or fewer remain; earlier, picks from the top
        # information-splitting candidates and shorter probes with natural human variety.
        if nc <= 5:
            return words[int(r.choice(cands.tolist()))]
        if len(pool) > 500:
            non_c = np.setdiff1d(pool, cands, assume_unique=True)
            k_extra = min(len(non_c), max(180, 500 - nc))
            extra = np.array(r.sample(non_c.tolist(), k_extra), dtype=np.int64)
            sub_pool = np.concatenate([cands, extra])
        else:
            sub_pool = pool
        is_cand = np.isin(sub_pool, cands)
        m = _clue_matrix(sub_pool, cands, arr, cnt)
        p_count = m.shape[0]
        inv_nc = 1.0 / nc
        vals = np.empty(p_count, dtype=np.float64)
        for i in range(p_count):
            bc = np.bincount(m[i])
            nz = bc[bc > 0]
            p = nz * inv_nc
            ent = float(-(p * np.log2(p)).sum())
            vals[i] = ent + (0.04 if is_cand[i] else 0.0)
        order = np.argsort(-vals)
        top = order[: min(10, len(order))]
        return words[int(sub_pool[int(r.choice(top.tolist()))])]

    # Ruthless (~70% bot win rate when human goes first):
    # Always calls when 2 candidates remain (probing would hand the human the win).
    # Otherwise evaluates full common-word pool (calls + shorter probes) using
    # shared-board parity scoring to avoid gifting size-1 buckets.
    if nc == 2:
        return words[int(cands[0])]

    if len(pool) > 2600 and nc > 150:
        non_c = np.setdiff1d(pool, cands, assume_unique=True)
        extra = np.array(r.sample(non_c.tolist(), 1400), dtype=np.int64)
        sub_pool = np.concatenate([cands, extra])
    else:
        sub_pool = pool
    is_cand = np.isin(sub_pool, cands)
    m = _clue_matrix(sub_pool, cands, arr, cnt)
    scores = _score_ruthless(m, is_cand, nc)
    best_idx = int(np.argmax(scores))
    return words[int(sub_pool[best_idx])]


# ---------- Key-moment banter (public events only, under 100 chars, zero em dashes) ----------

_BANTER: dict[str, dict[str, tuple[str, ...]]] = {
    "casual": {
        "opening": (
            "Let's have some fun. Your move!",
            "Ready when you are. Take the first swing!",
            "Warm-up time. Give me your best opener.",
            "Fresh board, fresh start. You first!",
            "Good to see you. Take the first swing whenever you like.",
        ),
        "big_clue": (
            "Ooh, nice clue! That narrows things down.",
            "Strong read! The board is opening up.",
            "Whoa, that's a big clue.",
            "Nice one! I need to rethink a few things.",
            "That helped a lot. Okay, my turn to keep up.",
        ),
        "zero_zero": (
            "Ha, 0-0! Happens to the best of us.",
            "Nothing there, which actually rules out a lot!",
            "Clean miss! At least we know what's not in it.",
            "Oops, 0-0! That stings a little.",
            "Well, that whiffed. Onward!",
        ),
        "bot_win": (
            "Got it! Great game, want a rematch?",
            "Snuck that one in! Fun round, run it back?",
            "Called it! That was a fun one.",
            "Woohoo, got there first! Good game.",
            "That one is mine! Thanks for the fun round.",
        ),
        "human_win": (
            "You got it! Nicely played.",
            "Clean solve! You read that board great.",
            "Boom, nicely done! Ready for another?",
            "Wow, you got me! Great job.",
            "You beat me fair and square. Nice solving!",
        ),
    },
    "sharp": {
        "opening": (
            "Game on. Let's see who reads the board better.",
            "Your move first. Don't waste it.",
            "Board is set. Show me what you've got.",
            "New round. Let us see who gets there first.",
            "Ready. Open strong.",
        ),
        "big_clue": (
            "Strong clue. I'm paying attention now.",
            "Now it's getting interesting.",
            "Big hit on the board. Race is on.",
            "That clue changes things. Noted.",
            "Solid hit. I will have to work for this one.",
        ),
        "zero_zero": (
            "Zero and zero. Bold, or unlucky?",
            "0-0. Eliminating letters the hard way.",
            "Blank slate on that row. Useful, though.",
            "A clean miss. Those letters are out.",
            "Nothing landed, but it still narrows the field.",
        ),
        "bot_win": (
            "Called it. Close one, run it back?",
            "Beat you to the finish. Rematch?",
            "Locked it in. Want another shot?",
            "Got it first. Good game.",
            "That one goes to me. Another round?",
        ),
        "human_win": (
            "Well played, you beat me to it.",
            "Sharp solve. You earned that one.",
            "Good read. I was one turn behind you.",
            "Nicely done. You read it faster than I did.",
            "You earned that one. Good game.",
        ),
    },
    "ruthless": {
        "opening": (
            "Good luck. You'll need a clean read.",
            "You go first. Make it count.",
            "No warm-ups here. Your move.",
            "Let us begin. Precision wins.",
            "The board is ready. Your move.",
        ),
        "big_clue": (
            "Useful. Noted.",
            "That narrows it. Stay sharp.",
            "Good clue. Don't leave the door open.",
            "Strong clue. I will use it.",
            "That helps. Keep it coming.",
        ),
        "zero_zero": (
            "No letters. The board still tells us plenty.",
            "0-0. Every miss trims the tree.",
            "Nothing matched. Quietly informative.",
            "0-0. Useful elimination.",
            "A miss, but not a wasted turn.",
        ),
        "bot_win": (
            "Solved. Good game.",
            "Closed it out. Try again when ready.",
            "Locked and solved. Rematch?",
            "Solved first. Good game.",
            "Finished it. Another round if you want one.",
        ),
        "human_win": (
            "Ruthless, beaten. That was sharp work.",
            "You beat Ruthless. Well read, I respect that.",
            "Clean win against Ruthless. Tip of the hat.",
            "You outplayed Ruthless. Well done.",
            "Ruthless, beaten cleanly. Respect.",
        ),
    },
}


def detect_turn_moment(
    secret_length: int,
    human_clue: tuple[int, int] | None,
    bot_clue: tuple[int, int] | None,
) -> str | None:
    """Return a key-moment banter event ('zero_zero' or 'big_clue') or None for normal turns."""
    clues = [c for c in (human_clue, bot_clue) if c is not None]
    if any(a == 0 and b == 0 for a, b in clues):
        return "zero_zero"
    for a, b in clues:
        if b >= 2 or a >= 3 or (secret_length <= 3 and a >= 2 and b >= 1):
            return "big_clue"
    return None


def bot_banter(difficulty: str, moment: str, rng: random.Random | None = None,
               avoid: str | None = None) -> str:
    """Pick a short, tier-flavored banter line for a key moment. Never sees the secret.

    avoid: the last banter line Grok Bot said in this round; it is never repeated back-to-back.
    """
    tier = normalize_difficulty(difficulty)
    lines = _BANTER[tier].get(moment)
    if not lines:
        return ""
    r = rng if rng is not None else random.Random()
    choices = [ln for ln in lines if ln != avoid] or list(lines)
    return r.choice(choices)
