# -*- coding: utf-8 -*-
import os
import sqlite3
import json
from datetime import datetime

DEFAULT_DB = os.path.join("data", "invoices.db")

def _conn(db_path=DEFAULT_DB):
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn

def init_db(db_path=DEFAULT_DB):
    with _conn(db_path) as con:
        con.execute("""
        CREATE TABLE IF NOT EXISTS invoices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            file TEXT UNIQUE,
            invoice_number TEXT,
            invoice_date TEXT,          -- YYYY-MM-DD
            vendor_name TEXT,
            vendor_details TEXT,
            total_amount REAL,
            missing TEXT,               -- "invoice_date;invoice_number" gibi
            ocr_text TEXT,              -- tam OCR metni 
            ocr_path TEXT,              -- out/ocr/xxx.txt
            crop_path TEXT,             -- out/crop/xxx_crop.jpg
            is_deleted INTEGER DEFAULT 0,
            created_at TEXT,
            updated_at TEXT
        );
        """)
        con.commit()

def _now():
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"

def compute_missing(entities: dict):
    needed = ["invoice_number", "invoice_date", "vendor_name", "total_amount"]
    miss = [k for k in needed if not entities.get(k)]
    return ";".join(miss) if miss else ""

def upsert_invoice(file_name: str, entities: dict, ocr_path: str=None,
                   crop_path: str=None, ocr_text: str=None, db_path=DEFAULT_DB):
    """
    Kayıt varsa günceller, yoksa ekler.
    """
    init_db(db_path)
    payload = {
        "invoice_number": entities.get("invoice_number"),
        "invoice_date":   entities.get("invoice_date"),
        "vendor_name":    entities.get("vendor_name"),
        "vendor_details": entities.get("vendor_details"),
        "total_amount":   float(entities["total_amount"]) if entities.get("total_amount") not in (None, "") else None,
    }
    missing = compute_missing({**entities})
    now = _now()

    with _conn(db_path) as con:
        # var mı?
        cur = con.execute("SELECT id FROM invoices WHERE file=?;", (file_name,))
        row = cur.fetchone()
        if row is None:
            con.execute("""
                INSERT INTO invoices
                (file, invoice_number, invoice_date, vendor_name, vendor_details, total_amount,
                 missing, ocr_text, ocr_path, crop_path, is_deleted, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?);
            """, (
                file_name,
                payload["invoice_number"], payload["invoice_date"],
                payload["vendor_name"], payload["vendor_details"], payload["total_amount"],
                missing, ocr_text, ocr_path, crop_path, now, now
            ))
        else:
            con.execute("""
                UPDATE invoices
                   SET invoice_number=?,
                       invoice_date=?,
                       vendor_name=?,
                       vendor_details=?,
                       total_amount=?,
                       missing=?,
                       ocr_text=COALESCE(?, ocr_text),
                       ocr_path=COALESCE(?, ocr_path),
                       crop_path=COALESCE(?, crop_path),
                       updated_at=?
                 WHERE file=? AND is_deleted=0;
            """, (
                payload["invoice_number"], payload["invoice_date"],
                payload["vendor_name"], payload["vendor_details"], payload["total_amount"],
                missing, ocr_text, ocr_path, crop_path, now, file_name
            ))
        con.commit()

def list_invoices(missing_only=False, include_deleted=False, db_path=DEFAULT_DB, limit=None):
    init_db(db_path)
    q = "SELECT * FROM invoices WHERE 1=1"
    params = []
    if not include_deleted:
        q += " AND is_deleted=0"
    if missing_only:
        q += " AND (missing IS NOT NULL AND missing <> '')"
    q += " ORDER BY created_at DESC"
    if limit:
        q += " LIMIT ?"
        params.append(int(limit))
    with _conn(db_path) as con:
        rows = con.execute(q, params).fetchall()
        return [dict(r) for r in rows]

"Belirli bir dosya adına ait tek bir fatura kaydını döndürür."
def get_invoice(file_name: str, include_deleted=False, db_path=DEFAULT_DB):
    init_db(db_path)
    with _conn(db_path) as con:
        q = "SELECT * FROM invoices WHERE file=?"
        if not include_deleted:
            q += " AND is_deleted=0"
        r = con.execute(q, (file_name,)).fetchone()
        return dict(r) if r else None

