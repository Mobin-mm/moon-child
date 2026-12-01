from engine.gate.bidi import fix_bidi, RLM
from engine.gate.validator import lint
from engine.config import GLOSSARY

SLANG = set(GLOSSARY["slang_allowed"])


def test_bidi_forces_rtl_and_wraps_latin():
    out = fix_bidi("بازار امروز کامل rekt.")
    assert out.startswith(RLM)
    assert "rekt" + RLM + "." in out


def test_bidi_leaves_blank_lines():
    assert fix_bidi("الف\n\nب").split("\n")[1] == ""


def test_digits_rejected_including_persian():
    assert lint("قیمت ۶۷۰۰۰ شد", allowed_latin=SLANG)
    assert lint("price 5 now", allowed_latin=SLANG)


def test_allowed_numbers():
    assert not lint("حد ضرر ۵ درصده", allowed_numbers={"5"}, allowed_latin=SLANG)


def test_banned_phrases_with_variants():
    assert lint("سود تضمینی داره", allowed_latin=SLANG)
    assert lint("این ارز ۱۰۰ برابر میشه", allowed_numbers={"100"}, allowed_latin=SLANG)
    assert lint("guaranteed profit", allowed_latin={"guaranteed", "profit"}, max_latin=5)


def test_slang_rules():
    ok = "بازار امروز کامل rekt"
    assert not lint(ok, allowed_latin=SLANG)
    assert lint("بازار bestie امروز آرومه", allowed_latin=SLANG)             # banned/unknown word
    assert lint("بازار rekt امروز آرومه", allowed_latin=SLANG)               # mid-sentence
    assert lint("rekt و pump هر دو", allowed_latin=SLANG, max_latin=1)       # too many


def test_length_and_emoji():
    assert lint("کلمه " * 80, allowed_latin=SLANG, max_words=70)
    assert lint("سلام 🌙🔥🚀💥", allowed_latin=SLANG)


def test_chart_skips_persian_label_without_raqm(monkeypatch, tmp_path):
    from engine.render import chart
    from engine import fixtures, indicators
    monkeypatch.setattr(chart.features, "check", lambda name: False)
    cs = fixtures.candles("BTC-USDT", "4H", 200)
    out = chart.read_card(cs, indicators.analyze(cs), str(tmp_path / "x.png"), "تحلیل بیت‌کوین", "BTC/USDT · 4H")
    assert (tmp_path / "x.png").exists() and out
