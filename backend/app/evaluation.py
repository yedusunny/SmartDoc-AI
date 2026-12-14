"""Per-field precision / recall / abstention against labelled ground truth.

For each (document, field):
  gt present, pred matches        -> TP
  gt present, pred wrong          -> FP and FN
  gt present, pred null           -> FN  (missed)
  gt null,    pred present        -> FP  (hallucination)
  gt null,    pred null           -> correct abstention
"""
import re

from .schemas import FIELDS, FIELD_LABELS


def _norm(field: str, v):
    if v is None:
        return None
    if field == "parties":
        return frozenset(re.sub(r"[^a-z0-9 ]", "", p.lower()).strip() for p in v)
    if isinstance(v, str):
        return re.sub(r"[^a-z0-9]", "", v.lower())
    return v


def _safe(num, den):
    return round(num / den, 4) if den else None


def evaluate(docs: list[dict]) -> dict:
    stats = {f: dict(tp=0, fp=0, fn=0, abstain_ok=0, abstain_total=0, docs=0) for f in FIELDS}
    labelled = 0
    for d in docs:
        gt, pred = d.get("ground_truth"), d.get("extraction")
        if not gt or pred is None:
            continue
        labelled += 1
        for f in FIELDS:
            g, p = _norm(f, gt.get(f)), _norm(f, pred.get(f))
            s = stats[f]
            s["docs"] += 1
            if g is None:
                s["abstain_total"] += 1
                if p is None:
                    s["abstain_ok"] += 1
                else:
                    s["fp"] += 1
            elif p is None:
                s["fn"] += 1
            elif p == g:
                s["tp"] += 1
            else:
                s["fp"] += 1
                s["fn"] += 1

    rows = []
    for f in FIELDS:
        s = stats[f]
        rows.append({"field": f, "label": FIELD_LABELS[f], **s,
                     "precision": _safe(s["tp"], s["tp"] + s["fp"]),
                     "recall": _safe(s["tp"], s["tp"] + s["fn"]),
                     "abstention": _safe(s["abstain_ok"], s["abstain_total"])})
    tp, fp, fn = (sum(s[k] for s in stats.values()) for k in ("tp", "fp", "fn"))
    ao, at = (sum(s[k] for s in stats.values()) for k in ("abstain_ok", "abstain_total"))
    p, r = _safe(tp, tp + fp), _safe(tp, tp + fn)
    f1 = round(2 * p * r / (p + r), 4) if p and r else None
    return {"labelled_documents": labelled, "fields": rows,
            "overall": {"precision": p, "recall": r, "f1": f1, "abstention": _safe(ao, at),
                        "tp": tp, "fp": fp, "fn": fn}}
