"""Seed-based cards (Moon School, Red Flag): hand-written fact seeds. The designed image card carries the lesson
(seed text, always accurate, no LLM needed). If cards are unavailable the LLM-rephrased/seed text post is used."""
from __future__ import annotations
import yaml
from engine import jalali
from engine.config import ROOT, GLOSSARY
from engine.brain import router
from engine.cards import compose as cards
from engine.gate.validator import numbers_in, LATIN_WORD_RE
from engine.render.post import Post
from engine.modules.common import Output, closing


def build_seeded(ctx, state, *, file, ptr, header, term_label, task, last_key, last_label, seed_suffix, max_words=95,
                 segment="", tag="", accent=None, example_label="مثال", card_name="lesson"):
    items = yaml.safe_load((ROOT / file).read_text(encoding="utf-8"))
    ptr_key = f"{ptr}:{ctx.mode}"
    idx = state["pointers"].get(ptr_key, 0) % len(items)
    it = items[idx]
    close_line = closing("morning", ctx.today + ptr)

    img = cards.make_lesson({"segment": segment, "tag": tag, "date": jalali.fmt_date(ctx.now), "accent": accent or cards.C["gold"],
                             "title": it["title"], "term": it["term"], "points": it["points"], "example": it.get("example", ""),
                             "example_label": example_label, "last_label": last_label.split(" ", 1)[-1].rstrip(":"),
                             "last_text": it[last_key]}, card_name)
    if img:
        caption = Post().header(f"{header} | {it['title']}").text(close_line)
        return Output(caption, img, {"item": it["id"], "provider": None, "fallback": False, "card": True},
                      {ptr_key: idx + 1}, caption=caption)

    seed_text = " ".join([it["title"], it["term"], *it["points"], it.get("example", ""), it[last_key]])
    allowed_latin = set(LATIN_WORD_RE.findall(it["term"])) | set(GLOSSARY["slang_allowed"])
    facts = {"title": it["title"], "term": it["term"], "points": it["points"],
             "example": it.get("example", ""), last_key: it[last_key]}

    def fallback():
        lines = list(it["points"])
        if it.get("example"):
            lines += ["", "💡 مثال: " + it["example"]]
        return "\n".join(lines + ["", f"{last_label} " + it[last_key]])

    text, meta = router.write_text(
        task, facts, fallback=fallback, temperature=0.6,
        lint_kwargs=dict(allowed_numbers=numbers_in(seed_text), allowed_latin=allowed_latin, max_latin=3,
                         max_words=max_words, max_emoji=3, strict_latin_position=False))
    meta["item"] = it["id"]
    post = (Post().header(f"{header} | {it['title']}").pre(f"{term_label}   {it['term']}").text("")
            .text(text).text("").text(close_line))
    return Output(post, None, meta, {ptr_key: idx + 1})
