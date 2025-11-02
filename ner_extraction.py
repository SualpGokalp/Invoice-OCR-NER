# -*- coding: utf-8 -*-
import re
from datetime import datetime

# ---------- Yardımcılar ----------

def _clean(s: str) -> str:
    s = s.replace("\u200f", " ").replace("\u200e", " ")
    s = s.replace("—", "-").replace("–", "-")
    # bazı yaygın OCR karakterleri
    s = s.replace("’", "'").replace("“", '"').replace("”", '"')
    # çift nokta vb. ayırıcılar kalsın; sadece fazla boşluğu sadeleştir
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    return s.strip()

def _norm(s: str) -> str:
    tr = {
        "İ":"I","ı":"i","Ş":"S","ş":"s","Ğ":"G","ğ":"g",
        "Ü":"U","ü":"u","Ö":"O","ö":"o","Ç":"C","ç":"c"
    }
    s = "".join(tr.get(c, c) for c in s)
    return s.upper()

def _safe_float(v):
    if not v:
        return None
    v = v.replace(" ", "")
    if "," in v and "." in v:
        last = max(v.rfind(","), v.rfind("."))
        intp = re.sub(r"[.,]", "", v[:last])
        decp = v[last+1:]
        v = f"{intp}.{decp}"
    else:
        v = v.replace(".", "").replace(",", ".")
    try:
        return float(v)
    except:
        return None

def _pick_lines(text: str, start=0, end=6):
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return lines[start:end]

# ---------- Vendor (firma) ----------

def _vendor_head(text: str):
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return None, None

    # ilk 5 satırdan büyük-harf oranı yüksek satırı seç
    cand = []
    for l in lines[:5]:
        letters = [c for c in l if c.isalpha()]
        if not letters:
            continue
        cap = sum(c.isupper() for c in letters)
        if cap / max(1, len(letters)) > 0.6:
            cand.append(l)
    name = (cand[0] if cand else lines[0]).strip()

    details_block = _pick_lines(text, 1, 6)
    details = "\n".join(details_block) if details_block else None
    if details:
        details = re.sub(r"\s{2,}", " ", details).strip()

    return name, details

# ---------- Tarih ----------

def _find_date(text: str, textN: str):
    # 1) ISO: 2025-03-28 / 2025/03/28 / 2025.03.28
    m = re.search(r"(20\d{2})\s*[.\-/ ]\s*(\d{1,2})\s*[.\-/ ]\s*(\d{1,2})", text)
    if m:
        y, mth, d = m.groups()
        try:
            return datetime(int(y), int(mth), int(d)).strftime("%Y-%m-%d")
        except:
            pass

    # 2) 28.03.2025 / 28-03-2025 / 28/03/2025 / 28.03 2025
    m = re.search(r"(\d{1,2})\s*[.\-/ ]\s*(\d{1,2})\s*[.\-/ ]\s*(\d{2,4})", text)
    if m:
        d, mth, y = m.groups()
        if len(y) == 2:
            y = "20" + y
        try:
            return datetime(int(y), int(mth), int(d)).strftime("%Y-%m-%d")
        except:
            pass

    # 3) Bozulmuş 'TARIH' anahtarı: TAR…H
    m = re.search(r"TAR\S{0,3}H.{0,20}?(\d{1,2})\D{1,3}(\d{1,2})\D{1,3}(20?\d{2})", textN, re.S)
    if m:
        d, mth, y = m.groups()
        if len(y) == 2:
            y = "20" + y
        try:
            return datetime(int(y), int(mth), int(d)).strftime("%Y-%m-%d")
        except:
            pass

    # 4) Ayracsız: 28 03 2025 (riskli, en sona)
    m = re.search(r"(^|\D)(\d{1,2})\s+(\d{1,2})\s+(20\d{2})(\D|$)", text)
    if m:
        _, d, mth, y, _ = m.groups()
        try:
            return datetime(int(y), int(mth), int(d)).strftime("%Y-%m-%d")
        except:
            pass

    return None

# ---------- Fiş/Fatura No ----------

