from __future__ import annotations
from engine.data.http import get_json

FA = {"extreme fear": "ترس شدید", "fear": "ترس", "neutral": "خنثی",
      "greed": "طمع", "extreme greed": "طمع شدید"}


def fear_greed() -> dict:
    d = get_json("https://api.alternative.me/fng/", {"limit": 2})["data"]
    now, prev = d[0], d[1] if len(d) > 1 else d[0]
    label = now["value_classification"]
    return {"value": int(now["value"]), "label": label,
            "label_fa": FA.get(label.lower(), label), "yesterday": int(prev["value"])}
