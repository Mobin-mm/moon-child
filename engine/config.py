from __future__ import annotations
import os
import pathlib
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _yaml(rel: str):
    with open(ROOT / rel, encoding="utf-8") as f:
        return yaml.safe_load(f)


SETTINGS = _yaml("config/settings.yaml")
GLOSSARY = _yaml("config/glossary.yaml")
COINS = {c["symbol"]: c for c in SETTINGS["coins"]}


def persona_text() -> str:
    return (ROOT / "config/persona.md").read_text(encoding="utf-8")


def banned_phrases() -> list[str]:
    out = []
    for line in (ROOT / "config/banned.txt").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            out.append(line)
    return out


def env(name: str, default: str | None = None) -> str | None:
    return os.environ.get(name) or default
