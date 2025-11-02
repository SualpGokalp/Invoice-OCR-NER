# -*- coding: utf-8 -*-
"""
Hızlı toplu işleyici (yalnızca GRAY varyant):
- Varyant: GRAY (grayscale + noise_removal)
- PSM sırası: 6, 11, 4, 3
- Dil: "tur+eng" (gerekirse "eng" devre dışı bırakılabilir)
- Her denemede NER'e ver; missing==0 olursa DERHAL DUR
- OUT klasörlerine: orijinal, gray, BEST(grey), OCR metni, NER JSON kaydeder.
- DB'ye upsert eder.

Kullanım:
    python test_batch.py test
( 'test' klasöründe .jpg/.jpeg dosyaları olsun )
"""

import os
import sys
import json
from pathlib import Path
import cv2
import pytesseract

from my_definition import (
    imread_unicode,
    grayscale,
    noise_removal,
    build_tesseract_config,
)
from ner_extraction import ner_from_text
from db import init_db, upsert_invoice

# ---- Parametreler ----
PSM_ORDER   = [6, 11, 4, 3]
LANGS_ORDER = ["tur+eng"]     # istersen ["tur+eng","eng"] yapabilirsin
OEM         = 1               # LSTM-only
REQUIRED_FIELDS = ["invoice_number", "invoice_date", "vendor_name", "total_amount"]

# ---- OUT klasörleri ----
OUT_DIR      = Path("out")
OUT_ORIG     = OUT_DIR / "orig"
OUT_VARIANTS = OUT_DIR / "variants"
OUT_BEST     = OUT_DIR / "best"
OUT_OCR      = OUT_DIR / "ocr"
OUT_ENT      = OUT_DIR / "entities"
for p in [OUT_DIR, OUT_ORIG, OUT_VARIANTS, OUT_BEST, OUT_OCR, OUT_ENT]:
    p.mkdir(parents=True, exist_ok=True)


def score_missing(ents: dict) -> int:
    return sum(1 for k in REQUIRED_FIELDS if not ents.get(k))


def preprocess_gray_variant(bgr_img):
    """Grayscale + noise removal (eşikleme yok, skew yok)."""
    g = grayscale(bgr_img)
    g = noise_removal(g)
    return g


def try_ocr(image, psm: int, lang: str):
    cfg = build_tesseract_config(lang=lang, psm=psm, oem=OEM)
    txt = pytesseract.image_to_string(image, config=cfg).strip()
    ents = ner_from_text(txt) or {}
    miss = score_missing(ents)
    return {
        "text": txt,
        "entities": ents,
        "missing_cnt": miss,
        "length": len(txt),
        "psm": psm,
        "lang": lang,
        "variant": "gray",
    }


def better(a, b):
    """b, a'dan daha iyi mi? (daha az missing; eşitlikte daha uzun metin)"""
    if a is None:
        return True
    if b["missing_cnt"] < a["missing_cnt"]:
        return True
    if b["missing_cnt"] == a["missing_cnt"] and b["length"] > a["length"]:
        return True
    return False


def iter_jpgs(folder: Path):
    pats = ("*.jpg", "*.jpeg", "*.JPG", "*.JPEG")
    files = []
    for pat in pats:
        files.extend(folder.glob(pat))
    uniq = {}
    for f in files:
        uniq[f.name.lower()] = f
    return list(uniq.values())


def save_outputs(fname: str, orig_img, gray_img, best_dict):
    stem = os.path.splitext(fname)[0]

    # orijinal kopya
    try:
        cv2.imwrite(str(OUT_ORIG / f"{stem}.jpg"), orig_img)
    except Exception:
        pass

    # gray varyant kopyası
    try:
        cv2.imwrite(str(OUT_VARIANTS / f"{stem}_gray.jpg"), gray_img)
    except Exception:
        pass

    # BEST: gray olduğu için aynısını kaydediyoruz
    try:
        cv2.imwrite(str(OUT_BEST / f"{stem}_BEST_gray_psm{best_dict['psm']}_{best_dict['lang']}.jpg"), gray_img)
    except Exception:
        pass

    # OCR metni
    try:
        with open(OUT_OCR / f"{stem}.txt", "w", encoding="utf-8") as f:
            f.write(best_dict.get("text", "") or "")
    except Exception:
        pass

    # NER JSON
    try:
        with open(OUT_ENT / f"{stem}.json", "w", encoding="utf-8") as f:
            json.dump(best_dict.get("entities", {}) or {}, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def process_one_file(fp: Path):
    fname = fp.name
    img = imread_unicode(str(fp))
    if img is None:
        print(f"[x] {fname}: okunamadı")
        return

    # Yalnızca GRAY varyantı
    gray = preprocess_gray_variant(img)

    best = None
    done = False
    for psm in PSM_ORDER:
        for lang in LANGS_ORDER:
            cand = try_ocr(gray, psm, lang)
            if better(best, cand):
                best = cand
            if cand["missing_cnt"] == 0:
                done = True
                break
        if done:
            break

    # OUT kayıtları
    save_outputs(fname, img, gray, best)

    # DB'ye kaydet (crop_path olarak BEST_gray dosyasını verdik)
    upsert_invoice(
        file_name=fname,
        entities=best["entities"],
        ocr_path=str(OUT_OCR / f"{os.path.splitext(fname)[0]}.txt"),
        crop_path=str(OUT_BEST / f"{os.path.splitext(fname)[0]}_BEST_gray_psm{best['psm']}_{best['lang']}.jpg"),
        ocr_text=best["text"],
    )

    # Log
    miss = [k for k in REQUIRED_FIELDS if not best["entities"].get(k)]
    if miss:
        print(f"[+] {fname}: eksik: {', '.join(miss)} "
              f"(psm={best['psm']}, lang={best['lang']}, var=gray, len={best['length']})")
    else:
        print(f"[+] {fname}: OK "
              f"(psm={best['psm']}, lang={best['lang']}, var=gray, len={best['length']})")


def main():
    in_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("test")
    if not in_dir.exists():
        print(f"[!] Klasör yok: {in_dir}")
        sys.exit(1)

    init_db()

    files = iter_jpgs(in_dir)
    if not files:
        print(f"[!] '{in_dir}' içinde JPG bulunamadı.")
        sys.exit(1)

    print(f"[i] {len(files)} dosya bulundu. İşleniyor...\n")
    for fp in files:
        try:
            process_one_file(fp)
        except Exception as e:
            print(f"[x] {fp.name}: HATA -> {e}")

    print("\n[i] Tamamlandı. Kayıtlar data/invoices.db ve out/ klasöründedir.")


if __name__ == "__main__":
    main()
