"""Macro calendar: unofficial free weekly JSON (faireconomy/ForexFactory format) + manual events.yaml."""
from __future__ import annotations
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import yaml
from engine.config import ROOT, SETTINGS
from engine.data.http import get_json


def fetch_high_impact_usd() -> list[dict]:
    """-> [{ts_ms, title, impact}] for USD high-impact events this week."""
    data = get_json(SETTINGS["calendar_url"])
    out = []
    for e in data:
        if e.get("country") == "USD" and str(e.get("impact", "")).lower() == "high":
            dt = datetime.fromisoformat(e["date"]).astimezone(timezone.utc)
            out.append({"ts_ms": int(dt.timestamp() * 1000), "title": e.get("title", "").strip()})
    return sorted(out, key=lambda x: x["ts_ms"])


def manual_events() -> list[dict]:
    raw = yaml.safe_load((ROOT / "config/events.yaml").read_text(encoding="utf-8")) or []
    out = []
    for e in raw:
        dt = datetime.fromisoformat(str(e["date"])).replace(tzinfo=timezone.utc) if "T" not in str(e["date"]) \
            else datetime.fromisoformat(str(e["date"]).replace("Z", "+00:00"))
        out.append({"ts_ms": int(dt.timestamp() * 1000), "title": e["title"], "manual": True})
    return out


def manual_blackouts() -> list[tuple[int, int]]:
    raw = yaml.safe_load((ROOT / "config/blackout.yaml").read_text(encoding="utf-8")) or []
    f = lambda s: int(datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp() * 1000)
    return [(f(b["start"]), f(b["end"])) for b in raw]


def to_local(ts_ms: int) -> datetime:
    return datetime.fromtimestamp(ts_ms / 1000, tz=ZoneInfo(SETTINGS["timezone"]))
