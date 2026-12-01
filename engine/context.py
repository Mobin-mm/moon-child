from __future__ import annotations
from datetime import datetime
from zoneinfo import ZoneInfo
from engine.config import SETTINGS
from engine import fixtures
from engine.data import market, sentiment, news as newsmod, calendar as cal


class Context:
    """Single access point for data; swaps to fixtures in offline mode."""

    def __init__(self, offline: bool = False, mode: str = "dry"):
        self.offline, self.mode = offline, mode
        self.now = datetime.now(ZoneInfo(SETTINGS["timezone"]))
        self.today = self.now.date().isoformat()
        self.now_ms = int(self.now.timestamp() * 1000)

    def tickers(self, coins):
        return fixtures.tickers(coins) if self.offline else market.tickers(coins)

    def candles(self, inst, bar="4H", limit=200):
        return fixtures.candles(inst, bar, limit) if self.offline else market.candles(inst, bar, limit)

    def fng(self):
        if self.offline:
            return fixtures.fng()
        try:
            return sentiment.fear_greed()
        except Exception as e:  # noqa: BLE001
            print(f"[context] fear&greed unavailable: {e}")
            return None

    def history(self, inst, bar="4H", years=3.0):
        if self.offline:
            return fixtures.candles(inst, bar, 3000)
        return market.history(inst, bar, years)

    def funding(self, symbol):
        if self.offline:
            return fixtures.funding().get(symbol)
        return market.funding_rate(f"{symbol}-USDT-SWAP")

    def spot(self, inst):
        if self.offline:
            return fixtures.usdc_usdt() if inst == "USDC-USDT" else None
        return market.ticker_price(inst)

    def news_items(self):
        from engine.config import SETTINGS
        return fixtures.news() if self.offline else newsmod.fetch(SETTINGS["news_feeds"])

    def rekt_item(self, seen: list[str]):
        if self.offline:
            return fixtures.rekt()
        import feedparser
        from engine.config import SETTINGS
        d = feedparser.parse(SETTINGS["rekt_feed"], agent="MoonChildCrypto/1.0")
        for e in d.entries[:10]:
            if e.get("id", e.get("link")) not in seen:
                return {"id": e.get("id", e.get("link")), "title": e.get("title", ""), "link": e.get("link", ""),
                        "summary": newsmod.strip_html(e.get("summary", ""))[:900]}
        return None

    def calendar_events(self):
        return fixtures.calendar() if self.offline else cal.fetch_high_impact_usd()
