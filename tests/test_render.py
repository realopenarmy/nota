"""Board layout: a wide, short card with large tiles, cropped to the guesses on it."""
from pathlib import Path

from PIL import Image

from nota import render


def _row(player, word, a, b, kind="probe", color="#FF573E"):
    return {"player": player, "word": word.upper(), "a": a, "b": b, "kind": kind, "color": color}


def _spec(length=6, rows=None, **extra):
    return {"kind": "board", "game": "t", "length": length, "rows": rows or [], **extra}


def test_empty_board_is_landscape(tmp_path):
    path = tmp_path / "empty.png"
    spec = _spec()
    layout = render.board_layout(spec)
    render.render_board(spec, path)
    with Image.open(path) as im:
        assert im.size == (layout["w"], layout["h"])
        assert im.width == render.BOARD_W
        assert render.MIN_BOARD_H <= im.height < im.width
        assert im.height % 60 == 0


def test_six_guess_board_is_near_square_with_large_tiles(tmp_path):
    rows = [
        _row("RealOpenArmy", "PEOPLE", 1, 1, "call"),
        _row("RealOpenArmy", "SEARCH", 1, 0, "call"),
        _row("RealOpenArmy", "LEFTY", 0, 0),
        _row("RealOpenArmy", "PLUMB", 1, 0),
        _row("RealOpenArmy", "REOPEN", 3, 1, "call"),
        _row("RealOpenArmy", "FLOATY", 1, 1, "call"),
    ]
    spec = _spec(rows=rows)
    layout = render.board_layout(spec)
    assert layout["hidden"] == 0
    assert layout["tile"] >= 160
    assert layout["h"] <= render.MAX_PAPER_H
    assert layout["h"] / layout["w"] <= 1.15
    path = tmp_path / "user.png"
    render.render_board(spec, path)
    with Image.open(path) as im:
        assert im.size == (render.BOARD_W, layout["h"])


def test_long_game_shows_latest_rows_and_caps_height(tmp_path):
    players = ["@ana", "@ben", "@chloe_the_very_long_name", "@dev"]
    rows = [_row(players[i % 4], w, 1, 0) for i, w in enumerate(
        ["cat", "dog", "map", "chip", "camp", "champ", "pianos", "onions", "scoops",
         "champion", "machine", "sponsor", "mansion", "chimps", "phonics"])]
    spec = _spec(length=9, rows=rows)
    layout = render.board_layout(spec)
    assert layout["hidden"] >= 1
    assert len(layout["shown"]) <= render.MAX_ROWS
    assert layout["shown"][-1]["word"] == "PHONICS"
    assert layout["h"] <= render.MAX_PAPER_H
    assert layout["tile"] >= render.MIN_TILE
    render.render_board(spec, tmp_path / "long.png")
    with Image.open(tmp_path / "long.png") as im:
        assert im.width == render.BOARD_W
        assert im.height <= render.MAX_PAPER_H


def test_shared_boards_render_three_and_eight_players(tmp_path):
    rows = [_row("@mina", "STONE", 3, 2, color="#FF573E")]
    three = _spec(rows=rows, room="K7P3", players=[
        {"name": "@mina", "color": "#FF573E", "turn": False},
        {"name": "@alex", "color": "#14AAA4", "turn": True},
        {"name": "@sam", "color": "#7B6CFF", "turn": False},
    ])
    eight = _spec(length=5, rows=rows, room="AB12", players=[
        {"name": n, "color": c, "turn": i == 4}
        for i, (n, c) in enumerate([("@mina", "#FF573E"), ("@alex", "#14AAA4"), ("@sam", "#7B6CFF"),
                                    ("@kim", "#E8A548"), ("@player5", "#3D8BFF"), ("@jo", "#E0559A"),
                                    ("@nixa", "#3FAE5A"), ("@wally", "#9C6B3F")])
    ])
    for spec, name in ((three, "shared3.png"), (eight, "shared8.png")):
        layout = render.board_layout(spec)
        assert layout["w"] == render.BOARD_W
        # 5+ players take a second header line, so the first row starts lower
        if len(spec["players"]) > 4:
            assert layout["first"] > render.board_layout(three)["first"]
        render.render_board(spec, tmp_path / name)
        with Image.open(tmp_path / name) as im:
            assert im.width == render.BOARD_W


def test_short_and_long_words_keep_readable_tiles(tmp_path):
    for n, word in ((3, "CAT"), (10, "CHAMPIONED")):
        spec = _spec(length=n, rows=[_row("@a", word, n, n, "call")])
        layout = render.board_layout(spec)
        assert layout["tile"] >= render.MIN_TILE
        render.render_board(spec, tmp_path / f"n{n}.png")
        with Image.open(tmp_path / f"n{n}.png") as im:
            assert im.width == render.BOARD_W
            assert im.height <= render.MAX_PAPER_H


def test_winner_and_cancelled_cards_keep_portrait_size(tmp_path):
    render.render_winner(
        {"player": "@alex", "color": "#14AAA4", "word": "PLANET", "points": 28, "probes": 7, "players": 3},
        tmp_path / "winner.jpg",
    )
    render.render_cancelled(
        {"word": "GARDEN", "votes": 2, "active": 2, "probes": 5},
        tmp_path / "cancelled.jpg",
    )
    for name in ("winner.jpg", "cancelled.jpg"):
        with Image.open(tmp_path / name) as im:
            assert im.size == (render.W, render.MIN_H)


def test_paper_height_rounds_and_clamps():
    assert render.paper_height(721) == 780
    assert render.paper_height(100) == render.MIN_BOARD_H
    assert render.paper_height(9000) == render.MAX_PAPER_H


def test_warm_predraws_board_and_card_paper(tmp_path, monkeypatch):
    monkeypatch.setenv("NOTA_RENDERS", str(tmp_path))
    # paths.renders_dir reads the env on each call, but only if we don't cache it — it doesn't
    built = render.warm()
    cache = tmp_path / "_cache"
    assert (cache / f"paper{render.PAPER_VERSION}-{render.W}x{render.MIN_H}.png").exists()
    assert (cache / f"paper{render.PAPER_VERSION}-{render.BOARD_W}x{render.MIN_BOARD_H}.png").exists()
    assert (cache / f"paper{render.PAPER_VERSION}-{render.BOARD_W}x{render.MAX_PAPER_H}.png").exists()
    assert built >= 2
    assert render.warm() == 0  # second call hits the cache
