"""Risk gate: every candidate signal must pass ALL checks. Also circuit breaker and public-release gate."""
from __future__ import annotations
from engine.config import SETTINGS
from engine.signals import trade as T
from engine.signals.strategies import CFG

S = SETTINGS["signals"]
H = 3_600_000


def circuit_until(closed: list[dict], now_ms: int) -> int:
    """Pause all new signals after N straight losses or a bad 24h. Stateless: recomputed from history."""
    cl = sorted([t for t in closed if t["closed_t"]], key=lambda t: t["closed_t"])
    if not cl:
        return 0
    last = cl[-1]["closed_t"]
    n = S["circuit_consecutive_losses"]
    streak = len(cl) >= n and all(t["net_r"] < 0 for t in cl[-n:])
    day_r = sum(t["net_r"] for t in cl if t["closed_t"] > last - 24 * H)
    if streak or day_r <= -S["circuit_daily_loss_r"]:
        return last + S["circuit_pause_hours"] * H
    return 0


def check(sig: dict, sym: str, *, open_trades: list[dict], closed: list[dict], now_ms: int,
          candle_t: int, bar_ms: int, blackouts: list[tuple[int, int]], price_now: float | None) -> tuple[bool, str]:
    risk = sig["entry"] - sig["stop"]
    rpct = 100 * risk / sig["entry"]
    if circuit_until(closed, now_ms) > now_ms:
        return False, "circuit breaker active"
    if any(a <= now_ms <= b for a, b in blackouts):
        return False, "macro blackout window"
    if not (S["min_risk_pct"] <= rpct <= S["max_risk_pct"]):
        return False, f"risk {rpct:.2f}% outside allowed range"
    if T.blended_rr(sig) < S["min_blended_rr"]:
        return False, f"blended R:R {T.blended_rr(sig):.2f} below minimum"
    if len([t for t in open_trades if t["status"] != "closed"]) >= S["max_open_total"]:
        return False, "max open signals reached"
    if any(t["sym"] == sym and t["status"] != "closed" for t in open_trades):
        return False, "already an open signal on this coin"
    losses = [t for t in closed if t["sym"] == sym and t["net_r"] < 0]
    if losses and now_ms - max(t["closed_t"] for t in losses) < S["cooldown_bars_after_loss"] * bar_ms:
        return False, "cooldown after a recent loss on this coin"
    if now_ms - (candle_t + bar_ms) > 45 * 60_000:
        return False, "signal candle is stale"
    if price_now is not None and abs(price_now - sig["entry"]) / risk > S["max_price_drift_r"]:
        return False, "price already moved away from the signal price"
    return True, "ok"


def backtest_passes(name: str, bt: dict) -> bool:
    r = (bt.get("strategies") or {}).get(name)
    return bool(r and r.get("pass"))


def paper_ok(name: str, trades: list[dict], now_ms: int) -> tuple[bool, str]:
    g = CFG["paper_gate"]
    cl = [t for t in trades if t["strategy"] == name and t["status"] == "closed" and t["channel"] != "public"]
    if len(cl) < g["min_trades"]:
        return False, f"paper trades {len(cl)}/{g['min_trades']}"
    span_days = (now_ms - min(t["created_t"] for t in cl)) / 86_400_000
    if span_days < g["min_days"]:
        return False, f"paper days {span_days:.0f}/{g['min_days']}"
    exp = T.stats(cl)["expectancy_r"]
    if exp <= g["min_expectancy_r"]:
        return False, f"paper expectancy {exp:+.2f}R not positive"
    return True, "ok"


def status_of(name: str, trades: list[dict], bt: dict, strategies_state: dict, now_ms: int) -> tuple[str, str]:
    """-> ('public'|'paper'|'disabled'|'off', reason)"""
    cfg = CFG[name]
    if not cfg.get("enabled", True):
        return "off", "disabled in config"
    if name in strategies_state and strategies_state[name].get("disabled_at"):
        return "disabled", strategies_state[name].get("reason", "auto-disabled")
    if not cfg.get("publish", False):
        return "paper", "publish: false in config"
    if not backtest_passes(name, bt):
        return "paper", "backtest has not passed (run the backtest workflow)"
    ok, why = paper_ok(name, trades, now_ms)
    return ("public", "ok") if ok else ("paper", why)


def should_auto_disable(name: str, trades: list[dict]) -> str | None:
    a = CFG["auto_disable"]
    cl = sorted([t for t in trades if t["strategy"] == name and t["status"] == "closed"], key=lambda t: t["closed_t"])
    if len(cl) < a["window_trades"]:
        return None
    exp = T.stats(cl[-a["window_trades"]:])["expectancy_r"]
    return f"rolling expectancy {exp:+.2f}R over last {a['window_trades']} trades" if exp < a["min_expectancy_r"] else None
