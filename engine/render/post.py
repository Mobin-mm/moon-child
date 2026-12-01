from __future__ import annotations
import html
from dataclasses import dataclass, field
from engine.gate.bidi import fix_bidi


@dataclass
class Post:
    """A post is a list of blocks. Persian text goes through the bidi fixer; data tables live in
    <pre> blocks, which Telegram always renders left-to-right and perfectly aligned."""
    blocks: list = field(default_factory=list)

    def header(self, s: str):
        self.blocks.append(("header", s)); return self

    def text(self, s: str):
        self.blocks.append(("text", s)); return self

    def pre(self, s: str):
        self.blocks.append(("pre", s)); return self

    def to_html(self) -> str:
        parts = []
        for kind, c in self.blocks:
            if kind == "header":
                parts.append("<b>" + html.escape(fix_bidi(c)) + "</b>")
            elif kind == "text":
                parts.append(html.escape(fix_bidi(c)))
            else:
                parts.append("<pre>" + html.escape(c) + "</pre>")
        return "\n".join(parts)

    def to_plain(self) -> str:
        return "\n".join(f"```\n{c}\n```" if k == "pre" else c for k, c in self.blocks)
