# SmartDoc AI: Document Intelligence Pipeline

Upload contracts (PDF or scanned images) → parse text → OCR fallback → LLM extraction → Pydantic validation → store → analytics and precision/recall evaluation against labelled data (CUAD-style fields).

## What is implemented and tested
- PDF parsing (pdfplumber, pypdf fallback), per-page OCR fallback (pdf2image + Tesseract), direct image upload
- Extraction of 11 contract fields with evidence quotes: Anthropic or OpenAI API when a key is set, rule-based fallback otherwise (the fallback is noted on the document)
- Pydantic validation and normalisation (ISO dates, integers, booleans); invalid values are nulled and reported, not stored
- Evaluation: per-field precision, recall and correct-abstention, micro-averaged overall
- React UI: dashboard, upload, document detail (evidence, JSON, raw text, label editor), evaluation; Excel and JSON export
- `pytest` suite covering validation, the full pipeline (incl. a scanned PDF) and metric edge cases

## Run locally
```bash
cd backend && pip install -r requirements.txt
cd ../frontend && npm install && npm run build
cd ../backend && uvicorn app.main:app --port 8000     # open http://localhost:8000
python -m pytest tests -q
```
Click **Load demo data** on the Documents page for 5 labelled contracts (one scanned).

## Docker (with Postgres)
```bash
docker compose up --build        # http://localhost:8080
```

## Deploy to Google Cloud Run
```bash
gcloud run deploy smartdoc --source . --region <region> --allow-unauthenticated \
  --set-env-vars DATABASE_URL=postgresql://...,ANTHROPIC_API_KEY=...
```
Use a managed Postgres (Cloud SQL, Neon, Supabase). Cloud Run's disk is ephemeral, so move uploads to object storage before real use.

## Honest status and known gaps
- **Stack deviation:** this was built where FastAPI, SQLAlchemy and psycopg could not be installed, so the API runs on **Starlette** (FastAPI's base layer; routes port to FastAPI mechanically) with a small SQL layer instead of SQLAlchemy.
- **PostgreSQL path is untested.** The code path exists (`DATABASE_URL=postgresql://...`) but was only run against SQLite.
- **LLM path is untested.** No API key was available; only the rule-based extractor ran. Add a key and check the Evaluation page.
- The 100% scores come from synthetic template contracts that the rule-based extractor was tuned on. They show the metrics work, not real-world accuracy. Evaluate on real CUAD contracts.
- Not yet built: user accounts/auth, background job queue (uploads are processed in the request), rate limits, object storage.
