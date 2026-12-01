"""Designed image cards, one builder per feature. Each public `make_*` returns a PNG path, or None when cards are
unavailable or rendering failed, in which case the caller posts the text-only version instead (never a broken image)."""
from __future__ import annotations

from engine import fmt, jalali
from engine.cards import theme as T
from engine.cards.theme import C, M, R, W, change_chip, coin_badge, donut, gauge, render, sparkline
from engine.config import ROOT, COINS
from engine.render import chart

OUT = ROOT / "out"


def _path(name: str) -> str:
    OUT.mkdir(parents=True, exist_ok=True)
    return str(OUT / f"{name}.png")


def _safe(fn):
    """Cards must never break a post: any failure -> None -> text fallback."""
    def wrapper(*a, **k):
        if not T.supported():
            print("[cards] Raqm text layout unavailable: posting text only")
            return None
        try:
            return fn(*a, **k)
        except Exception as e:  # noqa: BLE001
            print(f"[cards] {fn.__name__} failed ({type(e).__name__}: {e}); posting text only")
            return None
    wrapper.__name__ = fn.__name__
    return wrapper


def _fa(n) -> str:
    return jalali.fa_digits(n)


# ============================================================================ shared pieces
def coin_row(c, y: int, coin: dict) -> int:
    h = 150
    c.panel((M, y, R, y + h))
    cy = y + h // 2
    coin_badge(c, R - 62, cy, coin["sym"], 42)
    c.text(R - 128, y + 24, coin["name_fa"], 38, C["white"], True, "right")
    c.text(R - 128, y + 84, f"{coin['sym']}/USDT", 24, C["muted"], align="right")
    c.text(M + 28, y + 16, fmt.price(coin["price"]), 50, C["white"], True)
    change_chip(c, M + 28, y + 90, coin["chg"], 24)
    if coin.get("spark"):
        sparkline(c, (M + 330, y + 22, R - 330, y + h - 22), coin["spark"], C["green"] if coin["chg"] >= 0 else C["red"])
    return y + h


def _label_value(c, x_right, x_left, y, label, value, value_color=None, size=28):
    c.text(x_right, y, label, size, C["silver"], True, "right")
    c.text(x_left, y + 2, value, size, value_color or C["white"], True)


# ============================================================================ GM Moon / Moonset
def build_gm(c, d):
    y = c.header("GM MOON", "صبح بخیر Moon Child", d["date"], C["pink"]) + 10
    for coin in d["coins"]:
        y = coin_row(c, y, coin) + 20
    top, h = y, 430
    c.panel((M, top, M + 470, top + h))
    c.text(M + 235, top + 22, "ترس و طمع", 28, C["muted"], align="center")
    if d.get("fng"):
        gauge(c, M + 235, top + 225, 150, d["fng"]["value"], d["fng"]["label"], d["fng"]["label_fa"])
    c.panel((M + 490, top, R, top + h))
    rx, lx = R - 28, M + 490 + 28
    c.text(rx, top + 22, "حرکت ۲۴ ساعت اخیر", 28, C["muted"], align="right")
    yy = top + 80
    for label, item in (("بیشترین رشد", d.get("top")), ("بیشترین افت", d.get("weak"))):
        if item:
            c.text(rx, yy, label, 30, C["silver"], True, "right")
            c.text(rx, yy + 48, item[0], 26, C["muted"], align="right")
            change_chip(c, lx, yy + 8, item[1], 26)
            yy += 108
    if d.get("levels"):
        c.d.line((lx, yy + 4, rx, yy + 4), fill=(255, 255, 255, 36), width=2)
        for label, val, col in (("مقاومت BTC", d["levels"]["resistance"], C["pink"]), ("حمایت BTC", d["levels"]["support"], C["green"])):
            yy += 16
            c.text(rx, yy, label, 26, C["silver"], align="right")
            c.text(lx, yy, fmt.price(val), 28, col, True)
            yy += 46
    return top + h


