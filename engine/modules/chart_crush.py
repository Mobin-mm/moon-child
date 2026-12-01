from __future__ import annotations
import os
from engine import fmt, indicators, jalali
from engine.config import SETTINGS, ROOT
from engine.brain import router, fallbacks
from engine.cards import compose as cards
from engine.render import chart
from engine.render.post import Post
from engine.modules.common import Output, closing, risk_line, commentary_lint

TASK = """Write the commentary for 'Chart Crush', the chart of the day (daily timeframe).
2-3 short sentences, max 50 words: trend, where price sits relative to the key levels, what would change the picture.
Use only the qualitative FACTS. No digits, no tickers, no predictions, no advice to buy or sell."""


def _words_30d(p: float) -> str:
    return ("ریزش بزرگ" if p < -15 else "نزولی" if p < -5 else "تقریباً خنثی" if p < 5 else "صعودی" if p < 15 else "رشد بزرگ")


def build(ctx, state) -> Output:
    cfgs = SETTINGS["chart_crush"]
    cfg = cfgs[ctx.now.toordinal() % len(cfgs)]
    candles = ctx.candles(cfg["inst"], cfg["bar"], 200)
    if len(candles) < 60:
        raise RuntimeError("not enough candles")
    a = indicators.analyze(candles)
    pf = fmt.price if cfg["quote"] == "USDT" else fmt.ratio
    ch30 = 100 * (candles[-1]["c"] / candles[-31]["c"] - 1)
    pair = cfg["inst"].replace("-", "/")
    rows = [("Pair", pair), ("Price", pf(a["price"])), ("Trend", f"{a['trend']} (1D)"),
            ("30d", fmt.pct(ch30)), ("RSI", f"{a['rsi']:.0f}")]
    facts = {"asset": cfg["name_fa"], "trend": a["trend_fa"], "price_position": a["position_fa"],
             "rsi_state": a["rsi_zone_fa"], "last_30_days": _words_30d(ch30)}
    fb = {"_trend": a["trend"], "_position": a["position"], "_rsi_zone": a["rsi_zone"]}
    text, meta = router.write_text(TASK, facts, fallback=lambda: fallbacks.the_read(fb, ctx.today + "cc"),
                                   lint_kwargs=commentary_lint(max_words=50))
    full = (Post().header("📈 Chart Crush | چارت امروز").pre(fmt.table(rows)).text("").text(text).text("")
            .text(closing("morning", ctx.today + "cc")).text(risk_line()))
    img = cards.make_read({"segment": "Chart Crush", "title_fa": cfg["name_fa"], "subtitle": f"{pair} · {cfg['bar']}",
                           "date": jalali.fmt_date(ctx.now), "candles": candles, "a": a, "price_fmt": pf, "pair": pair,
                           "accent": cards.C["violet"]}, "chart_crush")
    caption = None
    if img:
        caption = (Post().header("📈 Chart Crush | چارت امروز").text(text).text("")
                   .text(closing("morning", ctx.today + "cc")).text(risk_line()))
    else:
        img = str(ROOT / "out" / "chart_crush.png")
        os.makedirs(os.path.dirname(img), exist_ok=True)
        chart.candle_card(candles, a, img, "Chart Crush", f"چارت امروز | {cfg['name_fa']}", f"{pair} · {cfg['bar']}", pf)
    return Output(full, img, meta, caption=caption)
