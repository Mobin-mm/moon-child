from __future__ import annotations
import random
from dataclasses import dataclass, field
from engine.config import SETTINGS, GLOSSARY
from engine.render.post import Post


class Skip(Exception):
    """Nothing worth posting right now (not an error)."""


@dataclass
class Output:
    post: Post
    image: str | None = None
    meta: dict = field(default_factory=dict)
    state_updates: dict = field(default_factory=dict)
    caption: Post | None = None      # short caption used when an image card is sent (the card carries the data)


def closing(kind: str, seed: str) -> str:
    return random.Random(seed + kind).choice(SETTINGS["closing_lines"][kind])


def risk_line() -> str:
    return SETTINGS["risk_line"]


def commentary_lint(**over) -> dict:
    base = dict(allowed_latin=set(GLOSSARY["slang_allowed"]), max_latin=1, max_words=70, max_emoji=3)
    base.update(over)
    return base
