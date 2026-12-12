"""Board is the original notebook layout on a wide card that fills a phone chat."""
from pathlib import Path

from PIL import Image

from nota import render
from nota.render import italic, _fit


def _row(player, word, a, b, kind="probe", color="#FF573E"):
    return {"player": player, "word": word.upper(), "a": a, "b": b, "kind": kind, "color": color}


def test_geometry_spans_the_wide_card():
    assert render.W == 1080
    assert render.BOARD_W == 1920
    g6 = render._geometry(6)
    assert g6["tile"] >= 180  # was 88 on the 1080 card, then 104
    assert g6["clue_x"] + g6["clue_w"] >= render.BOARD_W - 40  # clues sit near the right edge
    assert g6["name_x"] >= g6["bind"]
    for n in range(3, 11):
        g = render._geometry(n)
        assert g["tile"] >= 110
        assert g["clue_x"] + g["clue_w"] >= render.BOARD_W - 40
        assert g["tiles_x"] + g["tiles_w"] <= g["clue_x"]


def test_owner_name_fits_in_the_name_column():
    g = render._geometry(6)
    nf = italic(36, 460)
    assert _fit("RealOpenArmy", nf, g["name_w"] - 40) == "RealOpenArmy"


def test_board_is_a_wide_notebook(tmp_path):
    rows = [
        _row("RealOpenArmy", "PEOPLE", 1, 1, "call"),
        _row("RealOpenArmy", "SEARCH", 1, 0, "call"),
        _row("RealOpenArmy", "LEFTY", 0, 0),
        _row("RealOpenArmy", "PLUMB", 1, 0),
        _row("RealOpenArmy", "REOPEN", 3, 1, "call"),
        _row("RealOpenArmy", "FLOATY", 1, 1, "call"),
    ]
    path = tmp_path / "board.png"
    render.render_board({"kind": "board", "game": "t", "length": 6, "rows": rows}, path)
    with Image.open(path) as im:
        assert im.width == render.BOARD_W
        assert im.height % 60 == 0
        assert im.height <= render.MAX_PAPER_H
        # A typical 6-row game should fill a phone bubble: near-square, not a tall portrait
        assert im.width / im.height >= 0.85


def test_short_and_long_words_and_shared_boards(tmp_path):
    for n, word in ((3, "CAT"), (10, "CHAMPIONSS")):
        path = tmp_path / f"w{n}.png"
        rows = [_row("Ada", word[:n], 1, 0, "call")]
        render.render_board({"kind": "board", "game": "t", "length": n, "rows": rows}, path)
        with Image.open(path) as im:
            assert im.width == render.BOARD_W
            assert im.height % 60 == 0
            assert im.height <= render.MAX_PAPER_H

    from nota.game import PALETTE
    for count in (3, 8):
        players = [{"name": f"Player{i}", "color": PALETTE[i], "turn": i == 0} for i in range(count)]
        path = tmp_path / f"shared{count}.png"
        rows = [_row(players[0]["name"], "PLANET", 2, 1, "call", players[0]["color"])]
        render.render_board({"kind": "board", "game": "t", "length": 6, "rows": rows,
                             "players": players, "room": "K7P3"}, path)
        with Image.open(path) as im:
            assert im.width == render.BOARD_W


def test_cards_stay_portrait(tmp_path):
    w = tmp_path / "winner.jpg"
    c = tmp_path / "cancelled.jpg"
    render.render_winner({"kind": "winner", "game": "t", "player": "Ada", "color": "#FF573E",
                          "word": "PLANET", "points": 28, "probes": 6, "players": 1}, w)
    render.render_cancelled({"kind": "cancelled", "game": "t", "word": "PLANET", "votes": 1,
                             "active": 1, "probes": 3}, c)
    for path in (w, c):
        with Image.open(path) as im:
            assert im.width == 1080
            assert im.height == render.MIN_H


def test_long_board_shows_every_guess_and_keeps_the_footer(tmp_path):
    """Fifteen 9-letter guesses: all of them fit as tiles (shrunk), the picture stays under the cap."""
    from nota import rules
    from nota.game import PALETTE
    words = ["cat", "dog", "map", "chip", "camp", "champ", "pianos", "onions", "scoops",
             "champion", "machine", "sponsor", "mansion", "chimps", "phonics"]
    players = ["@ana", "@ben", "@chloe_the_very_long_name", "@dev"]
    rows = []
    for i, w in enumerate(words):
        a, b = rules.clue("CHAMPIONS", w)
        rows.append(_row(players[i % 4], w, a, b, color=PALETTE[i % 4]))
    lay = render.board_layout(9, rows)
    assert lay["compact"] == 0 and lay["cols"] == 1
    path = tmp_path / "long.png"
    render.render_board({"kind": "board", "game": "t", "length": 9, "rows": rows}, path)
    with Image.open(path) as im:
        assert im.width == render.BOARD_W
        assert im.height % 60 == 0
        assert im.height <= render.MAX_PAPER_H
        assert im.height >= 2400  # fifteen rows need nearly the whole height