def build_moonset(c, d):
    y = c.header("MOONSET", "خلاصه‌ی امروز", d["date"], C["violet"]) + 10
    c.panel((M, y, R, y + 170), alpha=215)
    c.text(R - 34, y + 22, "بازار امروز", 28, C["muted"], align="right")
    mood_col = C["green"] if d["btc_chg"] >= 0 else C["red"]
    c.text(R - 34, y + 66, d["mood_btc"], 66, mood_col, True, "right")
    change_chip(c, M + 34, y + 62, d["btc_chg"], 34)
    y += 190
    for coin in d["coins"]:
        y = coin_row(c, y, coin) + 20
    top, h = y, 400
    c.panel((M, top, M + 470, top + h))
    c.text(M + 235, top + 22, "ترس و طمع", 28, C["muted"], align="center")
    if d.get("fng"):
        gauge(c, M + 235, top + 215, 150, d["fng"]["value"], d["fng"]["label"], d["fng"]["label_fa"])
    c.panel((M + 490, top, R, top + h))
    rx = R - 28
    c.text(rx, top + 22, "حال‌وهوا", 28, C["muted"], align="right")
    yy = top + 90
    for label, val in d["moods"]:
        c.text(rx, yy, label, 30, C["silver"], True, "right")
        c.text(rx, yy + 48, val, 34, C["white"], True, "right")
        yy += 112
    return top + h


@_safe
def make_gm(d: dict) -> str:
    return render(build_gm, d, _path("gm_moon"), seed="gm", min_h=1300, max_h=1300, fixed=True)


@_safe
def make_moonset(d: dict) -> str:
    return render(build_moonset, d, _path("moonset"), seed="ms", min_h=1270, max_h=1270, fixed=True)


# ============================================================================ The Read / Chart Crush
def build_read(c, d):
    a = d["a"]
    y = c.header(d["segment"].upper(), d["title_fa"], d["date"], d.get("accent", C["pink"])) + 6
    c.text(M, y, d["subtitle"], 28, C["muted"])
    y += 52
    c.panel((M, y, R, y + 600))
    c.img.paste(d["plot"], (M + 4, y + 18), d["plot"])
    y += 620
    tile_w = (R - M - 40) // 3
    trend_fa = {"Up": "صعودی", "Down": "نزولی", "Range": "خنثی"}[a["trend"]]
    trend_col = {"Up": C["green"], "Down": C["red"], "Range": C["gold"]}[a["trend"]]
    tiles = [("روند", trend_fa, trend_col, a["trend"]), ("شاخص قدرت نسبی", f"{a['rsi']:.0f}", C["white"], a["rsi_zone_fa"]),
             ("قیمت", d["price_fmt"](a["price"]), C["white"], d["pair"])]
    for i, (label, val, col, sub) in enumerate(tiles):
        x1 = R - i * (tile_w + 20)
        x0 = x1 - tile_w
        c.panel((x0, y, x1, y + 160))
        c.text(x1 - 22, y + 16, label, 24, C["muted"], align="right")
        c.text(x1 - 22, y + 56, val, 48, col, True, "right")
        c.text(x1 - 22, y + 118, sub, 22, C["muted"], align="right")
    y += 180
    c.panel((M, y, R, y + 200))
    half = (R - M) // 2
    for i, (title, levels, col) in enumerate((("مقاومت‌ها", a["resistances"], C["pink"]), ("حمایت‌ها", a["supports"], C["green"]))):
        x1 = R - 28 - i * half
        c.text(x1, y + 18, title, 28, col, True, "right")
        for j, lv in enumerate(levels[:2]):
            yy = y + 70 + j * 56
            dist = 100 * (lv - a["price"]) / a["price"]
            c.text(x1, yy, d["price_fmt"](lv), 34, C["white"], True, "right")
            c.text(x1 - 230, yy + 6, f"{dist:+.1f}%", 26, C["muted"], align="right")
    c.d.line((M + half, y + 24, M + half, y + 176), fill=(255, 255, 255, 36), width=2)
    y += 220
    if d.get("invalidation"):
        c.panel((M, y, R, y + c.para_height(d["invalidation"], 30, 880) + 56), fill=C["panel_hi"])
        c.text(R - 26, y + 18, "سناریوی خلاف", 24, C["gold"], True, "right")
        y = c.para(R - 26, y + 56, d["invalidation"], 30, C["silver"], max_w=880) + 14
    return y


