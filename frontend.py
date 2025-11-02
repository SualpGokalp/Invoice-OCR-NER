# -*- coding: utf-8 -*-
import streamlit as st
import requests
import json
from io import BytesIO
from fpdf import FPDF

BACKEND = st.secrets.get("BACKEND_URL", "http://localhost:8000")

st.set_page_config(page_title="Invoice Processor", layout="wide")

# --- Neon CSS ---
st.markdown(
    """
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@700&display=swap');
        html, body { background-color: #0b0c10 !important; }
        [data-testid="stAppViewContainer"], [data-testid="stToolbar"], [data-testid="stSidebar"], [data-testid="stDecoration"] {
            background-color: #0b0c10 !important; color: #00fff7 !important; font-family: 'Orbitron', monospace, sans-serif !important;
        }
        main > div > div > div { background: #1b1f24 !important; border-radius: 20px !important; padding: 1.5rem !important;
            box-shadow: 0 0 12px #00fff7, 0 0 24px #ff00d4, 0 0 40px #00fff7; border: 2px solid #00fff7 !important; color: #00fff7 !important; }
        h1, h2, h3, h4 { color: #ff00d4 !important; text-shadow: 0 0 8px #ff00d4,0 0 20px #ff00d4,0 0 40px #ff00d4; font-family: 'Orbitron', monospace, sans-serif !important; }
        .chip { display: inline-block; padding: 4px 10px; margin: 4px; border-radius: 12px; background: #2b2f36; border: 1px solid #ff00d4; font-size: 12px; }
        .extracted-box { background:#121a21; border-radius: 18px; padding: 1.2rem; box-shadow: inset 0 0 12px #00fff7aa, 0 0 18px #ff00d4cc; white-space: pre-wrap; }
        .muted { color:#9adadd; font-size:12px; }
    </style>
    """,
    unsafe_allow_html=True,
)

# --- Session State ---
if "entities" not in st.session_state:
    st.session_state.entities = None
if "edit_mode" not in st.session_state:
    st.session_state.edit_mode = False
if "entities_text" not in st.session_state:
    st.session_state.entities_text = ""
if "file_name" not in st.session_state:
    st.session_state.file_name = None
if "db_items" not in st.session_state:
    st.session_state.db_items = []
if "selected_file" not in st.session_state:
    st.session_state.selected_file = None

# --- Helpers ---
def latin1_safe(text):
    repl = {"ğ":"g","Ğ":"G","ü":"u","Ü":"U","ş":"s","Ş":"S","ı":"i","İ":"I","ö":"o","Ö":"O","ç":"c","Ç":"C"}
    for k,v in repl.items():
        text = text.replace(k, v)
    return text

@st.cache_data(show_spinner=False)
def get_required_fields():
    try:
        r = requests.get(f"{BACKEND}/required_fields", timeout=10)
        r.raise_for_status()
        return r.json().get("required", [])
    except Exception:
        return []

def create_pdf(data_dict):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=14)
    pdf.cell(200, 10, latin1_safe("Extracted Entities"), ln=True, align="L")
    pdf.ln(5)
    pdf.set_font("Arial", size=12)
    for key, value in data_dict.items():
        pdf.multi_cell(0, 8, latin1_safe(f"{key}: {value}"))
    return BytesIO(pdf.output(dest="S").encode("latin-1"))

def fetch_db_list():
    r = requests.get(f"{BACKEND}/invoices", timeout=15)
    r.raise_for_status()
    data = r.json()
    return data.get("items", [])

def fetch_one(file_name: str):
    r = requests.get(f"{BACKEND}/invoice/{file_name}", timeout=15)
    r.raise_for_status()
    return r.json()

def save_entities(file_name: str, entities: dict):
    r = requests.put(f"{BACKEND}/invoice/{file_name}", json={"entities": entities}, timeout=20)
    r.raise_for_status()
    return True

# --- Layout ---
left, right = st.columns([1, 1])

