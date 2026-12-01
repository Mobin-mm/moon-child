"""LLM router: Gemini -> Groq -> OpenRouter (all free tiers). If everything fails or the text
cannot pass the quality gate, the caller's template fallback is used, so a post always ships."""
from __future__ import annotations
import json
import re
import time
import requests
from engine.config import SETTINGS, GLOSSARY, persona_text, env
from engine.gate.validator import lint


class LLMError(Exception):
    pass


def _post(url, headers, payload, timeout=60):
    for attempt in range(2):
        r = requests.post(url, headers=headers, json=payload, timeout=timeout)
        if r.status_code in (429, 500, 502, 503) and attempt == 0:
            time.sleep(3)
            continue
        r.raise_for_status()
        return r.json()


def _gemini(system, user, temperature, max_tokens):
    key = env("GEMINI_API_KEY")
    if not key:
        raise LLMError("no GEMINI_API_KEY")
    model = env("GEMINI_MODEL", SETTINGS["llm"]["gemini_model"])
    d = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
              {"x-goog-api-key": key, "Content-Type": "application/json"},
              {"systemInstruction": {"parts": [{"text": system}]},
               "contents": [{"role": "user", "parts": [{"text": user}]}],
               "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens}})
    return d["candidates"][0]["content"]["parts"][0]["text"]


def _openai_compat(url, key_name, model_env, model_default, extra_headers=None):
    def call(system, user, temperature, max_tokens):
        key = env(key_name)
        if not key:
            raise LLMError(f"no {key_name}")
        d = _post(url, {"Authorization": f"Bearer {key}", **(extra_headers or {})},
                  {"model": env(model_env, model_default), "temperature": temperature,
                   "max_tokens": max_tokens,
                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
        return d["choices"][0]["message"]["content"]
    return call


PROVIDERS = {
    "gemini": _gemini,
    "groq": _openai_compat("https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY",
                           "GROQ_MODEL", SETTINGS["llm"]["groq_model"]),
    "openrouter": _openai_compat("https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_API_KEY",
                                 "OPENROUTER_MODEL", SETTINGS["llm"]["openrouter_model"],
                                 {"X-Title": "Moon Child Crypto"}),
}


def complete(system: str, user: str, temperature: float = 0.8, max_tokens: int = 900) -> tuple[str, str]:
    errors = []
    for name in SETTINGS["llm"]["order"]:
        try:
            return PROVIDERS[name](system, user, temperature, max_tokens), name
        except Exception as e:  # noqa: BLE001
            errors.append(f"{name}: {e}")
    raise LLMError("; ".join(errors))


def clean(raw: str) -> str:
    t = raw.strip()
    t = re.sub(r"^```\w*\n?|```$", "", t, flags=re.M).strip()
    t = t.replace("*", "").replace("#", "").strip().strip('"“”')
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t


def _glossary_hint() -> str:
    terms = "\n".join(f"- {en} -> {fa}" for en, fa in GLOSSARY["terms_fa"].items())
    slang = ", ".join(GLOSSARY["slang_allowed"])
    return f"\n\n# Preferred Persian terms\n{terms}\n\n# Allowed English slang (max 1 per post, optional)\n{slang}"


def write_text(task: str, facts: dict, *, fallback, lint_kwargs: dict, temperature: float = 0.8):
    """LLM writes the text, the gate lints it, failures are fed back for a rewrite.
    Returns (text, meta). Never raises: falls back to `fallback()` (pure template text)."""
    system = persona_text() + _glossary_hint() + "\n\n# Task\n" + task
    user = "FACTS (JSON):\n" + json.dumps(facts, ensure_ascii=False, indent=1) + "\n\nWrite the text now. Output only the text."
    meta = {"provider": None, "rounds": 0, "fallback": False}
    problems: list[str] = []
    for rnd in range(SETTINGS["llm"]["rounds"]):
        prompt = user if not problems else (
            user + "\n\nYour previous attempt was rejected: " + "; ".join(problems) + ". Rewrite and fix all of these.")
        try:
            raw, provider = complete(system, prompt, temperature)
        except LLMError as e:
            meta["error"] = str(e)
            break
        text = clean(raw)
        problems = lint(text, **lint_kwargs)
        meta.update(provider=provider, rounds=rnd + 1)
        if not problems:
            return text, meta
        print(f"[brain] round {rnd + 1} rejected: {problems}")
    meta.update(fallback=True, problems=problems)
    print(f"[brain] using template fallback ({meta})")
    return fallback(), meta
