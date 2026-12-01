#!/usr/bin/env python3
"""Render every card with sample data into out/preview/ (and a contact sheet). Run: python scripts/preview_cards.py"""
import pathlib
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from PIL import Image
from engine import fixtures, indicators, fmt, jalali
from engine.cards import compose as K
from engine.signals import trade as T
from engine.config import COINS

now = datetime.now(ZoneInfo("Asia/Tehran"))
date = jalali.fmt_date(now)
cs = fixtures.candles("BTC-USDT", "4H", 200)
sp = [c["c"] for c in cs[-42:]]
fng = {"value": 72, "label": "Greed", "label_fa": "طمع", "yesterday": 68}
coins = [{"sym": "BTC", "name_fa": "بیت‌کوین", "price": 67420.0, "chg": 2.1, "spark": sp},
         {"sym": "ETH", "name_fa": "اتریوم", "price": 3512.0, "chg": -0.4, "spark": sp[::-1]},
         {"sym": "SOL", "name_fa": "سولانا", "price": 172.0, "chg": 3.8, "spark": sp}]
a = indicators.analyze(cs)
sig = {"strategy": "trend", "entry": 67420.0, "stop": 65400.0, "tp1": 70450.0, "tp2": 73480.0, "reason_key": "trend_reclaim"}
tr = T.new_trade(sig, "BTC", "BTC-USDT", "4H", 1000, 1, "public", "x")
trs = []
for st in ("open", "tp1", "closed"):
    t = dict(tr); t['id'] = f'prev{st}'
    if st == "tp1":
        t["status"] = "tp1"
    if st == "closed":
        t.update(status="closed", outcome="tp1_then_stop", net_r=0.69)
    trs.append(t)
out = {}
out["gm"] = K.make_gm({"date": date, "coins": coins, "fng": fng, "top": ("SOL", 3.8), "weak": ("ETH", -0.4),
                       "levels": {"support": a["supports"][0], "resistance": a["resistances"][0]}})
out["moonset"] = K.make_moonset({"date": date, "coins": coins[:2], "fng": fng, "btc_chg": 2.1, "mood_btc": "صعودی",
                                 "moods": [("بیت‌کوین", "صعودی"), ("اتریوم", "تقریباً بدون تغییر"), ("ترس و طمع", "طمع")]})
out["read"] = K.make_read({"segment": "The Read", "title_fa": "تحلیل بیت‌کوین", "subtitle": "BTC/USDT · 4H", "date": date,
                           "candles": cs, "a": a, "price_fmt": fmt.price, "pair": "BTC/USDT",
                           "invalidation": "اگه قیمت زیر حمایت اول کلوز بده، این خوانش باطله."})
out["school"] = K.make_lesson({"segment": "MOON SCHOOL", "tag": "درس امروز", "date": date, "accent": K.C["gold"], "title": "حد ضرر",
        "term": "Stop Loss", "points": ["سفارشی که از قبل می‌ذاری تا اگه قیمت به نقطه‌ی مشخصی رسید، معامله خودکار بسته بشه.",
        "کارش اینه که ضرر رو قبل از ورود محدود کنه، نه بعد از ترس.", "جاش رو از روی ساختار بازار انتخاب کن، نه از روی مقدار ضرری که دوست داری تحمل کنی."],
        "example": "خرید در قیمت ۱۰۰ و حد ضرر در ۹۵ یعنی بیشترین ضرر ۵ درصده.", "last_label": "اشتباه رایج",
        "last_text": "جابه‌جا کردن یا حذف حد ضرر وقتی قیمت بهش نزدیک می‌شه."}, "moon_school")
