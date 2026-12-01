#!/usr/bin/env python3
"""Moon Child Crypto engine entry point.

  python run.py gm_moon --offline            # dry run with sample data
  MODE=review python run.py the_read         # draft goes to the ADMIN chat with Publish/Skip buttons
  MODE=live   python run.py moonset          # posts to the channel

Content modules: gm_moon moon_school the_read moonset moon_tea chart_crush orbit red_flag rekt_files receipts receipts_monthly
Jobs:            scan (signals + alerts)  analytics  weekly_report  backtest
Modes: dry (print only) | review (admin chat) | live (channel).   Kill switch: PAUSED=true.
"""
from __future__ import annotations
import argparse
import sys
import time
from engine import state as st, publisher
from engine.config import env
from engine.context import Context
from engine.jobs import JOBS
from engine.modules import REGISTRY, SLOTS
from engine.modules.common import Skip

BUTTONS = [[{"text": "✅ Publish to channel", "callback_data": "pub"}, {"text": "❌ Skip", "callback_data": "skip"}]]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("module", choices=sorted([*REGISTRY, *JOBS]))
    ap.add_argument("--mode", choices=["dry", "review", "live"], default=env("MODE", "dry"))
    ap.add_argument("--offline", action="store_true", help="use built-in sample data")
    ap.add_argument("--force", action="store_true", help="ignore the already-posted check")
    args = ap.parse_args()

    if (env("PAUSED", "") or "").lower() in ("1", "true", "yes"):
        print("PAUSED: kill switch is on, nothing posted.")
        return 0

    ctx = Context(offline=args.offline, mode=args.mode)

    if args.module in JOBS:
        out = JOBS[args.module](ctx, args.mode)
        print(f"[run] job {args.module} done")
        return 0

    s = st.load("state")
    tuning = st.load("tuning")
    if tuning["reduced"].get(args.module) and ctx.now.toordinal() % 2 == 1 and not args.force:
        print(f"[run] {args.module} is on reduced frequency (optimizer): skipping today.")
        return 0

    slot = SLOTS[args.module](ctx) if args.module in SLOTS else ""
    key = f"{args.mode}:{args.module}:{ctx.today}{':' + slot if slot else ''}"
    if args.mode != "dry" and key in s["posted"] and not args.force:
        print(f"Already posted ({key}), skipping.")
        return 0

    try:
        out = REGISTRY[args.module](ctx, s)
    except Skip as e:
        print(f"[run] {args.module} skipped: {e}")
        return 0
    print(f"[run] {args.module} built. meta={out.meta}")

    if args.mode == "dry":
        print("\n" + (out.caption or out.post).to_plain() + "\n")
        print(f"[image card] {out.image}" if out.image else "[no image: text-only post]")
        return 0

    if args.mode == "live":
        chat, buttons = env("TELEGRAM_CHANNEL_ID"), None
    else:
        chat, buttons = env("TELEGRAM_ADMIN_CHAT_ID"), BUTTONS
        if chat:
            publisher.send_plain(chat, f"🧪 REVIEW · {args.module}: tap Publish to post it to the channel, or Skip.")
    if not chat:
        raise RuntimeError("target chat id is not set (TELEGRAM_CHANNEL_ID / TELEGRAM_ADMIN_CHAT_ID)")

    msg_id = publisher.send((out.caption if (out.image and out.caption) else out.post), out.image, chat, buttons)
    s["posted"][key] = {"module": args.module, "mode": args.mode, "ts": time.time(), "message_id": msg_id,
                        "provider": out.meta.get("provider"), "fallback": out.meta.get("fallback", False)}
    s["pointers"].update(out.state_updates)
    st.save(s)
    print(f"[run] sent, message_id={msg_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
