"""Board stays the original portrait notebook, with larger tiles."""
from pathlib import Path

from PIL import Image

from nota import render


def _row(player, word, a, b, kind="probe", color="#FF573E"):
    return {"player": player, "word": word.upper(), "a": a, "b": b, "kind": kind, "color": color}


def test_geometry_tiles_are_larger_than_the_old_board():
    assert render.W == 1080
    g6 = render._geometry(6)
    assert g6["tile"] >= 100  # was 88, capped at 94
    assert g6["tile"] <= 120
    for n in (3, 5, 8, 9, 10):
        assert render._geometry(n)["tile"] >= 60


def test_board_is_still_a_portrait_notebook(tmp_path):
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
        assert im.width == 1080
        assert im.height >= 1080
        assert im.height <= render.MAX_PAPER_H
        assert im.height % 60 == 0