@_safe
def make_read(d: dict, name: str = "the_read") -> str:
    d = {**d, "plot": chart.plot_image(d["candles"], d["a"], d["price_fmt"])}
    return render(build_read, d, _path(name), seed=name, min_h=1350, max_h=1700)


# ============================================================================ Moon School / Red Flag (lesson cards)
def build_lesson(c, d):
    accent = d["accent"]
    y = c.header(d["segment"], d["tag"], d["date"], accent) + 14
    y = c.para(R, y, d["title"], 66, C["white"], max_w=960, bold=True, lh=1.35) + 6
    c.chip(R, y, d["term"], C["white"], accent, 28, align="right")
    y += 96
    for i, pt in enumerate(d["points"], 1):
        h = c.para_height(pt, 35, 800) + 40
        c.panel((M, y, R, y + h))
        cy = y + h / 2
        c.d.ellipse((R - 78, cy - 26, R - 26, cy + 26), fill=T.rgba(accent, 255))
        c.text(R - 52, cy - c.fs(20), _fa(i), 28, C["white"], True, "center")
        c.para(R - 100, y + 20, pt, 35, C["silver"], max_w=800)
        y += h + 16
    for label, text, col in ((d.get("example_label", "مثال"), d.get("example"), C["gold"]), (d["last_label"], d["last_text"], accent)):
        if not text:
            continue
        h = c.para_height(text, 32, 880) + 84
        c.d.rounded_rectangle((M, y, R, y + h), 34, fill=T.rgba(col, 34), outline=T.rgba(col, 120), width=2)
        c.text(R - 26, y + 16, label, 26, col, True, "right")
        c.para(R - 26, y + 62, text, 32, C["silver"], max_w=880)
        y += h + 16
    return y


@_safe
def make_lesson(d: dict, name: str) -> str:
    return render(build_lesson, d, _path(name), seed=name, min_h=1350, max_h=1900)


# ============================================================================ Moon Tea
def build_tea(c, d):
    y = c.header("MOON TEA", "خبرهای تأییدشده", d["date"], C["gold"]) + 14
    c.text(R, y, "هر خبر حداقل توسط دو منبع مستقل گزارش شده", 26, C["muted"], align="right")
    y += 62
    for i, st in enumerate(d["stories"], 1):
        h = c.para_height(st["text"], 38, 800, lh=1.55) + 130
        c.panel((M, y, R, y + h))
        c.d.ellipse((R - 82, y + 26, R - 26, y + 82), fill=T.rgba(C["gold"], 255))
        c.text(R - 54, y + 26 + c.fs(8), _fa(i), 32, (40, 30, 10), True, "center")
        yy = c.para(R - 104, y + 22, st["text"], 38, C["white"], max_w=790, lh=1.55)
        c.chip(M + 26, y + h - c.fs(76), " · ".join(st["sources"]), C["silver"], (255, 255, 255), 24, False, alpha=26)
        c.chip(R - 26, y + h - c.fs(76), f"✓ {_fa(len(st['sources']))} منبع", C["green"], C["green"], 24, True, align="right", alpha=36)
        y += h + 18
    return y


@_safe
def make_tea(d: dict) -> str:
    return render(build_tea, d, _path("moon_tea"), seed="tea", min_h=1080, max_h=1900)


