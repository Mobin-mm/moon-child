"""Live signal orchestrator, designed to be idempotent: it runs every ~15 min from GitHub Actions,
tracks open trades, and generates new signals only when a new closed 4H candle exists."""
from __future__ import annotations
from engine import state as st, publisher, indicators
from engine.config import SETTINGS, COINS, env
from engine.cards import compose as cards
from engine.signals import strategies as S, trade as T, gate, render

SG = SETTINGS["signals"]
COST = SG["fee_pct"] + SG["slippage_pct"]
H = 3_600_000
BAR_MS = 4 * H


def _targets(mode: str, status: str):
    admin, chan = env("TELEGRAM_ADMIN_CHAT_ID"), env("TELEGRAM_CHANNEL_ID")
    if status == "public" and mode == "live":
        return "public", chan
    if status == "public":
        return "review", admin
    return "paper", admin


def _admin(mode: str, text: str) -> None:
    if mode == "dry":
        print(f"[admin] {text}")
    elif env("TELEGRAM_ADMIN_CHAT_ID"):
        publisher.alert_admin(text)


def _final_event(tr: dict, ev: str) -> str:
    return "tp1_then_stop" if ev == "stop" and tr["outcome"] == "tp1_then_stop" else ev


def _notify_events(tr: dict, events: list[str], mode: str, now=None) -> None:
    if not events:
        return
    if mode == "dry":
        print(f"[signals] {tr['sym']} {tr['strategy']} events={events} status={tr['status']} outcome={tr['outcome']}")
        return
    if tr["channel"] == "paper":
        if SG["notify_admin_paper"] and tr["status"] == "closed":
            publisher.send_plain(env("TELEGRAM_ADMIN_CHAT_ID"),
                                 f"📝 PAPER closed · {tr['strategy']} {tr['sym']} · {tr['outcome']} · {tr['net_r']:+.2f}R")
        return
    if not (tr.get("chat") and tr.get("message_id")):
        return
    if tr.get("has_photo"):
        img = cards.make_setup(tr, now)
        if img:
            publisher.edit_photo(tr["chat"], tr["message_id"], render.setup_caption(tr), img)
        else:
            publisher.edit_caption(tr["chat"], tr["message_id"], render.setup_caption(tr))
    else:
        publisher.edit(tr["chat"], tr["message_id"], render.setup_post(tr))
    for ev in events:
        publisher.reply(tr["chat"], tr["message_id"], render.event_post(tr, ev))


def _track(ctx, tr: dict, now_ms: int, mode: str, sm: dict) -> None:
    events: list[str] = []
    for c in ctx.candles(tr["inst"], "1H", 300):
        events += T.step(tr, c, COST)
        if tr["status"] == "closed":
            break
    if tr["status"] != "closed" and now_ms - tr["created_t"] >= SG["expiry_hours"] * H:
        last = ctx.candles(tr["inst"], "1H", 5)[-1]
        T.expire(tr, last["c"], last["t"], COST)
        events.append("expired")
    events = [_final_event(tr, e) for e in events]
    if events:
        sm["events"].append({"id": tr["id"], "sym": tr["sym"], "events": events})
        _notify_events(tr, events, mode, ctx.now)


