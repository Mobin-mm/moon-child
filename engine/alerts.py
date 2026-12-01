"""Moon Alert detectors. Pure code, no LLM: fast, deterministic, impossible to hallucinate.
Each detector returns events {kind, key, exempt, post}; jobs.scan applies cooldowns, daily cap and sending."""
from __future__ import annotations
import time
from engine import fmt, indicators, jalali
from engine.cards.theme import C
from engine.config import SETTINGS, COINS
from engine.data import news as N, calendar as cal
from engine.render.post import Post

A = SETTINGS["alerts"]
H = 3_600_000


def _post(sentence: str, rows: list, context: str) -> Post:
    return Post().header("🚨 Moon Alert").text(sentence + "\n").pre(fmt.table(rows)).text("").text(context)


def _cut(text: str, n: int) -> str:
    """Shorten at a word boundary (never mid-word)."""
    if len(text) <= n:
        return text
    return text[:n].rsplit(" ", 1)[0].rstrip(",.;:") + "…"


def _caption(sentence: str) -> Post:
    return Post().header("🚨 Moon Alert").text(sentence)


def _card(ctx, tag, sentence, context, **extra) -> dict:
    return {"tag": tag, "date": jalali.fmt_date(ctx.now, weekday=False), "sentence": sentence, "context": context, **extra}


def volatility(ctx) -> list[dict]:
    out = []
    for sym, th in A["volatility_pct_1h"].items():
        try:
            c = ctx.candles(COINS[sym]["okx"], "15m", 8)
            if len(c) < 4:
                continue
            chg = 100 * (c[-1]["c"] / c[-4]["o"] - 1)
            if abs(chg) >= th:
                up = chg > 0
                sentence = f"{COINS[sym]['name_fa']} توی یه ساعت گذشته " + ("رشد تندی داشت." if up else "ریزش تندی داشت.")
                context = ("حرکت‌های تند هر دو طرف رو می‌سوزونن؛ دنبال کردن هیجانی ریسک داره." if up
                           else "ریزش‌های تند معمولاً با لیکوئید همراهن؛ با سر خنک تصمیم بگیر.")
                out.append({"kind": "volatility", "key": f"vol:{sym}:{'up' if up else 'down'}", "exempt": False,
                            "post": _post(sentence, [(sym, fmt.price(c[-1]["c"]), f"{fmt.pct(chg)} in 60m")], context),
                            "caption": _caption(sentence),
                            "card": _card(ctx, "نوسان", sentence, context, big=f"{chg:+.1f}%", big_label="تغییر یک ساعت اخیر",
                                          big_color=C["green"] if up else C["red"], spark=[x["c"] for x in c[-8:]],
                                          rows=[(sym, fmt.price(c[-1]["c"]))])})
        except Exception as e:  # noqa: BLE001
            print(f"[alerts] volatility {sym}: {e}")
    return out


def level_break_events(ctx) -> list[dict]:
    events, buf = [], A["level_break_buffer_pct"] / 100
    for sym in ("BTC", "ETH"):
        try:
            a = indicators.analyze(ctx.candles(COINS[sym]["okx"], "4H", 150))
            c15 = ctx.candles(COINS[sym]["okx"], "15m", 2)
            px = c15[-1]["c"] if c15 else a["price"]
            res, sup = a["resistances"][0], a["supports"][0]
            hit = ("up", res) if px > res * (1 + buf) else ("down", sup) if px < sup * (1 - buf) else None
            if not hit:
                continue
            d, lv = hit
            step = 50 if lv > 1000 else 1
            name = COINS[sym]["name_fa"]
            sentence = f"{name} مقاومت مهم رو بالا زد." if d == "up" else f"{name} حمایت مهم رو از دست داد."
            context = "تا وقتی کلوز کندل تأیید نکنه، شکست قطعی نیست."
            events.append({"kind": "level", "key": f"lvl:{sym}:{d}:{round(lv / step)}", "exempt": False,
                           "post": _post(sentence, [(sym, "Level", fmt.price(lv)), (sym, "Price", fmt.price(px))], context),
                           "caption": _caption(sentence),
                           "card": _card(ctx, "شکست سطح", sentence, context, big=fmt.price(px), big_label="قیمت فعلی",
                                         big_color=C["green"] if d == "up" else C["red"],
                                         rows=[("Level", fmt.price(lv)), ("Price", fmt.price(px))])})
        except Exception as e:  # noqa: BLE001
            print(f"[alerts] level {sym}: {e}")
    return events


