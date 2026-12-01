"""Moon Child chart card: navy-violet background, silver text, one pink accent, Vazirmatn font."""
from __future__ import annotations
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.patches import Circle
import numpy as np
from PIL import Image, ImageDraw, ImageFont, features
from engine.config import ROOT
from engine import fmt, indicators

BG, PANEL, SILVER, PINK, UP, DOWN = "#0E0B24", "#15103A", "#C9CEE8", "#FF4FA3", "#2ED8A3", "#FF5C7A"


FONT_PATH = ROOT / "assets/fonts/Vazirmatn-Regular.ttf"


def persian_image(text: str, size_px: int, color: str):
    """Persian text -> RGBA array via Pillow's Raqm engine (real shaping + RTL from the logical string).
    Without Raqm (e.g. many Windows installs) the Persian label is SKIPPED rather than drawn incorrectly:
    the production images are rendered on GitHub's Linux runners where Raqm is available."""
    if not features.check("raqm"):
        print("[chart] Raqm text layout unavailable: skipping Persian label in the image")
        return None
    font = ImageFont.truetype(str(FONT_PATH), size_px, layout_engine=ImageFont.Layout.RAQM)
    kw = {"direction": "rtl", "language": "fa"}
    l, t, r, b = font.getbbox(text, **kw)
    img = Image.new("RGBA", (r - l + 8, b - t + 8), (0, 0, 0, 0))
    ImageDraw.Draw(img).text((4 - l, 4 - t), text, font=font, fill=color, **kw)
    return np.asarray(img)


def put_persian(fig, text: str, right_frac: float, center_y_frac: float, size_px: int, color: str):
    """Place Persian text right-aligned at (right_frac, center_y_frac) in figure coordinates."""
    arr = persian_image(text, size_px, color)
    if arr is None:
        return
    W, H = fig.get_size_inches() * fig.dpi
    h, w = arr.shape[:2]
    xo = int(right_frac * W - w)
    yo = int(center_y_frac * H - h / 2)
    fig.figimage(arr, xo=xo, yo=yo, origin="upper", zorder=10)


def _font() -> str:
    p = ROOT / "assets/fonts/Vazirmatn-Regular.ttf"
    if p.exists():
        fm.fontManager.addfont(str(p))
        return fm.FontProperties(fname=str(p)).get_name()
    return "DejaVu Sans"


def candle_card(candles: list[dict], a: dict, path: str, segment: str, title_fa: str, subtitle: str,
                price_fmt=fmt.price, n: int = 90) -> str:
    plt.rcParams["font.family"] = _font()
    cs = candles[-n:]
    fig = plt.figure(figsize=(10, 6), dpi=160, facecolor=BG)
    ax = fig.add_axes([0.05, 0.09, 0.84, 0.71], facecolor=PANEL)

    for i, c in enumerate(cs):
        col = UP if c["c"] >= c["o"] else DOWN
        ax.vlines(i, c["l"], c["h"], color=col, linewidth=1)
        ax.bar(i, max(abs(c["c"] - c["o"]), 1e-9), bottom=min(c["o"], c["c"]), width=0.65, color=col)

    closes = [c["c"] for c in candles]
    for period, col, lab in ((20, SILVER, "EMA 20"), (50, PINK, "EMA 50")):
        e = indicators.ema(closes, period)[-n:]
        ax.plot(range(len(cs)), e, color=col, linewidth=1.2, alpha=0.9, label=lab)
    ax.legend(loc="upper left", frameon=False, labelcolor=SILVER, fontsize=8)

    x_end = len(cs) - 1
    for lv in a["supports"] + a["resistances"]:
        ax.axhline(lv, color=SILVER, linestyle=":", linewidth=0.8, alpha=0.55)
        ax.text(x_end + 1.2, lv, price_fmt(lv), color=SILVER, fontsize=7.5, va="center")
    ax.axhline(a["price"], color=PINK, linewidth=1)
    ax.text(x_end + 1.2, a["price"], price_fmt(a["price"]), color="white", fontsize=8, va="center",
            bbox=dict(boxstyle="round,pad=0.25", fc=PINK, ec="none"))

    lo = min(min(c["l"] for c in cs), min(a["supports"]))
    hi = max(max(c["h"] for c in cs), max(a["resistances"]))
    pad = (hi - lo) * 0.06
    ax.set_ylim(lo - pad, hi + pad)
    ax.set_xlim(-1, len(cs) + 12)
    ax.set_xticks([])
    ax.yaxis.tick_right()
    ax.tick_params(colors=SILVER, labelsize=8, length=0)
    ax.yaxis.set_major_formatter((lambda v, _: f"{v:.4f}") if hi < 1 else (lambda v, _: f"{v:,.0f}"))
    ax.grid(color=SILVER, alpha=0.07)
    for s in ax.spines.values():
        s.set_visible(False)

    # header: moon icon + segment name (left), Persian title (right)
    moon = fig.add_axes([0.04, 0.865, 0.06, 0.1])
    moon.set_aspect("equal"); moon.axis("off"); moon.set_xlim(-1.2, 1.2); moon.set_ylim(-1.2, 1.2)
    moon.add_patch(Circle((0, 0), 1, color=SILVER)); moon.add_patch(Circle((0.5, 0.3), 0.88, color=BG))
    fig.text(0.105, 0.915, segment, color="white", fontsize=19, va="center", ha="left")
    fig.text(0.105, 0.865, subtitle, color=SILVER, fontsize=10, va="center", ha="left", alpha=0.8)
    put_persian(fig, title_fa, 0.95, 0.915, 50, PINK)
    fig.text(0.05, 0.03, "MOON CHILD CRYPTO", color=SILVER, fontsize=8, alpha=0.6, ha="left")
    put_persian(fig, "مشاوره مالی نیست", 0.95, 0.03, 20, "#8A8FAE")

    fig.savefig(path, facecolor=BG)
    plt.close(fig)
    return path


