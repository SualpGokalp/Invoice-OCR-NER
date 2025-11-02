# 🧾 Invoice OCR & NER Processing System

![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)
![FastAPI](https://img.shields.io/badge/FastAPI-0.68+-green.svg)
![Streamlit](https://img.shields.io/badge/Streamlit-1.0+-red.svg)
![License](https://img.shields.io/badge/License-MIT-yellow.svg)

**Computer Engineering Graduation Project** - An intelligent invoice processing system that extracts key information using OCR and Named Entity Recognition.

## 🚀 Features

- **Smart OCR Processing** - Advanced image preprocessing for better text recognition
- **Named Entity Recognition** - Automatic extraction of invoice fields (number, date, vendor, amount)
- **Web Interface** - User-friendly Streamlit dashboard
- **REST API** - FastAPI backend for integration
- **Database Management** - SQLite with soft delete and search capabilities
- **Batch Processing** - Support for multiple invoice processing

## 🛠️ Tech Stack

- **Backend**: FastAPI, Python
- **Frontend**: Streamlit
- **OCR**: Tesseract, OpenCV
- **Database**: SQLite
- **Image Processing**: OpenCV, NumPy

## 📦 Installation

### Prerequisites
- Python 3.8+
- Tesseract OCR
- Turkish language data for Tesseract

### Setup
```bash
# Clone repository
git clone https://github.com/yourusername/invoice-ocr-ner.git
cd invoice-ocr-ner

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt