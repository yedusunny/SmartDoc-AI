"""Tiny DB layer: SQLite by default, PostgreSQL when DATABASE_URL is postgres://.

JSON is stored as TEXT so the same schema works on both engines.
"""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .config import settings

IS_PG = settings.database_url.startswith(("postgres://", "postgresql://"))

_PK = "SERIAL PRIMARY KEY" if IS_PG else "INTEGER PRIMARY KEY AUTOINCREMENT"
SCHEMA = f"""
CREATE TABLE IF NOT EXISTS documents (
    id {_PK},
    filename TEXT NOT NULL,
    stored_path TEXT,
    status TEXT NOT NULL DEFAULT 'uploaded',
    page_count INTEGER DEFAULT 0,
    used_ocr INTEGER DEFAULT 0,
    text TEXT DEFAULT '',
    method TEXT,
    extraction TEXT,
    evidence TEXT,
    validation_errors TEXT,
    ground_truth TEXT,
    error TEXT,
    processing_ms INTEGER DEFAULT 0,
    created_at TEXT NOT NULL
)
"""

JSON_COLS = ("extraction", "evidence", "validation_errors", "ground_truth")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def conn():
    if IS_PG:
        import psycopg  # type: ignore
        from psycopg.rows import dict_row  # type: ignore
        c = psycopg.connect(settings.database_url, row_factory=dict_row)
    else:
        path = settings.database_url.replace("sqlite:///", "", 1)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(path, timeout=30)
        c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def _q(sql: str) -> str:
    return sql.replace("?", "%s") if IS_PG else sql


def init_db() -> None:
    with conn() as c:
        c.execute(SCHEMA)


def _row(r) -> dict | None:
    if r is None:
        return None
    d = dict(r)
    for k in JSON_COLS:
        if d.get(k):
            try:
                d[k] = json.loads(d[k])
            except (TypeError, ValueError):
                d[k] = None
        else:
            d[k] = None
    d["used_ocr"] = bool(d.get("used_ocr"))
    return d


def insert_document(filename: str, stored_path: str) -> int:
    with conn() as c:
        sql = "INSERT INTO documents (filename, stored_path, status, created_at) VALUES (?,?,?,?)"
        if IS_PG:
            return c.execute(_q(sql) + " RETURNING id", (filename, stored_path, "processing", now())).fetchone()["id"]
        return c.execute(sql, (filename, stored_path, "processing", now())).lastrowid


def update_document(doc_id: int, **fields) -> None:
    if not fields:
        return
    for k in JSON_COLS:
        if k in fields and fields[k] is not None:
            fields[k] = json.dumps(fields[k])
    cols = ", ".join(f"{k}=?" for k in fields)
    with conn() as c:
        c.execute(_q(f"UPDATE documents SET {cols} WHERE id=?"), (*fields.values(), doc_id))


def get_document(doc_id: int) -> dict | None:
    with conn() as c:
        return _row(c.execute(_q("SELECT * FROM documents WHERE id=?"), (doc_id,)).fetchone())


def list_documents(include_text: bool = False) -> list[dict]:
    cols = "*" if include_text else ("id, filename, stored_path, status, page_count, used_ocr, method, extraction, "
                                     "evidence, validation_errors, ground_truth, error, processing_ms, created_at")
    with conn() as c:
        rows = c.execute(f"SELECT {cols} FROM documents ORDER BY id DESC").fetchall()
    return [_row(r) for r in rows]


def delete_document(doc_id: int) -> None:
    with conn() as c:
        c.execute(_q("DELETE FROM documents WHERE id=?"), (doc_id,))
