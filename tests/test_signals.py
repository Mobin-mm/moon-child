import copy
import pytest
from engine import fixtures
from engine.signals import trade as T, gate, strategies as S, backtest

COST = 0.15


def mk(entry=100.0, stop=95.0, tp1=107.5, tp2=115.0):
    sig = {"strategy": "trend", "entry": entry, "stop": stop, "tp1": tp1, "tp2": tp2, "reason_key": "trend_reclaim"}
    return T.new_trade(sig, "BTC", "BTC-USDT", "4H", 1_000_000, 14_400_000, "paper"), sig


def candle(t, o, h, l, c):
    return {"t": t, "o": o, "h": h, "l": l, "c": c, "v": 1}


T0 = 1_000_000 + 14_400_000          # first candle after the signal candle


def test_tp1_then_breakeven_stop():
    tr, _ = mk()
    assert T.step(tr, candle(T0, 100, 108, 99, 107), COST) == ["tp1"]
    assert tr["stop_now"] == 100 and tr["status"] == "tp1"
    assert T.step(tr, candle(T0 + 1, 105, 106, 99, 100), COST) == ["stop"]
    assert tr["outcome"] == "tp1_then_stop" and tr["r_gross"] == pytest.approx(0.75)
    assert tr["net_r"] == pytest.approx(0.75 - 2 * COST / 100 * 100 / 5)


def test_tp2_full_win():
    tr, _ = mk()
    T.step(tr, candle(T0, 100, 108, 99, 107), COST)
    assert T.step(tr, candle(T0 + 1, 107, 116, 106, 115), COST) == ["tp2"]
    assert tr["r_gross"] == pytest.approx(2.25) and tr["status"] == "closed"


def test_stop_wins_when_candle_touches_both_stop_and_target():
    tr, _ = mk()
    assert T.step(tr, candle(T0, 100, 120, 94, 110), COST) == ["stop"]
    assert tr["r_gross"] == pytest.approx(-1.0)


def test_gap_through_stop_fills_at_open():
    tr, _ = mk()
    T.step(tr, candle(T0, 90, 92, 88, 91), COST)
    assert tr["r_gross"] == pytest.approx(-2.0)


def test_one_event_per_candle_and_old_candles_ignored():
    tr, _ = mk()
    assert T.step(tr, candle(T0, 100, 120, 99, 118), COST) == ["tp1"]     # would also reach tp2: only one event
    assert T.step(tr, candle(1_000_001, 100, 200, 1, 100), COST) == []    # inside signal candle: ignored


def test_expire():
    tr, _ = mk()
    T.expire(tr, 102.5, T0, COST)
    assert tr["outcome"] == "expired" and tr["r_gross"] == pytest.approx(0.5)


def test_stats():
    a, _ = mk(); b, _ = mk()
    T.step(a, candle(T0, 100, 108, 99, 107), COST); T.step(a, candle(T0 + 1, 107, 116, 106, 115), COST)
    T.step(b, candle(T0, 100, 101, 94, 95), COST)
    s = T.stats([a, b])
    assert s["trades"] == 2 and s["wins"] == 1 and s["max_drawdown_r"] > 0 and s["profit_factor"] > 1


def gate_args(**over):
    base = dict(open_trades=[], closed=[], now_ms=100_000_000, candle_t=100_000_000 - 14_400_000 - 60_000,
                bar_ms=14_400_000, blackouts=[], price_now=None)
    base.update(over)
    return base


def test_gate_accepts_good_and_rejects_bad():
    _, sig = mk()
    assert gate.check(sig, "BTC", **gate_args())[0]
    assert not gate.check({**sig, "tp2": 101, "tp1": 100.5}, "BTC", **gate_args())[0]            # RR too low
    assert not gate.check({**sig, "stop": 99.9}, "BTC", **gate_args())[0]                           # risk too small
    assert not gate.check({**sig, "stop": 80.0}, "BTC", **gate_args())[0]                           # risk too big
    assert not gate.check(sig, "BTC", **gate_args(blackouts=[(99_000_000, 101_000_000)]))[0]          # macro window
    assert not gate.check(sig, "BTC", **gate_args(candle_t=0))[0]                                   # stale
    assert not gate.check(sig, "BTC", **gate_args(price_now=103.0))[0]                              # moved away
    open_tr, _ = mk()
    assert not gate.check(sig, "BTC", **gate_args(open_trades=[open_tr]))[0]                        # one per coin


def test_circuit_breaker_after_losing_streak():
    losers = []
    for i in range(3):
        t, _ = mk(); T.step(t, candle(T0 + i, 100, 101, 94, 95), COST); t["closed_t"] = 5_000_000 + i
        losers.append(t)
    assert gate.circuit_until(losers, 6_000_000) > 6_000_000
    assert gate.circuit_until(losers[:2], 6_000_000) == 0


def test_public_release_gate():
    now = 100 * 86_400_000
    assert gate.status_of("trend", [], {}, {}, now)[0] == "paper"                    # publish: false
    from engine.signals.strategies import CFG
    CFG["trend"]["publish"] = True
    try:
        assert "backtest" in gate.status_of("trend", [], {}, {}, now)[1]
        bt = {"strategies": {"trend": {"pass": True}}}
        assert "paper trades" in gate.status_of("trend", [], bt, {}, now)[1]
        paper = []
        for i in range(16):
            t, _ = mk(); t["channel"] = "paper"; t["created_t"] = now - (40 - i) * 86_400_000
            T.step(t, candle(t["last_t"] + 1, 100, 108, 99, 107), COST)
            T.step(t, candle(t["last_t"] + 1, 107, 116, 106, 115), COST); t["closed_t"] = now - i
            paper.append(t)
        assert gate.status_of("trend", paper, bt, {}, now)[0] == "public"
        assert gate.status_of("trend", paper, bt, {"trend": {"disabled_at": 1}}, now)[0] == "disabled"
    finally:
        CFG["trend"]["publish"] = False


def test_strategies_are_causal_no_lookahead():
    cs = fixtures.candles("BTC-USDT", "4H", 700)
    full = S.prepare(cs)
    checked = hits = 0
    for i in range(70, 700, 2):
        part = S.prepare(cs[:i + 1])
        for name in S.NAMES:
            a, b = S.evaluate(full, i, name), S.evaluate(part, i, name)
            assert (a is None) == (b is None), (name, i)
            if a:
                hits += 1
                assert all(abs(a[k] - b[k]) < 1e-9 for k in ("entry", "stop", "tp1", "tp2"))
            checked += 1
    assert checked > 500 and hits >= 5, (checked, hits)


def test_backtest_runs_and_reports_oos():
    hist = {"BTC": fixtures.candles("BTC-USDT", "4H", 3000)}
    res = backtest.evaluate_history(hist)
    assert res["n_trades"] > 0 and set(res["strategies"]) == {"trend", "breakout", "meanrev"}
    for r in res["strategies"].values():
        assert {"all", "in_sample", "out_of_sample", "pass"} <= set(r)
    assert res["combined"]["trades"] == res["n_trades"]
