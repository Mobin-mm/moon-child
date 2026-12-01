from __future__ import annotations
from urllib.parse import urlparse
from engine import jalali
from engine.brain import router
from engine.cards import compose as cards
from engine.gate.validator import numbers_in
from engine.render.post import Post
from engine.modules.common import Output, Skip, closing

TASK = """Write a short Persian post-mortem of this security incident in exactly 3 short lines:
(1) what happened, (2) what went wrong technically or operationally, (3) a line starting with 'درس:' with the lesson.
At most 65 words. Use only the INCIDENT data. Write every name and brand in Persian script, never English letters.
Digits only if present in the data. No blame on named individuals, no speculation beyond the data, no advice to buy or sell."""


def build(ctx, state) -> Output:
    item = ctx.rekt_item(state["rekt_seen"])
    if not item:
        raise Skip("no unseen incident")
    src = item["title"] + " " + item["summary"]
    text, meta = router.write_text(
        TASK, {"incident_title": item["title"], "details": item["summary"]}, fallback=lambda: None,
        lint_kwargs=dict(allowed_numbers=numbers_in(src), allowed_latin=set(), max_latin=0, max_words=70,
                         max_emoji=1, strict_latin_position=False), temperature=0.4)
    if not text or meta.get("fallback"):
        raise Skip("incident text did not pass the quality gate (not posting unchecked text)")
    state["rekt_seen"].append(item["id"])
    post = (Post().header("🕯️ Rekt Files | پرونده‌ی جدید").text("پرونده‌ی امروز:\n").text(text).text("")
            .pre(f"Source   {item['link']}").text("").text(closing("morning", ctx.today + "rekt")))
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    lesson = None
    for i, l in enumerate(lines):
        if l.startswith("درس"):
            lesson = l.split(":", 1)[-1].strip() or None
            lines.pop(i)
            break
    if lesson is None and len(lines) >= 3:
        lesson = lines.pop()
    domain = urlparse(item["link"]).netloc or "rekt.news"
    img = cards.make_rekt({"date": jalali.fmt_date(ctx.now), "source": domain, "lines": lines[:2], "lesson": lesson})
    caption = (Post().header("🕯️ Rekt Files | پرونده‌ی جدید").pre(f"Source   {item['link']}").text("")
               .text(closing("morning", ctx.today + "rekt"))) if img else None
    return Output(post, img, meta, caption=caption)
