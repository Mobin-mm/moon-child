from __future__ import annotations
from engine import fmt, indicators, jalali
from engine.config import SETTINGS, COINS
from engine.brain import router, fallbacks
from engine.brain.buckets import bucket, fng_zone, vs_yesterday
from engine.cards import compose as cards
from engine.render.post import Post
from engine.modules.common import Output, closing, risk_line, commentary_lint

TASK = """Write the 'نگاه امروز' commentary of the morning post (GM Moon).
2-3 short sentences, at most 45 words. Dry, confident, slightly witty; calm if the market is down.
The greeting and sign-off already exist: do not greet, do not sign. No digits, no coin tickers.
Describe the mood of the market from the FACTS only. No predictions, no advice to buy or sell."""


def _spark(ctx, sym):
    try:
        return [c["c"] for c in ctx.candles(COINS[sym]["okx"], "4H", 60)][-42:]
    except Exception as e:  # noqa: BLE001
        print(f"[gm_moon] sparkline {sym} skipped: {e}")
        return []


def build(ctx, state) -> Output:
    brief = [COINS[s] for s in SETTINGS["brief_coins"]]
    tk = ctx.tickers(brief)
    if "BTC" not in tk:
        raise RuntimeError("no BTC price data available: refusing to post")
    fng = ctx.fng()

    rows = [(s, fmt.price(tk[s]["price"]), fmt.pct(tk[s]["change_24h"])) for s in SETTINGS["brief_coins"] if s in tk]
    if fng:
        rows.append(("F&G", str(fng["value"]), fng["label"]))

    watch, top, weak, levels = [], None, None, None
    if len(tk) >= 2:
        t_, w_ = max(tk, key=lambda s: tk[s]["change_24h"]), min(tk, key=lambda s: tk[s]["change_24h"])
        if t_ != w_:
            top, weak = (t_, tk[t_]["change_24h"]), (w_, tk[w_]["change_24h"])
            watch += [("Top mover", t_, fmt.pct(top[1])), ("Weakest", w_, fmt.pct(weak[1]))]
    try:
        a = indicators.analyze(ctx.candles(COINS[SETTINGS["analysis_coin"]]["okx"], SETTINGS["analysis_bar"]))
        levels = {"support": a["supports"][0], "resistance": a["resistances"][0]}
        watch += [("Support", "BTC", fmt.price(levels["support"])), ("Resistance", "BTC", fmt.price(levels["resistance"]))]
    except Exception as e:  # noqa: BLE001
        print(f"[gm_moon] key levels skipped: {e}")

    b_key, _ = bucket(tk["BTC"]["change_24h"])
    z_key, z_fa = fng_zone(fng["value"]) if fng else ("neutral", "خنثی")
    facts = {"btc_24h": bucket(tk["BTC"]["change_24h"])[1]}
    for s in ("ETH", "SOL"):
        if s in tk:
            facts[f"{COINS[s]['name_fa']}_24h"] = bucket(tk[s]["change_24h"])[1]
    facts["fear_greed_zone"] = z_fa
    if fng:
        facts["fear_greed_vs_yesterday"] = vs_yesterday(fng["value"], fng["yesterday"])
    fb_facts = {"_btc_bucket": b_key, "_fng_zone": z_key}

    text, meta = router.write_text(TASK, facts, fallback=lambda: fallbacks.gm_moon(fb_facts, ctx.today),
                                   lint_kwargs=commentary_lint(max_words=45))
    full = (Post().header("🌙 صبح بخیر Moon Child")
            .text("قهوه‌ت رو بردار، ببین بازار چه خبره ☕\n")
            .pre(fmt.table(rows)).text("")
            .text("🧠 نگاه امروز:").text(text).text("")
            .text("👀 امروز حواست به این‌ها باشه:").pre(fmt.table(watch)).text("")
            .text(closing("morning", ctx.today)).text(risk_line()))
    img = cards.make_gm({
        "date": jalali.fmt_date(ctx.now),
        "coins": [{"sym": s, "name_fa": COINS[s]["name_fa"], "price": tk[s]["price"], "chg": tk[s]["change_24h"],
                   "spark": _spark(ctx, s)} for s in SETTINGS["brief_coins"] if s in tk],
        "fng": fng, "top": top, "weak": weak, "levels": levels})
    caption = (Post().header("🌙 صبح بخیر Moon Child").text(text).text("")
               .text(closing("morning", ctx.today)).text(risk_line())) if img else None
    return Output(full, img, meta, caption=caption)
