"""Quality gate for LLM-written text. Numbers come from code, words from the AI:
commentary may contain no digits at all (except ones present in the source seed)."""
from __future__ import annotations
import re
from engine.config import banned_phrases

_FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫٬", "01234567890123456789.,")
NUM_RE = re.compile(r"\d+(?:[.,]\d+)*")
LATIN_RUN_RE = re.compile(r"[A-Za-z][A-Za-z0-9&'/+\-]*(?: [A-Za-z][A-Za-z0-9&'/+\-]*)*")
LATIN_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9&'\-]*")
EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50\u2B06]")


def norm_fa(s: str) -> str:
    s = s.translate(_FA_DIGITS).replace("ي", "ی").replace("ك", "ک").replace("\u200c", " ")
    return re.sub(r"\s+", " ", s).lower()


def numbers_in(text: str) -> set[str]:
    return set(NUM_RE.findall(text.translate(_FA_DIGITS)))


def lint(text: str, *, allowed_numbers=frozenset(), allowed_latin=frozenset(), max_latin: int = 1,
         max_words: int = 120, max_emoji: int = 3, strict_latin_position: bool = True) -> list[str]:
    problems: list[str] = []
    if not text.strip():
        return ["empty text"]

    bad_nums = numbers_in(text) - {n.translate(_FA_DIGITS) for n in allowed_numbers}
    if bad_nums:
        problems.append(f"contains numbers {sorted(bad_nums)}: numbers must not appear in the text")

    n = norm_fa(text)
    for phrase in banned_phrases():
        if norm_fa(phrase) in n:
            problems.append(f"banned phrase: {phrase}")

    allowed = {w.lower() for w in allowed_latin}
    words = LATIN_WORD_RE.findall(text)
    unknown = sorted({w for w in words if w.lower() not in allowed})
    if unknown:
        problems.append(f"English words not allowed: {unknown}; write Persian only")
    if len(words) > max_latin:
        problems.append(f"too many English words ({len(words)}, max {max_latin})")

    if strict_latin_position:
        for line in text.split("\n"):
            for m in LATIN_RUN_RE.finditer(line):
                before = re.sub(r"[\W_]", "", line[:m.start()])
                after = re.sub(r"[\W_]", "", line[m.end():])
                if before and after:
                    problems.append(f"English word '{m.group(0)}' is mid-sentence; "
                                    "it may only be at the start or end of a line")

    if len(text.split()) > max_words:
        problems.append(f"too long ({len(text.split())} words, max {max_words})")
    if len(EMOJI_RE.findall(text)) > max_emoji:
        problems.append(f"too many emoji (max {max_emoji})")
    return problems
