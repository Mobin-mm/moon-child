from __future__ import annotations
from engine import jalali
from engine.brain import router
from engine.cards import compose as cards
from engine.data import news as N
from engine.gate.validator import numbers_in
from engine.render.post import Post
from engine.modules.common import Output, Skip, closing

TASK = """Write ONE Persian sentence (max 26 words) summarising this multi-source news story for a crypto audience.
Use only the HEADLINES/SUMMARY. Write every name, brand and token in Persian script (e.g. بایننس، بلک‌راک، اتریوم);
never use English letters. Digits are allowed only if they appear in the headlines. No hype, no predictions,
no advice to buy or sell, no urgency."""


def build(ctx, state) -> Output:
    clusters = N.confirmed(N.cluster(ctx.news_items()))
    fresh = [c for c in clusters if c["key"] not in state["news_seen"]]
    lines, rows, used, meta_all, stories = [], [], [], [], []
    for c in fresh:
        if len(lines) == 3:
            break
        src_text = " ".join(c["headlines"]) + " " + c["summary"]
        text, meta = router.write_text(
            TASK, {"headlines": c["headlines"], "summary": c["summary"], "outlets_reporting": c["n_sources"]},
            fallback=lambda: None,
            lint_kwargs=dict(allowed_numbers=numbers_in(src_text), allowed_latin=set(), max_latin=0, max_words=30,
                             max_emoji=0, strict_latin_position=False), temperature=0.4)
        if not text or meta.get("fallback"):
            continue                                             # no unchecked / untranslated news, ever
        lines.append("• " + text)
        stories.append({"text": text, "sources": c["sources"]})
        rows.append(f"{len(lines)}  " + ", ".join(c["sources"]))
        used.append(c["key"]); meta_all.append(meta)
    if not lines:
        raise Skip("no confirmed, fresh, gate-passing news")
    state["news_seen"].extend(used)
    post = (Post().header("☕ Moon Tea | خبرهای تأییدشده").text("هر خبر حداقل توسط دو منبع مستقل گزارش شده.\n")
            .text("\n\n".join(lines)).text("").pre("Sources\n" + "\n".join(rows)).text("")
            .text(closing("morning", ctx.today + "tea")))
    meta = {"provider": meta_all[0]["provider"], "fallback": False, "stories": len(lines)}
    img = cards.make_tea({"date": jalali.fmt_date(ctx.now), "stories": stories})
    caption = (Post().header("☕ Moon Tea | خبرهای تأییدشده").text("هر خبر حداقل توسط دو منبع مستقل گزارش شده.\n")
               .text(closing("morning", ctx.today + "tea"))) if img else None
    return Output(post, img, meta, caption=caption)
