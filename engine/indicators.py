from __future__ import annotations


def ema(values: list[float], period: int) -> list[float]:
    k = 2 / (period + 1)
    out = [values[0]]
    for v in values[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def rsi(closes: list[float], period: int = 14) -> float:
    if len(closes) <= period:
        return 50.0
    gains = losses = 0.0
    for i in range(1, period + 1):
        d = closes[i] - closes[i - 1]
        gains += max(d, 0)
        losses += max(-d, 0)
    avg_g, avg_l = gains / period, losses / period
    for i in range(period + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        avg_g = (avg_g * (period - 1) + max(d, 0)) / period
        avg_l = (avg_l * (period - 1) + max(-d, 0)) / period
    if avg_l == 0:
        return 100.0
    return 100 - 100 / (1 + avg_g / avg_l)


def atr(candles: list[dict], period: int = 14) -> float:
    trs = []
    for i in range(1, len(candles)):
        c, p = candles[i], candles[i - 1]
        trs.append(max(c["h"] - c["l"], abs(c["h"] - p["c"]), abs(c["l"] - p["c"])))
    if not trs:
        return 0.0
    a = sum(trs[:period]) / min(period, len(trs))
    for tr in trs[period:]:
        a = (a * (period - 1) + tr) / period
    return a


def _dedupe(levels: list[float], min_gap_pct: float) -> list[float]:
    out: list[float] = []
    for lv in levels:
        if all(abs(lv - o) / o * 100 >= min_gap_pct for o in out):
            out.append(lv)
    return out


def swing_levels(candles: list[dict], price: float, window: int = 4, lookback: int = 150,
                 min_gap_pct: float = 0.8) -> tuple[list[float], list[float]]:
    cs = candles[-lookback:]
    highs, lows = [], []
    for i in range(window, len(cs) - window):
        seg = cs[i - window:i + window + 1]
        if cs[i]["h"] == max(x["h"] for x in seg):
            highs.append(cs[i]["h"])
        if cs[i]["l"] == min(x["l"] for x in seg):
            lows.append(cs[i]["l"])
    sup = _dedupe(sorted([l for l in lows if l < price], reverse=True), min_gap_pct)[:2]
    res = _dedupe(sorted([h for h in highs if h > price]), min_gap_pct)[:2]
    if not sup:
        sup = [min(c["l"] for c in cs)]
    if not res:
        res = [max(c["h"] for c in cs)]
    return sup, res


RSI_ZONES = [(30, "oversold", "اشباع فروش"), (45, "weak", "ضعیف"), (55, "neutral", "خنثی"),
             (70, "strong", "قوی"), (101, "overbought", "اشباع خرید")]


def analyze(candles: list[dict]) -> dict:
    closes = [c["c"] for c in candles]
    price = closes[-1]
    e20, e50 = ema(closes, 20)[-1], ema(closes, 50)[-1]
    r = rsi(closes)
    a = atr(candles)
    sup, res = swing_levels(candles, price)
    if price > e20 > e50:
        trend, trend_fa = "Up", "صعودی"
    elif price < e20 < e50:
        trend, trend_fa = "Down", "نزولی"
    else:
        trend, trend_fa = "Range", "خنثی و در محدوده"
    zone, zone_fa = next((k, fa) for lim, k, fa in RSI_ZONES if r < lim)
    d_sup = (price - sup[0]) / a if a else 99
    d_res = (res[0] - price) / a if a else 99
    if d_sup < 1.0 and d_sup <= d_res:
        position, position_fa = "near_support", "نزدیک حمایت اول"
    elif d_res < 1.0:
        position, position_fa = "near_resistance", "نزدیک مقاومت اول"
    else:
        position, position_fa = "middle", "وسط دو سطح کلیدی"
    return {"price": price, "ema20": e20, "ema50": e50, "rsi": r, "atr": a,
            "trend": trend, "trend_fa": trend_fa, "rsi_zone": zone, "rsi_zone_fa": zone_fa,
            "supports": sup, "resistances": res, "position": position, "position_fa": position_fa}


# ------------------------------------------------------------------ series versions (causal)
import math
NAN = float("nan")


def sma_series(values: list[float], n: int) -> list[float]:
    out, acc = [NAN] * len(values), 0.0
    for i, v in enumerate(values):
        acc += v
        if i >= n:
            acc -= values[i - n]
        if i >= n - 1:
            out[i] = acc / n
    return out


def rsi_series(closes: list[float], period: int = 14) -> list[float]:
    n = len(closes)
    out = [NAN] * n
    if n <= period:
        return out
    g = l = 0.0
    for i in range(1, period + 1):
        d = closes[i] - closes[i - 1]
        g += max(d, 0); l += max(-d, 0)
    ag, al = g / period, l / period
    out[period] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    for i in range(period + 1, n):
        d = closes[i] - closes[i - 1]
        ag = (ag * (period - 1) + max(d, 0)) / period
        al = (al * (period - 1) + max(-d, 0)) / period
        out[i] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    return out


def _tr(c: list[dict]) -> list[float]:
    tr = [0.0] * len(c)
    for i in range(1, len(c)):
        tr[i] = max(c[i]["h"] - c[i]["l"], abs(c[i]["h"] - c[i - 1]["c"]), abs(c[i]["l"] - c[i - 1]["c"]))
    return tr


def atr_series(c: list[dict], period: int = 14) -> list[float]:
    n = len(c)
    out = [NAN] * n
    if n <= period:
        return out
    tr = _tr(c)
    a = sum(tr[1:period + 1]) / period
    out[period] = a
    for i in range(period + 1, n):
        a = (a * (period - 1) + tr[i]) / period
        out[i] = a
    return out


def adx_series(c: list[dict], period: int = 14) -> list[float]:
    n = len(c)
    out = [NAN] * n
    if n < period * 2 + 1:
        return out
    tr = _tr(c)
    pdm, mdm = [0.0] * n, [0.0] * n
    for i in range(1, n):
        up, dn = c[i]["h"] - c[i - 1]["h"], c[i - 1]["l"] - c[i]["l"]
        pdm[i] = up if up > dn and up > 0 else 0.0
        mdm[i] = dn if dn > up and dn > 0 else 0.0
    s_tr, s_p, s_m = sum(tr[1:period + 1]), sum(pdm[1:period + 1]), sum(mdm[1:period + 1])
    dx = [NAN] * n

    def calc(i):
        pdi = 100 * s_p / s_tr if s_tr else 0.0
        mdi = 100 * s_m / s_tr if s_tr else 0.0
        dx[i] = 100 * abs(pdi - mdi) / (pdi + mdi) if (pdi + mdi) else 0.0

    calc(period)
    for i in range(period + 1, n):
        s_tr = s_tr - s_tr / period + tr[i]
        s_p = s_p - s_p / period + pdm[i]
        s_m = s_m - s_m / period + mdm[i]
        calc(i)
    first = 2 * period - 1
    out[first] = sum(dx[period:first + 1]) / period
    for i in range(first + 1, n):
        out[i] = (out[i - 1] * (period - 1) + dx[i]) / period
    return out


def rolling_max_prev(values: list[float], n: int) -> list[float]:
    """max of the previous n values, EXCLUDING the current one (no look-ahead)."""
    return [max(values[i - n:i]) if i >= n else NAN for i in range(len(values))]


def bollinger(closes: list[float], n: int = 20, k: float = 2.0):
    mid = sma_series(closes, n)
    up, lo = [NAN] * len(closes), [NAN] * len(closes)
    for i in range(n - 1, len(closes)):
        seg = closes[i - n + 1:i + 1]
        sd = math.sqrt(sum((x - mid[i]) ** 2 for x in seg) / n)
        up[i], lo[i] = mid[i] + k * sd, mid[i] - k * sd
    return mid, up, lo