with left:
    st.markdown("<h1>🧾 Invoice Processor</h1>", unsafe_allow_html=True)
    st.markdown("<p>Upload a <strong>JPG</strong>, review OCR/NER, then edit missing fields inline.</p>", unsafe_allow_html=True)

    uploaded = st.file_uploader("Choose a JPG file", type=["jpg","jpeg"], label_visibility="collapsed")
    if uploaded is not None and st.button("🚀 Run OCR + NER (Upload)", use_container_width=True):
        try:
            files = {"file": (uploaded.name, uploaded.getvalue(), "image/jpeg")}
            r = requests.post(f"{BACKEND}/upload", files=files, timeout=90)
            r.raise_for_status()
            data = r.json()
            st.session_state.file_name = data.get("file_name", uploaded.name)
            st.session_state.entities = data.get("entities", {}) or {}
            st.session_state.entities_text = json.dumps(st.session_state.entities, indent=2, ensure_ascii=False)
            st.session_state.edit_mode = False
            st.success("OCR/NER tamam, DB'ye kaydedildi ✅")
        except Exception as e:
            st.error(f"Upload failed: {e}")

    st.markdown("### 📚 Database (Existing Invoices)")
    colA, colB = st.columns([1,1])
    with colA:
        if st.button("🔄 Refresh List", use_container_width=True):
            try:
                st.session_state.db_items = fetch_db_list()
                st.success(f"Listelendi ({len(st.session_state.db_items)})")
            except Exception as e:
                st.error(f"Liste alınamadı: {e}")
    with colB:
        if st.session_state.db_items:
            # Sadece dosya adları
            options = [it["file_name"] for it in st.session_state.db_items]
            sel = st.selectbox("Kayıt seç", options=options, index=0, label_visibility="collapsed")
            if sel and st.button("📥 Load Selected", use_container_width=True):
                try:
                    res = fetch_one(sel)
                    st.session_state.file_name = res.get("file_name", sel)
                    st.session_state.entities = res.get("entities", {}) or {}
                    st.session_state.entities_text = json.dumps(st.session_state.entities, indent=2, ensure_ascii=False)
                    st.session_state.edit_mode = False
                    st.success(f"Yüklendi: {st.session_state.file_name}")
                except Exception as e:
                    st.error(f"Kayıt çekilemedi: {e}")
        else:
            st.markdown("<span class='muted'>Önce Refresh List'e basın.</span>", unsafe_allow_html=True)

with right:
    st.markdown("### 🔍 Extracted / Editable Entities")
    if st.session_state.entities is not None:
        required = get_required_fields()
        missing = [k for k in required if not st.session_state.entities.get(k)]
        if missing:
            st.markdown("**Missing:** " + " ".join([f"<span class='chip'>{m}</span>" for m in missing]), unsafe_allow_html=True)
        else:
            st.markdown("**All required fields present.** ✅")

        c1, c2, c3 = st.columns(3)
        with c1:
            if not st.session_state.edit_mode and st.button("✏️ Edit JSON", use_container_width=True):
                st.session_state.edit_mode = True
        with c2:
            if st.session_state.edit_mode and st.button("💾 Save", use_container_width=True):
                try:
                    new_entities = json.loads(st.session_state.entities_text)
                    fn = st.session_state.file_name or "uploaded.jpg"
                    save_entities(fn, new_entities)
                    st.session_state.entities = new_entities
                    st.session_state.edit_mode = False
                    st.success("Saved changes ✅")
                except json.JSONDecodeError:
                    st.error("Invalid JSON format.")
                except Exception as e:
                    st.error(f"Save failed: {e}")
        with c3:
            if st.session_state.entities:
                pdf = create_pdf(st.session_state.entities)
                st.download_button(
                    label="⬇️ Download Extracted Entities (PDF)",
                    data=pdf,
                    file_name="extracted_entities.pdf",
                    mime="application/pdf",
                    use_container_width=True,
                )

        if st.session_state.edit_mode:
            st.session_state.entities_text = st.text_area(
                "Edit JSON",
                value=st.session_state.entities_text,
                height=360,
                label_visibility="collapsed",
            )
        else:
            st.json(st.session_state.entities)
    else:
        st.markdown("<span class='muted'>Henüz veri yok. Soldan upload yapın veya 'Refresh List' ile kayıt seçin.</span>", unsafe_allow_html=True)
