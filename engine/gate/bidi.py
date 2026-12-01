"""Keeps mixed Persian/English lines readable in Telegram.

Telegram picks each line's direction from its first strong character, then reorders the rest.
Two fixes: force every line RTL with a leading RLM, and put an RLM after each English run so
neighbouring punctuation/Persian words stay on the correct side."""
from __future__ import annotations
import re

RLM = "\u200f"
LATIN_RUN = re.compile(r"[A-Za-z][A-Za-z0-9&'/+\-]*(?: [A-Za-z][A-Za-z0-9&'/+\-]*)*")


def fix_bidi(text: str) -> str:
    out = []
    for line in text.split("\n"):
        if not line.strip():
            out.append(line)
            continue
        line = LATIN_RUN.sub(lambda m: m.group(0) + RLM, line)
        line = line.replace(RLM + RLM, RLM)
        if not line.startswith(RLM):
            line = RLM + line
        out.append(line)
    return "\n".join(out)