def funding(ctx) -> list[dict]:
    out = []
    for sym in ("BTC", "ETH"):
        r = ctx.funding(sym)
        if r is None or abs(r * 100) < A["funding_abs_pct"]:
            continue
        pos = r > 0
        name = COINS[sym]["name_fa"]
        sentence = f"نرخ فاندینگ {name} " + ("خیلی مثبته؛ بازار شلوغِ لانگه." if pos else "منفیه؛ بازار شلوغِ شورته.")
        context = "فاندینگ شدید یعنی ریسک لیکوئید دسته‌جمعی بیشتره، نه سیگنال ورود."
        out.append({"kind": "funding", "key": f"fund:{sym}:{'pos' if pos else 'neg'}", "exempt": False,
                    "post": _post(sentence, [(sym, "Funding", f"{r * 100:+.3f}%")], context), "caption": _caption(sentence),
                    "card": _card(ctx, "فاندینگ", sentence, context, big=f"{r * 100:+.3f}%", big_label=f"نرخ فاندینگ {sym}",
                                  big_color=C["gold"], rows=[(sym, "Perpetual swap")])})
    return out


def depeg(ctx) -> list[dict]:
    p = ctx.spot("USDC-USDT")
    if p is None or abs(p - 1) * 100 < A["depeg_pct"]:
        return []
    sentence = "نرخ تبدیل دو استیبل‌کوین بزرگ از برابری فاصله گرفته؛ یکی از دو ارز دی‌پگ شده."
    context = "تا روشن شدن ماجرا، منبع رسمی هر دو استیبل‌کوین رو چک کن و عجله نکن."
    return [{"kind": "depeg", "key": "depeg:usdc-usdt", "exempt": True,
             "post": _post(sentence, [("USDC/USDT", f"{p:.4f}")], context), "caption": _caption(sentence),
             "card": _card(ctx, "دی‌پگ", sentence, context, big=f"{p:.4f}", big_label="نرخ USDC به USDT", big_color=C["gold"])}]


def hacks(ctx) -> list[dict]:
    kws = A["hack_keywords"]
    out = []
    for c in N.confirmed(N.cluster(ctx.news_items())):
        text = " ".join(c["headlines"]).lower()
        if any(k in text for k in kws):
            sentence = "چند منبع از یه هک یا سوءاستفاده‌ی امنیتی جدید خبر میدن."
            context = "قبل از هر تعامل با پروتکل‌های درگیر، منبع رسمی‌شون رو چک کن و به لینک‌ها و دایرکت‌های ناشناس اعتماد نکن."
            out.append({"kind": "hack", "key": f"hack:{c['key']}", "exempt": True,
                        "post": _post(sentence, [("Sources", ", ".join(c["sources"])), ("Headline", c["headlines"][0][:70])], context),
                        "caption": _caption(sentence),
                        "card": _card(ctx, "هک و نفوذ", sentence, context,
                                      rows=[("Sources", _cut(", ".join(c["sources"]), 40)), ("Headline", _cut(c["headlines"][0], 42))])})
    return out


def detect(ctx, alerts_state: dict) -> list[dict]:
    evs = volatility(ctx) + level_break_events(ctx) + funding(ctx) + depeg(ctx)
    now = time.time()
    if ctx.offline or now - alerts_state.get("news_fetched", 0) > 1800:       # news every 30 min, not every 15
        evs += hacks(ctx)
        alerts_state["news_fetched"] = now
    return evs


def get_calendar(ctx, alerts_state: dict) -> list[dict]:
    c = alerts_state.setdefault("calendar", {})
    if ctx.offline or time.time() - c.get("fetched", 0) > 6 * 3600:
        try:
            c["events"], c["fetched"] = ctx.calendar_events(), time.time()
        except Exception as e:  # noqa: BLE001
            print(f"[alerts] calendar refresh failed (using cached/manual): {e}")
    return c.get("events", [])


def blackout_windows(events: list[dict]) -> list[tuple[int, int]]:
    s = SETTINGS["signals"]
    w = [(e["ts_ms"] - s["blackout_before_min"] * 60_000, e["ts_ms"] + s["blackout_after_min"] * 60_000) for e in events]
    return w + cal.manual_blackouts()
