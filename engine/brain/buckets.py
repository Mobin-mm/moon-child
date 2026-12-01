"""Turns raw numbers into words, so the LLM never sees (and never repeats) a number."""
from __future__ import annotations

BUCKETS = [(-4.0, "strong_down", "ریزش شدید"), (-1.5, "down", "نزولی"), (-0.4, "slight_down", "کمی نزولی"),
           (0.4, "flat", "تقریباً بدون تغییر"), (1.5, "slight_up", "کمی صعودی"), (4.0, "up", "صعودی"),
           (1e9, "strong_up", "رشد شدید")]


def bucket(pct: float) -> tuple[str, str]:
    for lim, key, fa in BUCKETS:
        if pct < lim:
            return key, fa
    return BUCKETS[-1][1], BUCKETS[-1][2]


def fng_zone(value: int) -> tuple[str, str]:
    if value <= 44:
        return "fear", "ترس"
    if value >= 56:
        return "greed", "طمع"
    return "neutral", "خنثی"


def vs_yesterday(now: int, prev: int) -> str:
    if now - prev >= 4:
        return "بالاتر از دیروز"
    if prev - now >= 4:
        return "پایین‌تر از دیروز"
    return "تقریباً مثل دیروز"
