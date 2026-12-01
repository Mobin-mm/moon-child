"""Trade lifecycle. ONE implementation used by the backtester and by live tracking.

Rules (deliberately conservative):
- entry is at the signal candle's close; management starts with the NEXT candle
- if a candle touches both the stop and a target, the STOP is assumed to hit first
- at most one event per candle; stop gaps fill at the candle open if worse than the stop
- TP1 closes half and moves the stop to entry; TP2 closes the rest
- costs (fee + slippage, both sides) are charged in R
"""
from __future__ import annotations
import hashlib

TP1_SHARE = 0.5


def new_trade(sig: dict, sym: str, inst: str, bar: str, t_open_ms: int, bar_ms: int, channel: str, reason: str = "") -> dict:
    risk = sig["entry"] - sig["stop"]
    tid = hashlib.sha1(f"{sig['strategy']}{sym}{t_open_ms}".encode()).hexdigest()[:10]
    return {"id": tid, "strategy": sig["strategy"], "sym": sym, "inst": inst, "bar": bar, "created_t": t_open_ms,
            "entry": sig["entry"], "stop": sig["stop"], "stop_now": sig["stop"], "tp1": sig["tp1"], "tp2": sig["tp2"],
            "risk": risk, "status": "open", "tp1_hit": False, "last_t": t_open_ms + bar_ms - 1, "channel": channel,
            "reason": reason, "reason_key": sig.get("reason_key"), "outcome": None, "r_gross": None, "net_r": None,
            "closed_t": None, "message_id": None, "chat": None}


def blended_rr(sig: dict) -> float:
    risk = sig["entry"] - sig["stop"]
    return TP1_SHARE * (sig["tp1"] - sig["entry"]) / risk + (1 - TP1_SHARE) * (sig["tp2"] - sig["entry"]) / risk


def _close(tr: dict, r_gross: float, outcome: str, t: int, cost_pct: float) -> None:
    cost_r = 2 * cost_pct / 100 * tr["entry"] / tr["risk"]
    tr.update(status="closed", outcome=outcome, r_gross=r_gross, net_r=r_gross - cost_r, closed_t=t)


def step(tr: dict, c: dict, cost_pct: float) -> list[str]:
    """Apply one candle. Returns events: 'tp1' | 'tp2' | 'stop' (trade may be closed)."""
    if tr["status"] == "closed" or c["t"] <= tr["last_t"]:
        return []
    tr["last_t"] = c["t"]
    r1 = (tr["tp1"] - tr["entry"]) / tr["risk"]
    r2 = (tr["tp2"] - tr["entry"]) / tr["risk"]
    if c["l"] <= tr["stop_now"]:
        fill = min(tr["stop_now"], c["o"])
        leg = (fill - tr["entry"]) / tr["risk"]
        if tr["tp1_hit"]:
            _close(tr, TP1_SHARE * r1 + (1 - TP1_SHARE) * leg, "tp1_then_stop", c["t"], cost_pct)
        else:
            _close(tr, leg, "stop", c["t"], cost_pct)
        return ["stop"]
    if not tr["tp1_hit"] and c["h"] >= tr["tp1"]:
        tr["tp1_hit"], tr["stop_now"], tr["status"] = True, tr["entry"], "tp1"
        return ["tp1"]
    if tr["tp1_hit"] and c["h"] >= tr["tp2"]:
        _close(tr, TP1_SHARE * r1 + (1 - TP1_SHARE) * r2, "tp2", c["t"], cost_pct)
        return ["tp2"]
    return []


def expire(tr: dict, price: float, t: int, cost_pct: float) -> None:
    r1 = (tr["tp1"] - tr["entry"]) / tr["risk"]
    leg = (price - tr["entry"]) / tr["risk"]
    _close(tr, TP1_SHARE * r1 + (1 - TP1_SHARE) * leg if tr["tp1_hit"] else leg, "expired", t, cost_pct)


def stats(trades: list[dict]) -> dict:
    closed = [t for t in trades if t["status"] == "closed" and t["net_r"] is not None]
    n = len(closed)
    wins = [t for t in closed if t["net_r"] > 0]
    gp = sum(t["net_r"] for t in wins)
    gl = -sum(t["net_r"] for t in closed if t["net_r"] <= 0)
    peak = cum = dd = 0.0
    for t in sorted(closed, key=lambda x: x["closed_t"]):
        cum += t["net_r"]; peak = max(peak, cum); dd = max(dd, peak - cum)
    return {"trades": n, "wins": len(wins), "losses": n - len(wins),
            "win_rate": round(100 * len(wins) / n, 1) if n else 0.0,
            "net_r": round(sum(t["net_r"] for t in closed), 2),
            "expectancy_r": round(sum(t["net_r"] for t in closed) / n, 3) if n else 0.0,
            "profit_factor": round(gp / gl, 2) if gl > 0 else (99.0 if gp > 0 else 0.0),
            "max_drawdown_r": round(dd, 2)}
