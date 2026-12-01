"""RSS news + cross-source confirmation. A story is 'confirmed' only if 2+ different outlets cover it."""
from __future__ import annotations
import hashlib
import re
import time
import html as htmlmod
import feedparser

STOP = set("""the a an and or of to in on for with as at by from is are was were be been this that these those it its
into over after before about amid than more new says say said will would could may might can how why what who
crypto bitcoin price prices market markets report reports reportedly today week""".split())


def tokens(title: str) -> set[str]:
    words = re.findall(r"[a-z0-9$%.]+", title.lower())
    return {w.strip(".") for w in words if len(w.strip(".")) >= 3 and w not in STOP}


def strip_html(s: str) -> str:
    return re.sub(r"\s+", " ", htmlmod.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def fetch(feeds: list[dict], max_age_h: float = 30) -> list[dict]:
    items, now = [], time.time()
    for f in feeds:
        try:
            d = feedparser.parse(f["url"], agent="MoonChildCrypto/1.0")
            for e in d.entries[:40]:
                ts = time.mktime(e.published_parsed) if getattr(e, "published_parsed", None) else now
                if now - ts > max_age_h * 3600:
                    continue
                items.append({"source": f["name"], "title": strip_html(e.get("title", "")),
                              "link": e.get("link", ""), "ts": ts, "summary": strip_html(e.get("summary", ""))[:600]})
        except Exception as ex:  # noqa: BLE001
            print(f"[news] {f['name']} failed: {ex}")
    return [i for i in items if i["title"]]


def cluster(items: list[dict], min_overlap: int = 3, ratio: float = 0.5) -> list[dict]:
    clusters: list[dict] = []
    for it in sorted(items, key=lambda x: -x["ts"]):
        tk = tokens(it["title"])
        for c in clusters:
            inter = len(tk & c["tokens"])
            if inter >= min_overlap and inter / max(1, min(len(tk), len(c["tokens"]))) >= ratio:
                c["items"].append(it); c["tokens"] |= tk
                break
        else:
            clusters.append({"tokens": set(tk), "items": [it]})
    out = []
    for c in clusters:
        sources = sorted({i["source"] for i in c["items"]})
        lead = max(c["items"], key=lambda i: len(i["summary"]))
        key = hashlib.sha1(" ".join(sorted(c["tokens"])[:8]).encode()).hexdigest()[:12]
        out.append({"key": key, "sources": sources, "n_sources": len(sources), "headlines": [i["title"] for i in c["items"]][:4],
                    "summary": lead["summary"], "ts": max(i["ts"] for i in c["items"])})
    return out


def confirmed(clusters: list[dict]) -> list[dict]:
    return sorted([c for c in clusters if c["n_sources"] >= 2], key=lambda c: (-c["n_sources"], -c["ts"]))