# ============================================================================ Rekt Files
def build_rekt(c, d):
    y = c.header("REKT FILES", "پرونده‌ی جدید", d["date"], C["red"]) + 14
    c.chip(R, y, "CASE FILE", C["white"], C["red"], 26, align="right")
    c.chip(M, y, d["source"], C["silver"], (255, 255, 255), 24, False, alpha=26)
    y += 100
    labels = ["چی شد؟", "چی خراب شد؟"]
    for lab, line in zip(labels, d["lines"]):
        h = c.para_height(line, 36, 880) + 90
        c.panel((M, y, R, y + h))
        c.text(R - 28, y + 16, lab, 26, C["muted"], True, "right")
        c.para(R - 28, y + 62, line, 36, C["white"], max_w=880)
        y += h + 18
    if d.get("lesson"):
        h = c.para_height(d["lesson"], 38, 880) + 90
        c.d.rounded_rectangle((M, y, R, y + h), 34, fill=T.rgba(C["gold"], 34), outline=T.rgba(C["gold"], 130), width=2)
        c.text(R - 28, y + 16, "درس", 26, C["gold"], True, "right")
        y = c.para(R - 28, y + 62, d["lesson"], 38, C["white"], max_w=880, bold=True) + 24
    return y


@_safe
def make_rekt(d: dict) -> str:
    return render(build_rekt, d, _path("rekt_files"), seed="rekt", min_h=1080, max_h=1900)


# ============================================================================ Orbit
def build_orbit(c, d):
    y = c.header("ORBIT", "مدار این هفته", d["date"], C["violet"]) + 6
    col = {"quiet": C["green"], "normal": C["gold"], "busy": C["red"]}[d["level"]]
    c.chip(R, y, {"quiet": "هفته‌ی خلوت", "normal": "هفته‌ی متوسط", "busy": "هفته‌ی پرخبر"}[d["level"]], C["white"], col, 28, align="right")
    c.text(M, y + 6, "ساعت‌ها به وقت تهران", 26, C["muted"])
    y += 96
    for day in d["days"]:
        events = day["events"]
        h = 92 + len(events) * 70
        c.panel((M, y, R, y + h))
        c.text(R - 28, y + 18, day["label"], 32, C["white"], True, "right")
        c.d.line((M + 28, y + 80, R - 28, y + 80), fill=(255, 255, 255, 30), width=2)
        for i, (hhmm, title, hot) in enumerate(events):
            yy = y + 96 + i * 70
            c.d.ellipse((M + 30, yy + 16, M + 48, yy + 34), fill=T.rgba(C["pink"] if hot else C["muted"]))
            c.text(M + 70, yy, hhmm, 34, C["white"], True)
            c.text(M + 220, yy + 2, title, 32, C["pink"] if hot else C["silver"], hot)
        y += h + 18
    return y


@_safe
def make_orbit(d: dict) -> str:
    return render(build_orbit, d, _path("orbit"), seed="orbit", min_h=1080, max_h=1900)


# ============================================================================ Receipts
def build_receipts(c, d):
    s, a = d["stats"], d["all"]
    y = c.header("RECEIPTS", d["title_fa"], d["date"], C["green"]) + 10
    c.panel((M, y, R, y + 330))
    net_col = C["green"] if s["net_r"] > 0 else C["red"] if s["net_r"] < 0 else C["silver"]
    c.text(R - 40, y + 26, "خالص بعد از کارمزد", 28, C["muted"], align="right")
    c.text(R - 40, y + 70, f"{s['net_r']:+.2f}R", 112, net_col, True, "right")
    donut(c, M + 170, y + 165, 100, s["win_rate"] / 100)
    c.text(M + 170, y + 130, f"{s['win_rate']:.0f}%", 50, C["white"], True, "center")
    c.text(M + 170, y + 190, "نرخ برد", 24, C["muted"], align="center")
    y += 350
    tile_w = (R - M - 40) // 3
    for i, (label, val, col) in enumerate((("ستاپ", s["trades"], C["white"]), ("برد", s["wins"], C["green"]), ("باخت", s["losses"], C["red"]))):
        x1 = R - i * (tile_w + 20)
        c.panel((x1 - tile_w, y, x1, y + 140))
        c.text(x1 - 24, y + 16, label, 26, C["muted"], align="right")
        c.text(x1 - 24, y + 56, str(val), 56, col, True, "right")
    y += 160
    c.panel((M, y, R, y + 150))
    c.text(R - 28, y + 16, "از ابتدا تا الان", 26, C["muted"], align="right")
    parts = [("Signals", str(a["trades"])), ("Win rate", f"{a['win_rate']:.0f}%"), ("Net R", f"{a['net_r']:+.1f}R"), ("Max DD", f"{a['max_drawdown_r']:.1f}R")]
    cw = (R - M - 40) / 4
    for i, (k, v) in enumerate(parts):
        x = M + 20 + i * cw
        c.text(x, y + 66, v, 36, C["white"], True)
        c.text(x, y + 112, k, 22, C["muted"])
    y += 170
    if d.get("recent"):
        c.text(R, y, "آخرین نتیجه‌ها", 28, C["muted"], True, "right")
        y += 56
        for t in d["recent"][:5]:
            c.panel((M, y, R, y + 84), radius=26)
            coin_badge(c, R - 56, y + 42, t["sym"], 28)
            c.text(R - 108, y + 20, t["strategy"], 28, C["silver"], True, "right")
            col = C["green"] if t["net_r"] > 0 else C["red"]
            c.chip(M + 24, y + 16, f"{t['net_r']:+.2f}R", col, col, 26, True, alpha=40)
            c.text(M + 220, y + 22, t["outcome"], 26, C["muted"])
            y += 98
    return y


