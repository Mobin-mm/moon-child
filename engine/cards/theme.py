"""Moon Child design system for image cards.

All Persian text is drawn through Pillow's Raqm layout engine (real shaping + RTL). If Raqm is missing
(e.g. some Windows installs) `supported()` is False and callers fall back to the text-only post; we never
draw Persian incorrectly.
"""
from __future__ import annotations

import math
import random
import re
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

from engine.config import ROOT, SETTINGS

W = 1080
M = 60                       # outer margin
R = W - M                    # right edge of content
FOOT = 130                   # space reserved for the footer
FONT_REG = ROOT / "assets/fonts/Vazirmatn-Regular.ttf"
FONT_BOLD = ROOT / "assets/fonts/Vazirmatn-Bold.ttf"

C = dict(top=(21, 14, 62), bottom=(7, 6, 24), panel=(31, 25, 82), panel_hi=(44, 36, 104),
         silver=(216, 221, 242), muted=(143, 149, 187), pink=(255, 79, 163), violet=(139, 108, 255),
         green=(46, 216, 163), red=(255, 92, 122), gold=(255, 200, 87), white=(255, 255, 255))
COIN_COLORS = {"BTC": (247, 147, 26), "ETH": (112, 126, 255), "SOL": (153, 69, 255), "USDC": (39, 117, 202)}

_RTL = re.compile(r"[\u0600-\u06FF]")


def supported() -> bool:
    return bool(SETTINGS.get("cards", {}).get("enabled", True) and features.check("raqm") and FONT_REG.exists())


@lru_cache(maxsize=None)
def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = FONT_BOLD if (bold and FONT_BOLD.exists()) else FONT_REG
    return ImageFont.truetype(str(path), int(size), layout_engine=ImageFont.Layout.RAQM)


def _kw(text: str) -> dict:
    return {"direction": "rtl", "language": "fa"} if _RTL.search(text) else {"direction": "ltr", "language": "en"}


def tw(text: str, size: int, bold: bool = False) -> float:
    return font(size, bold).getlength(text, **_kw(text))


def rgba(c, a: int = 255):
    return (*c[:3], a)


def wrap(text: str, size: int, max_w: int, bold: bool = False) -> list[str]:
    lines: list[str] = []
    for para in str(text).split("\n"):
        cur = ""
        for word in para.split():
            cand = f"{cur} {word}".strip()
            if cur and tw(cand, size, bold) > max_w:
                lines.append(cur)
                cur = word
            else:
                cur = cand
        lines.append(cur)
    return lines


def ss_layer(img: Image.Image, box, painter, scale: int = 3) -> None:
    """Supersampled drawing: painter(draw, scale) draws on a transparent layer, which is downscaled and composited."""
    x0, y0, x1, y1 = [int(v) for v in box]
    w, h = x1 - x0, y1 - y0
    layer = Image.new("RGBA", (w * scale, h * scale), (0, 0, 0, 0))
    painter(ImageDraw.Draw(layer), scale)
    layer = layer.resize((w, h), Image.LANCZOS)
    img.paste(layer, (x0, y0), layer)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def gauge_color(t: float):
    stops = [(0.0, C["red"]), (0.35, (255, 150, 90)), (0.55, C["gold"]), (1.0, C["green"])]
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        if t <= t1:
            return lerp(c0, c1, (t - t0) / (t1 - t0))
    return stops[-1][1]


