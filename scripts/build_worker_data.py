#!/usr/bin/env python3
"""Builds worker/src/data.json (glossary for /define) from the lesson and red-flag seeds. Re-run after editing them."""
import json
import pathlib
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
terms = []
for f in ("curriculum/lessons.yaml", "curriculum/red_flags.yaml"):
    for it in yaml.safe_load((ROOT / f).read_text(encoding="utf-8")):
        keys = [it["title"], it["term"], it["id"].replace("_", " ")]
        text = "\n".join(it["points"][:2]) + (f"\n\n💡 {it['example']}" if it.get("example") else "")
        terms.append({"keys": keys, "title": it["title"], "term": it["term"], "text": text})
out = ROOT / "worker/src/data.json"
out.write_text(json.dumps({"terms": terms}, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"wrote {len(terms)} glossary entries -> {out}")
