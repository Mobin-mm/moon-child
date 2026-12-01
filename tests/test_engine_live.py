import json
import pytest
from engine import fixtures, state as st
from engine.context import Context
from engine.signals import engine as E, strategies as S, gate

H = 3_600_000


def make_ctx(monkeypatch, candles4h):
    monkeypatch.setitem(E.SG, "coins", ["BTC"])               # the mock returns the same candles for every coin
    ctx = Context(offline=True, mode="live")
    ctx.now_ms = candles4h[-1]["t"] + 4 * H + 60_000          # one minute after the last 4H close
    box = {"c1h": []}
    monkeypatch.setattr(ctx, "candles", lambda inst, bar, limit=200: candles4h if bar == "4H" else box["c1h"])
    return ctx, box


def force_signal(monkeypatch, candles4h):
    c = candles4h[-1]["c"]
    sig = {"strategy": "trend", "entry": c, "stop": c * 0.97, "tp1": c * 1.045, "tp2": c * 1.09, "reason_key": "trend_reclaim"}
    monkeypatch.setattr(S, "evaluate", lambda P, i, name: dict(sig) if name == "trend" else None)
    return sig


def test_paper_signal_is_silent_to_channel_and_tracked(tmp_state, no_llm, tg, monkeypatch):
    cs = fixtures.candles("BTC-USDT", "4H", 300)
    ctx, box = make_ctx(monkeypatch, cs)
    force_signal(monkeypatch, cs)
    sm = E.run(ctx, "live", [])
    assert sm["new"] and sm["new"][0]["channel"] == "paper"            # strategies start in paper mode
    assert all(c[1]["chat_id"] == "admin" for c in tg)                 # nothing reached the channel
    assert st.load("signals")["trades"][0]["channel"] == "paper"
    # same candle again: idempotent, no second signal
    n = len(tg); E.run(ctx, "live", [])
    assert len(tg) == n and len(st.load("signals")["trades"]) == 1


def test_public_signal_lifecycle_post_edit_reply(tmp_state, no_llm, tg, monkeypatch):
    cs = fixtures.candles("BTC-USDT", "4H", 300)
    ctx, box = make_ctx(monkeypatch, cs)
    sig = force_signal(monkeypatch, cs)
    monkeypatch.setattr(gate, "status_of", lambda *a, **k: ("public", "ok"))
    E.run(ctx, "live", [])
    assert tg[0][0] == "sendPhoto" and tg[0][1]["chat_id"] == "@chan"          # designed image card
    assert "Moon Setup" in tg[0][1]["caption"] and "<pre>" not in tg[0][1]["caption"]
    tr = st.load("signals")["trades"][0]
    assert tr["channel"] == "public" and tr["message_id"]

    # next hour: TP1 is hit -> original post edited + short reply
    t1 = tr["created_t"] + 4 * H
    box["c1h"] = [{"t": t1, "o": sig["entry"], "h": sig["tp1"] * 1.001, "l": sig["entry"] * 0.999, "c": sig["tp1"], "v": 1}]
    ctx.now_ms = t1 + H + 60_000
    E.run(ctx, "live", [])
    methods = [c[0] for c in tg]
    assert "editMessageMedia" in methods and methods.count("sendMessage") == 1         # new card + one short reply
    edit = next(c for c in tg if c[0] == "editMessageMedia")[1]
    assert "هدف اول خورد" in json.loads(edit["media"])["caption"] and edit["chat_id"] == "@chan"
    # then the stop at entry closes it as a small win
    box["c1h"].append({"t": t1 + H, "o": sig["tp1"], "h": sig["tp1"], "l": sig["entry"] * 0.99, "c": sig["entry"], "v": 1})
    E.run(ctx, "live", [])
    final = st.load("signals")["trades"][0]
    assert final["status"] == "closed" and final["outcome"] == "tp1_then_stop" and final["net_r"] > 0
    pub = st.load("public")
    assert pub["open"] == [] and pub["stats_30d"]["trades"] == 1


def test_review_mode_never_posts_to_channel(tmp_state, no_llm, tg, monkeypatch):
    cs = fixtures.candles("BTC-USDT", "4H", 300)
    ctx, _ = make_ctx(monkeypatch, cs)
    force_signal(monkeypatch, cs)
    monkeypatch.setattr(gate, "status_of", lambda *a, **k: ("public", "ok"))
    E.run(ctx, "review", [])
    assert all(c[1]["chat_id"] == "admin" for c in tg)
    assert st.load("signals")["trades"][0]["channel"] == "review"


def test_blackout_blocks_signal(tmp_state, no_llm, tg, monkeypatch):
    cs = fixtures.candles("BTC-USDT", "4H", 300)
    ctx, _ = make_ctx(monkeypatch, cs)
    force_signal(monkeypatch, cs)
    sm = E.run(ctx, "live", [(ctx.now_ms - H, ctx.now_ms + H)])
    assert not sm["new"] and any("blackout" in r for r in sm["rejected"])


def test_dry_mode_persists_nothing(tmp_state, no_llm, tg, monkeypatch, capsys):
    cs = fixtures.candles("BTC-USDT", "4H", 300)
    ctx, _ = make_ctx(monkeypatch, cs)
    force_signal(monkeypatch, cs)
    E.run(ctx, "dry", [])
    assert tg == [] and not list(tmp_state.iterdir())


def test_auto_disable_on_bad_rolling_expectancy(tmp_state, no_llm, tg, monkeypatch):
    from engine.signals import trade as T
    cs = fixtures.candles("BTC-USDT", "4H", 300)
    ctx, _ = make_ctx(monkeypatch, cs)
    bad = []
    for i in range(20):
        t = T.new_trade({"strategy": "meanrev", "entry": 100, "stop": 95, "tp1": 107, "tp2": 115, "reason_key": "band_bounce"},
                        "ETH", "ETH-USDT", "4H", 1000 + i, 1, "paper")
        T.step(t, {"t": 5000 + i, "o": 100, "h": 101, "l": 90, "c": 92, "v": 1}, 0.15)
        bad.append(t)
    st.save({"trades": bad, "last_scan_t": {}}, "signals")
    E.run(ctx, "live", [])
    assert "disabled_at" in st.load("strategies")["meanrev"]
    assert any("auto-disabled" in c[1].get("text", "") for c in tg)


def test_text_fallback_when_cards_unavailable(tmp_state, no_llm, tg, monkeypatch):
    from engine.cards import theme
    monkeypatch.setattr(theme, "supported", lambda: False)
    cs = fixtures.candles("BTC-USDT", "4H", 300)
    ctx, box = make_ctx(monkeypatch, cs)
    sig = force_signal(monkeypatch, cs)
    monkeypatch.setattr(gate, "status_of", lambda *a, **k: ("public", "ok"))
    E.run(ctx, "live", [])
    assert tg[0][0] == "sendMessage" and "<pre>" in tg[0][1]["text"]                  # classic text post
    tr = st.load("signals")["trades"][0]
    assert not tr.get("has_photo")
    t1 = tr["created_t"] + 4 * H
    box["c1h"] = [{"t": t1, "o": sig["entry"], "h": sig["tp1"] * 1.001, "l": sig["entry"] * 0.999, "c": sig["tp1"], "v": 1}]
    ctx.now_ms = t1 + H + 60_000
    E.run(ctx, "live", [])
    assert "editMessageText" in [c[0] for c in tg]
