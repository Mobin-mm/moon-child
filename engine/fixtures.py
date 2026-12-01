"""Offline sample data so everything can be tested without network access."""
from __future__ import annotations
import random


def tickers(coins):
    base = {"BTC": (67420.0, 2.1), "ETH": (3512.0, -0.4), "SOL": (172.0, 3.8)}
    return {c["symbol"]: {"price": base[c["symbol"]][0], "change_24h": base[c["symbol"]][1]}
            for c in coins if c["symbol"] in base}


def candles(inst: str = "BTC-USDT", bar: str = "4H", limit: int = 200):
    rng = random.Random(7)
    price, out, t = 52000.0, [], 1_700_000_000_000
    for i in range(limit):
        drift = 0.0012 if i < limit * 0.7 else -0.0006
        o = price
        c = o * (1 + drift + rng.gauss(0, 0.009))
        h = max(o, c) * (1 + abs(rng.gauss(0, 0.004)))
        l = min(o, c) * (1 - abs(rng.gauss(0, 0.004)))
        out.append({"t": t + i * 14_400_000, "o": o, "h": h, "l": l, "c": c, "v": rng.uniform(800, 2500)})
        price = c
    k = 67420.0 / out[-1]["c"]                      # rescale so the last close is 67,420
    return [{**c, "o": c["o"] * k, "h": c["h"] * k, "l": c["l"] * k, "c": c["c"] * k} for c in out]


def fng():
    return {"value": 72, "label": "Greed", "label_fa": "طمع", "yesterday": 68}


def news():
    import time
    now = time.time()
    return [
        {"source": "CoinDesk", "title": "Spot ether ETF sees record inflows as institutions return", "link": "https://x/1", "ts": now - 3600, "summary": "Spot ether ETFs recorded their largest daily inflows."},
        {"source": "Decrypt", "title": "Ether ETF record inflows as institutional investors return", "link": "https://x/2", "ts": now - 3000, "summary": ""},
        {"source": "The Block", "title": "Major lending protocol drained in exploit worth $12 million", "link": "https://x/3", "ts": now - 2000, "summary": "A lending protocol lost $12 million in an exploit."},
        {"source": "Cointelegraph", "title": "Lending protocol exploit drained $12 million attackers", "link": "https://x/4", "ts": now - 1500, "summary": ""},
        {"source": "CoinDesk", "title": "Regulator publishes new stablecoin framework draft", "link": "https://x/5", "ts": now - 5000, "summary": ""},
        {"source": "Decrypt", "title": "Single source story about a small token", "link": "https://x/6", "ts": now - 900, "summary": ""},
    ]


def rekt():
    return {"id": "rekt-1", "title": "ExampleLend - Rekt", "link": "https://rekt.news/examplelend-rekt/",
            "summary": "ExampleLend lost $12 million after an attacker manipulated a price oracle and borrowed against inflated collateral. "
                       "The team had not audited the latest oracle change."}


def calendar():
    from datetime import datetime, timezone, timedelta
    base = datetime.now(timezone.utc).replace(hour=12, minute=30, second=0, microsecond=0) + timedelta(days=1)
    return [{"ts_ms": int((base + timedelta(days=d, hours=h)).timestamp() * 1000), "title": t}
            for d, h, t in ((0, 0, "CPI m/m"), (1, 2, "FOMC Statement"), (3, 0, "Unemployment Claims"))]


def funding():
    return {"BTC": 0.0007, "ETH": 0.0001}


def usdc_usdt():
    return 0.9985
