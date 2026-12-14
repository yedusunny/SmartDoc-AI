"""SmartDoc AI API (Starlette). Route layout mirrors what a FastAPI port would use."""
import io
import json
import re
import uuid
from collections import Counter
from pathlib import Path

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from . import db, demo
from .config import settings
from .evaluation import evaluate
from .pipeline import process_document
from .schemas import FIELDS, FIELD_LABELS, validate_extraction

ALLOWED = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff"}


def err(msg: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"detail": msg}, status_code=status)


def public(d: dict, with_text: bool = False) -> dict:
    d = {k: v for k, v in d.items() if k != "stored_path"}
    if not with_text:
        d.pop("text", None)
    return d


async def health(request):
    return JSONResponse({"status": "ok", "llm_provider": settings.provider(),
                         "database": "postgres" if db.IS_PG else "sqlite"})


async def upload(request):
    form = await request.form()
    files = [f for f in form.getlist("files") if hasattr(f, "filename")]
    if not files:
        return err("No files uploaded (use multipart field 'files')")
    created = []
    for f in files:
        ext = Path(f.filename).suffix.lower()
        if ext not in ALLOWED:
            return err(f"Unsupported file type '{ext}'. Allowed: PDF, PNG, JPG, TIFF")
        data = await f.read()
        if len(data) > settings.max_upload_mb * 1024 * 1024:
            return err(f"{f.filename} exceeds {settings.max_upload_mb} MB", 413)
        if ext == ".pdf" and not data.startswith(b"%PDF"):
            return err(f"{f.filename} is not a valid PDF")
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", Path(f.filename).name)
        path = settings.upload_dir / f"{uuid.uuid4().hex[:8]}_{safe}"
        path.write_bytes(data)
        doc_id = db.insert_document(Path(f.filename).name, str(path))
        doc = await run_in_threadpool(process_document, doc_id)
        created.append(public(doc))
    return JSONResponse(created, status_code=201)


async def list_docs(request):
    return JSONResponse([public(d) for d in db.list_documents()])


async def get_doc(request):
    d = db.get_document(int(request.path_params["id"]))
    return JSONResponse(public(d, with_text=True)) if d else err("Not found", 404)


async def delete_doc(request):
    d = db.get_document(int(request.path_params["id"]))
    if not d:
        return err("Not found", 404)
    try:
        Path(d["stored_path"]).unlink(missing_ok=True)
    except OSError:
        pass
    db.delete_document(d["id"])
    return Response(status_code=204)


async def reextract(request):
    doc_id = int(request.path_params["id"])
    if not db.get_document(doc_id):
        return err("Not found", 404)
    doc = await run_in_threadpool(process_document, doc_id)
    return JSONResponse(public(doc, with_text=True))


async def source_file(request):
    d = db.get_document(int(request.path_params["id"]))
    if not d or not Path(d["stored_path"]).exists():
        return err("Not found", 404)
    return FileResponse(d["stored_path"], filename=d["filename"])


async def set_ground_truth(request):
    doc_id = int(request.path_params["id"])
    if not db.get_document(doc_id):
        return err("Not found", 404)
    try:
        body = await request.json()
    except ValueError:
        return err("Body must be JSON")
    if body is None:
        db.update_document(doc_id, ground_truth=None)
        with db.conn() as c:
            c.execute(db._q("UPDATE documents SET ground_truth=NULL WHERE id=?"), (doc_id,))
        return JSONResponse(public(db.get_document(doc_id)))
    clean, errors = validate_extraction(body)
    if errors:
        return JSONResponse({"detail": "Invalid ground-truth values", "errors": errors}, status_code=422)
    db.update_document(doc_id, ground_truth=clean)
    return JSONResponse(public(db.get_document(doc_id)))


async def evaluation(request):
    return JSONResponse(evaluate(db.list_documents()))


