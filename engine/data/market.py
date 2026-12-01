"""Market data. Primary: OKX public API (reachable from GitHub's US runners).
Fallbacks: CoinGecko (prices), Binance market-data endpoint (candles)."""
from __future__ import annotations
from engine.data.http import get_json

OKX = "https://www.okx.com/api/v5"
COINGECKO = "https://api.coingecko.com/api/v3"
BINANCE_VISION = "https://data-api.binance.vision/api/v3"


def tickers(coins: list[dict]) -> dict[str, dict]:
    """-> {SYMBOL: {price, change_24h}} (USDT prices, 24h change in %)."""
    out: dict[str, dict] = {}
    try:
        data = get_json(f"{OKX}/market/tickers", {"instType": "SPOT"})["data"]
        by_id = {d["instId"]: d for d in data}
        for c in coins:
            d = by_id.get(c["okx"])
            if d:
                last, op = float(d["last"]), float(d["open24h"])
                out[c["symbol"]] = {"price": last, "change_24h": (last / op - 1) * 100 if op else 0.0}
    except Exception as e:  # noqa: BLE001
        print(f"[market] OKX tickers failed: {e}")

    missing = [c for c in coins if c["symbol"] not in out]
    if missing:
        try:
            ids = ",".join(c["cg"] for c in missing)
            data = get_json(f"{COINGECKO}/simple/price",
                            {"ids": ids, "vs_currencies": "usd", "include_24hr_change": "true"})
            for c in missing:
                d = data.get(c["cg"])
                if d:
                    out[c["symbol"]] = {"price": float(d["usd"]), "change_24h": float(d.get("usd_24h_change") or 0)}
        except Exception as e:  # noqa: BLE001
            print(f"[market] CoinGecko fallback failed: {e}")
    return out


def candles(inst: str, bar: str = "4H", limit: int = 200) -> list[dict]:
    """Closed candles, oldest first: [{t,o,h,l,c,v}]."""
    try:
        rows = get_json(f"{OKX}/market/candles", {"instId": inst, "bar": bar, "limit": limit})["data"]
        rows = [r for r in rows if r[8] == "1"]          # confirmed (closed) only
        rows.reverse()
        return [{"t": int(r[0]), "o": float(r[1]), "h": float(r[2]), "l": float(r[3]),
                 "c": float(r[4]), "v": float(r[5])} for r in rows]
    except Exception as e:  # noqa: BLE001
        print(f"[market] OKX candles failed ({e}); trying Binance market-data endpoint")
    rows = get_json(f"{BINANCE_VISION}/klines",
                    {"symbol": inst.replace("-", ""), "interval": bar.lower(), "limit": limit})
    rows = rows[:-1]                                     # drop the still-open candle
    return [{"t": int(r[0]), "o": float(r[1]), "h": float(r[2]), "l": float(r[3]),
             "c": float(r[4]), "v": float(r[5])} for r in rows]


def funding_rate(swap_inst: str) -> float | None:
    """Current funding rate of a perpetual swap as a fraction (0.0001 = 0.01%)."""
    try:
        d = get_json(f"{OKX}/public/funding-rate", {"instId": swap_inst})["data"]
        return float(d[0]["fundingRate"])
    except Exception as e:  # noqa: BLE001
        print(f"[market] funding failed {swap_inst}: {e}")
        return None


def ticker_price(inst: str) -> float | None:
    try:
        return float(get_json(f"{OKX}/market/ticker", {"instId": inst})["data"][0]["last"])
    except Exception as e:  # noqa: BLE001
        print(f"[market] ticker failed {inst}: {e}")
        return None


def history(inst: str, bar: str = "4H", years: float = 3.0) -> list[dict]:
    """Paged OKX history for backtests, oldest first. ~100 candles per request."""
    import time
    stop_ms = int((time.time() - years * 365 * 86400) * 1000)
    out, after = [], None
    for _ in range(400):
        params = {"instId": inst, "bar": bar, "limit": 100}
        if after:
            params["after"] = after
        rows = get_json(f"{OKX}/market/history-candles", params)["data"]
        if not rows:
            break
        for r in rows:
            if r[8] == "1":
                out.append({"t": int(r[0]), "o": float(r[1]), "h": float(r[2]), "l": float(r[3]),
                            "c": float(r[4]), "v": float(r[5])})
        after = rows[-1][0]
        if int(after) <= stop_ms:
            break
        time.sleep(0.15)
    out = sorted({c["t"]: c for c in out}.values(), key=lambda c: c["t"])
    return [c for c in out if c["t"] >= stop_ms]
