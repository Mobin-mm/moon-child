"""Three simple, uncorrelated, long-only spot strategies. All indicators are causal: a decision at
candle i uses only data up to and including candle i (no look-ahead), so backtest == live logic."""
from __future__ import annotations
import math
from engine import indicators as ind
from engine.config import _yaml

CFG = _yaml("config/strategies.yaml")
NAMES = ["trend", "breakout", "meanrev"]


def _ok(*xs) -> bool:
    return all(x is not None and not (isinstance(x, float) and math.isnan(x)) for x in xs)


def htf_flags(candles: list[dict], ema_n: int = 20) -> list[bool | None]:
    """Daily trend filter built from the 4H candles: last COMPLETED UTC day's close > its EMA(20)."""
    day = lambda c: c["t"] // 86_400_000
    order, closes, idx = [], {}, {}
    for c in candles:
        d = day(c)
        if d not in closes:
            idx[d] = len(order); order.append(d)
        closes[d] = c["c"]
    dc = [closes[d] for d in order]
    e = ind.ema(dc, ema_n)
    out = []
    for c in candles:
        k = idx[day(c)] - 1
        out.append(None if k < ema_n else dc[k] > e[k])
    return out


def prepare(candles: list[dict]) -> dict:
    c = [x["c"] for x in candles]
    mid, up, lo = ind.bollinger(c, 20, 2.0)
    return {"n": len(c), "t": [x["t"] for x in candles], "o": [x["o"] for x in candles], "h": [x["h"] for x in candles],
            "l": [x["l"] for x in candles], "c": c, "v": [x["v"] for x in candles],
            "ema20": ind.ema(c, 20), "ema50": ind.ema(c, 50), "rsi": ind.rsi_series(c), "atr": ind.atr_series(candles),
            "adx": ind.adx_series(candles), "don_hi": ind.rolling_max_prev([x["h"] for x in candles], 20),
            "vsma": ind.sma_series([x["v"] for x in candles], 20), "bb_mid": mid, "bb_up": up, "bb_lo": lo,
            "htf_up": htf_flags(candles)}


def _sig(name, entry, stop, tp1, tp2, reason_key, **extra):
    if not (_ok(entry, stop, tp1, tp2) and stop < entry < tp1 < tp2):
        return None
    return {"strategy": name, "entry": entry, "stop": stop, "tp1": tp1, "tp2": tp2, "reason_key": reason_key, **extra}


def trend(P, i, cfg=CFG["trend"]):
    if i < 60:
        return None
    c = P["c"]
    if not (_ok(P["adx"][i], P["atr"][i]) and P["adx"][i] >= cfg["adx_min"] and P["htf_up"][i]):
        return None
    if not (P["ema20"][i] > P["ema50"][i] and c[i] > P["ema20"][i] and c[i - 1] <= P["ema20"][i - 1]):
        return None                                   # trigger = the bar that reclaims EMA20
    if not any(c[j] <= P["ema20"][j] for j in range(i - cfg["pullback_bars"], i)):
        return None
    entry = c[i]
    stop = min(P["l"][i - 6:i + 1]) - 0.2 * P["atr"][i]
    risk = entry - stop
    if risk <= 0:
        return None
    return _sig("trend", entry, stop, entry + cfg["tp1_r"] * risk, entry + cfg["tp2_r"] * risk, "trend_reclaim")


def breakout(P, i, cfg=CFG["breakout"]):
    if i < 60:
        return None
    c = P["c"]
    if not _ok(P["don_hi"][i], P["vsma"][i], P["atr"][i], P["adx"][i]):
        return None
    if not (c[i] > P["don_hi"][i] and c[i - 1] <= P["don_hi"][i - 1] if _ok(P["don_hi"][i - 1]) else False):
        return None
    if not (P["v"][i] > cfg["volume_mult"] * P["vsma"][i] and P["htf_up"][i] and c[i] > P["ema50"][i]
            and P["adx"][i] >= cfg["adx_min"]):
        return None
    entry = c[i]
    risk = cfg["atr_stop_mult"] * P["atr"][i]
    return _sig("breakout", entry, entry - risk, entry + cfg["tp1_r"] * risk, entry + cfg["tp2_r"] * risk, "range_breakout")


def meanrev(P, i, cfg=CFG["meanrev"]):
    if i < 60:
        return None
    c = P["c"]
    if not _ok(P["adx"][i], P["bb_lo"][i], P["bb_lo"][i - 1], P["rsi"][i - 1], P["atr"][i]):
        return None
    if not (P["adx"][i] < cfg["adx_max"] and c[i - 1] < P["bb_lo"][i - 1] and P["rsi"][i - 1] <= cfg["rsi_max"]
            and c[i] > P["o"][i] and c[i] > P["bb_lo"][i]):
        return None                                   # prior bar closed below the band, this bar reclaims it
    entry = c[i]
    stop = min(P["l"][i - 1], P["l"][i]) - 0.3 * P["atr"][i]
    return _sig("meanrev", entry, stop, P["bb_mid"][i], P["bb_up"][i], "band_bounce")


FUNCS = {"trend": trend, "breakout": breakout, "meanrev": meanrev}


def evaluate(P, i: int, name: str):
    return FUNCS[name](P, i)