async def analytics(request):
    docs = db.list_documents()
    done = [d for d in docs if d["status"] == "completed"]
    cov = []
    for f in FIELDS:
        n = sum(1 for d in done if (d.get("extraction") or {}).get(f) is not None)
        cov.append({"field": f, "label": FIELD_LABELS[f], "found": n, "total": len(done),
                    "rate": round(n / len(done), 4) if done else None})
    per_day = Counter(d["created_at"][:10] for d in docs)
    ev = evaluate(docs)
    return JSONResponse({
        "totals": {"documents": len(docs), "completed": len(done),
                   "failed": sum(1 for d in docs if d["status"] == "failed"),
                   "ocr_documents": sum(1 for d in done if d["used_ocr"]),
                   "pages": sum(d["page_count"] or 0 for d in docs),
                   "validation_issues": sum(len(d.get("validation_errors") or []) for d in done),
                   "avg_processing_ms": int(sum(d["processing_ms"] or 0 for d in done) / len(done)) if done else 0},
        "methods": dict(Counter(d["method"] for d in done if d["method"])),
        "per_day": [{"date": k, "count": v} for k, v in sorted(per_day.items())][-14:],
        "coverage": cov, "evaluation": {"labelled_documents": ev["labelled_documents"], **ev["overall"]},
    })


async def export_json(request):
    docs = [public(d) for d in db.list_documents() if d["status"] == "completed"]
    return Response(json.dumps(docs, indent=2), media_type="application/json",
                    headers={"Content-Disposition": 'attachment; filename="smartdoc_export.json"'})


async def export_xlsx(request):
    from openpyxl import Workbook
    wb = Workbook(); ws = wb.active; ws.title = "Extractions"
    ws.append(["ID", "Filename", "Method", "OCR", *[FIELD_LABELS[f] for f in FIELDS]])
    for d in reversed(db.list_documents()):
        if d["status"] != "completed":
            continue
        e = d["extraction"] or {}
        ws.append([d["id"], d["filename"], d["method"], "yes" if d["used_ocr"] else "no",
                   *[", ".join(e[f]) if isinstance(e.get(f), list) else e.get(f) for f in FIELDS]])
    buf = io.BytesIO(); wb.save(buf)
    return Response(buf.getvalue(), headers={
        "Content-Disposition": 'attachment; filename="smartdoc_export.xlsx"'},
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


async def load_demo(request):
    def run():
        out = []
        for path, gt in demo.generate():
            doc_id = db.insert_document(path.name, str(path))
            process_document(doc_id)
            db.update_document(doc_id, ground_truth=gt)
            out.append(public(db.get_document(doc_id)))
        return out
    return JSONResponse(await run_in_threadpool(run), status_code=201)


async def spa(request):
    index = settings.static_dir / "index.html"
    if index.exists():
        return FileResponse(index)
    return JSONResponse({"detail": "Frontend not built. Run: cd frontend && npm run build"}, status_code=404)


def create_app() -> Starlette:
    db.init_db()
    routes = [
        Route("/api/health", health),
        Route("/api/documents", upload, methods=["POST"]),
        Route("/api/documents", list_docs, methods=["GET"]),
        Route("/api/documents/{id:int}", get_doc, methods=["GET"]),
        Route("/api/documents/{id:int}", delete_doc, methods=["DELETE"]),
        Route("/api/documents/{id:int}/reextract", reextract, methods=["POST"]),
        Route("/api/documents/{id:int}/file", source_file, methods=["GET"]),
        Route("/api/documents/{id:int}/ground-truth", set_ground_truth, methods=["PUT"]),
        Route("/api/evaluation", evaluation),
        Route("/api/analytics", analytics),
        Route("/api/export.json", export_json),
        Route("/api/export.xlsx", export_xlsx),
        Route("/api/demo", load_demo, methods=["POST"]),
    ]
    if (settings.static_dir / "assets").exists():
        routes.append(Mount("/assets", StaticFiles(directory=settings.static_dir / "assets")))
    routes.append(Route("/{path:path}", spa))
    return Starlette(routes=routes, middleware=[Middleware(CORSMiddleware, allow_origins=["*"],
                                                           allow_methods=["*"], allow_headers=["*"])])


app = create_app()