# ---------- board layout: every guess is on the board ----------

def _rows(n, k):
    return [_row("@a%d" % (i % 3), "".join("ABCDEFGHIJ"[(i + j) % 10] for j in range(n)), i % 3, i % 2, "call")
            for i in range(k)]


def test_up_to_five_four_letter_guesses_look_like_today():
    g = render._geometry(4)
    for k in range(1, 6):
        lay = render.board_layout(4, _rows(4, k))
        assert (lay["cols"], lay["tile"], lay["compact"]) == (1, g["tile"], 0) and lay["tile"] == 280
        assert lay["secret_tile"] == 280 and lay["pitch"] == 330 and lay["first"] == 612
    assert render.board_layout(4, _rows(4, 5))["h"] == 2400  # same height as before


def test_tiles_shrink_in_steps_then_two_columns_then_compact_lines_for_four_letters():
    lays = {k: render.board_layout(4, _rows(4, k)) for k in range(1, 61)}
    assert lays[6]["cols"] == 1 and lays[6]["tile"] < 280 and lays[6]["compact"] == 0  # no fold at 6
    assert lays[16]["cols"] == 1 and lays[16]["tile"] == render.MIN_TILE               # one column down to the minimum
    assert lays[17]["cols"] == 2 and lays[17]["tile"] >= render.MIN_TILE and lays[17]["compact"] == 0
    first_compact = min(k for k, l in lays.items() if l["compact"])
    assert first_compact > 17
    for k in range(1, first_compact):
        assert lays[k]["compact"] == 0                       # compact lines only past two full columns
    assert lays[first_compact - 1]["cols"] == 2
    assert lays[first_compact]["cols"] == 2 and lays[first_compact]["compact"] >= 1
    prev = 0
    for k in range(1, 61):
        lay = lays[k]
        assert lay["h"] <= render.MAX_PAPER_H
        assert lay["tile"] >= render.MIN_TILE and lay["secret_tile"] >= min(render.SECRET_MIN_TILE, 280)
        assert lay["compact"] >= prev and lay["compact"] <= k   # grows steadily, never more than there are guesses
        assert lay["per_col"] * lay["cols"] >= k - lay["compact"]  # every other guess has a tile slot
        prev = lay["compact"]


def test_longer_words_never_get_two_columns_but_still_show_every_guess():
    for n in (5, 6, 8, 10):
        assert render._two_col_geometry(n)["max_tile"] < render.MIN_TILE
        for k in (3, 12, 25, 40):
            lay = render.board_layout(n, _rows(n, k))
            assert lay["cols"] == 1 and lay["h"] <= render.MAX_PAPER_H
            assert lay["tile"] >= min(render.MIN_TILE, render._geometry(n)["tile"])
            assert lay["per_col"] >= k - lay["compact"]
    assert render.board_layout(6, _rows(6, 10))["compact"] == 0
    assert render.board_layout(6, _rows(6, 25))["compact"] > 0
    assert render.board_layout(10, _rows(10, 14))["compact"] == 0  # 10 letters: more rows than the old 12 cap fit as tiles


def test_compact_lines_hold_the_oldest_guesses_in_order():
    rows = _rows(4, 40)
    lay = render.board_layout(4, rows)
    flat = [r for line in lay["compact_lines"] for r in line]
    assert flat == rows[:lay["compact"]]
    assert len(lay["compact_lines"]) >= 1 and lay["compact"] + lay["per_col"] * 2 >= 40


def test_render_draws_all_guesses_and_no_fold_text(tmp_path):
    import inspect
    assert "earlier guess" not in inspect.getsource(render)
    assert not hasattr(render, "MAX_ROWS")
    for n, k in ((4, 6), (4, 17), (4, 40), (6, 25), (10, 30)):
        path = tmp_path / f"b{n}-{k}.png"
        render.render_board({"kind": "board", "game": "t", "length": n, "rows": _rows(n, k)}, path)
        with Image.open(path) as im:
            assert im.width == render.BOARD_W and im.height % 60 == 0 and im.height <= render.MAX_PAPER_H


def test_call_tag_and_clue_size_rules():
    assert render.CLUE_MIN_PX == 72 and render.CALL_TAG_MIN_TILE == 150
    lay = render.board_layout(4, _rows(4, 40))
    assert lay["pitch"] * 0.62 >= render.CLUE_MIN_PX  # even the smallest rows leave room for 72 px clues
