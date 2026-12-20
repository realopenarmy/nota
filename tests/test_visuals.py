"""Mobile readability, optional dark mode, and 1080 px board output."""
from PIL import Image

from nota import cli, render, shared
from tests.test_shared import fake, join_room, say, state  # noqa: F401  (fake is a fixture)


def _row(player, word, a, b, kind="probe", color="#FF573E"):
    return {"player": player, "word": word.upper(), "a": a, "b": b, "kind": kind, "color": color}


def _rows(n, k):
    return [_row("@a%d" % (i % 3), "".join("ABCDEFGHIJ"[(i + j) % 10] for j in range(n)), i % 3, i % 2, "call")
            for i in range(k)]


def _brightness(path, box):
    with Image.open(path) as im:
        w, h = im.size
        crop = im.convert("L").crop((int(box[0] * w), int(box[1] * h), int(box[2] * w), int(box[3] * h)))
        px = list(crop.get_flattened_data())
    return sum(px) / len(px)


def _say(chat, text, msg=None):
    cmd, word = cli.parse(text)
    return cli.run(cmd, chat, "@a", word, msg_id=msg)


# ---------- 1080 px output ----------

def test_boards_are_saved_1080_wide_with_proportional_height(tmp_path):
    path = tmp_path / "b.jpg"
    render.render_board({"kind": "board", "game": "t", "length": 5, "rows": _rows(5, 6)}, path)
    lay = render.board_layout(5, _rows(5, 6))
    with Image.open(path) as im:
        assert im.width == 1080
        assert im.height == round(lay["h"] * 1080 / 1920)


# ---------- mobile readability ----------

def test_footer_and_compact_lines_are_bigger():
    assert render.FOOTER_HINT_PX >= 36          # was 22
    assert render.COMPACT_PX >= 46              # was 34
    assert render.COMPACT_LINE_H >= render.COMPACT_PX + 16   # pitch grows with the text


def _ink_rows(path, y0, y1, dark_theme=False):
    # rows (as pixel indices) between fractions y0 and y1 of the height that hold text ink
    with Image.open(path) as im:
        g = im.convert("L")
        w, h = g.size
        px = g.load()
        hits = []
        for y in range(int(y0 * h), int(y1 * h)):
            n = 0
            for x in range(int(0.1 * w), int(0.9 * w)):
                v = px[x, y]
                if (v > 150) if dark_theme else (v < 120):
                    n += 1
            if n > 3:
                hits.append(y)
        return hits, h


def test_compact_lines_render_taller_and_do_not_touch_neighbours(tmp_path):
    for n, k in ((5, 35), (4, 40)):
        rows = _rows(n, k)
        lay = render.board_layout(n, rows)
        assert lay["compact"] > 0
        path = tmp_path / f"c{n}.png"
        render.render_board({"kind": "board", "game": "t", "length": n, "rows": rows}, path)
        # compact area: below the secret slots, above the first tile row
        top = (render.SECRET_TOP + lay["secret_tile"]) / lay["h"]
        bottom = lay["first"] / lay["h"]
        hits, h = _ink_rows(path, top + 0.005, bottom - 0.004)
        assert hits, (n, k)
        lines = len(lay["compact_lines"])
        per_line = (hits[-1] - hits[0] + 1) / lines
        # 48 px text on the 1920 grid is about 27 px at 1080; the old 34 px text was about 19 px
        assert per_line >= 17, (n, per_line)  # glyph ink height, not the em size
        assert hits[-1] < bottom * h  # stays above the first tile row


def test_footer_hint_is_taller(tmp_path):
    path = tmp_path / "f.png"
    render.render_board({"kind": "board", "game": "t", "length": 5, "rows": _rows(5, 3)}, path)
    with Image.open(path) as im:
        h = im.height
    scale = 1920 / 1080  # footer offsets are on the 1920 design grid
    hits, _ = _ink_rows(path, 1 - 95 / (h * scale), 1 - 45 / (h * scale))
    assert hits and hits[-1] - hits[0] + 1 >= 14   # was about 9 px for the 22 px hint


# ---------- dark mode rendering ----------

CORNER = (0.90, 0.30, 0.98, 0.40)


def test_dark_theme_draws_a_dark_background(tmp_path):
    spec = {"kind": "board", "game": "t", "length": 6, "rows": _rows(6, 8), "room": "K7P3",
            "players": [{"name": "Ana", "color": "#FF573E", "turn": True}, {"name": "Ben", "color": "#3B82F6"}]}
    light, dark = tmp_path / "l.jpg", tmp_path / "d.jpg"
    render.render_board(spec, light)
    render.render_board(dict(spec, theme="dark"), dark)
    assert _brightness(light, CORNER) > 180
    assert _brightness(dark, CORNER) < 60
    with Image.open(dark) as im:
        assert im.width == 1080
    for card, sp in (("winner", {"kind": "winner", "game": "t", "player": "Ana", "color": "#FF573E", "word": "PLANET",
                                 "points": 1, "probes": 6, "players": 1}),
                     ("cancelled", {"kind": "cancelled", "game": "t", "word": "PLANET", "votes": 1, "active": 1,
                                    "probes": 3})):
        p = tmp_path / f"{card}.jpg"
        render.RENDERERS[card](dict(sp, theme="dark"), p)
        assert _brightness(p, CORNER) < 60


def test_dark_and_light_pictures_are_cached_separately():
    spec = {"kind": "board", "game": "g1", "length": 5, "rows": []}
    assert render.image_path("k", spec) != render.image_path("k", dict(spec, theme="dark"))
    assert render.image_path("k", dict(spec, theme="dark")).name.endswith("-dark.jpg")


