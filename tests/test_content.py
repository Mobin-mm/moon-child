import time
import pytest
from engine import fixtures, state as st, alerts, analytics
from engine.brain import router
from engine.context import Context
from engine.data import news as N
from engine.modules import REGISTRY
from engine.modules.common import Skip
from engine.signals import trade as T

STATE = lambda: {"posted": {}, "pointers": {}, "news_seen": [], "rekt_seen": []}


def test_news_confirmation_requires_two_outlets():
    cl = N.confirmed(N.cluster(fixtures.news()))
    assert len(cl) == 2 and all(c["n_sources"] >= 2 for c in cl)


def test_moon_tea_posts_only_gate_passing_confirmed_news(monkeypatch):
    monkeypatch.setattr(router, "complete", lambda *a, **k: ("یه خبر مهم از بازار منتشر شد.", "fake"))
    s = STATE()
    out = REGISTRY["moon_tea"](Context(offline=True), s)
    html = out.post.to_html()
    assert html.count("•") == 2 and len(s["news_seen"]) == 2 and "<pre>Sources" in html
    with pytest.raises(Skip):                                   # nothing fresh left
        REGISTRY["moon_tea"](Context(offline=True), s)


def test_moon_tea_rejects_english_or_numbers(monkeypatch):
    replies = iter(["Bitcoin ETF 500 inflows"] * 9)
    monkeypatch.setattr(router, "complete", lambda *a, **k: (next(replies), "fake"))
    with pytest.raises(Skip):
        REGISTRY["moon_tea"](Context(offline=True), STATE())


def test_rekt_files(monkeypatch):
    monkeypatch.setattr(router, "complete", lambda *a, **k: ("یه پروتکل وام‌دهی هک شد.\nنرخ قیمت دستکاری شد.\nدرس: تغییرات رو قبل از انتشار بررسی کن.", "fake"))
    s = STATE()
    out = REGISTRY["rekt_files"](Context(offline=True), s)
    assert "Rekt Files" in out.post.to_html() and s["rekt_seen"] == ["rekt-1"]


def test_alert_detectors_offline(monkeypatch):
    ctx = Context(offline=True)
    kinds = {e["kind"] for e in alerts.funding(ctx) + alerts.hacks(ctx)}
    assert kinds == {"funding", "hack"}
    assert alerts.depeg(ctx) == []
    monkeypatch.setattr(ctx, "spot", lambda inst: 0.985)
    d = alerts.depeg(ctx)
    assert d and d[0]["exempt"]


def test_volatility_alert(monkeypatch):
    ctx = Context(offline=True)
    c = [{"t": i, "o": 100, "h": 101, "l": 99, "c": 100, "v": 1} for i in range(8)]
    c[-1]["c"] = 96.0
    monkeypatch.setattr(ctx, "candles", lambda *a, **k: c)
    ev = alerts.volatility(ctx)
    assert {e["key"] for e in ev} == {"vol:BTC:down", "vol:ETH:down"}            # 4% drop beats BTC 2.5%, ETH 3.5%; SOL needs 5%
    assert "Moon Alert" in ev[0]["post"].to_html()


def test_scan_job_cooldown_and_exemptions(tmp_state, no_llm, tg, monkeypatch):
    from engine import jobs
    ctx = Context(offline=True, mode="live")
    jobs.scan(ctx, "live")
    first = len(tg)
    assert first >= 2                                                           # funding + hack at least
    jobs.scan(ctx, "live")
    assert len(tg) == first                                                     # cooldown: nothing repeated


def test_receipts_counts_only_public_trades(tmp_state, no_llm, monkeypatch):
    ctx = Context(offline=True)
    trades = []
    for ch, win in (("public", True), ("public", False), ("paper", True)):
        t = T.new_trade({"strategy": "trend", "entry": 100, "stop": 95, "tp1": 107.5, "tp2": 115, "reason_key": "trend_reclaim"},
                        "BTC", "BTC-USDT", "4H", 1000, 1, ch)
        c = {"t": 5000, "o": 100, "h": 108, "l": 99, "c": 107, "v": 1}
        if win:
            T.step(t, c, 0.15); T.step(t, {**c, "t": 5001, "h": 116}, 0.15)
        else:
            T.step(t, {"t": 5000, "o": 100, "h": 101, "l": 94, "c": 95, "v": 1}, 0.15)
        t["closed_t"] = ctx.now_ms - 1000
        trades.append(t)
    st.save({"trades": trades, "last_scan_t": {}}, "signals")
    out = REGISTRY["receipts"](ctx, STATE())
    html = out.post.to_html()
    import re
    assert "Receipts" in html and re.search(r"Signals\s+2", html) and re.search(r"Wins\s+1", html)
    assert "Net R" in html


def test_receipts_skips_when_nothing_public(tmp_state, no_llm):
    with pytest.raises(Skip):
        REGISTRY["receipts"](Context(offline=True), STATE())


def test_view_parsing_and_counts():
    page = ('<div data-post="moonchild/101"><span class="tgme_widget_message_views">1.2K</span></div>'
            '<div data-post="moonchild/102"><span class="tgme_widget_message_views">987</span></div>')
    assert analytics.parse_views(page) == {"101": 1200, "102": 987}
    assert analytics.parse_count("2.5M") == 2_500_000


def test_optimizer_reduces_weak_modules_and_never_touches_core():
    stats = {"gm_moon": {"avg": 1000, "n": 9}, "the_read": {"avg": 900, "n": 9}, "moon_school": {"avg": 300, "n": 9},
             "moonset": {"avg": 100, "n": 9}}
    t, actions = analytics.optimise(stats, {"reduced": {}, "alert_cap": None}, {})
    assert t["reduced"] == {"moon_school": True}                  # moonset is weak too but NOT reducible
    assert "alternate" in actions[0] or "every other day" in actions[0]
    stats["moon_school"]["avg"] = 950
    t, actions = analytics.optimise(stats, t, {})
    assert t["reduced"] == {}


def test_churn_guard_lowers_alert_cap():
    members = {f"2026-12-{d:02d}": 1000 - (d * 6) for d in range(1, 10)}      # steady decline
    t, actions = analytics.optimise({}, {"reduced": {}, "alert_cap": None}, members)
    assert t["alert_cap"] == 3 and any("alert cap" in a for a in actions)


def test_weekly_report_builds(tmp_state, no_llm):
    ctx = Context(offline=True)
    st.save({"members": {"2026-11-20": 1000, "2026-11-29": 1040}, "views": {"1": 900}}, "analytics")
    text = analytics.weekly_report(ctx, "dry")
    assert "Moon Child weekly report" in text and "Signals" in text and "trend" in text and "Optimizer" in text