def run(ctx, mode: str, blackouts: list[tuple[int, int]]) -> dict:
    sg, strat, bt = st.load("signals"), st.load("strategies"), st.load("backtest")
    trades, now = sg["trades"], ctx.now_ms
    sm = {"events": [], "new": [], "rejected": [], "errors": []}

    for tr in [t for t in trades if t["status"] != "closed"]:
        try:
            _track(ctx, tr, now, mode, sm)
        except Exception as e:  # noqa: BLE001
            sm["errors"].append(f"track {tr['id']}: {e}")

    for name in S.NAMES:
        why = gate.should_auto_disable(name, trades)
        if why and not strat.get(name, {}).get("disabled_at"):
            strat[name] = {"disabled_at": now, "reason": why}
            _admin(mode, f"🛑 Strategy '{name}' auto-disabled: {why}. Delete its entry in state/strategies.json to re-enable.")

    closed = [t for t in trades if t["status"] == "closed"]
    circ = gate.circuit_until(closed, now)
    if circ > now and strat.get("_circuit_notified_until") != circ:
        strat["_circuit_notified_until"] = circ
        _admin(mode, "⏸ Circuit breaker: new signals paused for 24h after a losing streak / bad day.")
    statuses = {n: gate.status_of(n, trades, bt, strat, now) for n in S.NAMES}
    strat["_status"] = {n: {"status": s, "reason": r} for n, (s, r) in statuses.items()}

    for sym in SG["coins"]:
        try:
            candles = ctx.candles(COINS[sym]["okx"], SG["bar"], 300)
            if len(candles) < 120 or candles[-1]["t"] <= sg["last_scan_t"].get(sym, 0):
                continue
            P = S.prepare(candles)
            i = P["n"] - 1
            a = indicators.analyze(candles)
            sg.setdefault("levels", {})[sym] = {"price": a["price"], "trend": a["trend"], "rsi": round(a["rsi"], 1),
                                                "supports": a["supports"], "resistances": a["resistances"],
                                                "updated": now}
            for name in S.NAMES:
                status, _ = statuses[name]
                if status in ("off", "disabled"):
                    continue
                sig = S.evaluate(P, i, name)
                if not sig:
                    continue
                ok, why = gate.check(sig, sym, open_trades=trades, closed=closed, now_ms=now, candle_t=candles[-1]["t"],
                                     bar_ms=BAR_MS, blackouts=blackouts, price_now=ctx.spot(COINS[sym]["okx"]))
                if not ok:
                    sm["rejected"].append(f"{sym} {name}: {why}")
                    continue
                channel, chat = _targets(mode, status)
                tr = T.new_trade(sig, sym, COINS[sym]["okx"], SG["bar"], candles[-1]["t"], BAR_MS, channel)
                tr["reason"] = (render.reason_text(sig, name)[0] if channel != "paper" else render.REASON_FA[sig["reason_key"]])
                tr["chat"] = chat
                sm["new"].append({"id": tr["id"], "sym": sym, "strategy": name, "channel": channel})
                if mode == "dry":
                    print(render.setup_post(tr).to_plain())
                else:
                    trades.append(tr)
                    if channel == "paper":
                        if SG["notify_admin_paper"]:
                            publisher.send_plain(chat, f"📝 PAPER signal · {name} {sym} · entry {tr['entry']:.2f} stop {tr['stop']:.2f} "
                                                       f"tp1 {tr['tp1']:.2f} tp2 {tr['tp2']:.2f}")
                    else:
                        img = cards.make_setup(tr, ctx.now)
                        if img:
                            tr["message_id"] = publisher.send(render.setup_caption(tr), img, chat)
                            tr["has_photo"] = True
                        else:
                            tr["message_id"] = publisher.send(render.setup_post(tr), None, chat)
                break                                              # one signal per coin per candle
            sg["last_scan_t"][sym] = candles[-1]["t"]
        except Exception as e:  # noqa: BLE001
            sm["errors"].append(f"scan {sym}: {e}")

    sm["public"] = build_public(sg, now)
    if mode != "dry":
        sg["trades"] = trades[-400:]
        st.save(sg, "signals")
        st.save(strat, "strategies")
        st.save(sm["public"], "public")
    return sm


def build_public(sg: dict, now_ms: int) -> dict:
    trades = sg["trades"]
    pub = [t for t in trades if t["channel"] == "public"]
    recent = [t for t in pub if t["status"] == "closed" and t["closed_t"] and t["closed_t"] > now_ms - 30 * 24 * H]
    return {"updated": now_ms, "levels": sg.get("levels", {}),
            "open": [{k: t[k] for k in ("id", "sym", "strategy", "entry", "stop", "tp1", "tp2", "status")}
                     for t in pub if t["status"] != "closed"],
            "stats_30d": T.stats(recent)}
