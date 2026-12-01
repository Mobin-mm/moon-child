"""Backtester: same strategies + same trade rules as live, with fees and slippage.
Walk-forward: first 70% of history = in-sample (for information only), last 30% = out-of-sample (decides pass/fail).
No parameter optimisation is performed anywhere, so there is nothing to curve-fit."""
from __future__ import annotations
import json
from engine.config import SETTINGS, COINS
from engine.signals import strategies as S, trade as T, gate
from engine.signals.strategies import CFG

SG = SETTINGS["signals"]
COST = SG["fee_pct"] + SG["slippage_pct"]
BAR_MS = {"4H": 4 * 3_600_000, "1H": 3_600_000}


def run_coin(candles: list[dict], sym: str, names: list[str]) -> list[dict]:
    P = S.prepare(candles)
    trades: list[dict] = []
    open_t = None
    last_loss_t = {}
    bar_ms = BAR_MS[SG["bar"]]
    for i in range(60, P["n"] - 1):
        c = candles[i]
        if open_t:                                              # manage with the candle after entry (and later)
            ev = T.step(open_t, c, COST)
            if open_t["status"] != "closed" and c["t"] - open_t["created_t"] >= SG["expiry_hours"] * 3_600_000:
                T.expire(open_t, c["c"], c["t"], COST)
            if open_t["status"] == "closed":
                if open_t["net_r"] < 0:
                    last_loss_t[open_t["strategy"]] = c["t"]
                open_t = None
        if open_t:
            continue
        for name in names:
            sig = S.evaluate(P, i, name)
            if not sig:
                continue
            if T.blended_rr(sig) < SG["min_blended_rr"]:
                continue
            rpct = 100 * (sig["entry"] - sig["stop"]) / sig["entry"]
            if not (SG["min_risk_pct"] <= rpct <= SG["max_risk_pct"]):
                continue
            if c["t"] - last_loss_t.get(name, -10**15) < SG["cooldown_bars_after_loss"] * bar_ms:
                continue
            open_t = T.new_trade(sig, sym, f"{sym}-USDT", SG["bar"], c["t"], bar_ms, "backtest")
            trades.append(open_t)
            break
    return trades


def evaluate_history(history: dict[str, list[dict]], names: list[str] | None = None) -> dict:
    names = names or [n for n in S.NAMES if CFG[n].get("enabled", True)]
    all_trades = []
    for sym, candles in history.items():
        all_trades += run_coin(candles, sym, names)
    if not all_trades:
        return {"strategies": {}, "combined": T.stats([]), "n_trades": 0}
    tmin = min(c["t"] for cs in history.values() for c in cs)
    tmax = max(c["t"] for cs in history.values() for c in cs)
    split = tmin + 0.7 * (tmax - tmin)
    v = CFG["validation"]
    out = {"strategies": {}, "split_t": int(split), "cost_pct_per_side": COST}
    for name in names:
        tr = [t for t in all_trades if t["strategy"] == name]
        ins = [t for t in tr if t["created_t"] < split]
        oos = [t for t in tr if t["created_t"] >= split]
        so = T.stats(oos)
        out["strategies"][name] = {
            "all": T.stats(tr), "in_sample": T.stats(ins), "out_of_sample": so,
            "pass": bool(so["trades"] >= v["min_trades"] and so["profit_factor"] >= v["min_profit_factor"]
                         and so["expectancy_r"] >= v["min_expectancy_r"] and so["max_drawdown_r"] <= v["max_drawdown_r"])}
    out["combined"] = T.stats(all_trades)
    out["n_trades"] = len(all_trades)
    return out


def main(ctx, years: float = 3.0) -> dict:
    hist = {}
    for sym in SG["coins"]:
        hist[sym] = ctx.history(COINS[sym]["okx"], SG["bar"], years)
        print(f"[backtest] {sym}: {len(hist[sym])} candles")
    res = evaluate_history(hist)
    res["generated"] = ctx.now.isoformat()
    res["years"] = years
    return res
