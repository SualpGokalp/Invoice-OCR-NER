from typing import Dict, List, Union
import os
import cv2
import pytesseract
import numpy as np
from pydantic import BaseModel
import traceback

# Güvenli import (my_definition)
try:
    from my_definition import (
        grayscale,
        noise_removal,
        remove_borders,
        build_tesseract_config,
        imread_unicode,
    )
except ImportError as e:
    raise ImportError(f"my_definition.py bulunamadı veya eksik fonksiyonlar var: {e}")

# Güvenli import (ner_extraction)
try:
    from ner_extraction import ner_from_text
except ImportError as e:
    def ner_from_text(_):
        print(f"[WARN] ner_extraction.py bulunamadı: {e}")
        return {}

# DB helper güvenli import
try:
    from db import init_db, upsert_invoice, get_invoice, list_invoices, update_invoice_entities
except ImportError:
    def init_db(): pass
    def upsert_invoice(**kwargs): pass
    def get_invoice(file_name: str): return None
    def list_invoices(): return []
    def update_invoice_entities(file_name: str, entities: Dict[str, str]): pass

# settings güvenli import
try:
    from settings import LANGS, PSM_TRY, OUT_OCR, OUT_CROP, REQUIRED_FIELDS
except ImportError as e:
    raise ImportError(f"settings.py bulunamadı veya eksik: {e}")

# ---- GEÇİŞ: entities değerleri için esnek tip ----
JSONPrimitive = Union[str, int, float, None]

class OCRResult(BaseModel):
    classification: str
    entities: Dict[str, JSONPrimitive]   # <<< ESKİ: Dict[str, str] -> YENİ: JSONPrimitive
    missing: List[str]
    ocr_text: str
    ocr_path: str
    crop_path: str
    file_name: str

def ensure_dirs():
    OUT_OCR.mkdir(parents=True, exist_ok=True)
    OUT_CROP.mkdir(parents=True, exist_ok=True)
    init_db()

def preprocess_for_ocr(bgr_img: np.ndarray) -> np.ndarray:
    try:
        gray = grayscale(bgr_img)
        bw = noise_removal(gray)
        crop = remove_borders(bw)
        return crop
    except Exception as e:
        raise RuntimeError(f"Ön işleme hatası: {e}")

def ocr_with_fallback(img_bw: np.ndarray) -> str:
    text_final = ""
    for psm in PSM_TRY:
        try:
            cfg = build_tesseract_config(lang=LANGS, psm=psm)
            text = pytesseract.image_to_string(img_bw, config=cfg)
            if len(text.strip()) >= 25:
                text_final = text
                break
            text_final = text
        except Exception as e:
            print(f"[WARN] OCR PSM {psm} hatası: {e}")
    return text_final

def row_from_entities(file_name: str, entities: Dict[str, JSONPrimitive]) -> Dict[str, JSONPrimitive]:
    return {
        "file": file_name,
        "invoice_number": entities.get("invoice_number"),
        "invoice_date": entities.get("invoice_date"),
        "vendor_name": entities.get("vendor_name"),
        "vendor_details": entities.get("vendor_details"),
        "total_amount": entities.get("total_amount"),
    }

def find_missing_fields(row: Dict[str, JSONPrimitive]) -> List[str]:
    return [k for k in REQUIRED_FIELDS if not row.get(k)]

def simple_classify(ocr_text: str) -> str:
    t = ocr_text.lower()
    if "fatura" in t or "invoice" in t:
        return "Invoice"
    if "electric" in t or "elektrik" in t:
        return "Utility Bill"
    return "Document"

def process_uploaded_bytes(file_name: str, file_bytes: bytes) -> OCRResult:
    try:
        ensure_dirs()

        file_np = np.frombuffer(file_bytes, np.uint8)
        img = cv2.imdecode(file_np, cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError("Görsel açılamadı. Geçerli bir JPG yükleyin.")

        crop = preprocess_for_ocr(img)

        crop_path = str((OUT_CROP / f"{os.path.splitext(file_name)[0]}_crop.jpg").as_posix())
        cv2.imwrite(crop_path, crop)

        ocr_text = ocr_with_fallback(crop)

        ocr_txt_path = str((OUT_OCR / f"{os.path.splitext(file_name)[0]}.txt").as_posix())
        with open(ocr_txt_path, "w", encoding="utf-8-sig") as f:
            f.write(ocr_text)

        # NER
        try:
            entities: Dict[str, JSONPrimitive] = ner_from_text(ocr_text) or {}
        except Exception as e:
            print(f"[WARN] NER hatası: {e}")
            entities = {}

        # Missing fields
        row = row_from_entities(file_name, entities)
        missing = find_missing_fields(row)

        # Classification
        cls = simple_classify(ocr_text)

        # DB upsert
        try:
            upsert_invoice(
                file_name=file_name,
                entities=entities,
                ocr_path=os.path.relpath(ocr_txt_path),
                crop_path=os.path.relpath(crop_path),
                ocr_text=ocr_text,
            )
        except Exception as e:
            print(f"[WARN] DB kaydı yapılamadı: {e}")

        return OCRResult(
            classification=cls,
            entities=entities,
            missing=missing,
            ocr_text=ocr_text,
            ocr_path=ocr_txt_path,
            crop_path=crop_path,
            file_name=file_name,
        )

    except Exception as e:
        tb = traceback.format_exc()
        print(f"[ERROR] process_uploaded_bytes hata: {e}\n{tb}")
        raise RuntimeError(f"OCR/NER işleme sırasında hata: {e}")
