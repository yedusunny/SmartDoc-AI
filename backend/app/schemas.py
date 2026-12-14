"""Pydantic schema for CUAD-style contract extraction, with normalisation."""
import re
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ValidationError, field_validator

FIELDS = [
    "title", "parties", "agreement_date", "effective_date", "expiration_date",
    "renewal_term_months", "governing_law", "notice_period_days",
    "liability_cap_usd", "non_compete", "exclusivity",
]
FIELD_LABELS = {
    "title": "Document title", "parties": "Parties", "agreement_date": "Agreement date",
    "effective_date": "Effective date", "expiration_date": "Expiration date",
    "renewal_term_months": "Renewal term (months)", "governing_law": "Governing law",
    "notice_period_days": "Notice to terminate (days)", "liability_cap_usd": "Cap on liability (USD)",
    "non_compete": "Non-compete", "exclusivity": "Exclusivity",
}

_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
          "nine": 9, "ten": 10, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30,
          "forty-five": 45, "forty five": 45, "sixty": 60, "ninety": 90, "one hundred twenty": 120}
_DATE_FORMATS = ["%Y-%m-%d", "%B %d, %Y", "%b %d, %Y", "%b. %d, %Y", "%m/%d/%Y", "%d %B %Y", "%B %d %Y"]


def to_int(v: Any) -> Optional[int]:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(v)
    s = str(v).strip().lower()
    if not s or s in {"null", "none", "n/a"}:
        return None
    if s in _WORDS:
        return _WORDS[s]
    m = re.search(r"\d[\d,]*(?:\.\d+)?", s)
    if m:
        return int(float(m.group(0).replace(",", "")))
    raise ValueError(f"cannot parse number from {v!r}")


def to_iso_date(v: Any) -> Optional[str]:
    if v is None:
        return None
    s = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", str(v).strip())
    if not s or s.lower() in {"null", "none", "n/a"}:
        return None
    for f in _DATE_FORMATS:
        try:
            return datetime.strptime(s, f).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"unrecognised date {v!r}")


def to_bool(v: Any) -> Optional[bool]:
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    if s in {"true", "yes", "y", "1"}:
        return True
    if s in {"false", "no", "n", "0"}:
        return False
    if s in {"", "null", "none", "n/a"}:
        return None
    raise ValueError(f"cannot parse boolean from {v!r}")


class ContractExtraction(BaseModel):
    title: Optional[str] = None
    parties: Optional[list[str]] = None
    agreement_date: Optional[str] = None
    effective_date: Optional[str] = None
    expiration_date: Optional[str] = None
    renewal_term_months: Optional[int] = None
    governing_law: Optional[str] = None
    notice_period_days: Optional[int] = None
    liability_cap_usd: Optional[int] = None
    non_compete: Optional[bool] = None
    exclusivity: Optional[bool] = None

    @field_validator("agreement_date", "effective_date", "expiration_date", mode="before")
    @classmethod
    def _dates(cls, v):
        return to_iso_date(v)

    @field_validator("renewal_term_months", "notice_period_days", "liability_cap_usd", mode="before")
    @classmethod
    def _ints(cls, v):
        return to_int(v)

    @field_validator("non_compete", "exclusivity", mode="before")
    @classmethod
    def _bools(cls, v):
        return to_bool(v)

    @field_validator("parties", mode="before")
    @classmethod
    def _parties(cls, v):
        if v is None:
            return None
        if isinstance(v, str):
            v = [v]
        out = [str(p).strip() for p in v if str(p).strip()]
        return out or None

    @field_validator("title", "governing_law", mode="before")
    @classmethod
    def _strs(cls, v):
        if v is None:
            return None
        s = str(v).strip()
        return s or None


def validate_extraction(raw: dict) -> tuple[dict, list[dict]]:
    """Validate raw model/heuristic output. Invalid fields are nulled and reported."""
    data = {k: raw.get(k) for k in FIELDS}
    errors: list[dict] = []
    for _ in range(len(FIELDS) + 1):
        try:
            return ContractExtraction.model_validate(data).model_dump(), errors
        except ValidationError as e:
            bad = {err["loc"][0] for err in e.errors() if err["loc"]}
            if not bad:
                break
            for err in e.errors():
                if err["loc"]:
                    errors.append({"field": str(err["loc"][0]), "message": err["msg"],
                                   "value": str(data.get(err["loc"][0]))[:120]})
            for k in bad:
                data[k] = None
    return ContractExtraction().model_dump(), errors