def _find_invoice_number(text: str, textN: str):
    """
    FİŞ/FATURA/BELGE/EVRAK/REF/PROVİZYON/Z NO varyasyonları;
    'NO' → 'N0/NU/NÜ' gibi OCR hataları toleranslı.
    """
    NO = r"(?:N[O0UÜ]|NO|NU|NÜ)"
    digits = r"([0-9]{3,10}(?:[/-][0-9]{1,4})?)"

    patterns = [
        rf"(?:F[I1]S|FIS|FIŞ|FIS|F!S)\s*{NO}[^0-9]{{0,6}}{digits}",
        rf"(?:FATURA|E[- ]?ARSIV|E[- ]?FATURA|EARSIV)\s*{NO}[^0-9]{{0,6}}{digits}",
        rf"(?:BELGE|EVRAK|S[Iİ]RA|Z)\s*{NO}[^0-9]{{0,6}}{digits}",
        rf"(?:REF(?:ERANS)?)\s*{NO}[^0-9]{{0,6}}{digits}",
        rf"(?:PROV[İI]ZYON)\s*{NO}[^0-9]{{0,6}}{digits}",
        # 'FIS ... 0522' gibi 'NO' olmadan da kısa takip
        r"(?:F[I1]S|FIS|FIŞ).{0,6}[:#-]?\s*([0-9]{3,10})",
        # 'FTR NO', 'FAT NO' gibi kısaltmalar
        rf"(?:FTR|FAT)\s*{NO}[^0-9]{{0,6}}{digits}",
    ]

    for p in patterns:
        m = re.search(p, textN)
        if m:
            val = m.group(1)
            val = val.replace("O", "0").replace("o", "0")
            return re.sub(r"[^0-9/\-]", "", val)

    # ---- Son çare heuristik ----
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    for l in lines[:12]:
        if re.search(r"\d{1,2}:\d{2}", l):  # saat
            continue
        cands = re.findall(r"\b(\d{3,6})\b", l)
        cands = [c for c in cands if not re.search(r"\d{7,}", l)]
        if re.search(r"\d+[.,]\d{2}", l):
            continue
        if cands:
            return cands[0]
    return None

# ---------- Toplam Tutar ----------

def _find_total(text: str, textN: str):
    money_rx = r"([0-9]{1,3}(?:\.[0-9]{3})*(?:,[0-9]{2})|[0-9]+,[0-9]{2})"

    # güçlü anahtarlar (genişlettik)
    keys = [
        r"GENEL\s*TOPLAM", r"TOPLAM\s*TUTAR", r"TOPLAM",
        r"ODENECEK\s*TUTAR", r"ODENECEK", r"TUTAR",
        r"KDV\s*DAH[Iİ]L\s*TOPLAM", r"TOPLAM\s*KDV\s*DAH[Iİ]L",
        r"KDV\s*DAH[Iİ]L", r"TUTAR\s*TOPLAM", r"ALINAN\s*TOPLAM",
    ]
    for k in keys:
        m = re.search(rf"{k}\D{{0,15}}{money_rx}", textN, re.S)
        if m:
            amt = m.group(m.lastindex)
            f = _safe_float(amt)
            if f is not None:
                return f"{f:.2f}"

    # Kredi kartı/Nakit satırlarından (fallback)
    pay_keys = [r"KRED[Iİ]\s*KART[Iİ]", r"NAK[Iİ]T", r"ODEME"]
    for k in pay_keys:
        m = re.search(rf"{k}.*?{money_rx}", textN, re.S)
        if m:
            amt = m.group(m.lastindex)
            f = _safe_float(amt)
            if f is not None and f > 0:
                return f"{f:.2f}"

    # Fallback: metindeki en büyük para değeri (bonus/puan satırlarını ele)
    lines = [ln for ln in text.splitlines() if ln.strip()]
    vals = []
    for ln in lines:
        if re.search(r"KAZANC|PUAN|MAXIPUAN|PUANINIZ|BONUS", _norm(ln)):
            continue
        for m in re.findall(money_rx, ln):
            f = _safe_float(m)
            if f is not None:
                vals.append(f)
    if vals:
        return f"{max(vals):.2f}"
    return None

# ---------- DIŞA AÇIK API ----------

def ner_from_text(raw_text: str) -> dict:
    """
    OCR metninden:
      - invoice_number
      - invoice_date (YYYY-MM-DD)
      - vendor_name
      - vendor_details
      - total_amount (onluk nokta)
    döndürür.
    """
    text  = _clean(raw_text)
    textN = _norm(text)

    vendor_name, vendor_details = _vendor_head(text)
    invoice_date   = _find_date(text, textN)
    invoice_number = _find_invoice_number(text, textN)
    total_amount   = _find_total(text, textN)

    if vendor_details and len(vendor_details) > 350:
        vendor_details = vendor_details[:350].rstrip() + "…"

    return {
        "invoice_number": invoice_number,
        "invoice_date":   invoice_date,
        "vendor_name":    vendor_name,
        "vendor_details": vendor_details,
        "total_amount":   total_amount
    }