# ---------- dark mode commands ----------

def test_parse_theme_commands():
    assert cli.parse("dark mode") == ("theme_set", "dark")
    assert cli.parse("Light mode!") == ("theme_set", "Light")
    assert cli.parse("dark-mode") == ("theme_set", "dark")
    assert cli.parse("dark") == ("bare", "dark")
    assert cli.parse("light") == ("bare", "light")


def test_dark_mode_is_off_by_default_and_toggles():
    chat = "solo"
    assert cli.chat_theme(chat) == "light"
    r = _say(chat, "dark mode")
    assert r["status"] == "theme_set" and r["theme"] == "dark" and "Dark mode is on" in r["message"]
    assert cli.chat_theme(chat) == "dark"
    r = _say(chat, "light mode")
    assert r["theme"] == "light" and cli.chat_theme(chat) == "light"


def test_bare_dark_and_light_outside_and_inside_matching_rounds():
    chat = "s2"
    # no game yet: bare dark / light switch the theme
    assert _say(chat, "dark")["status"] == "theme_set" and cli.chat_theme(chat) == "dark"
    assert _say(chat, "light")["status"] == "theme_set" and cli.chat_theme(chat) == "light"

    # 4-letter round: bare "dark" is a guess, bare "light" switches the theme, "dark mode" always switches
    cli.run("new", chat, "@a", None, now=1, secret="ROAD")
    r = _say(chat, "dark")
    assert r["status"] in ("probed", "called", "wrong_call") and cli.chat_theme(chat) == "light"
    r = _say(chat, "light")
    assert r["status"] == "theme_set" and cli.chat_theme(chat) == "light"
    r = _say(chat, "dark mode")
    assert r["status"] == "theme_set" and cli.chat_theme(chat) == "dark"
    assert r["image"] and r["image"].endswith("-dark.jpg")
    assert _brightness(r["image"], CORNER) < 60

    # 5-letter round: both bare "light" (5) and "dark" (4) fit the board, so both are guesses; "dark mode" switches
    chat = "s3"
    cli.run("new", chat, "@a", None, now=1, secret="STONE")
    r = _say(chat, "light")
    assert r["status"] in ("probed", "called", "wrong_call") and cli.chat_theme(chat) == "light"
    r = _say(chat, "dark")
    assert r["status"] in ("probed", "called", "wrong_call") and cli.chat_theme(chat) == "light"
    r = _say(chat, "dark mode")
    assert r["status"] == "theme_set" and cli.chat_theme(chat) == "dark"
    # 3-letter round: neither "dark" (4) nor "light" (5) fits, so both switch the theme
    chat = "s4"
    cli.run("new", chat, "@a", None, now=1, secret="CAT")
    assert _say(chat, "light")["status"] == "theme_set" and cli.chat_theme(chat) == "light"
    assert _say(chat, "dark")["status"] == "theme_set" and cli.chat_theme(chat) == "dark"
    assert _say(chat, "light mode")["status"] == "theme_set" and cli.chat_theme(chat) == "light"


def test_theme_persists_across_solo_rounds_and_new_games():
    chat = "s5"
    _say(chat, "dark mode")
    cli.run("new", chat, "@a", None, now=1, secret="STONE")
    r = _say(chat, "crane")
    assert r["image"].endswith("-dark.jpg")
    r = cli.run("board", chat, "@a")
    assert r["image"].endswith("-dark.jpg") and _brightness(r["image"], CORNER) < 60
    _say(chat, "stone")  # win
    cli.run("new", chat, "@a", None, now=9, secret="PLANET")
    r = cli.run("board", chat, "@a")
    assert r["image"].endswith("-dark.jpg")
    _say(chat, "light mode")
    r = cli.run("board", chat, "@a")
    assert not r["image"].endswith("-dark.jpg") and _brightness(r["image"], CORNER) > 180


def test_theme_duplicate_message_does_not_flip_twice():
    chat = "s6"
    _say(chat, "dark", msg="m1")
    r = _say(chat, "dark", msg="m1")
    assert r.get("duplicate") and cli.chat_theme(chat) == "dark"


def test_shared_theme_follows_the_same_rules(fake):
    join_room(fake)
    chat = "main"
    # lobby: bare dark switches
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(status="lobby", length=None, turn=None)})
    assert say("dark")["status"] == "theme_set" and cli.chat_theme(chat) == "dark"
    # active 5-letter round: both bare light (5) and dark (4) fit the board so both are guesses; "light mode" switches
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(length=5)})
    fake.replies["guess"] = (200, {"ok": True, "status": "probed", "word": "LIGHT", "a": 1, "b": 0, "state": state(length=5)})
    r = say("light")
    assert r["status"] != "theme_set" and cli.chat_theme(chat) == "dark"
    assert any("guess" in p for p, _ in fake.calls)
    r = say("dark")
    assert r["status"] != "theme_set" and cli.chat_theme(chat) == "dark"
    r = say("light mode")
    assert r["status"] == "theme_set" and cli.chat_theme(chat) == "light"
    assert r["image"] and not r["image"].endswith("-dark.jpg")
    # active 4-letter round: bare dark (4) is a guess, bare light (5 > 4) switches
    fake.replies["state"] = (200, {"ok": True, "status": "state", "state": state(length=4)})
    fake.replies["guess"] = (200, {"ok": True, "status": "probed", "word": "DARK", "a": 1, "b": 0, "state": state(length=4)})
    assert say("dark")["status"] != "theme_set" and cli.chat_theme(chat) == "light"
    assert say("light")["status"] == "theme_set"
    r = say("show board")
    assert r["image"] and not r["image"].endswith("-dark.jpg")

