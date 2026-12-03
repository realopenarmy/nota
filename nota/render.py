"""Board, winner card, cancelled card and avatar images (paper-notebook style)."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .paths import FONTS, renders_dir

S = 2  # supersample factor
W = 1080  # winner / cancelled cards
BOARD_W = 1600  # boards: a wide, short card that fills a phone chat bubble
MIN_H = 1350
BIND = 34
BOARD_BIND = 40
MAX_ROWS = 8  # latest guesses; older ones are noted above the list
MAX_PAPER_H = 1800  # keep boards near-square so the chat doesn't shrink the width
MIN_BOARD_H = 720
BOARD_MARGIN = 48
MAX_TILE = 180
MIN_TILE = 118
# JPEG (4:4:4, q90) is ~340 KB and encodes in ~10 ms; the same board as PNG is ~2 MB and ~150 ms.
# NOTA_IMAGE_FORMAT=png switches every picture back to PNG.
IMAGE_FORMAT = os.environ.get("NOTA_IMAGE_FORMAT", "jpg").lower().replace("jpeg", "jpg")
COPYRIGHT = "\u00a9 Nota, all rights reserved"

INK = (36, 22, 12, 255)
MUTED = (110, 86, 58, 255)
DIM = (138, 114, 84, 255)
SEAL = (163, 52, 32, 255)
TILE = (250, 243, 226, 255)
TILE_EDGE = (92, 64, 38, 255)
EMPTY_EDGE = (176, 150, 112, 170)


# ---------- fonts ----------

@lru_cache(maxsize=64)
def _font(name: str, px: float, weight: int | None = None) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(str(FONTS / name), size=max(1, int(round(px * S))))
    if weight is not None:
        try:
            vals = []
            for ax in f.get_variation_axes():
                nm = ax["name"].decode() if isinstance(ax["name"], bytes) else str(ax["name"])
                if "eight" in nm:
                    vals.append(max(ax["minimum"], min(ax["maximum"], weight)))
                elif "ptical" in nm:
                    vals.append(max(ax["minimum"], min(ax["maximum"], px)))
                else:
                    vals.append(ax["default"])
            f.set_variation_by_axes(vals)
        except OSError:
            pass
    return f


def title_font(px, w=650):
    return _font("PlayfairDisplay.ttf", px, w)


def serif(px, style="Semibold"):
    return _font(f"SourceSerifPro-{style}.ttf", px)


def italic(px, w=420):
    return _font("Newsreader-Italic.ttf", px, w)


def sans(px, w=750):
    return _font("Nunito.ttf", px, w)


# ---------- paper ----------

PAPER_VERSION = 2  # bump when the paper drawing changes so old caches are ignored


def _bind(w: int) -> int:
    return BOARD_BIND if w == BOARD_W else BIND


def _cx(w: int) -> float:
    return _bind(w) + (w - _bind(w)) / 2


def paper_height(raw: int, minimum: int = MIN_BOARD_H, maximum: int = MAX_PAPER_H) -> int:
    """Round a board's height up to the paper-cache step (60 px) and clamp it."""
    h = -(-int(raw) // 60) * 60
    return max(minimum, min(maximum, h))


def _paper(h: int, w: int = W) -> Image.Image:
    """Paper + ruled lines + stitched burgundy binding, as an RGBA canvas at S scale.
    The 1x paper is cached on disk by size (a small PNG); the S-scale canvas is an upscale of it."""
    cache = renders_dir() / "_cache"
    path = cache / f"paper{PAPER_VERSION}-{w}x{h}.png"
    if path.exists():
        base = Image.open(path).convert("RGB")
    else:
        cache.mkdir(parents=True, exist_ok=True)
        base = _make_paper(h, w)
        base.save(path, "PNG", compress_level=1)
    # nearest-neighbour upscale is nearly free and the 2x2 box reduce in _finish returns the paper exactly
    return base.resize((w * S, h * S), Image.Resampling.NEAREST).convert("RGBA")


def _make_paper(h: int, w: int = W) -> Image.Image:
    """Draw the 1x paper (about 0.2 s, once per size)."""
    import numpy as np
    bind = _bind(w)
    rng = np.random.default_rng(17)
    base = np.empty((h, w, 3), dtype=np.float32)
    base[:] = (244, 232, 206)
    blot = rng.normal(0, 1, (h // 8 + 1, w // 8 + 1)).astype(np.float32)
    blot = (blot - blot.min()) / (np.ptp(blot) + 1e-6) * 255
    b = np.asarray(Image.fromarray(blot.astype(np.uint8), "L").resize((w, h), Image.Resampling.BICUBIC),
                   dtype=np.float32) - 128
    base[..., 0] += b * 0.08
    base[..., 1] += b * 0.05
    base[..., 2] += b * 0.02
    base += rng.normal(0, 2.4, (h, w, 1))
    yy, xx = np.ogrid[:h, :w]  # warm vignette toward the edges
    r = np.sqrt(((xx - w / 2) / (w * 0.85)) ** 2 + ((yy - h * 0.46) / (h * 0.9)) ** 2)
    f = np.clip(1 - 0.22 * np.clip(r - 0.45, 0, 1) ** 1.15, 0, 1)[..., None]
    base = base * f + np.array([168, 140, 100]) * (1 - f)
    img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").convert("RGBA")

    # ruled lines, binding and holes: drawn at 2x for smooth edges, then folded in at 1x
    k = 2
    over = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    for y in range(40 * k, h * k, 36 * k):
        d.line([(54 * k, y), (w * k - 36 * k, y)], fill=(176, 148, 108, 36), width=k)
    bw = bind * k
    for x in range(bw):
        t = x / (bw - 1)
        d.line([(x, 0), (x, h * k)], fill=(int(92 - 16 * t), int(36 - 8 * t), int(32 - 6 * t), 255))
    d.line([(bw, 0), (bw, h * k)], fill=(196, 150, 110, 70), width=2 * k)
    hr = int(2.4 * k)
    for y in range(28 * k, h * k - 20 * k, 28 * k):
        cx = 17 * k
        d.ellipse([cx - hr, y - hr, cx + hr, y + hr], fill=(40, 16, 14, 220))
    over = over.resize((w, h), Image.Resampling.LANCZOS)
    return Image.alpha_composite(img, over).convert("RGB")


# ---------- primitives ----------

class Layers:
    """Batch translucent shapes and shadows so each is composited (and blurred) once."""

    def __init__(self, size):
        # shadows are soft, so they are drawn and blurred at 1x (about 4x cheaper) and scaled up
        self.size = size
        self.shadow = Image.new("L", (size[0] // S, size[1] // S), 0)
        self.over = Image.new("RGBA", size, (0, 0, 0, 0))
        self.sd = ImageDraw.Draw(self.shadow)
        self.od = ImageDraw.Draw(self.over)
        self.solid = []  # (box, radius, fill, outline, width) drawn after compositing
        self.after = []  # callables(img) run last (text etc.)

    shadow_rgb = (80, 50, 20)

    def shadow_box(self, box, radius, dy=1.5, color=(80, 50, 20, 44)):
        x0, y0, x1, y1 = box
        self.sd.rounded_rectangle([x0, y0 + dy, x1, y1 + dy], radius=radius, fill=color[3])
        self.shadow_rgb = color[:3]

    def rr(self, box, radius, fill=None, outline=None, width=1):
        self.od.rounded_rectangle([v * S for v in box], radius=radius * S, fill=fill, outline=outline,
                                  width=max(1, int(width * S)))

    def solid_rr(self, box, radius, fill, outline, width):
        self.solid.append((box, radius, fill, outline, width))

    def flatten(self, img, blur=3):
        if self.shadow.getbbox():
            mask = self.shadow.filter(ImageFilter.GaussianBlur(blur)).resize(self.size, Image.Resampling.BILINEAR)
            img.paste(self.shadow_rgb, (0, 0), mask)
        img = Image.alpha_composite(img, self.over)
        d = ImageDraw.Draw(img)
        for box, radius, fill, outline, width in self.solid:
            d.rounded_rectangle([v * S for v in box], radius=radius * S, fill=fill, outline=outline,
                                width=max(1, int(width * S)))
        for fn in self.after:
            fn(img)
        return img


def _text(img, xy, text, font, fill, anchor="mm"):
    ImageDraw.Draw(img).text((xy[0] * S, xy[1] * S), text, font=font, fill=fill, anchor=anchor)


def _tracked(img, xy, text, font, fill, tracking):
    d = ImageDraw.Draw(img)
    widths = [font.getlength(c) for c in text]
    total = sum(widths) + tracking * S * (len(text) - 1)
    x = xy[0] * S - total / 2
    for c, wd in zip(text, widths):
        d.text((x, xy[1] * S), c, font=font, fill=fill, anchor="lm")
        x += wd + tracking * S


def _tally(img, x, cy, h, color, width):
    """Five-bar tally: four uprights and a slash. Returns the x after it."""
    d = ImageDraw.Draw(img)
    gap = h * 0.30
    for i in range(4):
        tx = (x + i * gap) * S
        d.line([(tx, (cy - h / 2) * S), (tx, (cy + h / 2) * S)], fill=color, width=int(width * S))
    d.line([((x - 0.18 * h) * S, (cy - h / 2 + 0.08 * h) * S),
            ((x + 3 * gap + 0.18 * h) * S, (cy + h / 2 - 0.08 * h) * S)], fill=color, width=int(width * S))
    return x + 3 * gap


def _hex(c: str, a=255):
    c = c.lstrip("#")
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), a)


def _fit(text: str, font, max_w: float) -> str:
    if font.getlength(text) <= max_w * S:
        return text
    while text and font.getlength(text + "\u2026") > max_w * S:
        text = text[:-1]
    return text + "\u2026"


CX = BIND + (W - BIND) / 2  # optical centre of the page, right of the binding (cards)


def _header(img, length: int | None, sub: str | None = "Shorter words are fine", y0=110, room: str | None = None):
    tf = title_font(96)
    tw = tf.getlength("Nota") / S
    tally_w, gap = 34, 28
    left = CX - (tally_w + gap + tw) / 2
    _tally(img, left + 4, y0 + 10, 38, SEAL, 2.6)
    _text(img, (left + tally_w + gap, y0), "Nota", tf, INK, "lm")
    if length:
        label = f"{length} LETTERS" + (f"  \u00b7  ROOM {room}" if room else "")
        _tracked(img, (CX, y0 + 86), label, serif(18), MUTED, 4.2)
    if sub:
        _text(img, (CX, y0 + 126), sub, italic(24), DIM)


def _players_strip(img, players: list[dict], cy: float, w: int = W, bind: int = BIND,
                   x0: float | None = None, x1: float | None = None) -> None:
    """Shared games: every player's colour dot and name in turn order; whose turn it is is underlined in red."""
    cx = _cx(w)
    n = max(1, len(players))
    left, right = (x0, x1) if x0 is not None and x1 is not None else (bind + 60, w - 60)
    span = max(120, right - left)
    nf = italic(32 if n <= 4 else 28, 460)
    tf = italic(32 if n <= 4 else 28, 640)
    max_name = max(64, span / n - 50)
    items = []
    for p in players:
        f = tf if p.get("turn") else nf
        name = _fit(p["name"], f, max_name)
        items.append((p, name, f, f.getlength(name) / S))
    gap = 36
    total = sum(26 + wd for *_, wd in items) + gap * (len(items) - 1)
    x = (left + right - total) / 2
    d = ImageDraw.Draw(img)
    for p, name, f, wd in items:
        d.ellipse([x * S, (cy - 9) * S, (x + 18) * S, (cy + 9) * S], fill=_hex(p["color"]))
        _text(img, (x + 26, cy), name, f, SEAL if p.get("turn") else MUTED, "lm")
        if p.get("turn"):
            d.line([((x + 26) * S, (cy + 20) * S), ((x + 26 + wd) * S, (cy + 20) * S)], fill=SEAL, width=int(2.6 * S))
        x += 26 + wd + gap


def _footer(img, h, hint="type any word  \u00b7  vote cancel", w: int = W):
    if w == BOARD_W:
        bind = _bind(w)
        if hint:
            _text(img, (bind + BOARD_MARGIN, h - 32), hint, italic(24), MUTED, "lm")
        _text(img, (w - BOARD_MARGIN, h - 32), COPYRIGHT, serif(16, "Regular"), (130, 106, 78, 255), "rm")
        return
    if hint:
        _text(img, (CX, h - 110), hint, italic(21), MUTED)
    _text(img, (CX, h - 44), COPYRIGHT, serif(13, "Regular"), (130, 106, 78, 255))


def _tile(L: Layers, box, letter=None, font=None, radius=5):
    if letter is None:
        L.rr(box, radius, fill=(255, 250, 236, 40), outline=EMPTY_EDGE, width=1.4)
        return
    L.shadow_box(box, radius)
    L.solid_rr(box, radius, TILE, TILE_EDGE, 1.8)
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2 - 1
    L.after.append(lambda img: _text(img, (cx, cy), letter, font, INK))


def _finish(img: Image.Image, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    out = img.convert("RGB").reduce(S)  # S x S box average = the supersampling filter
    if path.suffix == ".png":
        out.save(path, "PNG", compress_level=1)
    else:
        out.save(path, "JPEG", quality=90, subsampling=0)
    return path


# ---------- board ----------

def _tile_gap(n: int) -> int:
    return 18 if n <= 6 else 14 if n <= 8 else 10


CLUE_W = 150
CLUE_GAP = 16


def _tile_size(n: int, w: int = BOARD_W, bind: int = BOARD_BIND) -> int:
    avail = w - bind - 2 * BOARD_MARGIN - CLUE_W - CLUE_GAP
    gap = _tile_gap(n)
    return max(MIN_TILE, min(MAX_TILE, int((avail - (n - 1) * gap) / n)))


def _row_metrics(tile: int, compact: bool) -> dict:
    name_h = 36 if compact else 44
    above = 6 if compact else 8
    below = 12 if compact else 16
    return {"name_h": name_h, "above": above, "below": below,
            "pitch": name_h + above + tile + below}


TITLE_RULE_Y = 88  # hairline under the title row


def _header_h(n_players: int, hidden: int) -> int:
    # content starts just below the title rule; 5+ players and "+ N earlier" each take a line
    y = TITLE_RULE_Y + 14
    if n_players > 4:
        y += 44
    if hidden:
        y += 36
    return y


def board_layout(spec: dict) -> dict:
    """Sizes and positions for a board: wide canvas, cropped to the guesses on it."""
    n = spec["length"]
    rows = spec["rows"]
    players = spec.get("players")
    w, bind = BOARD_W, BOARD_BIND
    cx = _cx(w)
    gap = _tile_gap(n)
    tile_max = _tile_size(n, w, bind)
    footer = 68

    def raw_h(shown_n: int, tile: int, compact: bool, hidden: int) -> int:
        head = _header_h(len(players or []), hidden)
        body = shown_n * _row_metrics(tile, compact)["pitch"] if shown_n else 220
        return head + body + footer + 24

    shown_n = min(len(rows), MAX_ROWS)
    while shown_n > 1 and raw_h(shown_n, MIN_TILE, True, len(rows) - shown_n) > MAX_PAPER_H:
        shown_n -= 1
    hidden = len(rows) - shown_n
    tile, compact = tile_max, False
    if shown_n and raw_h(shown_n, tile, False, hidden) > MAX_PAPER_H:
        compact = True
        while tile > MIN_TILE and raw_h(shown_n, tile, True, hidden) > MAX_PAPER_H:
            tile -= 2
    metrics = _row_metrics(tile, compact)
    raw = raw_h(shown_n, tile if shown_n else tile_max, compact, hidden)
    h = paper_height(raw)
    tiles_w = n * tile + (n - 1) * gap
    group_w = tiles_w + CLUE_GAP + CLUE_W
    tiles_x = cx - group_w / 2
    first = _header_h(len(players or []), hidden)
    return {"w": w, "h": h, "bind": bind, "cx": cx, "n": n, "tile": tile, "gap": gap,
            "tiles_x": tiles_x, "tiles_w": tiles_w, "clue_x": tiles_x + tiles_w + CLUE_GAP + CLUE_W / 2,
            "first": first, "footer": footer, "rule_y": TITLE_RULE_Y,
            "shown": rows[-shown_n:] if shown_n else [], "hidden": hidden, "compact": compact,
            "players": players, **metrics}


def render_board(spec: dict, path: Path) -> Path:
    Lyt = board_layout(spec)
    w, h, n, t = Lyt["w"], Lyt["h"], Lyt["n"], Lyt["tile"]
    img = _paper(h, w)
    _draw_board_header(img, Lyt, spec)
    d = ImageDraw.Draw(img)
    rule_y = Lyt["rule_y"]
    half = max(280, Lyt["tiles_w"] / 2 + 24)
    d.line([((Lyt["cx"] - half) * S, rule_y * S), ((Lyt["cx"] + half) * S, rule_y * S)],
           fill=(120, 86, 54, 110), width=int(1.4 * S))
    if Lyt["hidden"]:
        _text(img, (Lyt["cx"], Lyt["first"] - 18),
              f"+ {Lyt['hidden']} earlier guess{'es' if Lyt['hidden'] != 1 else ''}",
              italic(26, 460), MUTED)

    def tbox(col, top):
        x0 = Lyt["tiles_x"] + col * (t + Lyt["gap"])
        return (x0, top, x0 + t, top + t)

    layers = Layers(img.size)
    shown = Lyt["shown"]
    if not shown:
        block_h = 168
        y = Lyt["first"] + max(40, (h - Lyt["footer"] - Lyt["first"] - block_h) / 2)
        _text(img, (Lyt["cx"], y), "No guesses yet. Type any word.", italic(36, 460), MUTED)
        _text(img, (Lyt["cx"], y + 70), "Every guess gets a clue  A\u2013B", serif(28), INK)
        _text(img, (Lyt["cx"], y + 114), "A = letters in common   \u00b7   B = of those, in the same slot",
              italic(24), DIM)
        _text(img, (Lyt["cx"], y + 168), "e.g. vs WATER:   PLAY 1\u20130   \u00b7   WA 2\u20132", italic(24), DIM)
        _footer(img, h, spec.get("hint", "type any word  \u00b7  vote cancel"), w=w)
        return _finish(img, path)

    lf = serif(t * 0.52)
    nf = italic(40 if not Lyt["compact"] else 34, 460)
    cf = title_font(min(88, max(64, t * 0.52)), 700)
    tagf = serif(20)
    name_x = max(Lyt["tiles_x"], Lyt["bind"] + 56)
    name_max = Lyt["tiles_w"] - 20
    radius = 7 if t >= 140 else 6
    for i, r in enumerate(shown):
        top = Lyt["first"] + i * Lyt["pitch"]
        name_cy = top + Lyt["name_h"] / 2
        tile_top = top + Lyt["name_h"] + Lyt["above"]
        name = _fit(r["player"], nf, name_max)
        _text(img, (name_x, name_cy), name, nf, MUTED, "lm")
        nw = nf.getlength(name) / S
        dx = name_x - 28
        d.ellipse([(dx - 10) * S, (name_cy - 10) * S, (dx + 10) * S, (name_cy + 10) * S],
                  fill=_hex(r["color"]))
        if r["kind"] == "call":
            _text(img, (name_x + nw + 16, name_cy), "CALL", tagf, SEAL, "lm")
        for c in range(n):
            letter = r["word"][c] if c < len(r["word"]) else None
            _tile(layers, tbox(c, tile_top), letter, lf, radius=radius)
        cy = tile_top + t / 2
        _text(img, (Lyt["clue_x"], cy), f"{r['a']}\u2013{r['b']}", cf, SEAL)
    img = layers.flatten(img)
    _footer(img, h, spec.get("hint", "type any word  \u00b7  vote cancel"), w=w)
    return _finish(img, path)


def _tracked_width(text, font, tracking) -> float:
    return (sum(font.getlength(c) for c in text) + tracking * S * max(0, len(text) - 1)) / S


def _draw_board_header(img, Lyt: dict, spec: dict) -> None:
    y = 56
    tf = title_font(72)
    left = Lyt["bind"] + 36
    _tally(img, left + 4, y + 6, 32, SEAL, 2.5)
    _text(img, (left + 30 + 20, y), "Nota", tf, INK, "lm")
    room = spec.get("room")
    label = f"{spec['length']} LETTERS" + (f"  \u00b7  ROOM {room}" if room else "")
    sub = None if Lyt["players"] else "Shorter words are fine"
    right = Lyt["w"] - BOARD_MARGIN
    labelf = serif(30)
    tracking = 3.8
    right_block = 0.0
    if sub:
        subf = italic(30)
        sub_w = subf.getlength(sub) / S
        _text(img, (right, y), sub, subf, DIM, "rm")
        label_w = _tracked_width(label, labelf, tracking)
        _tracked(img, (right - sub_w - 28 - label_w / 2, y), label, labelf, MUTED, tracking)
        right_block = sub_w + 28 + label_w
    else:
        label_w = _tracked_width(label, labelf, tracking)
        _tracked(img, (right - label_w / 2, y), label, labelf, MUTED, tracking)
        right_block = label_w
    if Lyt["players"]:
        if len(Lyt["players"]) <= 4:
            title_end = left + 30 + 20 + tf.getlength("Nota") / S
            _players_strip(img, Lyt["players"], y, w=Lyt["w"], bind=Lyt["bind"],
                           x0=title_end + 36, x1=right - right_block - 36)
        else:
            _players_strip(img, Lyt["players"], TITLE_RULE_Y + 24, w=Lyt["w"], bind=Lyt["bind"])


# ---------- cards ----------

def _word_tiles(img, word, top, max_tile=104, filled=True):
    n = len(word)
    gap = 12 if n <= 6 else 8
    avail = (W - BIND) - 2 * 70
    t = min(max_tile, int((avail - (n - 1) * gap) / n))
    x = CX - (n * t + (n - 1) * gap) / 2
    lf = serif(t * 0.46)
    L = Layers(img.size)
    for ch in word:
        _tile(L, (x, top, x + t, top + t), ch if filled else None, lf, radius=6)
        x += t + gap
    return L.flatten(img), t


def _stamp(img, text, center, angle, px=54):
    f = serif(px, "Bold")
    tw = f.getlength(text)
    pad = 26 * S
    lw, lh = int(tw + 2 * pad), int(px * S * 1.75)
    layer = Image.new("RGBA", (lw + 20, lh + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([10, 10, 10 + lw, 10 + lh], radius=10 * S, outline=SEAL[:3] + (215,), width=5 * S)
    _x, _y = 10 + lw / 2, 10 + lh / 2
    widths = [f.getlength(c) for c in text]
    tr = 6 * S
    total = sum(widths) + tr * (len(text) - 1)
    x = _x - total / 2
    for c, wd in zip(text, widths):
        d.text((x, _y), c, font=f, fill=SEAL[:3] + (215,), anchor="lm")
        x += wd + tr
    # worn ink: knock out speckles
    import numpy as np
    a = np.array(layer)
    rng = np.random.default_rng(3)
    a[..., 3] = (a[..., 3] * (rng.random(a.shape[:2]) > 0.12)).astype(np.uint8)
    layer = Image.fromarray(a).rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
    cx, cy = center[0] * S, center[1] * S
    img.alpha_composite(layer, (int(cx - layer.width / 2), int(cy - layer.height / 2)))
    return img


def render_winner(spec: dict, path: Path) -> Path:
    h = MIN_H
    img = _paper(h)
    _header(img, None, None)
    _text(img, (CX, 350), "Called it!", title_font(88, 700), INK)
    nf = italic(38, 480)
    name = _fit(spec["player"], nf, 640)
    nw = nf.getlength(name) / S
    x0 = CX - (nw + 36) / 2
    ny = 448
    ImageDraw.Draw(img).ellipse([x0 * S, (ny - 12) * S, (x0 + 24) * S, (ny + 12) * S], fill=_hex(spec["color"]))
    _text(img, (x0 + 36, ny), name, nf, MUTED, "lm")
    img, t = _word_tiles(img, spec["word"], 540)
    py = 540 + t + 150
    _text(img, (CX, py), f"+{spec['points']}", title_font(150, 700), SEAL)
    _tracked(img, (CX, py + 108), "POINTS", serif(20), MUTED, 6)
    n, p, pl = len(spec["word"]), spec["probes"], spec.get("players", 1)
    line = f"{n} letters  \u00b7  {p} guess{'es' if p != 1 else ''}  \u00b7  {pl} player{'s' if pl != 1 else ''}"
    _text(img, (CX, py + 178), line, italic(28), DIM)
    _footer(img, h, spec.get("hint", "type new game to play again"))
    return _finish(img, path)


def render_cancelled(spec: dict, path: Path) -> Path:
    h = MIN_H
    img = _paper(h)
    _header(img, None, None)
    _text(img, (CX, 340), "Game cancelled", title_font(72, 700), INK)
    v, a = spec["votes"], spec["active"]
    _text(img, (CX, 430), f"{v} of {a} voted to stop", italic(30, 460), MUTED)
    img, t = _word_tiles(img, spec["word"], 520, filled=True)
    y = 520 + t
    _stamp(img, "VOID", (CX + 40, y + 20), -16, px=64)
    pr = spec["probes"]
    _text(img, (CX, y + 170), f"{pr} guess{'es' if pr != 1 else ''} made", italic(26), DIM)
    _text(img, (CX, y + 270), spec.get("note", "A new game has started."), italic(30, 480), SEAL)
    _footer(img, h, spec.get("hint", "type any word  \u00b7  vote cancel"))
    return _finish(img, path)


def render_avatar(path: Path, size=1024) -> Path:
    img = _paper_square(size)
    c = size / 2
    d = ImageDraw.Draw(img)
    for y in range(int(size * 0.08), size, int(size * 0.07)):  # faint notebook rules
        d.line([(0, y * S), (size * S, y * S)], fill=(176, 148, 108, 22), width=S)
    r = size * 0.43
    d.ellipse([(c - r) * S, (c - r) * S, (c + r) * S, (c + r) * S], outline=(96, 34, 30, 255),
              width=int(size * 0.014 * S))
    f = _font("PlayfairDisplay.ttf", size * 0.50, 720)
    _text(img, (c, c - size * 0.075), "N", f, INK)
    th = size * 0.13
    gap = th * 0.30
    _tally(img, c - 1.5 * gap, c + size * 0.255, th, SEAL, size * 0.015)
    return _finish(img, path)


def _paper_square(size):
    import numpy as np
    w = h = size * S
    rng = np.random.default_rng(5)
    base = np.empty((h, w, 3), dtype=np.float32)
    base[:] = (244, 232, 206)
    base += rng.normal(0, 4.5, (h, w, 1))
    yy, xx = np.ogrid[:h, :w]
    r = np.sqrt(((xx - w / 2) / (w * 0.7)) ** 2 + ((yy - h / 2) / (h * 0.7)) ** 2)
    f = np.clip(1 - 0.35 * np.clip(r - 0.4, 0, 1), 0, 1)[..., None]
    base = base * f + np.array([168, 140, 100]) * (1 - f)
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").convert("RGBA")


RENDERERS = {"board": render_board, "winner": render_winner, "cancelled": render_cancelled}


def image_path(chat_key: str, spec: dict) -> Path:
    tag = {"board": f"board-{len(spec.get('rows', []))}"}.get(spec["kind"], spec["kind"])
    if spec.get("tag"):
        tag += f"-{spec['tag']}"
    return renders_dir() / chat_key / f"{spec['game']}-{tag}.{IMAGE_FORMAT}"


def render(chat_key: str, spec: dict, force: bool = False) -> Path:
    path = image_path(chat_key, spec)
    if force or not path.exists():
        RENDERERS[spec["kind"]](spec, path)
    return path


def warm() -> int:
    """Pre-draw the paper for every board and card size so no guess pays for it. Returns how many were built."""
    cache = renders_dir() / "_cache"
    cache.mkdir(parents=True, exist_ok=True)
    built = 0
    jobs = [(MIN_H, W)]
    for h in range(MIN_BOARD_H, MAX_PAPER_H + 1, 60):
        jobs.append((h, BOARD_W))
    for h, w in jobs:
        path = cache / f"paper{PAPER_VERSION}-{w}x{h}.png"
        if not path.exists():
            _make_paper(h, w).save(path, "PNG", compress_level=1)
            built += 1
    return built
