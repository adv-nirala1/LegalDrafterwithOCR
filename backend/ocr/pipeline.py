"""
Unified OCR -> Classification -> Regex + Ollama Extraction -> SQLite Pipeline.
Used identically by File Upload, Mobile QR Upload, Scanner, Batch Folder, and Watch Folder.
"""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from typing import Any, Callable

import cv2
import numpy as np

from backend.config import PREPROCESSED_DIR, SUPPORTED_IMAGE_EXT, SUPPORTED_PDF_EXT
from backend.database import DatabaseManager, DocumentRecord, get_db_manager
from backend.extractors.id_extractor import extract_id_fields, normalise_doc_number
from backend.extractors.ollama_client import extract_id_with_ollama, is_available as ollama_available
from backend.ocr.engine import get_engine
from backend.ocr.pdf_utils import extract_digital_text, pdf_to_images
from backend.ocr.preprocess import load_image_bgr, preprocess_for_ocr

log = logging.getLogger("ldocr.pipeline")

EventCallback = Callable[[str, dict[str, Any]], None]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _merge_ollama_fields(base: dict[str, Any], ai_data: dict[str, Any] | None) -> dict[str, Any]:
    if not ai_data:
        return base
    merged = dict(base)
    keys = (
        "document_type", "name", "father_name", "mother_name", "husband_name",
        "dob", "age", "gender", "mobile_number", "address", "city",
        "district", "state", "pincode", "document_number",
        "aadhaar_number", "pan_number", "dl_number", "voter_number", "passport_number",
    )
    for k in keys:
        val = str(ai_data.get(k) or "").strip()
        if val and val.lower() not in ("null", "none", "n/a"):
            # Do not let Ollama overwrite a strong regex doc_type with 'custom'
            if k == "document_type" and val == "custom" and merged.get("document_type") not in ("", "custom", "unknown"):
                continue
            merged[k] = val
    return merged


