from pathlib import Path

# OCR language(s) – requires tesseract traineddata installed locally
LANGS = "tur+eng"
PSM_TRY = [6, 4, 3]

# Fields required for completeness check in UI
REQUIRED_FIELDS = ["invoice_number", "invoice_date", "vendor_name", "total_amount"]

# Output dirs (re‑use your batch pipeline structure)
BASE_DIR = Path(__file__).parent
OUT_DIR = BASE_DIR / "out"
OUT_OCR = OUT_DIR / "ocr"
OUT_CROP = OUT_DIR / "crop"

# Database path (your existing db.py should already use this)
DB_PATH = BASE_DIR / "data" / "invoices.db"