@_safe
def make_receipts(d: dict) -> str:
    return render(build_receipts, d, _path("receipts"), seed="rc", min_h=1350, max_h=1800)


# ============================================================================ Moon Setup (signal card, re-rendered on every status change)
STATUS_STYLE = {"open": ("باز", C["silver"]), "tp1": ("هدف اول خورد؛ حد ضرر روی ورود", C["green"]),
                "tp2": ("هدف دوم خورد", C["green"]), "stop": ("حد ضرر خورد", C["red"]),
                "tp1_then_stop": ("هدف اول خورد؛ بعدش روی ورود بسته شد", C["green"]), "expired": ("منقضی شد", C["gold"])}


def build_setup(c, d):
    e, stop, tp1, tp2 = d["entry"], d["stop"], d["tp1"], d["tp2"]
    y = c.header("MOON SETUP", d["name_fa"], d["date"], C["pink"]) + 10
    coin_badge(c, M + 50, y + 44, d["sym"], 44)
    x = M + 120
    for text, fg, bg, bold, alpha, size in (("LONG · SPOT", C["white"], C["green"], True, 255, 26),
                                            (d["strategy"].upper(), C["silver"], (255, 255, 255), False, 30, 24),
                                            (d["bar"], C["silver"], (255, 255, 255), False, 30, 24)):
        x += c.chip(x, y + 8, text, fg, bg, size, bold, alpha=alpha) + 14
    y += 110
    top, bot = y, y + 640
    c.panel((M, top, R, bot))
    levels = [("TP2", tp2, C["green"]), ("TP1", tp1, C["green"]), ("ENTRY", e, C["white"]), ("STOP", stop, C["red"])]
    lo, hi = stop - (tp2 - stop) * 0.08, tp2 + (tp2 - stop) * 0.08
    ypos = lambda p: bot - 40 - (p - lo) / (hi - lo) * (bot - top - 80)
    c.d.rectangle((M + 300, ypos(tp2), M + 560, ypos(e)), fill=T.rgba(C["green"], 40))
    c.d.rectangle((M + 300, ypos(e), M + 560, ypos(stop)), fill=T.rgba(C["red"], 48))
    for name, price, col in levels:
        yy = ypos(price)
        c.d.line((M + 300, yy, M + 560, yy), fill=T.rgba(col), width=5)
        c.text(M + 280, yy - c.fs(24), fmt.price(price), 34, col, True, "right")
        pct = 100 * (price - e) / e
        c.text(M + 590, yy - c.fs(26), name, 34, col, True)
        if name != "ENTRY":
            c.text(M + 590, yy + c.fs(14), f"{pct:+.2f}%", 24, C["muted"])
    rr1, rr2 = (tp1 - e) / (e - stop), (tp2 - e) / (e - stop)
    c.text(R - 30, top + 40, "ریسک به ریوارد", 26, C["muted"], align="right")
    c.text(R - 30, top + 86, f"1:{rr1:.1f}  /  1:{rr2:.1f}", 36, C["white"], True, "right")
    c.text(R - 30, top + 190, "ریسک پیشنهادی", 26, C["muted"], align="right")
    c.text(R - 30, top + 236, f"{_fa('0.5').replace('.', '٫')} تا {_fa(1)} درصد", 34, C["gold"], True, "right")
    c.text(R - 30, top + 340, "تایم‌فریم", 26, C["muted"], align="right")
    c.text(R - 30, top + 386, d["bar"], 36, C["white"], True, "right")
    y = bot + 24
    label, col = STATUS_STYLE[d["state"]]
    c.d.rounded_rectangle((M, y, R, y + 120), 34, fill=T.rgba(col, 38), outline=T.rgba(col, 150), width=2)
    c.text(R - 30, y + 16, "وضعیت", 24, C["muted"], align="right")
    c.text(R - 30, y + 52, label, 38, col, True, "right")
    if d.get("net_r") is not None:
        c.chip(M + 28, y + 34, f"{d['net_r']:+.2f}R", col, col, 34, True, alpha=44)
    y += 150
    c.text(R, y, "ضرر هم بخشی از معامله است", 26, C["muted"], align="right")
    return y + 40


