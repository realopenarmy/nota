"""Board, winner card, cancelled card and avatar images (paper-notebook style)."""
from __future__ import annotations

import contextvars
import os
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .paths import FONTS, renders_dir

S = 2  # supersample factor
W = 1080  # winner / cancelled cards
BOARD_W = 1920  # boards: a wide card that fills a phone chat bubble
MIN_H = 1350
BIND = 34
BOARD_BIND = 44
MAX_PAPER_H = 2520  # cap so a long board stays wide enough in chat
MIN_BOARD_H = 720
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

# ---------- themes ----------
#
# Light is the warm paper notebook (default). Optional dark mode ("dark mode" / "light mode") draws the same
# layout on a dark slate background with light letters. Every themed colour is looked up through C() while a
# picture is drawn, so the layout code is shared by both themes.

BOARD_OUT_W = 1080  # boards are laid out on the 1920 grid, then saved at 1080 px wide (proportional height)

THEMES = {
    "light": {
        "INK": INK, "MUTED": MUTED, "DIM": DIM, "SEAL": SEAL, "TILE": TILE, "TILE_EDGE": TILE_EDGE,
        "EMPTY_EDGE": EMPTY_EDGE,
        "EMPTY_FILL": (255, 250, 236, 40),
        "BLANK_FILL": (255, 250, 236, 50), "BLANK_EDGE": (140, 110, 78, 90), "BLANK_LINE": INK,
        "RULE": (120, 86, 54, 110), "RULE_SOFT": (120, 86, 54, 90), "RULE_MID": (120, 86, 54, 80),
        "COPYRIGHT": (130, 106, 78, 255),
        "SHADOW": (80, 50, 20, 44),
        "TURN_TEXT": (252, 246, 232, 255),
        "TURN_INNER": (252, 246, 232, 95),
    },
    "dark": {
        "INK": (240, 242, 246, 255),          # bright off-white letters and titles
        "MUTED": (184, 193, 208, 255),        # names, hints
        "DIM": (156, 166, 182, 255),          # small captions
        "SEAL": (255, 128, 104, 255),         # clues, tally, turn underline: warm coral on slate
        "TILE": (37, 43, 55, 255),            # tile cards a step lighter than the background
        "TILE_EDGE": (96, 108, 130, 255),     # subtle border so each card reads
        "EMPTY_EDGE": (104, 116, 138, 190),
        "EMPTY_FILL": (255, 255, 255, 10),
        "BLANK_FILL": (28, 33, 43, 255), "BLANK_EDGE": (118, 130, 152, 200),
        "BLANK_LINE": (226, 231, 239, 255),   # legible secret-word blanks
        "RULE": (140, 152, 174, 110), "RULE_SOFT": (140, 152, 174, 90), "RULE_MID": (140, 152, 174, 80),
        "COPYRIGHT": (132, 142, 160, 255),
        "SHADOW": (0, 0, 0, 110),
        "TURN_TEXT": (22, 26, 35, 255),
        "TURN_INNER": (22, 26, 35, 85),
    },
}
_theme: contextvars.ContextVar[str] = contextvars.ContextVar("nota_theme", default="light")


def C(name: str):
    return THEMES[_theme.get()][name]


def theme_of(spec: dict) -> str:
    return "dark" if spec.get("theme") == "dark" else "light"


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


def _paper(h: int, w: int = W) -> Image.Image:
    """Paper + ruled lines + stitched burgundy binding, as an RGBA canvas at S scale.
    The 1x paper is cached on disk by size (a small PNG); the S-scale canvas is an upscale of it.
    Dark mode uses its own cached slate background (drawn on first use)."""
    dark = _theme.get() == "dark"
    cache = renders_dir() / "_cache"
    path = cache / f"{'dark-' if dark else ''}paper{PAPER_VERSION}-{w}x{h}.png"
    if path.exists():
        base = Image.open(path).convert("RGB")
    else:
        cache.mkdir(parents=True, exist_ok=True)
        base = _make_dark_paper(h, w) if dark else _make_paper(h, w)
        base.save(path, "PNG", compress_level=1)
    # nearest-neighbour upscale is nearly free and the 2x2 box reduce in _finish returns the paper exactly
    return base.resize((w * S, h * S), Image.Resampling.NEAREST).convert("RGBA")


def _make_paper(h: int, w: int = W) -> Image.Image:
    """Draw the 1x paper (about 0.2 s, once per size)."""
    import numpy as np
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
    bw = _bind(w) * k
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


