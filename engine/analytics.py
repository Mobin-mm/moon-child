"""Daily collection (member count, per-post views) + weekly report + self-optimiser.
Bots cannot read channel view counts via the Bot API, so views are read from the public t.me/s/<username>
preview page (public channels only). If that is unavailable the report simply omits view-based stats."""
from __future__ import annotations
import re
import requests
from engine import state as st, publisher
from engine.config import SETTINGS, env
from engine.signals import trade as T, gate
from engine.signals.strategies import NAMES

T_CFG = SETTINGS["tuning"]


def parse_count(s: str) -> int:
    s = s.strip().upper().replace(",", "")
    mult = 1000 if s.endswith("K") else 1_000_000 if s.endswith("M") else 1
    return int(float(s.rstrip("KM")) * mult)


def parse_views(page: str) -> dict[str, int]:
    out = {}
    for m in re.finditer(r'data-post="[^"/]+/(\d+)"(.*?)(?=data-post="|\Z)', page, re.S):
        v = re.search(r'tgme_widget_message_views">([\d.,KM]+)<', m.group(2))
        if v:
            out[m.group(1)] = parse_count(v.group(1))
    return out


def collect(ctx, mode: str) -> dict:
    an = st.load("analytics")
    info = {}
    if ctx.offline:
        info["members"], views = 1234, {"101": 900, "102": 1100}
    else:
        info["members"] = publisher.member_count(env("TELEGRAM_CHANNEL_ID"))
        views = {}
        user = env("TELEGRAM_CHANNEL_USERNAME")
        if user:
            try:
                views = parse_views(requests.get(f"https://t.me/s/{user.lstrip('@')}", timeout=30,
                                                 headers={"User-Agent": "Mozilla/5.0"}).text)
            except Exception as e:  # noqa: BLE001
                print(f"[analytics] views unavailable: {e}")
    an["members"][ctx.today] = info["members"]
    an["views"].update(views)
    an["members"] = dict(sorted(an["members"].items())[-120:])
    an["views"] = dict(sorted(an["views"].items(), key=lambda kv: int(kv[0]))[-600:])
    if mode != "dry":
        st.save(an, "analytics")
    return {**info, "views_seen": len(views)}


def module_view_stats(state: dict, an: dict, now_ts: float, days: int = 14) -> dict[str, dict]:
    per: dict[str, list[int]] = {}
    for rec in state["posted"].values():
        if rec.get("mode") != "live" or not rec.get("ts") or now_ts - rec["ts"] > days * 86400:
            continue
        v = an["views"].get(str(rec.get("message_id")))
        if v is not None:
            per.setdefault(rec["module"], []).append(v)
    return {m: {"avg": sum(v) / len(v), "n": len(v)} for m, v in per.items()}


def optimise(stats: dict, tuning: dict, members: dict) -> tuple[dict, list[str]]:
    """Only ever REDUCES frequency automatically (safe direction) and restores it when performance recovers."""
    actions = []
    allv = [s["avg"] for s in stats.values()]
    overall = sum(allv) / len(allv) if allv else 0
    for m, s in stats.items():
        if m not in T_CFG["reducible"] or s["n"] < T_CFG["min_samples"] or not overall:
            continue
        ratio = s["avg"] / overall
        if ratio < T_CFG["reduce_below_ratio"] and not tuning["reduced"].get(m):
            tuning["reduced"][m] = True
            actions.append(f"{m}: avg views {ratio:.0%} of overall -> now posts every other day")
        elif ratio > T_CFG["restore_above_ratio"] and tuning["reduced"].get(m):
            tuning["reduced"].pop(m)
            actions.append(f"{m}: recovered ({ratio:.0%} of overall) -> back to daily")
    days = sorted(members)
    if len(days) >= 8:
        a, b = members[days[-8]], members[days[-1]]
        drop = 100 * (a - b) / a if a else 0
        if drop >= T_CFG["churn_drop_pct_7d"] and tuning.get("alert_cap") is None:
            tuning["alert_cap"] = T_CFG["churn_alert_cap"]
            actions.append(f"members down {drop:.1f}% in 7 days -> alert cap lowered to {tuning['alert_cap']}/day")
        elif drop < T_CFG["churn_drop_pct_7d"] / 2 and tuning.get("alert_cap") is not None:
            tuning["alert_cap"] = None
            actions.append("member loss recovered -> alert cap restored")
    return tuning, actions


def weekly_report(ctx, mode: str) -> str:
    state, an, sg = st.load("state"), st.load("analytics"), st.load("signals")
    strat, bt, tuning, al = st.load("strategies"), st.load("backtest"), st.load("tuning"), st.load("alerts")
    now_ts = ctx.now.timestamp()
    lines = [f"🌙 Moon Child weekly report · {ctx.today}", ""]

    days = sorted(an["members"])
    if days:
        cur = an["members"][days[-1]]
        d7 = cur - an["members"][days[-8]] if len(days) >= 8 else None
        lines.append(f"👥 Members: {cur}" + (f" ({d7:+d} in 7d)" if d7 is not None else ""))
    stats = module_view_stats(state, an, now_ts)
    if stats:
        lines.append("👁 Avg views (14d): " + ", ".join(f"{m} {s['avg']:.0f}" for m, s in sorted(stats.items())))
    else:
        lines.append("👁 Views: no data (set TELEGRAM_CHANNEL_USERNAME for public channels)")

    live = [r for r in state["posted"].values() if r.get("mode") == "live" and now_ts - r.get("ts", 0) < 7 * 86400]
    if live:
        fb = sum(1 for r in live if r.get("fallback"))
        lines.append(f"🤖 Posts (7d): {len(live)} · template fallback used in {fb} ({100 * fb // len(live)}%)")
    lines.append(f"🚨 Alerts (7d): {sum(1 for v in al['fired'].values() if now_ts - v.get('ts', 0) < 7 * 86400)}")

    lines += ["", "📈 Signals"]
    now_ms = ctx.now_ms
    for n in NAMES:
        status, why = gate.status_of(n, sg["trades"], bt, strat, now_ms)
        paper = T.stats([t for t in sg["trades"] if t["strategy"] == n and t["channel"] != "public"])
        pub = T.stats([t for t in sg["trades"] if t["strategy"] == n and t["channel"] == "public"])
        b = (bt.get("strategies") or {}).get(n)
        lines.append(f"· {n}: {status} ({why}) | backtest {'PASS' if b and b['pass'] else 'not passed' if b else 'not run'} | "
                     f"paper {paper['trades']}t {paper['net_r']:+.1f}R PF {paper['profit_factor']} | "
                     f"public {pub['trades']}t {pub['net_r']:+.1f}R")

    tuning, actions = optimise(stats, tuning, an["members"])
    lines += ["", "⚙️ Optimizer: " + ("; ".join(actions) if actions else "no changes")]
    if mode != "dry":
        st.save(tuning, "tuning")
    return "\n".join(lines)
