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


def test_long_board_has_room_for_the_footer(tmp_path):
    """Hidden-guess banner must be counted in the height so the footer does not sit on the last row."""
    from nota import rules
    from nota.game import PALETTE
    words = ["cat", "dog", "map", "chip", "camp", "champ", "pianos", "onions", "scoops",
             "champion", "machine", "sponsor", "mansion", "chimps", "phonics"]
    players = ["@ana", "@ben", "@chloe_the_very_long_name", "@dev"]
    rows = []
    for i, w in enumerate(words):
        a, b = rules.clue("CHAMPIONS", w)
        rows.append(_row(players[i % 4], w, a, b, color=PALETTE[i % 4]))
    path = tmp_path / "long.png"
    render.render_board({"kind": "board", "game": "t", "length": 9, "rows": rows}, path)
    with Image.open(path) as im:
        assert im.width == render.BOARD_W
        assert im.height % 60 == 0
        assert im.height <= render.MAX_PAPER_H
        # 12 visible 9-letter rows plus the "+ earlier" line need more than a 6-row board
        assert im.height >= 2460
