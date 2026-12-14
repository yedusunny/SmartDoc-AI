"""Information extraction: LLM (Anthropic / OpenAI) with a rule-based fallback.

Every path returns (raw_fields, evidence, method). Raw fields are validated by Pydantic
in pipeline.py; fields the document doesn't state must be null (correct abstention).
"""
import json
import re

import requests

from .config import settings
from .schemas import FIELDS

DATE = (r"(?:[A-Z][a-z]{2,8}\.? \d{1,2}(?:st|nd|rd|th)?,? \d{4}|\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4}"
        r"|\d{1,2} [A-Z][a-z]{2,8} \d{4})")
NUM = r"(\d+|[a-z]+(?:[- ][a-z]+)?)"

PROMPT = """You extract structured data from a commercial contract. Return ONLY a JSON object with these keys:
title (string), parties (array of company names), agreement_date, effective_date, expiration_date (ISO YYYY-MM-DD),
renewal_term_months (integer), governing_law (state/country name only), notice_period_days (integer, notice required
to terminate or not renew), liability_cap_usd (integer dollars, only if a fixed dollar cap is stated),
non_compete (true only if a non-compete covenant exists), exclusivity (true only if exclusivity is granted),
and "evidence": an object mapping each non-null key to a short verbatim quote from the contract.
Rules: use null for anything the contract does not explicitly state. Never guess. Abstaining is better than a wrong value.

CONTRACT:
"""


def _snippet(text: str, start: int, end: int, width: int = 220) -> str:
    s = text.rfind(".", 0, start) + 1
    e = text.find(".", end)
    e = len(text) if e == -1 else e + 1
    seg = text[max(s, start - width):min(e, end + width)]
    return re.sub(r"\s+", " ", seg).strip()


def heuristic_extract(text: str) -> tuple[dict, dict]:
    t = re.sub(r"[ \t]+", " ", text)
    flat = re.sub(r"\s+", " ", t)
    out: dict = {k: None for k in FIELDS}
    ev: dict = {}

    def find(field, pattern, group=1, flags=0, source=flat):
        m = re.search(pattern, source, flags)
        if m:
            out[field] = m.group(group).strip()
            ev[field] = _snippet(source, m.start(), m.end())
        return m

    first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    if first and len(first) < 100:
        out["title"], ev["title"] = first, first

    m = re.search(r"between\s+([A-Z][^,()]+?)\s*,\s*(?:an?\s|the\s)[^()]*?\([^)]*\)\s*,?\s*and\s+([A-Z][^,()]+?)\s*,", flat)
    if m:
        out["parties"] = [m.group(1).strip(), m.group(2).strip()]
        ev["parties"] = _snippet(flat, m.start(), m.end())

    find("agreement_date", rf"(?:dated|made|entered into)\s+(?:as of|on)\s+({DATE})")
    if not find("effective_date", rf"({DATE})\s*\(the\s+[\"“]?Effective Date"):
        if not find("effective_date", rf"Effective Date\s+(?:is|shall be)\s+({DATE})", flags=re.I):
            find("effective_date", rf"effective\s+(?:as of|on|from)\s+({DATE})", flags=re.I)
    find("expiration_date", rf"(?:expire[s]?|terminate[s]?|end[s]?)\s+on\s+({DATE})", flags=re.I)

    m = re.search(rf"automatically\s+renew\w*\s+for\s+(?:successive\s+|additional\s+)?(?:periods?\s+of\s+)?{NUM}(?:\s*\(\d+\))?[- ](month|year)s?", flat, re.I)
    if m:
        from .schemas import to_int
        try:
            n = to_int(m.group(1))
            out["renewal_term_months"] = n * (12 if m.group(2).lower() == "year" else 1)
            ev["renewal_term_months"] = _snippet(flat, m.start(), m.end())
        except ValueError:
            pass

    m = (re.search(rf"(?:at least|not less than|no less than)\s+{NUM}(?:\s*\(\d+\))?\s+days", flat, re.I)
         or re.search(rf"{NUM}(?:\s*\(\d+\))?\s+days['’]?\s+(?:prior\s+)?(?:written\s+)?notice", flat, re.I))
    if m:
        out["notice_period_days"] = m.group(1)
        ev["notice_period_days"] = _snippet(flat, m.start(), m.end())

    find("liability_cap_usd", r"liability[^.]{0,160}?\bexceed\s+(?:the\s+(?:sum|amount)\s+of\s+)?(\$\s?[\d,]+(?:\.\d+)?)", flags=re.I)

    if not find("governing_law", r"governed by[^.]{0,80}?laws of\s+(?:the\s+)?(?:State|Commonwealth)\s+of\s+([A-Z][a-z]+(?: [A-Z][a-z]+)?)"):
        find("governing_law", r"governed by[^.]{0,80}?laws of\s+(?:the\s+)?([A-Z][a-z]+(?: [A-Z][a-z]+)?)[,.]")

    m = re.search(r"shall not[^.]{0,100}\bcompet\w*|non-?compet\w*", flat, re.I)
    if m:
        out["non_compete"], ev["non_compete"] = True, _snippet(flat, m.start(), m.end())
    m = re.search(r"\bexclusive (?:supplier|provider|distributor|right)\w*|\bexclusivity\b", flat, re.I)
    if m:
        out["exclusivity"], ev["exclusivity"] = True, _snippet(flat, m.start(), m.end())
    return out, ev


def _parse_json(s: str) -> dict:
    s = s.strip()
    s = re.sub(r"^```(?:json)?|```$", "", s, flags=re.M).strip()
    i, j = s.find("{"), s.rfind("}")
    return json.loads(s[i:j + 1])


def _call_anthropic(prompt: str) -> str:
    r = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={"x-api-key": settings.anthropic_api_key, "anthropic-version": "2023-06-01",
                 "content-type": "application/json"},
        json={"model": settings.anthropic_model, "max_tokens": 2000, "temperature": 0,
              "messages": [{"role": "user", "content": prompt}]},
        timeout=90)
    r.raise_for_status()
    return "".join(b.get("text", "") for b in r.json()["content"])


def _call_openai(prompt: str) -> str:
    r = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {settings.openai_api_key}"},
        json={"model": settings.openai_model, "temperature": 0,
              "response_format": {"type": "json_object"},
              "messages": [{"role": "user", "content": prompt}]},
        timeout=90)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def extract(text: str) -> tuple[dict, dict, str, str | None]:
    """Returns (raw, evidence, method, note)."""
    provider = settings.provider()
    note = None
    if provider in ("anthropic", "openai") and text.strip():
        call = _call_anthropic if provider == "anthropic" else _call_openai
        try:
            data = _parse_json(call(PROMPT + text[:60000]))
            ev = data.pop("evidence", {}) or {}
            return data, ev, provider, None
        except Exception as e:  # network, auth, bad JSON: fall back, but say so
            note = f"{provider} call failed ({type(e).__name__}: {str(e)[:150]}); used rule-based fallback"
    raw, ev = heuristic_extract(text)
    return raw, ev, "heuristic", note
