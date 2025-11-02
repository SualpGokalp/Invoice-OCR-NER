# -*- coding: utf-8 -*-
from typing import Dict, Union
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# OCR + NER pipeline
from model import process_uploaded_bytes, REQUIRED_FIELDS

# DB fonksiyonları
from db import (
    get_invoice,
    list_invoices,
    update_invoice_entities,
    upsert_invoice,
)

# ---------------- FastAPI ----------------
app = FastAPI(title="OCR+NER Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # istersen kendi frontend domain(ler)ini yaz
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Esnek tip: str / int / float / None
JSONPrimitive = Union[str, int, float, None]

class UpdatePayload(BaseModel):
    entities: Dict[str, JSONPrimitive]

@app.get("/health")
def health():
    return {"ok": True}

@app.get("/required_fields")
def required_fields():
    return {"required": REQUIRED_FIELDS}

@app.post("/upload")
async def upload(file: UploadFile = File(...)):
    if not file.filename.lower().endswith((".jpg", ".jpeg")):
        raise HTTPException(status_code=400, detail="Sadece JPG/JPEG dosyaları kabul edilir.")

    contents = await file.read()
    # model.process_uploaded_bytes hem OUT_* klasörlerine yazıyor
    # hem de DB'ye upsert ediyor (model.py içinde upsert_invoice çağrısı var).
    result = process_uploaded_bytes(file.filename, contents)

    # Pydantic model -> dict
    return result.model_dump()

@app.get("/invoices")
def invoices():
    rows = list_invoices() or []
    items = []
    for row in rows:
        entities = {
            "invoice_number": row.get("invoice_number"),
            "invoice_date":   row.get("invoice_date"),
            "vendor_name":    row.get("vendor_name"),
            "vendor_details": row.get("vendor_details"),
            "total_amount":   row.get("total_amount"),
        }
        missing_fields = [k for k in REQUIRED_FIELDS if not entities.get(k)]
        items.append({
            "file_name": row.get("file"),
            "entities": entities,
            "missing": missing_fields,
        })
    return {"items": items}

@app.get("/invoice/{file_name}")
def get_one(file_name: str):
    row = get_invoice(file_name)
    if not row:
        raise HTTPException(status_code=404, detail="Invoice not found")
    entities = {
        "invoice_number": row.get("invoice_number"),
        "invoice_date":   row.get("invoice_date"),
        "vendor_name":    row.get("vendor_name"),
        "vendor_details": row.get("vendor_details"),
        "total_amount":   row.get("total_amount"),
    }
    missing_fields = [k for k in REQUIRED_FIELDS if not entities.get(k)]
    return {
        "file_name": row.get("file"),
        "entities": entities,
        "missing": missing_fields,
    }

@app.put("/invoice/{file_name}")
def update_one(file_name: str, payload: UpdatePayload):
    ok = update_invoice_entities(file_name, payload.entities)
    if not ok:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return {"ok": True}
