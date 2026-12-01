from __future__ import annotations
from engine import fmt
from engine.config import COINS
from engine.brain import router
from engine.modules.common import commentary_lint
from engine.render.post import Post
from engine.signals import trade as T
from engine.signals.strategies import CFG

REASON_FA = {
    "trend_reclaim": "روند صعودیه و قیمت بعد از یه عقب‌نشینی کوتاه، دوباره بالای میانگین متحرک برگشته.",
    "range_breakout": "قیمت با حجم بالا سقف چند روز اخیر رو شکسته و روند بزرگ‌تر هم صعودیه.",
    "band_bounce": "بازار توی محدوده‌ست و قیمت بعد از افت به کف باند، دوباره برگشته داخل محدوده.",
}
TASK = """Write ONE sentence (max 22 words) saying why this trade setup exists, as the line after 'چرا این ستاپ:'.
Use only the FACTS. Calm, precise, no hype, no digits, no tickers, no promise of profit, no urgency."""

STATUS = {"tp1": "✅ TP1 hit, stop moved to entry", "tp2": "🎯 TP2 hit", "stop": "❌ Stopped out",
          "tp1_then_stop": "✅ TP1 hit, then stopped at entry", "expired": "⏳ Expired"}


def reason_text(sig_or_trade: dict, strategy: str) -> tuple[str, dict]:
    fb = REASON_FA[sig_or_trade["reason_key"]]
    facts = {"strategy": CFG[strategy]["name_fa"], "what_happened": fb}
    return router.write_text(TASK, facts, fallback=lambda: fb, lint_kwargs=commentary_lint(max_words=28), temperature=0.5)


def setup_post(tr: dict) -> Post:
    e, risk = tr["entry"], tr["risk"]
    rr1, rr2 = (tr["tp1"] - e) / risk, (tr["tp2"] - e) / risk
    rows = [("Direction", "LONG (spot)"), ("Entry", fmt.price(e)),
            ("Stop", f"{fmt.price(tr['stop'])}   ({fmt.pct(-100 * risk / e)})"),
            ("TP1", f"{fmt.price(tr['tp1'])}   ({fmt.pct(100 * (tr['tp1'] - e) / e)})"),
            ("TP2", f"{fmt.price(tr['tp2'])}   ({fmt.pct(100 * (tr['tp2'] - e) / e)})"),
            ("R:R", f"1:{rr1:.1f} / 1:{rr2:.1f}"), ("Timeframe", tr["bar"]), ("Setup", tr["strategy"])]
    if tr["status"] == "tp1":
        rows.append(("Status", STATUS["tp1"]))
    elif tr["status"] == "closed":
        rows.append(("Status", f"{STATUS[tr['outcome']]} ({tr['net_r']:+.2f}R)"))
    name = COINS[tr["sym"]]["name_fa"]
    return (Post().header(f"🎯 Moon Setup | {name}")
            .pre(fmt.table(rows)).text("")
            .text("📌 چرا این ستاپ: " + tr["reason"])
            .text("🛡 ریسک پیشنهادی: ۰٫۵ تا ۱ درصد سرمایه")
            .text("❌ اگه قیمت به حد ضرر برسه، این ستاپ باطله").text("")
            .text("مشاوره مالی نیست. ضرر هم بخشی از معامله است"))


def event_post(tr: dict, event: str) -> Post:
    name = COINS[tr["sym"]]["name_fa"]
    line = {"tp1": f"✅ هدف اول {name} خورد. حد ضرر رفت روی نقطه‌ی ورود.",
            "tp2": f"🎯 هدف دوم {name} هم خورد.",
            "stop": f"❌ حد ضرر {name} خورد. ضرر بخشی از معامله‌ست و همین‌جا ثبت می‌شه.",
            "tp1_then_stop": f"✅ {name}: هدف اول خورد و بعدش روی نقطه‌ی ورود بسته شد.",
            "expired": f"⏳ ستاپ {name} منقضی شد و بسته شد."}[event]
    p = Post().text(line)
    if event != "tp1" and tr["status"] == "closed":
        p.pre(f"Result   {tr['net_r']:+.2f}R (after fees)")
    return p


def setup_caption(tr: dict) -> Post:
    """Short caption for the Moon Setup image card (the card carries the price ladder and status)."""
    from engine.cards.compose import STATUS_STYLE
    name = COINS[tr["sym"]]["name_fa"]
    state = "open"
    if tr["status"] == "tp1":
        state = "tp1"
    elif tr["status"] == "closed":
        state = tr["outcome"]
    p = (Post().header(f"🎯 Moon Setup | {name}").text("📌 چرا این ستاپ: " + tr["reason"])
         .text("🛡 ریسک پیشنهادی: ۰٫۵ تا ۱ درصد سرمایه"))
    if state != "open":
        label = STATUS_STYLE[state][0]
        p.text(f"وضعیت: {label}" + (f" ({tr['net_r']:+.2f}R)" if tr["status"] == "closed" else ""))
    return p.text("").text("مشاوره مالی نیست. ضرر هم بخشی از معامله است")
