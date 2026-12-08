"""
Application configuration for LegalDrafterOCR (offline-first).
Auto-detects local Windows binaries: Tesseract OCR, NAPS2, ONLYOFFICE DesktopEditors,
and local Ollama service on 127.0.0.1:11434.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

BASE_DIR: Path = Path(__file__).resolve().parent.parent
BACKEND_DIR: Path = Path(__file__).resolve().parent
STATIC_DIR: Path = BACKEND_DIR / "static"
PLUGIN_SRC_DIR: Path = BASE_DIR / "onlyoffice-plugin" / "legal-drafter-chc"

DATA_DIR: Path = Path(os.environ.get("LDOCR_DATA_DIR", BASE_DIR / "data"))
UPLOAD_DIR: Path = DATA_DIR / "uploads"
PREPROCESSED_DIR: Path = DATA_DIR / "preprocessed"
SCAN_DIR: Path = DATA_DIR / "scans"
DOCX_DIR: Path = DATA_DIR / "generated_docx"
EXPORT_DIR: Path = DATA_DIR / "exports"
DEFAULT_WATCH_DIR: Path = DATA_DIR / "watch_folder"
DEFAULT_DB_PATH: Path = DATA_DIR / "legal_drafter_ocr.db"

for _d in (
    DATA_DIR,
    UPLOAD_DIR,
    PREPROCESSED_DIR,
    SCAN_DIR,
    DOCX_DIR,
    EXPORT_DIR,
    DEFAULT_WATCH_DIR,
):
    _d.mkdir(parents=True, exist_ok=True)

SUPPORTED_IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
SUPPORTED_PDF_EXT = {".pdf"}
SUPPORTED_EXT = SUPPORTED_IMAGE_EXT | SUPPORTED_PDF_EXT

SERVER_HOST = os.environ.get("LDOCR_HOST", "0.0.0.0")
SERVER_PORT = int(os.environ.get("LDOCR_PORT", "8000"))

EASYOCR_LANGS = ["en", "hi"]
EASYOCR_CONFIDENCE_THRESHOLD = float(os.environ.get("LDOCR_OCR_THRESHOLD", "0.55"))

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_DEFAULT_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3:4b")
OLLAMA_TIMEOUT_SECS = int(os.environ.get("OLLAMA_TIMEOUT", "45"))


def find_tesseract() -> str | None:
    env_cmd = os.environ.get("TESSERACT_CMD")
    if env_cmd and Path(env_cmd).exists():
        return env_cmd
    which = shutil.which("tesseract")
    if which:
        return which
    candidates = [
        Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
        Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    return None


def find_naps2() -> str | None:
    env_cmd = os.environ.get("NAPS2_CMD")
    if env_cmd and Path(env_cmd).exists():
        return env_cmd
    which = shutil.which("NAPS2.Console.exe") or shutil.which("naps2")
    if which:
        return which
    candidates = [
        Path(r"C:\Program Files\NAPS2\NAPS2.Console.exe"),
        Path(r"C:\Program Files (x86)\NAPS2\NAPS2.Console.exe"),
        Path(r"C:\Program Files\NAPS2\NAPS2.exe"),
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    return None


def find_onlyoffice() -> str | None:
    env_cmd = os.environ.get("ONLYOFFICE_CMD")
    if env_cmd and Path(env_cmd).exists():
        return env_cmd
    which = shutil.which("DesktopEditors") or shutil.which("onlyoffice-desktopeditors")
    if which:
        return which
    candidates = [
        Path(r"C:\Program Files\ONLYOFFICE\DesktopEditors\DesktopEditors.exe"),
        Path(r"C:\Program Files (x86)\ONLYOFFICE\DesktopEditors\DesktopEditors.exe"),
        Path.home() / "AppData" / "Local" / "ONLYOFFICE" / "DesktopEditors" / "DesktopEditors.exe",
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    return None