def process_document_file(
    file_path: str | Path,
    *,
    source_method: str = "upload",
    db_manager: DatabaseManager | None = None,
    emit: EventCallback | None = None,
    session_id: str | None = None,
) -> dict[str, Any]:
    """Run complete preprocessing, OCR, classification, extraction, and DB storage."""
    path = Path(file_path)
    dbm = db_manager or get_db_manager()
    settings = dbm.get_settings()

    def _emit(event: str, payload: dict[str, Any]) -> None:
        if emit:
            try:
                if session_id:
                    payload = {**payload, "session_id": session_id}
                emit(event, payload)
            except Exception:
                pass

    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    ext = path.suffix.lower()
    if ext not in (SUPPORTED_IMAGE_EXT | SUPPORTED_PDF_EXT):
        raise ValueError(f"Unsupported file type: {ext}")

    f_hash = sha256_file(path)
    _emit("ocr_started", {"filename": path.name, "source_method": source_method})

    pref_engine = settings.get("ocr_engine", "auto")
    use_ollama = settings.get("use_ollama", "true").lower() == "true"
    ollama_model = settings.get("ollama_model", "qwen3:4b")

    raw_texts: list[str] = []
    confidences: list[float] = []
    engine_used = pref_engine
    preview_path = ""

    try:
        if ext in SUPPORTED_PDF_EXT:
            digital_text = extract_digital_text(path)
            images = pdf_to_images(path, dpi=220, max_pages=15)
            if images:
                clean0 = preprocess_for_ocr(images[0])
                prev_file = PREPROCESSED_DIR / f"{f_hash[:16]}_p0.png"
                cv2.imwrite(str(prev_file), clean0)
                preview_path = str(prev_file)

            if len(digital_text.strip()) >= 80:
                raw_texts.append(digital_text)
                confidences.append(0.99)
                engine_used = "pypdf-text"
            else:
                engine = get_engine()
                for idx, img in enumerate(images):
                    clean = preprocess_for_ocr(img)
                    agg = preprocess_for_ocr(img, aggressive=True)
                    if idx == 0 and not preview_path:
                        prev_file = PREPROCESSED_DIR / f"{f_hash[:16]}_p0.png"
                        cv2.imwrite(str(prev_file), clean)
                        preview_path = str(prev_file)
                    res = engine.read(clean, aggressive_img=agg, preferred_engine=pref_engine)
                    raw_texts.append(res.full_text)
                    confidences.append(res.avg_confidence)
                    engine_used = res.engine_used
        else:
            img = load_image_bgr(path)
            clean = preprocess_for_ocr(img)
            agg = preprocess_for_ocr(img, aggressive=True)
            prev_file = PREPROCESSED_DIR / f"{f_hash[:16]}_clean.png"
            cv2.imwrite(str(prev_file), clean)
            preview_path = str(prev_file)

            engine = get_engine()
            res = engine.read(clean, aggressive_img=agg, preferred_engine=pref_engine)
            raw_texts.append(res.full_text)
            confidences.append(res.avg_confidence)
            engine_used = res.engine_used

        full_text = "\n\n".join(t for t in raw_texts if t.strip()).strip()
        avg_conf = sum(confidences) / len(confidences) if confidences else 0.0

        _emit("ocr_completed", {
            "filename": path.name,
            "engine": engine_used,
            "confidence": round(avg_conf, 3),
            "text_length": len(full_text),
        })

        fields = extract_id_fields(full_text, ocr_confidence=avg_conf)

        # Optional local Ollama AI cleaning & normalization for ID cards
        if use_ollama and fields["document_type"] not in ("bail_order", "impugned_order") and full_text:
            if ollama_available(ollama_model):
                ai_fields = extract_id_with_ollama(full_text, model=ollama_model)
                fields = _merge_ollama_fields(fields, ai_fields)

        status = "failed" if not full_text else "pending_review"
        doc_num_norm = normalise_doc_number(fields.get("document_number", ""))

        with dbm.session() as db:
            record = DocumentRecord(
                document_type=fields.get("document_type", "custom"),
                status=status,
                name=fields.get("name", ""),
                father_name=fields.get("father_name", ""),
                mother_name=fields.get("mother_name", ""),
                husband_name=fields.get("husband_name", ""),
                dob=fields.get("dob", ""),
                age=fields.get("age", ""),
                gender=fields.get("gender", ""),
                mobile_number=fields.get("mobile_number", ""),
                address=fields.get("address", ""),
                city=fields.get("city", ""),
                district=fields.get("district", ""),
                state=fields.get("state", ""),
                pincode=fields.get("pincode", ""),
                document_number=fields.get("document_number", ""),
                aadhaar_number=fields.get("aadhaar_number", ""),
                pan_number=fields.get("pan_number", ""),
                dl_number=fields.get("dl_number", ""),
                voter_number=fields.get("voter_number", ""),
                passport_number=fields.get("passport_number", ""),
                document_number_norm=doc_num_norm,
                ocr_engine=engine_used,
                ocr_confidence=avg_conf,
                raw_ocr_text=full_text,
                extracted_json=json.dumps(fields, ensure_ascii=False),
                source_method=source_method,
                original_file_path=str(path),
                preprocessed_image_path=preview_path,
                file_hash=f_hash,
                error_message="" if full_text else "No text could be extracted",
            )
            db.add(record)
            db.commit()
            db.refresh(record)
            out = record.to_dict()

        dbm.log_action(
            "extraction",
            entity_type="document",
            entity_id=out["id"],
            details=f"{source_method}: {path.name} -> {out['document_type']} (conf={avg_conf:.2f})",
        )
        _emit("extraction_completed", {"document": out})
        return out

    except Exception as exc:
        log.exception("Pipeline failed for %s", path)
        with dbm.session() as db:
            record = DocumentRecord(
                document_type="custom",
                status="failed",
                source_method=source_method,
                original_file_path=str(path),
                preprocessed_image_path=preview_path,
                file_hash=f_hash,
                error_message=str(exc),
            )
            db.add(record)
            db.commit()
            db.refresh(record)
            out = record.to_dict()
        dbm.log_action("extraction", entity_type="document", entity_id=out["id"], details=f"FAILED: {exc}")
        _emit("extraction_completed", {"document": out, "error": str(exc)})
        return out