def search_invoices(qtext: str, include_deleted=False, db_path=DEFAULT_DB):
    """
    Basit LIKE araması: vendor_name, vendor_details, invoice_number içinde.
    """
    init_db(db_path)
    like = f"%{qtext}%"
    base = """
    SELECT * FROM invoices
     WHERE (vendor_name LIKE ? OR vendor_details LIKE ? OR invoice_number LIKE ?)
    """
    params = [like, like, like]
    if not include_deleted:
        base += " AND is_deleted=0"
    base += " ORDER BY created_at DESC"
    with _conn(db_path) as con:
        rows = con.execute(base, params).fetchall()
        return [dict(r) for r in rows]

def update_invoice(file_name: str, fields: dict, db_path=DEFAULT_DB):
    """
    Alanları günceller (elle düzeltme). missing’i yeniden hesaplar.
    fields: {"invoice_number": "...", "invoice_date": "YYYY-MM-DD", "total_amount": "123.45", ...}
    """
    init_db(db_path)
    now = _now()
    # mevcut kaydı al
    cur = get_invoice(file_name, include_deleted=True, db_path=db_path)
    if not cur:
        return False

    # yeni değerleri birleştir
    new_data = {
        "invoice_number": fields.get("invoice_number", cur.get("invoice_number")),
        "invoice_date":   fields.get("invoice_date",   cur.get("invoice_date")),
        "vendor_name":    fields.get("vendor_name",    cur.get("vendor_name")),
        "vendor_details": fields.get("vendor_details", cur.get("vendor_details")),
        "total_amount":   fields.get("total_amount",   cur.get("total_amount")),
    }
    if new_data["total_amount"] not in (None, ""):
        try:
            new_data["total_amount"] = float(new_data["total_amount"])
        except:
            pass

    missing = compute_missing(new_data)
    with _conn(db_path) as con:
        con.execute("""
            UPDATE invoices
               SET invoice_number=?,
                   invoice_date=?,
                   vendor_name=?,
                   vendor_details=?,
                   total_amount=?,
                   missing=?,
                   updated_at=?
             WHERE file=?;
        """, (
            new_data["invoice_number"], new_data["invoice_date"],
            new_data["vendor_name"], new_data["vendor_details"], new_data["total_amount"],
            missing, now, file_name
        ))
        con.commit()
    return True

def soft_delete(file_name: str, db_path=DEFAULT_DB):
    init_db(db_path)
    with _conn(db_path) as con:
        con.execute("UPDATE invoices SET is_deleted=1, updated_at=? WHERE file=? AND is_deleted=0;", (_now(), file_name))
        con.commit()

def restore(file_name: str, db_path=DEFAULT_DB):
    init_db(db_path)
    with _conn(db_path) as con:
        con.execute("UPDATE invoices SET is_deleted=0, updated_at=? WHERE file=?;", (_now(), file_name))
        con.commit()

def purge(file_name: str, db_path=DEFAULT_DB):
    init_db(db_path)
    with _conn(db_path) as con:
        con.execute("DELETE FROM invoices WHERE file=?;", (file_name,))
        con.commit()

def update_invoice_entities(file_name: str, entities: dict, db_path=DEFAULT_DB):
    """
    Frontend'ten gelen düzenlemeleri DB'ye işler.
    Yalnızca bilinen alanları günceller ve 'missing'i yeniden hesaplar.
    """
    init_db(db_path)
    cur = get_invoice(file_name, include_deleted=True, db_path=db_path)
    if not cur:
        return False

    allowed = ["invoice_number", "invoice_date", "vendor_name", "vendor_details", "total_amount"]
    new_data = {k: entities.get(k, cur.get(k)) for k in allowed}

    if new_data["total_amount"] not in (None, ""):
        try:
            new_data["total_amount"] = float(new_data["total_amount"])
        except:
            pass

    missing = compute_missing(new_data)
    now = _now()

    with _conn(db_path) as con:
        con.execute("""
            UPDATE invoices
               SET invoice_number=?,
                   invoice_date=?,
                   vendor_name=?,
                   vendor_details=?,
                   total_amount=?,
                   missing=?,
                   updated_at=?
             WHERE file=?;
        """, (
            new_data["invoice_number"], new_data["invoice_date"],
            new_data["vendor_name"], new_data["vendor_details"], new_data["total_amount"],
            missing, now, file_name
        ))
        con.commit()
    return True

