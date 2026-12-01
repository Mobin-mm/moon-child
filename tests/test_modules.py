import json
from engine.context import Context
from engine.modules import REGISTRY
from engine.brain import fallbacks, router
from engine.brain.buckets import BUCKETS
from engine.gate.validator import lint
from engine.config import GLOSSARY
from engine.modules.common import commentary_lint

STATE = {"posted": {}, "pointers": {}, "news_seen": [], "rekt_seen": []}


def test_all_fallback_texts_pass_the_gate():
    for _, key, _ in BUCKETS:
        for z in ("fear", "greed", "neutral"):
            f = {"_btc_bucket": key, "_fng_zone": z}
            for seed in ("a", "b", "c"):
                assert not lint(fallbacks.gm_moon(f, seed), **commentary_lint(max_words=45)), (key, z)
                assert not lint(fallbacks.moonset(f, seed), **commentary_lint(max_words=55)), (key, z)
    for t in ("Up", "Down", "Range"):
        for p in ("near_support", "near_resistance", "middle"):
            for r in ("overbought", "oversold", "neutral"):
                f = {"_trend": t, "_position": p, "_rsi_zone": r}
                assert not lint(fallbacks.the_read(f, "x"), **commentary_lint(max_words=60)), (t, p, r)


def test_every_module_builds_offline_without_llm(monkeypatch):
    monkeypatch.setattr(router, "complete", lambda *a, **k: (_ for _ in ()).throw(router.LLMError("no keys")))
    from engine.modules.common import Skip
    needs_llm_or_data = {"moon_tea", "rekt_files", "receipts", "receipts_monthly"}   # must Skip, never post unchecked text
    for name, build in REGISTRY.items():
        try:
            out = build(Context(offline=True), json.loads(json.dumps(STATE)))
        except Skip:
            assert name in needs_llm_or_data, name
            continue
        assert name not in needs_llm_or_data, name
        html = out.post.to_html()
        assert html and len(html) < 4000
        assert out.meta["fallback"] is True or out.meta.get("card")      # lesson cards come from the seed, not the LLM


def test_bad_llm_output_is_rewritten_then_accepted(monkeypatch):
    replies = iter(["قیمت ۶۷۰۰۰ شد و سود تضمینی هست", "بازار آروم و بی‌حرفه."])
    monkeypatch.setattr(router, "complete", lambda *a, **k: (next(replies), "fake"))
    out = REGISTRY["gm_moon"](Context(offline=True), json.loads(json.dumps(STATE)))
    assert out.meta["rounds"] == 2 and out.meta["fallback"] is False
    assert "بازار آروم و بی‌حرفه." in out.post.to_html()


def test_moon_school_rotates_and_covers_all_lessons(monkeypatch):
    monkeypatch.setattr(router, "complete", lambda *a, **k: (_ for _ in ()).throw(router.LLMError("x")))
    s = json.loads(json.dumps(STATE))
    seen = set()
    for _ in range(25):
        out = REGISTRY["moon_school"](Context(offline=True, mode="live"), s)
        seen.add(out.meta["item"])
        s["pointers"].update(out.state_updates)
    assert len(seen) == 25
