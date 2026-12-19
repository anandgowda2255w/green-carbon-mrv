"""Constrained action selection. Only constant, fictional cases can cross the boundary."""

import os, json
from urllib.parse import urlsplit
import httpx

CASES = {
    "suspicious": "Synthetic radar contradicts a declaration. 合成観測と申告が矛盾。",
    "insufficient": "Synthetic observations are sparse. 合成観測が不足。",
    "unconfirmed": "Synthetic observation dates disagree. 合成観測の日付が不一致。",
    "verified": "Synthetic observations support the dates. 合成観測の日付が一致。",
    "ineligible": "Synthetic eligibility criteria failed. 合成条件を満たさない。",
}
ACTIONS = {
    "suspicious": "compare",
    "insufficient": "collect",
    "unconfirmed": "dates",
    "verified": "review",
    "ineligible": "exclude",
}
ENDPOINTS = {
    "openai": "https://api.openai.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "openrouter": "https://openrouter.ai/api/v1",
    "deepseek": "https://api.deepseek.com/v1",
}


QUESTIONS = {
    "今年の削減量は？": "total",
    "2026年の削減量は？": "total",
    "What is the annual reduction?": "total",
    "月別の削減量は？": "monthly",
    "What are the monthly reductions?": "monthly",
    "上位の圃場は？": "rank",
    "Which fields rank highest?": "rank",
}


def plan(status, synthetic):
    default = ACTIONS.get(status, "review")
    return select(
        CASES.get(status) if synthetic else None,
        default,
        'Select one action: compare (conflict), collect (missing), dates (date mismatch), review (supported), exclude (ineligible). Return only JSON {"action":"..."}.',
    )


def route(question):
    return select(
        next((q for q in QUESTIONS if q == question), None),
        QUESTIONS.get(question),
        'Choose total, monthly or rank. Return only JSON {"action":"..."}.',
    )


def select(prompt, default, instruction):
    model = os.getenv("LLM_MODEL")
    key = os.getenv("LLM_API_KEY", "")
    if not (model and prompt):
        return default, "rules"
    provider = os.getenv("LLM_PROVIDER") or next(
        (
            n
            for prefix, n in [
                ("sk-or-", "openrouter"),
                ("gsk_", "groq"),
                ("AIza", "gemini"),
                ("sk-proj-", "openai"),
            ]
            if key.startswith(prefix)
        ),
        "",
    )
    url = (os.getenv("LLM_BASE_URL") or ENDPOINTS.get(provider, "")).rstrip("/")
    try:
        if urlsplit(url).hostname not in (
            "127.0.0.1",
            "localhost",
            "host.docker.internal",
        ) and not (key and url.startswith("https://")):
            return default, "rules"
        messages = [
            {
                "role": "system",
                "content": instruction,
            },
            {"role": "user", "content": prompt},
        ]
        with httpx.Client(timeout=12, trust_env=False) as client:
            r = client.post(
                url + "/chat/completions",
                headers={"Authorization": "Bearer " + (key or "local")},
                json=dict(model=model, messages=messages, temperature=0, max_tokens=48),
            )
            r.raise_for_status()
            candidate = json.loads(r.json()["choices"][0]["message"]["content"])[
                "action"
            ]
            if candidate == default:
                return candidate, model
    except (httpx.HTTPError, KeyError, ValueError, IndexError, TypeError):
        pass
    return default, "fallback"
