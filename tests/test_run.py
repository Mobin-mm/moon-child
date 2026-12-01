import json
import sys
from engine import state as st


def run(monkeypatch, *argv):
    import run as runner
    monkeypatch.setattr(sys, "argv", ["run.py", *argv])
    return runner.main()


def test_review_goes_to_admin_with_buttons_and_is_idempotent(tmp_state, no_llm, tg, monkeypatch):
    assert run(monkeypatch, "gm_moon", "--offline", "--mode", "review") == 0
    assert tg[0][0] == "sendMessage" and "REVIEW" in tg[0][1]["text"]
    assert tg[1][1]["chat_id"] == "admin" and "inline_keyboard" in tg[1][1]["reply_markup"]
    run(monkeypatch, "gm_moon", "--offline", "--mode", "review")          # skipped
    assert len(tg) == 2
    run(monkeypatch, "gm_moon", "--offline", "--mode", "review", "--force")
    assert len(tg) == 4


def test_live_goes_to_channel_with_photo_for_the_read(tmp_state, no_llm, tg, monkeypatch):
    run(monkeypatch, "the_read", "--offline", "--mode", "live")
    assert tg[0][0] == "sendPhoto" and tg[0][1]["chat_id"] == "@chan" and "reply_markup" not in tg[0][1]
    s = st.load("state")
    rec = next(v for k, v in s["posted"].items() if k.startswith("live:the_read"))
    assert rec["module"] == "the_read" and rec["fallback"] is True


def test_school_pointer_is_per_mode(tmp_state, no_llm, tg, monkeypatch):
    run(monkeypatch, "moon_school", "--offline", "--mode", "review", "--force")
    assert st.load("state")["pointers"] == {"school_next:review": 1}


def test_kill_switch(tmp_state, tg, monkeypatch):
    monkeypatch.setenv("PAUSED", "true")
    assert run(monkeypatch, "gm_moon", "--offline", "--mode", "live") == 0
    assert tg == []


def test_skip_is_not_an_error_and_posts_nothing(tmp_state, no_llm, tg, monkeypatch):
    assert run(monkeypatch, "moon_tea", "--offline", "--mode", "live") == 0     # no LLM -> no news post
    assert tg == []


def test_optimizer_reduction_skips_alternate_days(tmp_state, no_llm, tg, monkeypatch):
    import datetime
    from engine.context import Context
    odd = Context(offline=True).now.toordinal() % 2 == 1
    st.save({"reduced": {"moon_school": True}, "alert_cap": None}, "tuning")
    run(monkeypatch, "moon_school", "--offline", "--mode", "live")
    assert (tg == []) == odd


def test_moon_tea_slots_allow_two_posts_per_day(tmp_state, tg, monkeypatch):
    from engine.brain import router
    monkeypatch.setattr(router, "complete", lambda *a, **k: ("یه خبر مهم از بازار منتشر شد.", "fake"))
    run(monkeypatch, "moon_tea", "--offline", "--mode", "live")
    assert any(c[0] in ("sendMessage", "sendPhoto") for c in tg)
    keys = [k for k in st.load("state")["posted"] if "moon_tea" in k]
    assert len(keys) == 1 and keys[0].endswith((":am", ":pm"))
