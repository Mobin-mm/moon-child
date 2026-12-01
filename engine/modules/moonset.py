from __future__ import annotations
from engine import fmt, jalali
from engine.config import SETTINGS, COINS
from engine.brain import router, fallbacks
from engine.brain.buckets import bucket, fng_zone
from engine.cards import compose as cards
from engine.render.post import Post
from engine.modules.common import Output, closing, commentary_lint

TASK = """Write the evening recap commentary (Moonset): the day in at most 4 short lines, one sentence per line,
at most 55 words in total. Look back at how the day went and end with one calm, grounded thought for the night.
No digits, no tickers, no predictions about tomorrow, no advice to buy or sell. Do not greet or sign off."""


def _spark(ctx, sym):
    try:
        return [c["c"] for c in ctx.candles(COINS[sym]["okx"], "4H", 60)][-42:]
    except Exception as e:  # noqa: BLE001
        print(f"[moonset] sparkline {sym} skipped: {e}")
        return []


def build(ctx, state) -> Output:
    coins = [COINS[s] for s in ("BTC", "ETH")]
    tk = ctx.tickers(coins)
    if "BTC" not in tk:
        raise RuntimeError("no BTC price data available: refusing to post")
    fng = ctx.fng()
    rows = [(s, fmt.price(tk[s]["price"]), fmt.pct(tk[s]["change_24h"])) for s in ("BTC", "ETH") if s in tk]
    if fng:
        rows.append(("F&G", str(fng["value"]), fng["label"]))

    b_key, b_fa = bucket(tk["BTC"]["change_24h"])
    z_key, z_fa = fng_zone(fng["value"]) if fng else ("neutral", "خنثی")
    facts = {"btc_day": b_fa, "fear_greed_zone": z_fa}
    moods = [(COINS["BTC"]["name_fa"], b_fa)]
    if "ETH" in tk:
        e_fa = bucket(tk["ETH"]["change_24h"])[1]
        facts["eth_day"] = e_fa
        moods.append((COINS["ETH"]["name_fa"], e_fa))
    moods.append(("ترس و طمع", z_fa))
    fb = {"_btc_bucket": b_key, "_fng_zone": z_key}
    text, meta = router.write_text(TASK, facts, fallback=lambda: fallbacks.moonset(fb, ctx.today),
                                   lint_kwargs=commentary_lint(max_words=55))
    full = (Post().header("🌆 Moonset | خلاصه‌ی امروز")
            .pre(fmt.table(rows)).text("")
            .text(text).text("")
            .text(closing("evening", ctx.today)))
    img = cards.make_moonset({
        "date": jalali.fmt_date(ctx.now), "fng": fng, "btc_chg": tk["BTC"]["change_24h"], "mood_btc": b_fa, "moods": moods,
        "coins": [{"sym": s, "name_fa": COINS[s]["name_fa"], "price": tk[s]["price"], "chg": tk[s]["change_24h"],
                   "spark": _spark(ctx, s)} for s in ("BTC", "ETH") if s in tk]})
    caption = (Post().header("🌆 Moonset | خلاصه‌ی امروز").text(text).text("")
               .text(closing("evening", ctx.today))) if img else None
    return Output(full, img, meta, caption=caption)