def setup_data(tr: dict, now) -> dict:
    state = "open"
    if tr["status"] == "tp1":
        state = "tp1"
    elif tr["status"] == "closed":
        state = {"tp2": "tp2", "stop": "stop", "tp1_then_stop": "tp1_then_stop", "expired": "expired"}[tr["outcome"]]
    return {"sym": tr["sym"], "name_fa": COINS[tr["sym"]]["name_fa"], "strategy": tr["strategy"], "bar": tr["bar"],
            "entry": tr["entry"], "stop": tr["stop"], "tp1": tr["tp1"], "tp2": tr["tp2"], "state": state,
            "net_r": tr["net_r"] if tr["status"] == "closed" else None, "date": jalali.fmt_date(now, weekday=False),
            "footer": "این یک ستاپ آموزشی است"}


@_safe
def make_setup(tr: dict, now) -> str:
    return render(build_setup, setup_data(tr, now), _path(f"setup_{tr['id']}"), seed=tr["id"], min_h=1350, max_h=1500)


# ============================================================================ Moon Alert
def build_alert(c, d):
    y = c.header("MOON ALERT", d["tag"], d["date"], C["red"]) + 10
    h = c.para_height(d["sentence"], 50, 920, True, 1.4) + 60
    c.panel((M, y, R, y + h), fill=C["panel_hi"])
    y = c.para(R - 30, y + 28, d["sentence"], 50, C["white"], max_w=920, bold=True, lh=1.4) + 40
    if d.get("big"):
        c.panel((M, y, R, y + 300))
        c.text(R - 36, y + 24, d["big_label"], 28, C["muted"], align="right")
        c.text(R - 36, y + 74, d["big"], 120, d["big_color"], True, "right")
        if d.get("spark"):
            sparkline(c, (M + 30, y + 50, M + 400, y + 250), d["spark"], d["big_color"])
        y += 320
    if d.get("rows"):
        h = 40 + len(d["rows"]) * 64
        c.panel((M, y, R, y + h))
        for i, (k, v) in enumerate(d["rows"]):
            yy = y + 22 + i * 64
            c.text(R - 30, yy, k, 28, C["muted"], align="right")
            c.text(M + 30, yy + 2, v, 32, C["white"], True)
        y += h + 20
    if d.get("context"):
        h = c.para_height(d["context"], 32, 880) + 52
        c.d.rounded_rectangle((M, y, R, y + h), 34, fill=T.rgba(C["gold"], 30), outline=T.rgba(C["gold"], 110), width=2)
        y = c.para(R - 28, y + 26, d["context"], 32, C["silver"], max_w=880) + 22
    return y


@_safe
def make_alert(d: dict) -> str:
    return render(build_alert, d, _path("alert"), seed=d.get("tag", "a"), min_h=1080, max_h=1700)
