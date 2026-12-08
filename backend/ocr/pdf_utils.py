"""
PDF utilities using pure-wheel pypdf + pypdfium2 (no Poppler or fitz DLL issues).
Supports fast digital PDF text-layer extraction as well as 300-DPI rendering
for scanned PDFs.
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
from pypdf import PdfReader
import pypdfium2 as pdfium

log = logging.getLogger("ldocr.pdf_utils")

DEFAULT_DPI = 300


def extract_digital_text(path: str | Path) -> str:
    """Extract embedded text layer from a digital PDF if present."""
    try:
        reader = PdfReader(str(path))
        chunks: list[str] = []
        for page in reader.pages:
            txt = (page.extract_text() or "").strip()
            if txt:
                chunks.append(txt)
        return "\n\n".join(chunks).strip()
    except Exception as exc:
        log.warning("pypdf text extraction failed for %s: %s", path, exc)
        return ""


def pdf_to_images(path: str | Path, dpi: int = DEFAULT_DPI, max_pages: int = 25) -> list[np.ndarray]:
    """Render PDF pages to BGR numpy arrays at `dpi` resolution."""
    images: list[np.ndarray] = []
    scale = dpi / 72.0
    doc = pdfium.PdfDocument(str(path))
    try:
        count = min(len(doc), max_pages)
        for idx in range(count):
            page = doc[idx]
            bitmap = page.render(scale=scale)
            pil_img = bitmap.to_pil().convert("RGB")
            images.append(np.array(pil_img)[:, :, ::-1].copy())
            page.close()
    finally:
        doc.close()
    return images


def page_count(path: str | Path) -> int:
    doc = pdfium.PdfDocument(str(path))
    try:
        return len(doc)
    finally:
        doc.close()
