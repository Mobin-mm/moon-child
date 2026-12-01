from __future__ import annotations
import os
from engine import fmt, indicators, jalali
from engine.config import SETTINGS, COINS, ROOT
from engine.brain import router, fallbacks
from engine.cards import compose as cards
from engine.render import chart
from engine.render.post import Post
from engine.modules.common import Output, closing, risk_line, commentary_lint

TASK = """Write the analysis commentary of 'The Read', a technical read of one coin on the 4H chart.
3-4 short sentences, at most 60 words. Explain the trend, where price sits relative to the key levels,
and what the buyers or sellers would need next. Calm, precise, a little dry. Use only the qualitative FACTS.
No digits, no tickers, no price targets, no advice to buy or sell, no urgency."""

INVALIDATION = {"Up": "اگه قیمت زیر حمایت اول کلوز بده، این خوانش باطله.",
                "Down": "اگه قیمت بالای مقاومت اول کلوز بده، این خوانش باطله.",
                "Range": "اگه یکی از دو سطح کلیدی با کلوز واضح شکسته بشه، این خوانش باطله."}


def build(ctx, state) -> Output:
    coin = COINS[SETTINGS["analysis_coin"]]
    bar = SETTINGS["analysis_bar"]
    candles = ctx.candles(coin["okx"], bar, 200)
    if len(candles) < 60:
        raise RuntimeError("not enough candles for analysis")
    a = indicators.analyze(candles)

    rows = [("Price", fmt.price(a["price"])), ("Trend", f"{a['trend']} ({bar})"),
            ("Support", " / ".join(fmt.price(x) for x in a["supports"])),
            ("Resist.", " / ".join(fmt.price(x) for x in a["resistances"])),
            ("RSI", f"{a['rsi']:.0f}")]
    facts = {"coin": coin["name_fa"], "trend": a["trend_fa"], "price_position": a["position_fa"],
             "rsi_state": a["rsi_zone_fa"]}
    fb = {"_trend": a["trend"], "_position": a["position"], "_rsi_zone": a["rsi_zone"]}
    text, meta = router.write_text(TASK, facts, fallback=lambda: fallbacks.the_read(fb, ctx.today),
                                   lint_kwargs=commentary_lint(max_words=60))
    title = f"تحلیل {coin['name_fa']}"
    pair = f"{coin['symbol']}/USDT"
    full = (Post().header(f"🔮 The Read | {title}")
            .pre(fmt.table(rows)).text("")
            .text(text).text("")
            .text("⚠️ سناریوی خلاف: " + INVALIDATION[a["trend"]]).text("")
            .text(closing("morning", ctx.today + "read")).text(risk_line()))

    img = cards.make_read({"segment": "The Read", "title_fa": title, "subtitle": f"{pair} · {bar}", "date": jalali.fmt_date(ctx.now),
                           "candles": candles, "a": a, "price_fmt": fmt.price, "pair": pair,
                           "invalidation": INVALIDATION[a["trend"]]}, "the_read")
    caption = None
    if img:
        caption = (Post().header(f"🔮 The Read | {title}").text(text).text("")
                   .text("⚠️ سناریوی خلاف: " + INVALIDATION[a["trend"]]).text("")
                   .text(closing("morning", ctx.today + "read")).text(risk_line()))
    else:                                                    # cards unavailable: classic chart image (Latin-only if no Raqm)
        img = str(ROOT / "out" / "the_read.png")
        os.makedirs(os.path.dirname(img), exist_ok=True)
        chart.read_card(candles, a, img, title, f"{pair} · {bar}")
    return Output(full, img, meta, caption=caption)