class Card:
    """A 1080px-wide canvas with the Moon Child look. `s` is a text scale used for auto-fitting."""

    def __init__(self, h: int = 1350, seed: str = "moon", simple: bool = False, s: float = 1.0):
        self.h, self.s = h, s
        if simple:                                    # cheap canvas used only to measure layouts
            self.img = Image.new("RGB", (W, h), C["bottom"])
        else:
            self.img = self._background(h, seed)
        self.d = ImageDraw.Draw(self.img, "RGBA")

    # ------------------------------------------------------------------ background
    @staticmethod
    def _background(h: int, seed: str) -> Image.Image:
        t = np.linspace(0, 1, h)[:, None, None]
        grad = np.array(C["top"])[None, None, :] * (1 - t) + np.array(C["bottom"])[None, None, :] * t
        img = Image.fromarray(np.broadcast_to(grad, (h, W, 3)).astype("uint8"), "RGB").convert("RGBA")
        glow = Image.new("RGBA", (W, h), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.ellipse((W - 560, -300, W + 220, 460), fill=(255, 79, 163, 64))
        gd.ellipse((-340, h - 640, 560, h + 240), fill=(110, 80, 255, 78))
        img = Image.alpha_composite(img, glow.filter(ImageFilter.GaussianBlur(130))).convert("RGB")
        rng = random.Random(seed)
        sd = ImageDraw.Draw(img, "RGBA")
        for _ in range(80):
            x, y, r = rng.randrange(W), rng.randrange(h), rng.choice([1, 1, 2])
            sd.ellipse((x, y, x + r, y + r), fill=(255, 255, 255, rng.randint(50, 160)))
        return img

    # ------------------------------------------------------------------ text
    def fs(self, size: float) -> int:
        return max(12, int(size * self.s))

    def text(self, x: float, y: float, text: str, size: int, fill=None, bold: bool = False, align: str = "left") -> float:
        size = self.fs(size)
        w = tw(text, size, bold)
        X = x if align == "left" else x - w if align == "right" else x - w / 2
        self.d.text((X, y), text, font=font(size, bold), fill=rgba(fill or C["silver"]), **_kw(text),
                    stroke_width=1 if (bold and not FONT_BOLD.exists()) else 0, stroke_fill=rgba(fill or C["silver"]))
        return w

    def para(self, x_right: float, y: float, text: str, size: int, fill=None, max_w: int = 900, bold: bool = False,
             lh: float = 1.62, align: str = "right") -> float:
        """Wrapped paragraph inside a block whose right edge is x_right; returns the y below it."""
        s = self.fs(size)
        for line in wrap(text, s, max_w, bold):
            w = tw(line, s, bold)
            x = x_right - w if align == "right" else x_right - max_w if align == "left" else x_right - max_w / 2 - w / 2
            self.d.text((x, y), line, font=font(s, bold), fill=rgba(fill or C["silver"]), **_kw(line))
            y += s * lh
        return y

    def para_height(self, text: str, size: int, max_w: int = 900, bold: bool = False, lh: float = 1.62) -> float:
        size_s = self.fs(size)
        return len(wrap(text, size_s, max_w, bold)) * size_s * lh

    # ------------------------------------------------------------------ shapes
    def panel(self, box, fill=None, alpha: int = 205, radius: int = 34, outline=(255, 255, 255, 30)) -> None:
        self.d.rounded_rectangle(box, radius, fill=rgba(fill or C["panel"], alpha), outline=outline, width=2)

    def chip(self, x: float, y: float, text: str, fg, bg, size: int = 26, bold: bool = True, padx: int = 20,
             align: str = "left", alpha: int = 255) -> float:
        size = self.fs(size)
        w = tw(text, size, bold) + padx * 2
        h = size * 1.75
        X = x if align == "left" else x - w
        self.d.rounded_rectangle((X, y, X + w, y + h), h / 2, fill=rgba(bg, alpha))
        self.text(X + padx, y + size * 0.2, text, size / self.s, fg, bold)
        return w

    def moon(self, x: int, y: int, size: int = 84, color=None) -> None:
        col, k = color or C["silver"], 3
        n = size * k
        layer = Image.new("RGBA", (n, n), (0, 0, 0, 0))
        ImageDraw.Draw(layer).ellipse((0, 0, n, n), fill=rgba(col))
        cut = Image.new("L", (n, n), 0)
        ImageDraw.Draw(cut).ellipse((int(n * 0.30), int(-n * 0.06), int(n * 1.12), int(n * 0.80)), fill=255)
        layer.putalpha(Image.composite(Image.new("L", (n, n), 0), layer.getchannel("A"), cut))
        small = layer.resize((size, size), Image.LANCZOS)
        self.img.paste(small, (x, y), small)

    # ------------------------------------------------------------------ page furniture
    def header(self, title: str, tag: str | None = None, date_text: str | None = None, accent=None) -> float:
        accent = accent or C["pink"]
        self.moon(M, 50, 86, C["silver"])
        self.text(M + 112, 46, title, 60, C["white"], True)
        self.d.rounded_rectangle((M + 114, 128, M + 114 + 74, 133), 3, fill=rgba(accent))
        if date_text:
            self.text(R, 64, date_text, 30, C["muted"], align="right")
        if tag:
            self.chip(R, 108, tag, C["white"], accent, 24, align="right")
        return 190

    def footer(self, extra: str = "") -> None:
        y = self.h - 84
        self.d.line((M, y - 22, R, y - 22), fill=(255, 255, 255, 28), width=2)
        self.text(M, y, "MOON CHILD CRYPTO", 24, C["muted"])
        self.text(R, y - 6, extra or "مشاوره مالی نیست", 26, C["muted"], align="right")

    def save(self, path: str) -> str:
        self.img.save(path, optimize=True)
        return path


def render(build, data: dict, path: str, *, seed: str = "moon", min_h: int = 1080, max_h: int = 2000,
           fixed: bool = False) -> str:
    """Two-pass layout: measure on a scratch canvas (shrinking text if needed), then draw for real."""
    scale, h = 1.0, min_h
    for scale in (1.0, 0.94, 0.88, 0.82, 0.76):
        probe = Card(3600, simple=True, s=scale)
        y_end = build(probe, data)
        h = min_h if fixed else max(min_h, int(y_end + FOOT))
        if h <= max_h:
            break
    h = min(h, max_h)
    card = Card(h, seed=seed, s=scale)
    build(card, data)
    card.footer(data.get("footer", ""))
    return card.save(path)


# ---------------------------------------------------------------------------- widgets
def sparkline(card: Card, box, vals: list[float], color, fill_alpha: int = 55) -> None:
    if len(vals) < 3:
        return
    x0, y0, x1, y1 = [int(v) for v in box]
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or 1.0

    def paint(d, k):
        w, h = (x1 - x0) * k, (y1 - y0) * k
        pts = [(10 * k + i * (w - 20 * k) / (len(vals) - 1), h - 12 * k - (v - lo) / span * (h - 24 * k)) for i, v in enumerate(vals)]
        d.polygon([(0, h), *pts, (w, h)], fill=rgba(color, fill_alpha))
        d.line(pts, fill=rgba(color), width=4 * k, joint="curve")
        d.ellipse((pts[-1][0] - 7 * k, pts[-1][1] - 7 * k, pts[-1][0] + 7 * k, pts[-1][1] + 7 * k), fill=rgba(color))
    ss_layer(card.img, (x0, y0, x1, y1), paint)


def gauge(card: Card, cx: int, cy: int, r: int, value: float, label_en: str = "", label_fa: str = "") -> None:
    value = max(0, min(100, value))
    box = (cx - r - 20, cy - r - 20, cx + r + 20, cy + 30)

    def paint(d, k):
        ox, oy = (cx - box[0]) * k, (cy - box[1]) * k
        bb = (ox - r * k, oy - r * k, ox + r * k, oy + r * k)
        for i in range(0, 180, 2):
            d.arc(bb, 180 + i, 180 + i + 2.6, fill=rgba(gauge_color(i / 180)), width=int(30 * k))
        ang = math.radians(180 + 180 * value / 100)
        nx, ny = ox + math.cos(ang) * (r - 44) * k, oy + math.sin(ang) * (r - 44) * k
        d.line((ox, oy, nx, ny), fill=rgba(C["white"]), width=int(7 * k))
        d.ellipse((ox - 13 * k, oy - 13 * k, ox + 13 * k, oy + 13 * k), fill=rgba(C["white"]))
    ss_layer(card.img, box, paint)
    card.text(cx, cy + 30, str(int(round(value))), 70, gauge_color(value / 100), True, "center")
    if label_fa:
        card.text(cx, cy + 112, label_fa, 34, gauge_color(value / 100), True, "center")
    if label_en:
        card.text(cx, cy + 158, label_en, 24, C["muted"], align="center")


def donut(card: Card, cx: int, cy: int, r: int, frac: float, good=None, bad=None) -> None:
    box = (cx - r - 10, cy - r - 10, cx + r + 10, cy + r + 10)

    def paint(d, k):
        o = (r + 10) * k
        bb = (o - r * k, o - r * k, o + r * k, o + r * k)
        d.arc(bb, 0, 360, fill=rgba(bad or C["red"], 90), width=int(26 * k))
        if frac > 0:
            d.arc(bb, -90, -90 + 360 * min(frac, 0.9999), fill=rgba(good or C["green"]), width=int(26 * k))
    ss_layer(card.img, box, paint)


def change_chip(card: Card, x: float, y: float, pct: float, size: int = 26, align: str = "left") -> float:
    up = pct >= 0
    col = C["green"] if up else C["red"]
    txt = f"{pct:+.1f}%"
    s = card.fs(size)
    w = tw(txt, s, True) + 62
    h = s * 1.75
    X = x if align == "left" else x - w
    card.d.rounded_rectangle((X, y, X + w, y + h), h / 2, fill=rgba(col, 48))
    tri = [(X + 18, y + h * 0.62), (X + 38, y + h * 0.62), (X + 28, y + h * 0.34)] if up else \
          [(X + 18, y + h * 0.38), (X + 38, y + h * 0.38), (X + 28, y + h * 0.66)]
    card.d.polygon(tri, fill=rgba(col))
    card.text(X + 48, y + s * 0.2, txt, size, col, True)
    return w


def coin_badge(card: Card, cx: int, cy: int, sym: str, r: int = 40) -> None:
    col = COIN_COLORS.get(sym, C["violet"])
    card.d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=rgba(col, 255))
    card.d.ellipse((cx - r + 5, cy - r + 5, cx + r - 5, cy + r - 5), outline=(255, 255, 255, 70), width=2)
    card.text(cx, cy - card.fs(17), sym[:4], 24, C["white"], True, "center")
