from __future__ import annotations
from engine import jalali
from engine.brain import router
from engine.cards import compose as cards
from engine.data import calendar as cal
from engine.modules.common import Output, Skip, closing, commentary_lint
from engine.render.post import Post
from engine import fmt

TASK = """Write the commentary for 'Orbit', the week-ahead post. 2-3 short sentences, max 45 words.
Say how busy the week is with high-impact macro events and which themes matter (use only the FACTS).
Calm and dry. No digits, no tickers, no predictions about prices, no advice."""

THEMES = [("cpi", "تورم"), ("ppi", "تورم تولیدکننده"), ("fomc", "نرخ بهره"), ("fed", "نرخ بهره"), ("rate", "نرخ بهره"),
          ("payroll", "بازار کار"), ("employment", "بازار کار"), ("unemployment", "بازار کار"), ("gdp", "رشد اقتصادی"),
          ("retail", "مصرف"), ("pmi", "فعالیت اقتصادی")]
DAY_FA = {0: "دوشنبه", 1: "سه‌شنبه", 2: "چهارشنبه", 3: "پنجشنبه", 4: "جمعه", 5: "شنبه", 6: "یکشنبه"}
FB = {"quiet": "هفته نسبتاً خلوته و خبر بزرگ کلان‌اقتصادی کم داریم؛ بازار بیشتر دنبال خبرهای خودش می‌ره.",
      "normal": "هفته چند رویداد مهم کلان‌اقتصادی داره؛ حواست به ساعت اعلام‌ها باشه.",
      "busy": "هفته پرخبریه و رویدادهای کلان‌اقتصادی پشت‌سرهم میان؛ نوسان ناگهانی دور از انتظار نیست."}


def build(ctx, state) -> Output:
    try:
        events = ctx.calendar_events()
    except Exception as e:  # noqa: BLE001
        print(f"[orbit] calendar unavailable: {e}")
        events = []
    events = sorted(events + cal.manual_events(), key=lambda e: e["ts_ms"])
    lo, hi = ctx.now_ms - 3_600_000, ctx.now_ms + 7 * 86_400_000
    events = [e for e in events if lo <= e["ts_ms"] <= hi][:8]
    if not events:
        raise Skip("no calendar data: not claiming a quiet week")

    rows = []
    for e in events:
        d = cal.to_local(e["ts_ms"])
        rows.append((d.strftime("%a"), d.strftime("%H:%M"), e["title"][:28]))
    themes = sorted({fa for e in events for k, fa in THEMES if k in e["title"].lower()})
    busiest = max({cal.to_local(e["ts_ms"]).weekday() for e in events},
                  key=lambda w: sum(cal.to_local(e["ts_ms"]).weekday() == w for e in events))
    level = "quiet" if len(events) <= 2 else "normal" if len(events) <= 5 else "busy"
    facts = {"event_load": {"quiet": "خلوت", "normal": "متوسط", "busy": "پرخبر"}[level],
             "themes": themes or ["متفرقه"], "busiest_day": DAY_FA[busiest]}
    text, meta = router.write_text(TASK, facts, fallback=lambda: FB[level], lint_kwargs=commentary_lint(max_words=45))
    post = (Post().header("🛰️ Orbit | مدار این هفته").text("رویدادهای مهم آمریکا (ساعت به وقت تهران):\n")
            .pre(fmt.table(rows)).text("").text(text).text("").text(closing("morning", ctx.today + "orbit")))
    days: dict = {}
    for e in events:
        d = cal.to_local(e["ts_ms"])
        hot = (not e.get("manual")) and any(k in e["title"].lower() for k, _ in THEMES)
        days.setdefault(d.date(), {"label": jalali.fmt_date(d), "events": []})["events"].append((d.strftime("%H:%M"), e["title"][:34], hot))
    img = cards.make_orbit({"date": jalali.fmt_date(ctx.now, weekday=False), "level": level, "days": list(days.values())})
    caption = (Post().header("🛰️ Orbit | مدار این هفته").text(text).text("").text(closing("morning", ctx.today + "orbit"))) if img else None
    return Output(post, img, meta, caption=caption)