def read_card(candles, a, path, title_fa, subtitle, n=90):
    return candle_card(candles, a, path, "The Read", title_fa, subtitle, fmt.price, n)


def plot_image(candles: list[dict], a: dict, price_fmt=fmt.price, w: int = 960, h: int = 560, n: int = 90):
    """Candles + EMAs + levels on a transparent background (for composing into a card)."""
    import io
    from PIL import Image
    plt.rcParams["font.family"] = _font()
    cs = candles[-n:]
    fig = plt.figure(figsize=(w / 160, h / 160), dpi=160)
    fig.patch.set_alpha(0)
    ax = fig.add_axes([0.01, 0.04, 0.86, 0.92])
    ax.set_facecolor("none")
    for i, c in enumerate(cs):
        col = UP if c["c"] >= c["o"] else DOWN
        ax.vlines(i, c["l"], c["h"], color=col, linewidth=1.1)
        ax.bar(i, max(abs(c["c"] - c["o"]), 1e-9), bottom=min(c["o"], c["c"]), width=0.66, color=col)
    closes = [c["c"] for c in candles]
    for period, col, lab in ((20, SILVER, "EMA 20"), (50, PINK, "EMA 50")):
        ax.plot(range(len(cs)), indicators.ema(closes, period)[-n:], color=col, linewidth=1.5, alpha=0.9, label=lab)
    ax.legend(loc="upper left", frameon=False, labelcolor=SILVER, fontsize=8)
    x_end = len(cs) - 1
    for lv in a["supports"] + a["resistances"]:
        ax.axhline(lv, color=SILVER, linestyle=":", linewidth=0.9, alpha=0.5)
        ax.text(x_end + 1.5, lv, price_fmt(lv), color=SILVER, fontsize=8, va="center")
    ax.axhline(a["price"], color=PINK, linewidth=1.2)
    ax.text(x_end + 1.5, a["price"], price_fmt(a["price"]), color="white", fontsize=8.5, va="center",
            bbox=dict(boxstyle="round,pad=0.25", fc=PINK, ec="none"))
    lo = min(min(c["l"] for c in cs), min(a["supports"]))
    hi = max(max(c["h"] for c in cs), max(a["resistances"]))
    pad = (hi - lo) * 0.06
    ax.set_ylim(lo - pad, hi + pad)
    ax.set_xlim(-1, len(cs) + 13)
    ax.set_xticks([])
    ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_visible(False)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", transparent=True)
    plt.close(fig)
    buf.seek(0)
    return Image.open(buf).convert("RGBA").resize((w, h), Image.LANCZOS)