out["redflag"] = K.make_lesson({"segment": "RED FLAG", "tag": "هشدار کلاهبرداری", "date": date, "accent": K.C["red"], "title": "پشتیبان قلابی",
        "term": "Fake Support", "points": ["کلاهبردارها برای هر کسی که مشکل داره، به‌عنوان «پشتیبان» دایرکت میدن.",
        "هدفشون اینه که سید فریز یا دسترسی از راه دور بگیرن.", "پشتیبانی واقعی هیچ‌وقت اول دایرکت نمی‌ده."],
        "example": "زیر پست شکایت از یه صرافی، یه اکانت با آرم همون صرافی بهت پیام میده.", "example_label": "نمونه",
        "last_label": "چطور محافظت کنی", "last_text": "فقط از راه سایت رسمی تماس بگیر و سید فریز رو به هیچ‌کس نگو."}, "red_flag")
out["tea"] = K.make_tea({"date": date, "stories": [
        {"text": "ورود پول به صندوق‌های اتریوم رکورد زد و سرمایه‌گذاران نهادی دوباره به بازار برگشتن.", "sources": ["CoinDesk", "Decrypt"]},
        {"text": "یه پروتکل وام‌دهی در حمله‌ی امنیتی حدود ۱۲ میلیون دلار از دست داد.", "sources": ["The Block", "Cointelegraph", "Decrypt"]}]})
out["rekt"] = K.make_rekt({"date": date, "source": "rekt.news", "lines": ["یه پروتکل وام‌دهی ۱۲ میلیون دلار از دست داد.", "مهاجم قیمت‌ها رو دستکاری کرد و با وثیقه‌ی بادکرده وام گرفت."],
        "lesson": "تغییرات حساس رو قبل از انتشار حتماً بررسی امنیتی کن."})
out["orbit"] = K.make_orbit({"date": date, "level": "busy", "days": [
        {"label": "سه‌شنبه ۱۰ آذر", "events": [("16:00", "CPI m/m", True), ("21:30", "Unemployment Claims", False)]},
        {"label": "چهارشنبه ۱۱ آذر", "events": [("22:30", "FOMC Statement", True)]}]})
out["receipts"] = K.make_receipts({"date": date, "title_fa": "هفته‌ی ۴۸", "stats": {"trades": 5, "wins": 3, "losses": 2, "win_rate": 60.0, "net_r": 2.34},
        "all": {"trades": 12, "win_rate": 58.0, "net_r": 5.1, "max_drawdown_r": 2.2},
        "recent": [{"sym": "BTC", "strategy": "trend", "net_r": 2.2, "outcome": "TP2"}, {"sym": "ETH", "strategy": "breakout", "net_r": -1.06, "outcome": "Stopped"}]})
for i, t in enumerate(trs):
    out[f"setup_{i}"] = K.make_setup(t, now)
out["alert"] = K.make_alert({"tag": "نوسان", "date": date, "sentence": "بیت‌کوین توی یه ساعت گذشته ریزش تندی داشت.", "big": "-3.4%",
        "big_label": "تغییر ۶۰ دقیقه‌ی اخیر", "big_color": K.C["red"], "spark": sp[-8:][::-1], "rows": [("BTC", "$65,120"), ("Level", "$64,969")],
        "context": "ریزش‌های تند معمولاً با لیکوئید همراهن؛ با سر خنک تصمیم بگیر."})
d = ROOT / "out" / "preview"
d.mkdir(parents=True, exist_ok=True)
imgs = []
for k, p in out.items():
    if not p:
        print("FAILED", k); continue
    im = Image.open(p); im.save(d / f"{k}.png"); imgs.append((k, im)); print(f"{k:12s} {im.size}")
th = 360
sheet = Image.new("RGB", (th * 4 + 50, int(th * 1.45) * ((len(imgs) + 3) // 4) + 30), (10, 10, 20))
for i, (k, im) in enumerate(imgs):
    t = im.copy(); t.thumbnail((th, int(th * 1.6)))
    sheet.paste(t, (10 + (i % 4) * (th + 10), 10 + (i // 4) * int(th * 1.45)))
sheet.save(d / "_contact_sheet.png")