def _make_dark_paper(h: int, w: int = W) -> Image.Image:
    """Dark mode: a dark slate background with faint ruled lines and a darker stitched binding."""
    import numpy as np
    rng = np.random.default_rng(17)
    base = np.empty((h, w, 3), dtype=np.float32)
    base[:] = (22, 26, 34)  # #161A22
    blot = rng.normal(0, 1, (h // 8 + 1, w // 8 + 1)).astype(np.float32)
    blot = (blot - blot.min()) / (np.ptp(blot) + 1e-6) * 255
    b = np.asarray(Image.fromarray(blot.astype(np.uint8), "L").resize((w, h), Image.Resampling.BICUBIC),
                   dtype=np.float32) - 128
    base += (b * 0.025)[..., None]
    base += rng.normal(0, 1.6, (h, w, 1))
    yy, xx = np.ogrid[:h, :w]  # gentle vignette toward the edges
    r = np.sqrt(((xx - w / 2) / (w * 0.85)) ** 2 + ((yy - h * 0.46) / (h * 0.9)) ** 2)
    f = np.clip(1 - 0.30 * np.clip(r - 0.45, 0, 1) ** 1.15, 0, 1)[..., None]
    base = base * f + np.array([12, 14, 19]) * (1 - f)
    img = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").convert("RGBA")

    k = 2
    over = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    for y in range(40 * k, h * k, 36 * k):
        d.line([(54 * k, y), (w * k - 36 * k, y)], fill=(150, 162, 184, 22), width=k)
    bw = _bind(w) * k
    for x in range(bw):
        t = x / (bw - 1)
        d.line([(x, 0), (x, h * k)], fill=(int(34 - 10 * t), int(39 - 11 * t), int(50 - 13 * t), 255))
    d.line([(bw, 0), (bw, h * k)], fill=(120, 132, 156, 80), width=2 * k)
    hr = int(2.4 * k)
    for y in range(28 * k, h * k - 20 * k, 28 * k):
        cx = 17 * k
        d.ellipse([cx - hr, y - hr, cx + hr, y + hr], fill=(8, 9, 12, 230))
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


CX = BIND + (W - BIND) / 2  # optical centre of the page, right of the binding


def _header(img, length: int | None, sub: str | None = "Shorter words are fine", y0=110, room: str | None = None,
           cx: float | None = None, header_label: str | None = None):
    cx = CX if cx is None else cx
    tf = title_font(96)
    tw = tf.getlength("Nota") / S
    tally_w, gap = 34, 28
    left = cx - (tally_w + gap + tw) / 2
    _tally(img, left + 4, y0 + 10, 38, C("SEAL"), 2.6)
    _text(img, (left + tally_w + gap, y0), "Nota", tf, C("INK"), "lm")
    if length:
        len_text = f"{length} LETTERS"
        len_font = serif(26, "Bold")
        len_tr = 3.2
        right_label = f"ROOM {room}" if room else header_label
        if right_label:
            room_text = f"  \u00b7  {right_label}"
            room_font = serif(20, "Semibold")
            room_tr = 3.0
            d_hdr = ImageDraw.Draw(img)
            lw = [len_font.getlength(c) for c in len_text]
            rw = [room_font.getlength(c) for c in room_text]
            total = (sum(lw) + len_tr * S * max(0, len(len_text) - 1)
                     + sum(rw) + room_tr * S * max(0, len(room_text) - 1))
            x = cx * S - total / 2
            y = (y0 + 86) * S
            for c, wd in zip(len_text, lw):
                d_hdr.text((x, y), c, font=len_font, fill=C("INK"), anchor="lm")
                x += wd + len_tr * S
            for c, wd in zip(room_text, rw):
                d_hdr.text((x, y), c, font=room_font, fill=C("MUTED"), anchor="lm")
                x += wd + room_tr * S
        else:
            _tracked(img, (cx, y0 + 86), len_text, len_font, C("INK"), len_tr)
    if sub:
        _text(img, (cx, y0 + 126), sub, italic(24), C("DIM"))


def _your_turn_badge(img, w: int, y0: float = 114) -> None:
    """Shared boards when it is the viewer's turn: a crisp notebook-seal YOUR TURN pill in the top-right header."""
    bw, bh = 356, 80
    x1 = w - 56
    x0 = x1 - bw
    y_top = y0 - bh / 2
    y_bot = y0 + bh / 2
    rad = bh / 2
    # subtle drop shadow
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    od.rounded_rectangle([x0 * S, (y_top + 4) * S, x1 * S, (y_bot + 4) * S], radius=rad * S, fill=C("SHADOW"))
    ov = ov.filter(ImageFilter.GaussianBlur(radius=4 * S))
    img.alpha_composite(ov)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([x0 * S, y_top * S, x1 * S, y_bot * S], radius=rad * S, fill=C("SEAL"))
    d.rounded_rectangle(
        [(x0 + 6) * S, (y_top + 6) * S, (x1 - 6) * S, (y_bot - 6) * S],
        radius=(rad - 6) * S,
        outline=C("TURN_INNER"),
        width=max(1, int(1.6 * S)),
    )
    _tracked(img, ((x0 + x1) / 2, y0 - 1), "YOUR TURN", sans(32, 850), C("TURN_TEXT"), 3.2)


def _players_strip(img, players: list[dict], cy: float, w: int | None = None, bind: int | None = None,
                   cx: float | None = None) -> None:
    """Shared games: every player's colour dot and name in turn order; whose turn it is is underlined in red."""
    w = W if w is None else w
    bind = BIND if bind is None else bind
    cx = CX if cx is None else cx
    n = max(1, len(players))
    wide = w >= BOARD_W
    nf = italic((26 if n <= 4 else 22) if wide else (23 if n <= 4 else 20), 460)
    tf = italic((26 if n <= 4 else 22) if wide else (23 if n <= 4 else 20), 640)
    max_name = max(60, (w - bind - 120) / n - 46)
    items = []
    for p in players:
        f = tf if p.get("turn") else nf
        name = _fit(p["name"], f, max_name)
        items.append((p, name, f, f.getlength(name) / S))
    gap = 34
    total = sum(24 + ww for *_, ww in items) + gap * (len(items) - 1)
    x = cx - total / 2
    d = ImageDraw.Draw(img)
    for p, name, f, w in items:
        d.ellipse([x * S, (cy - 8) * S, (x + 16) * S, (cy + 8) * S], fill=_hex(p["color"]))
        _text(img, (x + 24, cy), name, f, C("SEAL") if p.get("turn") else C("MUTED"), "lm")
        if p.get("turn"):
            d.line([((x + 24) * S, (cy + 17) * S), ((x + 24 + w) * S, (cy + 17) * S)], fill=C("SEAL"),
                   width=int(2.4 * S))
        x += 24 + w + gap


def _footer(img, h, hint="type any word  \u00b7  vote cancel", cx: float | None = None, tight: bool = False):
    cx = CX if cx is None else cx
    if tight:
        if hint:
            _text(img, (cx, h - 70), hint, italic(FOOTER_HINT_PX), C("MUTED"))
        _text(img, (cx, h - 26), COPYRIGHT, serif(FOOTER_COPY_PX, "Regular"), C("COPYRIGHT"))
        return
    if hint:
        _text(img, (cx, h - 110), hint, italic(21), C("MUTED"))
    _text(img, (cx, h - 44), COPYRIGHT, serif(13, "Regular"), C("COPYRIGHT"))


FOOTER_HINT_PX = 38       # board footer hint (was 22): readable on a phone without zooming
FOOTER_COPY_PX = 18       # board copyright line (was 14)


def _tile(L: Layers, box, letter=None, font=None, radius=5):
    if letter is None:
        L.rr(box, radius, fill=C("EMPTY_FILL"), outline=C("EMPTY_EDGE"), width=1.4)
        return
    L.shadow_box(box, radius, color=C("SHADOW"))
    L.solid_rr(box, radius, C("TILE"), C("TILE_EDGE"), 1.8)
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2 - 1
    ink = C("INK")
    L.after.append(lambda img: _text(img, (cx, cy), letter, font, ink))


def _blank(L: Layers, box, radius=5):
    x0, y0, x1, y1 = box
    L.rr(box, radius, fill=C("BLANK_FILL"), outline=C("BLANK_EDGE"), width=1.2)
    line = C("BLANK_LINE")
    yl = y1 - max(6, (y1 - y0) * 0.1)
    inset = max(5, (x1 - x0) * 0.08)
    tick = max(6, (y1 - y0) * 0.1)
    for seg in ([(x0 + inset, yl), (x1 - inset, yl)], [(x0 + inset, yl - tick), (x0 + inset, yl)],
                [(x1 - inset, yl - tick), (x1 - inset, yl)]):
        L.od.line([(x * S, y * S) for x, y in seg], fill=line, width=int(2.2 * S))


def _finish(img: Image.Image, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    out = img.convert("RGB").reduce(S)  # S x S box average = the supersampling filter
    if out.width == BOARD_W and BOARD_OUT_W != BOARD_W:  # boards: 1920 -> 1080 wide, same proportions
        out = out.resize((BOARD_OUT_W, round(out.height * BOARD_OUT_W / BOARD_W)), Image.Resampling.LANCZOS)
        if path.suffix == ".png":
            out.save(path, "PNG", compress_level=1)
        else:
            out.save(path, "JPEG", quality=88, subsampling=0, optimize=True)
        return path
    if path.suffix == ".png":
        out.save(path, "PNG", compress_level=1)
    else:
        out.save(path, "JPEG", quality=90, subsampling=0)
    return path


# ---------- board ----------
#
# Every guess is on the board (2026-12-12.3). The picture never grows past MAX_PAPER_H; instead the tiles
# shrink in steps, then a second column opens, then the oldest guesses become compact text lines.

MIN_TILE = 100            # smallest readable tile at 1920 px wide (one or two columns)
TILE_STEP = 8             # tiles shrink in steps of this many px
SECRET_MIN_TILE = 150     # the hidden-word slots shrink with the guesses but never below this
CLUE_MIN_PX = 72          # clue numbers stay at least this big
SECRET_TOP = 280
FOOTER_H = 100
EMPTY_FOOTER_GAP = 10   # space between the empty-board explainer and the footer hint
COMPACT_PX = 48           # size of the compact "WORD A-B" lines (was 34): readable on a phone
COMPACT_LINE_H = 68       # line pitch grows with the text (was 50)
COMPACT_PAD = 34          # room under the last compact line (it holds a thin rule)
COL_GUTTER = 24
TWO_MIN_TILE = 64         # two columns show only a colour dot per row, so tiles may shrink a bit further
TWO_DOT_W = 44            # two columns: room left of the tiles for the player's colour dot
TWO_CLUE_W = 132          # two columns: room right of the tiles for the clue (fits "10–10")
SECRET_GAP = {1: 52, 2: 44}  # space between the secret slots and the first guess row
CALL_TAG_MIN_TILE = 150   # below this size (or in two columns) the small CALL tag is dropped


def _geometry(n: int):
    """Name on the left, tiles spanning the wide card, clues against the right edge."""
    w, bind = BOARD_W, BOARD_BIND
    right, left_pad = 28, 20
    name_w, clue_w, g1, g2 = 300, 220, 16, 28
    max_tile = 280
    gap = 16 if n <= 6 else 12 if n <= 8 else 8
    name_x = bind + left_pad
    tiles_x = name_x + name_w + g1
    clue_x = w - right - clue_w
    tiles_span = clue_x - g2 - tiles_x
    tile = min(max_tile, int((tiles_span - (n - 1) * gap) / n))
    tiles_w = n * tile + (n - 1) * gap
    leftover = tiles_span - tiles_w
    if leftover > 0 and n > 1:
        gap += leftover // (n - 1)
        tiles_w = n * tile + (n - 1) * gap
    return {"tile": tile, "gap": gap, "name_x": name_x, "name_w": name_w,
            "tiles_x": tiles_x, "clue_x": clue_x, "clue_w": clue_w, "tiles_w": tiles_w,
            "w": w, "bind": bind}




def _gap2(t: float) -> float:
    return max(6, int(t * 0.12))


def _two_col_geometry(n: int) -> dict:
    """Two columns: left column top to bottom, then the right one. Each column's x ranges and the biggest tile.

    Each row shows only the player's colour dot (the legend at the top names the colours), not the full name,
    so 3- to 10-letter words all fit side by side."""
    w, bind = BOARD_W, BOARD_BIND
    left0, right1 = bind + 20, w - 28
    mid = (left0 + right1) / 2
    cols = []
    for a0, a1 in ((left0, mid - COL_GUTTER), (mid + COL_GUTTER, right1)):
        cols.append({"x0": a0, "x1": a1, "tiles_x0": a0 + TWO_DOT_W, "tiles_x1": a1 - TWO_CLUE_W,
                     "clue_c": a1 - TWO_CLUE_W / 2, "clue_w": TWO_CLUE_W})
    span = cols[0]["tiles_x1"] - cols[0]["tiles_x0"]
    t = 280
    while t > 8 and n * t + (n - 1) * _gap2(t) > span:
        t -= 1
    return {"cols": cols, "mid": mid, "max_tile": t, "span": span}


def _compact_font():
    return serif(COMPACT_PX, "Semibold")


def _compact_lines(rows: list[dict]) -> list[list[dict]]:
    """Pack the oldest guesses into centred text lines, oldest first, wrapping to as many lines as needed."""
    f = _compact_font()
    maxw = BOARD_W - BOARD_BIND - 28 - 2 * 44
    sep = f.getlength("  \u00b7  ") / S
    lines: list[list[dict]] = [[]]
    used = 0.0
    for r in rows:
        wd = f.getlength(f"{r['word']} {r['a']}\u2013{r['b']}") / S
        add = wd + (sep if lines[-1] else 0)
        if lines[-1] and used + add > maxw:
            lines.append([])
            used, add = 0.0, wd
        lines[-1].append(r)
        used += add
    return lines


def board_layout(n: int, rows: list[dict]) -> dict:
    """How the guesses are laid out. Pure arithmetic on the word length and the rows.

    One column at today's tile size while every row fits under MAX_PAPER_H; then the tile shrinks in TILE_STEP
    steps down to MIN_TILE; then two columns (only if tiles of at least TWO_MIN_TILE fit side by side); then the oldest
    "compact" guesses turn into text lines and the newest stay as tiles."""
    N = len(rows)
    G = _geometry(n)
    t0 = G["tile"]
    two = _two_col_geometry(n)
    floor_t = min(MIN_TILE, t0)

    def secret_tile(t):
        return min(t0, max(t, SECRET_MIN_TILE))

    def pitch_of(t):
        return t + max(12, int(t * 0.18))

    def height(t, cols, per_col, compact_h):
        first = SECRET_TOP + secret_tile(t) + SECRET_GAP[cols] + compact_h
        h = max(MIN_BOARD_H, first + per_col * pitch_of(t) + FOOTER_H)
        return -(-h // 60) * 60

    def pick(cols, tiles, cap, compact_h, floor_t=floor_t):
        per_col = -(-tiles // cols) if tiles else 0
        t = cap
        while t >= floor_t:
            if height(t, cols, per_col, compact_h) <= MAX_PAPER_H:
                return t
            t -= TILE_STEP
        if cap >= floor_t and height(floor_t, cols, per_col, compact_h) <= MAX_PAPER_H:
            return floor_t
        return None

    def finish(cols, t, k, lines):
        per_col = -(-(N - k) // cols) if N - k else 0
        compact_h = len(lines) * COMPACT_LINE_H + COMPACT_PAD if k else 0
        first = SECRET_TOP + secret_tile(t) + SECRET_GAP[cols] + compact_h
        return {"cols": cols, "tile": t, "secret_tile": secret_tile(t), "pitch": pitch_of(t), "per_col": per_col,
                "compact": k, "compact_lines": lines, "compact_h": compact_h, "first": first,
                "h": height(t, cols, per_col, compact_h), "t0": t0}

    if N == 0:
        out = finish(1, t0, 0, [])
        # the "No guesses yet" explainer runs down to about first + 215: keep it clear of the (larger) footer hint
        need = out["first"] + 215 + EMPTY_FOOTER_GAP + FOOTER_H
        out["h"] = max(out["h"], -(-need // 60) * 60)
        return out
    t = pick(1, N, t0, 0)
    if t is not None:
        return finish(1, t, 0, [])
    two_cap = min(t0, two["max_tile"])
    two_ok = two_cap >= TWO_MIN_TILE
    # two columns keep the one-column minimum while their tiles can reach it; longer words may go down to TWO_MIN_TILE
    two_floor = min(floor_t, two_cap) if two_cap >= MIN_TILE else TWO_MIN_TILE
    if two_ok:
        t = pick(2, N, two_cap, 0, two_floor)
        if t is not None:
            return finish(2, t, 0, [])
    cols = 2 if two_ok else 1
    cap = two_cap if two_ok else t0
    floor_c = two_floor if two_ok else floor_t
    for k in range(1, N + 1):
        lines = _compact_lines(rows[:k])
        t = pick(cols, N - k, cap, len(lines) * COMPACT_LINE_H + COMPACT_PAD, floor_c)
        if t is not None:
            return finish(cols, t, k, lines)
    out = finish(cols, floor_c, N, _compact_lines(rows))  # absurdly long game: all compact, the picture grows
    out["h"] = -(-(out["first"] + FOOTER_H) // 60) * 60
    return out


def render_board(spec: dict, path: Path) -> Path:
    n = spec["length"]
    rows = spec["rows"]
    LY = board_layout(n, rows)
    G = _geometry(n)
    t0, t, cols = LY["t0"], LY["tile"], LY["cols"]
    k, ts = LY["compact"], LY["secret_tile"]
    h, first, pitch, per_col = LY["h"], LY["first"], LY["pitch"], LY["per_col"]
    w, bind = G["w"], G["bind"]
    cx = _cx(w)
    shown = rows[k:]
    img = _paper(h, w)
    players = spec.get("players")
    _header(img, n, None if players else "Shorter words are fine", room=spec.get("room"), cx=cx,
            header_label=spec.get("header_label"))
    if players:
        _players_strip(img, players, 236, w=w, bind=bind, cx=cx)
        if spec.get("your_turn"):
            _your_turn_badge(img, w)
    d = ImageDraw.Draw(img)
    d.line([((bind + 28) * S, 274 * S), ((w - 28) * S, 274 * S)], fill=C("RULE"), width=int(1.25 * S))

    two = _two_col_geometry(n)
    span_c = G["tiles_x"] + G["tiles_w"] / 2
    L = Layers(img.size)
    sgap = G["gap"] * ts / t0  # the hidden word's slots shrink along with the guesses
    sx = span_c - (n * ts + (n - 1) * sgap) / 2
    srad = max(5, int(ts * 0.045))
    for c in range(n):
        x0 = sx + c * (ts + sgap)
        _blank(L, (x0, SECRET_TOP, x0 + ts, SECRET_TOP + ts), radius=srad)

    if cols == 1:
        gap = G["gap"] if t == t0 else max(6, G["gap"] * t / t0)
        tw = n * t + (n - 1) * gap
        colgeo = [{"tiles_x0": span_c - tw / 2, "name_right": span_c - tw / 2 - 22,
                   "clue_c": span_c + tw / 2 + 28 + G["clue_w"] / 2, "name_w": G["name_w"]}]
        name_px = 36 if (t >= 140 or t == t0) else 32
    else:
        gap = _gap2(t)
        tw = n * t + (n - 1) * gap
        colgeo = [{"tiles_x0": (c["tiles_x0"] + c["tiles_x1"]) / 2 - tw / 2, "x0": c["x0"],
                   "clue_c": c["clue_c"], "clue_w": c["clue_w"]} for c in two["cols"]]
        name_px = 28
    rad = max(4, int(t * 0.045))
    lf = serif(t * 0.48)
    nf = italic(name_px, 460)
    cf = title_font(min(110, max(t * 0.55, CLUE_MIN_PX), pitch * 0.62), 700)
    show_call = cols == 1 and t >= CALL_TAG_MIN_TILE
    tagf = serif(16)
    dot = max(7, int(t * 0.055))
    if cols == 2:
        dot = max(9, dot)  # the dot alone marks who played, so keep it easy to see

    if k:  # the oldest guesses as text lines at the top of the guess area
        f = _compact_font()
        sep = "  \u00b7  "
        y = SECRET_TOP + ts + SECRET_GAP[cols] + COMPACT_LINE_H / 2 - 6
        for line in LY["compact_lines"]:
            parts = []
            for i, r in enumerate(line):
                if i:
                    parts.append((sep, C("MUTED")))
                parts.append((r["word"] + " ", C("INK")))
                parts.append((f"{r['a']}\u2013{r['b']}", C("SEAL")))
            x = cx - sum(f.getlength(tx) / S for tx, _ in parts) / 2
            for tx, col in parts:
                _text(img, (x, y), tx, f, col, "lm")
                x += f.getlength(tx) / S
            y += COMPACT_LINE_H
        ry = first - COMPACT_PAD / 2 - 4
        d.line([((bind + 60) * S, ry * S), ((w - 60) * S, ry * S)], fill=C("RULE_SOFT"), width=int(1.25 * S))
    if cols == 2 and shown:
        d.line([(two["mid"] * S, (first - 10) * S), (two["mid"] * S, (first + per_col * pitch - 8) * S)],
               fill=C("RULE_MID"), width=int(1.25 * S))
    if not shown and not k:
        y = first + 10
        _text(img, (cx, y), "No guesses yet. Type any word.", italic(34, 460), C("MUTED"))
        _text(img, (cx, y + 90), "Every guess gets a clue  A\u2013B", serif(26), C("INK"))
        _text(img, (cx, y + 132), "A = letters in common   \u00b7   B = of those, in the same slot", italic(24), C("DIM"))
        _text(img, (cx, y + 190), "e.g. vs WATER:   PLAY 1\u20130   \u00b7   WA 2\u20132", italic(24), C("DIM"))
    for i, r in enumerate(shown):
        CG = colgeo[i // per_col]
        top = first + (i % per_col) * pitch
        row_cy = top + t / 2
        if cols == 1:
            name = _fit(r["player"], nf, CG["name_w"] - 40)
            right = CG["name_right"]
            with_tag = show_call and r["kind"] == "call"
            name_cy = row_cy - (10 if with_tag else 0)
            _text(img, (right, name_cy), name, nf, C("MUTED"), "rm")
            dx = right - nf.getlength(name) / S - 18
            ImageDraw.Draw(img).ellipse([(dx - dot) * S, (name_cy - dot) * S, (dx + dot) * S, (name_cy + dot) * S],
                                        fill=_hex(r["color"]))
            if with_tag:
                _tracked_right(img, right, row_cy + 20, "CALL", tagf, C("SEAL"), 2.5)
        elif players and r.get("color"):
            # two columns: just the colour dot, a fixed gap left of this row's first tile
            dx = max(CG["tiles_x0"] - 14 - dot, CG["x0"] + dot + 2)
            ImageDraw.Draw(img).ellipse([(dx - dot) * S, (row_cy - dot) * S, (dx + dot) * S, (row_cy + dot) * S],
                                        fill=_hex(r["color"]))
        for c in range(n):
            x0 = CG["tiles_x0"] + c * (t + gap)
            letter = r["word"][c] if c < len(r["word"]) else None
            _tile(L, (x0, top, x0 + t, top + t), letter, lf, radius=rad)
        clue = f"{r['a']}\u2013{r['b']}"
        clue_f = cf
        if cols == 2:  # keep a wide clue ("10–10") inside its column
            px = min(110, max(t * 0.55, CLUE_MIN_PX), pitch * 0.62)
            while px > 30 and clue_f.getlength(clue) / S > CG["clue_w"] - 12:
                px -= 2
                clue_f = title_font(px, 700)
        _text(img, (CG["clue_c"], row_cy - 2), clue, clue_f, C("SEAL"))
    img = L.flatten(img)
    _footer(img, h, spec.get("hint", "type any word  \u00b7  vote cancel"), cx=cx, tight=True)
    return _finish(img, path)


def _tracked_right(img, right, cy, text, font, fill, tracking):
    total = (sum(font.getlength(c) for c in text) + tracking * S * (len(text) - 1)) / S
    _tracked(img, (right - total / 2, cy), text, font, fill, tracking)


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
    d.rounded_rectangle([10, 10, 10 + lw, 10 + lh], radius=10 * S, outline=C("SEAL")[:3] + (215,), width=5 * S)
    _x, _y = 10 + lw / 2, 10 + lh / 2
    widths = [f.getlength(c) for c in text]
    tr = 6 * S
    total = sum(widths) + tr * (len(text) - 1)
    x = _x - total / 2
    for c, wd in zip(text, widths):
        d.text((x, _y), c, font=f, fill=C("SEAL")[:3] + (215,), anchor="lm")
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
    _text(img, (CX, 350), "Called it!", title_font(88, 700), C("INK"))
    nf = italic(38, 480)
    name = _fit(spec["player"], nf, 640)
    nw = nf.getlength(name) / S
    x0 = CX - (nw + 36) / 2
    ny = 448
    ImageDraw.Draw(img).ellipse([x0 * S, (ny - 12) * S, (x0 + 24) * S, (ny + 12) * S], fill=_hex(spec["color"]))
    _text(img, (x0 + 36, ny), name, nf, C("MUTED"), "lm")
    img, t = _word_tiles(img, spec["word"], 540)
    py = 540 + t + 150
    _text(img, (CX, py), f"+{spec['points']}", title_font(150, 700), C("SEAL"))
    _tracked(img, (CX, py + 108), "POINTS", serif(20), C("MUTED"), 6)
    n, p, pl = len(spec["word"]), spec["probes"], spec.get("players", 1)
    line = f"{n} letters  \u00b7  {p} guess{'es' if p != 1 else ''}  \u00b7  {pl} player{'s' if pl != 1 else ''}"
    _text(img, (CX, py + 178), line, italic(28), C("DIM"))
    _footer(img, h, spec.get("hint", "type new game to play again"))
    return _finish(img, path)


def render_cancelled(spec: dict, path: Path) -> Path:
    h = MIN_H
    img = _paper(h)
    _header(img, None, None)
    _text(img, (CX, 360), "The word was", italic(42, 450), C("MUTED"))
    img, t = _word_tiles(img, spec["word"], 430)
    y = 430 + t + 150
    img = _stamp(img, "CANCELLED", (CX, y), 5, px=58)
    v, a = spec["votes"], spec["active"]
    _text(img, (CX, y + 120), f"by vote  \u00b7  {v} of {a} active player{'s' if a != 1 else ''}", italic(30, 450), C("MUTED"))
    pr = spec["probes"]
    _text(img, (CX, y + 170), f"{pr} guess{'es' if pr != 1 else ''} made", italic(26), C("DIM"))
    note = spec.get("note", "Type new game to play again.")
    nf = italic(30, 480)
    if nf.getlength(note) <= 900 * S or " " not in note:
        _text(img, (CX, y + 270), note, nf, C("SEAL"))
    else:  # a long note wraps onto two centred lines instead of running off the page
        words, lines, cur = note.split(" "), [], ""
        for w in words:
            trial = (cur + " " + w).strip()
            if cur and nf.getlength(trial) > 900 * S:
                lines.append(cur)
                cur = w
            else:
                cur = trial
        lines.append(cur)
        top = y + 270 - 20 * (len(lines) - 1)
        for i, ln in enumerate(lines):
            _text(img, (CX, top + 40 * i), ln, nf, C("SEAL"))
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


# ---------- invite card ----------

INVITE_W, INVITE_H = 1080, 1050
PILL = (236, 221, 190, 255)
PILL_EDGE = (176, 150, 112, 255)


def _invite_paper(h: int, w: int) -> Image.Image:
    """The board paper with its grain softened (a grainy PNG is ~600 KB, this one ~150 KB). Cached on disk."""
    cache = renders_dir() / "_cache"
    path = cache / f"invite-paper{PAPER_VERSION}-{w}x{h}.png"
    if path.exists():
        base = Image.open(path).convert("RGB")
    else:
        cache.mkdir(parents=True, exist_ok=True)
        base = _paper(h, w).convert("RGB").reduce(S)
        x0 = BIND + 3
        page = base.crop((x0, 0, w, h)).filter(ImageFilter.GaussianBlur(6))
        base.paste(page, (x0, 0))
        base.save(path, "PNG", compress_level=1)
    return base.resize((w * S, h * S), Image.Resampling.NEAREST).convert("RGBA")


def render_invite(spec: dict, path: Path) -> Path:
    """The card a friend's Nota posts when they are invited: who, the room code in tiles, length, time left."""
    w, h = INVITE_W, INVITE_H
    img = _invite_paper(h, w)
    cx = _cx(w)
    k = w / 840  # laid out on an 840-wide grid
    tf = title_font(64 * k, 700)
    tw = tf.getlength("Nota") / S
    th = 64 * k * 0.62
    gap = th * 0.30
    total = 3 * gap + 64 * k * 0.22 + tw
    left = cx - total / 2
    _tally(img, left, 80 * k, th, SEAL, 3.4 * k)
    _text(img, (left + 3 * gap + 64 * k * 0.22, 78 * k), "Nota", tf, INK, "lm")
    rule = (176, 148, 108, 255)
    d = ImageDraw.Draw(img)
    for y in (128 * k, 676 * k):
        d.line([((cx - 300 * k) * S, y * S), ((cx + 300 * k) * S, y * S)], fill=rule, width=2 * S)
    _tracked(img, (cx, 176 * k), "YOU'RE INVITED", serif(30 * k), SEAL, 7 * k)
    nf = title_font(54 * k, 700)
    _text(img, (cx, 236 * k), _fit(str(spec["from"]), nf, w - BIND - 120), nf, INK)
    _text(img, (cx, 292 * k), "invited you to a shared game", title_font(36 * k, 500), MUTED)
    L = Layers(img.size)
    code = str(spec["room"])
    t, tg = 150 * k, 22 * k
    ty = 338 * k
    x = cx - (len(code) * t + (len(code) - 1) * tg) / 2
    lf = serif(96 * k, "Regular")
    for ch in code:
        _tile(L, (x, ty, x + t, ty + t), ch, lf, radius=12 * k)
        x += t + tg
    pf = serif(28 * k)
    items = [spec["length_text"], spec["left_text"]]
    ws = [pf.getlength(s_) / S + 56 * k for s_ in items]
    x = cx - (sum(ws) + 20 * k) / 2
    pills = []
    for s_, pw in zip(items, ws):
        L.solid_rr((x, 572 * k, x + pw, 634 * k), 31 * k, PILL, PILL_EDGE, 2)
        pills.append((x + pw / 2, s_))
        x += pw + 20 * k
    img = L.flatten(img, blur=4)
    _tracked(img, (cx, 536 * k), "ROOM CODE", serif(22 * k), DIM, 6 * k)
    for px, s_ in pills:
        _text(img, (px, 603 * k), s_, pf, MUTED)
    _text(img, (cx, 720 * k), spec.get("hint", "Tap Join game, or type join"), italic(32 * k), MUTED)
    _text(img, (cx, 766 * k), "2–8 players · the host starts the round", italic(28 * k), DIM)
    _text(img, (cx, h - 22), COPYRIGHT, italic(15), DIM)
    path.parent.mkdir(parents=True, exist_ok=True)
    out = img.convert("RGB").reduce(S)
    if path.suffix == ".png":  # a small palette: the softened paper and the text need few colours
        out.quantize(64, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE).save(path, "PNG")
    else:
        out.save(path, "JPEG", quality=90, subsampling=0)
    return path


def _themed(fn):
    """Draw board / winner / cancelled pictures in the spec's theme ("dark" or light by default)."""
    def draw(spec: dict, path: Path) -> Path:
        token = _theme.set(theme_of(spec))
        try:
            return fn(spec, path)
        finally:
            _theme.reset(token)
    draw.__name__ = fn.__name__
    draw.__doc__ = fn.__doc__
    return draw


render_board = _themed(render_board)
render_winner = _themed(render_winner)
render_cancelled = _themed(render_cancelled)

RENDERERS = {"board": render_board, "winner": render_winner, "cancelled": render_cancelled,
             "invite": render_invite}


def image_path(chat_key: str, spec: dict) -> Path:
    tag = {"board": f"board-{len(spec.get('rows', []))}"}.get(spec["kind"], spec["kind"])
    if spec.get("tag"):
        tag += f"-{spec['tag']}"
    if spec.get("your_turn") and spec["kind"] == "board" and "-yt" not in tag:
        tag += "-yt"
    if theme_of(spec) == "dark" and spec["kind"] != "invite":
        tag += "-dark"  # a theme switch never reuses the other theme's cached picture
    ext = "png" if spec["kind"] == "invite" else IMAGE_FORMAT  # the invite card is always a small PNG
    return renders_dir() / chat_key / f"{spec['game']}-{tag}.{ext}"


def render(chat_key: str, spec: dict, force: bool = False) -> Path:
    path = image_path(chat_key, spec)
    if force or not path.exists():
        RENDERERS[spec["kind"]](spec, path)
    return path


def warm() -> int:
    """Pre-draw the paper for every board height so no guess pays for it. Returns how many were built."""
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
    if not (cache / f"invite-paper{PAPER_VERSION}-{INVITE_W}x{INVITE_H}.png").exists():
        _invite_paper(INVITE_H, INVITE_W)
        built += 1
    return built
