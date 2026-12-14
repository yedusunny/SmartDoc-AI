import os, sys, tempfile
from pathlib import Path

tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{tmp}/t.db"
os.environ["UPLOAD_DIR"] = f"{tmp}/up"
os.environ["LLM_PROVIDER"] = "heuristic"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db, demo  # noqa: E402
from app.evaluation import evaluate  # noqa: E402
from app.pipeline import process_document  # noqa: E402
from app.schemas import validate_extraction  # noqa: E402


def test_validation_nulls_bad_fields():
    clean, errors = validate_extraction({"effective_date": "not a date", "notice_period_days": "sixty",
                                         "liability_cap_usd": "$1,500,000", "non_compete": "yes"})
    assert clean["effective_date"] is None and errors[0]["field"] == "effective_date"
    assert clean["notice_period_days"] == 60 and clean["liability_cap_usd"] == 1500000
    assert clean["non_compete"] is True


def test_end_to_end_with_ocr_and_evaluation():
    db.init_db()
    for path, gt in demo.generate(Path(tmp) / "up"):
        i = db.insert_document(path.name, str(path))
        doc = process_document(i)
        assert doc["status"] == "completed", doc["error"]
        db.update_document(i, ground_truth=gt)
    docs = db.list_documents()
    assert any(d["used_ocr"] for d in docs), "scanned PDF should trigger OCR"
    ev = evaluate(docs)
    print({r["field"]: (r["precision"], r["recall"], r["abstention"]) for r in ev["fields"]}, ev["overall"])
    assert ev["labelled_documents"] == 5
    assert ev["overall"]["precision"] >= 0.9 and ev["overall"]["recall"] >= 0.85


def test_evaluation_counts_hallucination_and_abstention():
    docs = [{"ground_truth": {"governing_law": None, "exclusivity": True},
             "extraction": {"governing_law": "Ohio", "exclusivity": None}}]
    rows = {r["field"]: r for r in evaluate(docs)["fields"]}
    assert rows["governing_law"]["fp"] == 1 and rows["governing_law"]["abstention"] == 0.0
    assert rows["exclusivity"]["fn"] == 1
    assert rows["title"]["abstention"] == 1.0
