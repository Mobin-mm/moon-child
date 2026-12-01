"""Non-content jobs: scan (signals + alerts), analytics, weekly report, backtest."""
from __future__ import annotations
import json
import time
from engine import state as st, publisher, alerts, analytics
from engine.cards import compose as cards
from engine.config import SETTINGS, env
from engine.signals import engine as sig_engine, backtest as bt

H = 3_600_000


def _dest(mode: str):
    return env("TELEGRAM_CHANNEL_ID") if mode == "live" else env("TELEGRAM_ADMIN_CHAT_ID")


def scan(ctx, mode: str) -> dict:
    al = st.load("alerts")
    cal = alerts.get_calendar(ctx, al)
    sm = sig_engine.run(ctx, mode, alerts.blackout_windows(cal))
    now = time.time()
    tuning = st.load("tuning")
    cap = tuning.get("alert_cap") or SETTINGS["alerts"]["max_per_day"]
    fired = al["fired"]
    for k in [k for k, v in fired.items() if now - v["ts"] > 3 * 86400]:
        fired.pop(k)
    sent = []
    for ev in alerts.detect(ctx, al):
        cd = SETTINGS["alerts"]["cooldown_hours"][ev["kind"]] * 3600
        if ev["key"] in fired and now - fired[ev["key"]]["ts"] < cd:
            continue
        today_n = sum(1 for v in fired.values() if not v["exempt"] and now - v["ts"] < 86400)
        if not ev["exempt"] and today_n >= cap:
            print(f"[scan] daily alert cap reached, dropping {ev['key']}")
            continue
        img = cards.make_alert(ev["card"]) if ev.get("card") else None
        if mode == "dry":
            print((ev["caption"] if img else ev["post"]).to_plain(), f"\n[image card] {img}" if img else "")
        else:
            publisher.send(ev["caption"] if img else ev["post"], img, _dest(mode))
            fired[ev["key"]] = {"ts": now, "exempt": ev["exempt"]}
        sent.append(ev["key"])
    if mode != "dry":
        st.save(al, "alerts")
    sm["alerts_sent"] = sent
    if sm["errors"]:
        print(f"[scan] errors: {sm['errors']}")
        if mode != "dry":
            publisher.alert_admin("⚠️ scan errors: " + "; ".join(sm["errors"])[:900])
    return sm


def run_analytics(ctx, mode: str) -> dict:
    return analytics.collect(ctx, mode)


def weekly_report(ctx, mode: str) -> str:
    text = analytics.weekly_report(ctx, mode)
    if mode == "dry":
        print(text)
    else:
        publisher.send_plain(env("TELEGRAM_ADMIN_CHAT_ID"), text)
    return text


def backtest(ctx, mode: str) -> dict:
    years = float(env("BACKTEST_YEARS", "3"))
    res = bt.main(ctx, years)
    lines = [f"🧪 Backtest {years:g}y · fees+slippage {res.get('cost_pct_per_side', 0):.2f}%/side · out-of-sample = last 30%"]
    for n, r in res["strategies"].items():
        o = r["out_of_sample"]
        lines.append(f"· {n}: OOS {o['trades']}t, win {o['win_rate']}%, PF {o['profit_factor']}, exp {o['expectancy_r']:+.2f}R, "
                     f"maxDD {o['max_drawdown_r']}R → {'PASS' if r['pass'] else 'FAIL'}")
    text = "\n".join(lines)
    if mode == "dry":
        print(text)
    else:
        st.save(res, "backtest")
        publisher.send_plain(env("TELEGRAM_ADMIN_CHAT_ID"), text)
    return res


JOBS = {"scan": scan, "analytics": run_analytics, "weekly_report": weekly_report, "backtest": backtest}
