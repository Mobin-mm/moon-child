from __future__ import annotations
from engine import state as st, fmt, jalali
from engine.cards import compose as cards
from engine.brain import router
from engine.signals import trade as T
from engine.render.post import Post
from engine.modules.common import Output, Skip, closing, commentary_lint

TASK = """Write ONE short, honest Persian comment (max 28 words) on the signal results below, for the 'Receipts' post.
Be matter-of-fact: if the result is negative say so plainly; if positive do not boast and remind that past results
do not guarantee anything. No digits, no tickers, no excuses, no hype."""
FB = {"pos": "این بازه مثبت بسته شد؛ ولی نتیجه‌ی خوب گذشته، تضمین آینده نیست.",
      "neg": "این بازه منفی بود و همین‌جا ثبت می‌شه. مدیریت ریسک یعنی باختن بدون خراب شدن.",
      "zero": "این بازه تقریباً صفر بسته شد؛ نه چیزی بردیم نه چیزی باختیم."}
H = 3_600_000


def _window(ctx, state, days: int, title: str) -> Output:
    sg = st.load("signals")
    pub = [t for t in sg["trades"] if t["channel"] == "public"]
    win = [t for t in pub if t["status"] == "closed" and t["closed_t"] and t["closed_t"] > ctx.now_ms - days * 24 * H]
    if not win:
        raise Skip("no closed public signals in this window")
    s, allt = T.stats(win), T.stats(pub)
    res = "pos" if s["net_r"] > 0.25 else "neg" if s["net_r"] < -0.25 else "zero"
    text, meta = router.write_text(
        TASK, {"result": {"pos": "مثبت", "neg": "منفی", "zero": "تقریباً صفر"}[res],
               "open_now": sum(t["status"] != "closed" for t in pub)},
        fallback=lambda: FB[res], lint_kwargs=commentary_lint(max_words=30), temperature=0.5)
    rows = [("Signals", s["trades"]), ("Wins", s["wins"]), ("Losses", s["losses"]),
            ("Win rate", f"{s['win_rate']:.0f}%"), ("Net R", f"{s['net_r']:+.2f}R")]
    rows_all = [("Signals", allt["trades"]), ("Win rate", f"{allt['win_rate']:.0f}%"), ("Net R", f"{allt['net_r']:+.2f}R"),
                ("Max DD", f"{allt['max_drawdown_r']:.1f}R")]
    post = (Post().header(title).pre(fmt.table(rows)).text("")
            .text("همه‌ی اعداد بعد از کارمزد و لغزش حساب شدن؛ بُردها و باخت‌ها، همه شفاف.\n").text("📊 از ابتدا تا الان:")
            .pre(fmt.table(rows_all)).text("").text(text).text("").text(closing("morning", ctx.today + "rc")))
    outcome = {"tp2": "TP2", "stop": "Stopped", "tp1_then_stop": "TP1 + BE", "expired": "Expired"}
    recent = sorted([t for t in pub if t["status"] == "closed" and t["closed_t"]], key=lambda t: -t["closed_t"])[:5]
    img = cards.make_receipts({"date": jalali.fmt_date(ctx.now, weekday=False),
                               "title_fa": jalali.fa_digits(title.split("| ", 1)[-1]) if "| " in title else title,
                               "stats": s, "all": allt,
                               "recent": [{"sym": t["sym"], "strategy": t["strategy"], "net_r": t["net_r"],
                                           "outcome": outcome.get(t["outcome"], t["outcome"])} for t in recent]})
    caption = (Post().header(title).text("همه‌ی اعداد بعد از کارمزد و لغزش حساب شدن؛ بُردها و باخت‌ها، همه شفاف.\n")
               .text(text).text("").text(closing("morning", ctx.today + "rc"))) if img else None
    return Output(post, img, meta, caption=caption)


def build_weekly(ctx, state) -> Output:
    return _window(ctx, state, 7, f"🧾 Receipts | هفته‌ی {ctx.now.isocalendar()[1]}")


def build_monthly(ctx, state) -> Output:
    return _window(ctx, state, 31, "🧾 Receipts | گزارش ماه")
