from __future__ import annotations
import json
from engine.config import ROOT

DIR = ROOT / "state"
DEFAULTS = {"state": {"posted": {}, "pointers": {}, "news_seen": [], "rekt_seen": []},
            "signals": {"trades": [], "last_scan_t": {}},
            "alerts": {"fired": {}, "calendar": {}},
            "analytics": {"members": {}, "views": {}},
            "tuning": {"reduced": {}, "alert_cap": None},
            "strategies": {}, "backtest": {}}


def load(name: str = "state") -> dict:
    p = DIR / f"{name}.json"
    s = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    for k, v in json.loads(json.dumps(DEFAULTS.get(name, {}))).items():
        s.setdefault(k, v)
    return s


def save(s: dict, name: str = "state") -> None:
    if name == "state":
        keys = sorted(s["posted"])[-300:]
        s["posted"] = {k: s["posted"][k] for k in keys}
        s["news_seen"] = s["news_seen"][-300:]
        s["rekt_seen"] = s["rekt_seen"][-100:]
    DIR.mkdir(parents=True, exist_ok=True)
    (DIR / f"{name}.json").write_text(json.dumps(s, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
