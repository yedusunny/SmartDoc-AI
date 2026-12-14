import time

from . import db
from .extraction import extract
from .parsing import parse_document
from .schemas import validate_extraction


def process_document(doc_id: int) -> dict:
    """parse -> OCR fallback -> extract -> validate -> store."""
    doc = db.get_document(doc_id)
    t0 = time.time()
    try:
        parsed = parse_document(doc["stored_path"]) if not doc.get("text") else \
            {"text": doc["text"], "page_count": doc["page_count"], "used_ocr": doc["used_ocr"]}
        if not parsed["text"].strip():
            db.update_document(doc_id, status="failed", error="No readable text found (even after OCR)",
                               page_count=parsed["page_count"], processing_ms=int((time.time() - t0) * 1000))
            return db.get_document(doc_id)
        raw, evidence, method, note = extract(parsed["text"])
        clean, errors = validate_extraction(raw)
        evidence = {k: v for k, v in (evidence or {}).items() if clean.get(k) is not None}
        db.update_document(
            doc_id, status="completed", text=parsed["text"], page_count=parsed["page_count"],
            used_ocr=int(parsed["used_ocr"]), method=method, extraction=clean, evidence=evidence,
            validation_errors=errors, error=note, processing_ms=int((time.time() - t0) * 1000))
    except Exception as e:
        db.update_document(doc_id, status="failed", error=f"{type(e).__name__}: {str(e)[:300]}",
                           processing_ms=int((time.time() - t0) * 1000))
    return db.get_document(doc_id)
