import cv2
import numpy as np
import re

# -------- Genel yardımcılar --------
def build_tesseract_config(lang="tur+eng", psm=6, oem=3):
    return f'--oem {oem} --psm {psm} -l {lang}'

def grayscale(img):
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if len(img.shape) == 3 else img

def _clahe(gray):
    clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8,8))
    return clahe.apply(gray)

def _unsharp(gray):
    # hafif keskinleştirme
    blur = cv2.GaussianBlur(gray, (0,0), 1.0)
    sharp = cv2.addWeighted(gray, 1.5, blur, -0.5, 0)
    return sharp

def _upscale_if_needed(img, target_min_side=1100):
    h, w = img.shape[:2]
    s = max(h, w)
    if s < target_min_side:
        scale = target_min_side / s
        new_size = (int(w*scale), int(h*scale))
        return cv2.resize(img, new_size, interpolation=cv2.INTER_CUBIC)
    return img

def noise_removal(gray):
    # çok agresif olmayalım: bilateral, sonra median
    den = cv2.bilateralFilter(gray, 7, 50, 50)
    den = cv2.medianBlur(den, 3)
    return den

def _binarize_candidates(gray):
    # Aday-1: Otsu (metin siyah)
    g1 = cv2.GaussianBlur(gray, (5,5), 0)
    _, bw1 = cv2.threshold(g1, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    # Aday-2: Adaptif (sönük baskılar için)
    bw2 = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY, 31, 11
    )

    # Aday-3: İnvert adaptif (bazı fişlerde yararlı)
    bw3 = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY_INV, 31, 11
    )
    # Metin siyah olacak şekilde normalize edelim
    # (siyah oranı > beyaz oranı ise invert et)
    cands = []
    for bw in (bw1, bw2, bw3):
        black_ratio = (bw < 128).mean()
        if black_ratio > 0.8:  # neredeyse tamamı siyahsa invert et
            bw = cv2.bitwise_not(bw)
            black_ratio = (bw < 128).mean()
        cands.append((bw, black_ratio))
    return cands

def _choose_best_binary(cands):
    # hedef: siyah oranı %8–35 arası (çok az → silik, çok fazla → dolmuş)
    target_low, target_high = 0.08, 0.35
    best, best_score = None, 1e9
    for bw, r in cands:
        # aralığa yakın olan kazansın
        if r < target_low:
            score = (target_low - r)
        elif r > target_high:
            score = (r - target_high)
        else:
            score = 0.0
        if score < best_score:
            best, best_score = bw, score
    return best

def remove_borders(img_bin, margin=12):
    """
    Güvenli kırpma: en geniş (dış) konturu bulur, 
    dikdörtgene kırpar, kenarlarda küçük bir pay bırakır.
    img_bin: metin siyah/beyaz ikili görüntü (metin siyah)
    """
    if len(img_bin.shape) != 2:
        gray = grayscale(img_bin)
    else:
        gray = img_bin

    # metin siyahsa kontur aramak için invert edelim (metin beyaz gibi)
    inv = cv2.bitwise_not(gray)
    cnts, _ = cv2.findContours(inv, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return img_bin
    c = max(cnts, key=cv2.contourArea)
    x, y, w, h = cv2.boundingRect(c)
    x = max(0, x - margin); y = max(0, y - margin)
    xe = min(inv.shape[1], x + w + margin)
    ye = min(inv.shape[0], y + h + margin)
    cropped = img_bin[y:ye, x:xe]
    return cropped

def preprocess_for_ocr(bgr_img):
    """
    1) Büyütme  2) Gri  3) CLAHE + Unsharp  4) Gürültü azaltma
    5) Çoklu eşi̇kleme (Otsu/Adaptif) -> en iyi aday
    6) Güvenli kırpma
    """
    img = _upscale_if_needed(bgr_img, target_min_side=1300)
    g = grayscale(img)
    g = _clahe(g)
    g = _unsharp(g)
    g = noise_removal(g)

    cands = _binarize_candidates(g)
    bw = _choose_best_binary(cands)

    # Çok küçük parazitleri silelim (1–2 px noktalar)
    kernel = np.ones((2,2), np.uint8)
    bw = cv2.morphologyEx(bw, cv2.MORPH_OPEN, kernel, iterations=1)

    crop = remove_borders(bw, margin=14)
    return crop

import numpy as np
import cv2

def imread_unicode(path, flags=cv2.IMREAD_COLOR):
    """
    Windows'ta Türkçe/boşluklu dosya adlarını güvenle okumak için.
    cv2.imread yerine np.fromfile + cv2.imdecode kullanır.
    """
    try:
        data = np.fromfile(str(path), dtype=np.uint8)
        if data.size == 0:
            return None
        return cv2.imdecode(data, flags)
    except Exception:
        # Son çare: klasik imread
        return cv2.imread(str(path), flags)

