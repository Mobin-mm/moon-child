import pytest
from PIL import Image
from engine import fixtures, indicators, fmt, jalali
from engine.cards import compose as K, theme as T
from engine.context import Context
from engine.modules import REGISTRY
from engine.signals import trade as TR

NOW = Context(offline=True).now
DATE = jalali.fmt_date(NOW)


def sample_coin(sym="BTC", chg=2.1):
    cs = fixtures.candles("BTC-USDT", "4H", 100)
    return {"sym": sym, "name_fa": "بیت‌کوین", "price": 67420.0, "chg": chg, "spark": [c["c"] for c in cs[-42:]]}


def check(path, w=1080, min_h=1000, max_h=2000):
    assert path, "card failed to render"
    im = Image.open(path)
    assert im.size[0] == w and min_h <= im.size[1] <= max_h, im.size
    return im


def test_all_cards_render_with_sample_data():
    cs = fixtures.candles("BTC-USDT", "4H", 200)
    a = indicators.analyze(cs)
    fng = {"value": 20, "label": "Extreme Fear", "label_fa": "ترس شدید", "yesterday": 25}
    check(K.make_gm({"date": DATE, "coins": [sample_coin(), sample_coin("ETH", -3.2)], "fng": fng,
                     "top": ("BTC", 2.1), "weak": ("ETH", -3.2), "levels": {"support": 64000.0, "resistance": 69000.0}}), max_h=1300)
    check(K.make_moonset({"date": DATE, "coins": [sample_coin()], "fng": None, "btc_chg": -2.0, "mood_btc": "نزولی",
                          "moods": [("بیت‌کوین", "نزولی")]}), max_h=1300)
    check(K.make_read({"segment": "The Read", "title_fa": "تحلیل بیت‌کوین", "subtitle": "BTC/USDT · 4H", "date": DATE, "candles": cs,
                       "a": a, "price_fmt": fmt.price, "pair": "BTC/USDT", "invalidation": "اگه قیمت زیر حمایت کلوز بده، باطله."}))
    check(K.make_receipts({"date": DATE, "title_fa": "گزارش ماه", "stats": {"trades": 4, "wins": 1, "losses": 3, "win_rate": 25.0, "net_r": -1.4},
                           "all": {"trades": 4, "win_rate": 25.0, "net_r": -1.4, "max_drawdown_r": 2.0},
                           "recent": [{"sym": "ETH", "strategy": "trend", "net_r": -1.06, "outcome": "Stopped"}]}))
    check(K.make_orbit({"date": DATE, "level": "quiet", "days": [{"label": "دوشنبه ۱ دی", "events": [("16:00", "CPI m/m", True)]}]}))
    check(K.make_alert({"tag": "هک و نفوذ", "date": DATE, "sentence": "یه هک جدید گزارش شده.", "context": "منبع رسمی رو چک کن.",
                        "rows": [("Sources", "CoinDesk, Decrypt")]}))


def test_long_persian_text_is_fitted_not_cut_off():
    long = "این یک جمله‌ی خیلی طولانی برای آزمایش شکستن خط و جا شدن متن داخل کارت است. " * 4
    p = K.make_lesson({"segment": "MOON SCHOOL", "tag": "درس امروز", "date": DATE, "accent": K.C["gold"], "title": "عنوان خیلی طولانی " * 3,
                       "term": "Long Term", "points": [long, long, long], "example": long, "last_label": "اشتباه رایج", "last_text": long}, "t_long")
    im = check(p, max_h=1900)
    assert im.size[1] > 1350                                   # grew to fit instead of overflowing


def test_every_status_of_a_setup_card_renders():
    sig = {"strategy": "meanrev", "entry": 100.0, "stop": 96.0, "tp1": 105.0, "tp2": 110.0, "reason_key": "band_bounce"}
    for status, outcome, net in (("open", None, None), ("tp1", None, None), ("closed", "tp2", 2.2), ("closed", "stop", -1.1),
                                 ("closed", "tp1_then_stop", 0.7), ("closed", "expired", 0.2)):
        tr = TR.new_trade(sig, "SOL", "SOL-USDT", "4H", 1000, 1, "public", "x")
        tr.update(status=status, outcome=outcome, net_r=net)
        check(K.make_setup(tr, NOW), max_h=1500)


def test_cards_return_none_without_raqm(monkeypatch):
    monkeypatch.setattr(T, "supported", lambda: False)
    assert K.make_alert({"tag": "x", "date": DATE, "sentence": "s"}) is None


def test_card_failure_is_swallowed(monkeypatch):
    monkeypatch.setattr(K, "build_alert", lambda c, d: 1 / 0)
    assert K.make_alert({"tag": "x", "date": DATE, "sentence": "s"}) is None


def test_modules_attach_card_and_compact_caption(no_llm):
    ctx = Context(offline=True)
    state = {"posted": {}, "pointers": {}, "news_seen": [], "rekt_seen": []}
    for name in ("gm_moon", "moonset", "the_read", "chart_crush", "moon_school", "red_flag", "orbit"):
        out = REGISTRY[name](ctx, state)
        assert out.image and out.caption, name
        html = out.caption.to_html()
        assert "<pre>" not in html or name == "rekt_files", name          # data lives in the image, not duplicated in the caption
        assert len(html) < 900, (name, len(html))                         # comfortably inside Telegram's 1024-char caption limit
        check(out.image, min_h=1000, max_h=1900)


def test_jalali_dates():
    from datetime import date
    assert jalali.to_jalali(date(2026, 12, 1)) == (1405, 9, 10)
    assert jalali.to_jalali(date(2026, 3, 21)) == (1405, 1, 1)
    assert jalali.fmt_date(date(2026, 12, 1)).endswith("۱۰ آذر ۱۴۰۵")
