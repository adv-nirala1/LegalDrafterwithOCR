"""
LegalDrafterOCR FastAPI + Socket.IO + Native WebSocket Server.
100% offline-first local LAN server integrating:
  - Smart Document OCR & Auto-Fill (Upload, Mobile QR, Scanner, Batch, Watch Folder)
  - Legal Drafter Pro (Chhattisgarh HC Cause Title from ID, Bail from Lower Court Order,
    Writ from Impugned Order, Rules 2007 Checker, Court DOCX Generator)
  - ONLYOFFICE DesktopEditors Word Integration & Lawyer Plugin API
"""
from __future__ import annotations

import asyncio
import json
import logging
import shutil
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import socketio
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from backend.config import (
    BASE_DIR,
    SERVER_PORT,
    STATIC_DIR,
    SUPPORTED_EXT,
    UPLOAD_DIR,
    find_naps2,
    find_onlyoffice,
    find_tesseract,
)
from backend.database import AuditLog, DocumentRecord, LegalCase, MobileSession, get_db_manager
from backend.extractors.id_extractor import extract_id_fields, normalise_doc_number
from backend.extractors.legal_drafter import (
    KINDS,
    check_chc_rules,
    draft_from_order,
    format_cause_title_from_id,
)
from backend.extractors.ollama_client import list_models as list_ollama_models
from backend.ocr.pipeline import process_document_file
from backend.schemas import (
    BatchAttachFolderRequest,
    BatchFolderRequest,
    CauseTitleFieldsRequest,
    CauseTitleInsertRequest,
    ExtractTextRequest,
    DocumentUpdate,
    DocxExportRequest,
    DocumentDraftLinkRequest,
    DraftFromOrderRequest,
    LegalCaseSaveRequest,
    ScanRequest,
    SettingsUpdate,
)
from backend.services import onlyoffice_service, qr_service, scanner_service
from backend.services.docx_builder import build_chc_docx
from backend.services.exporter import export_records
from backend.services.watcher_service import WatchFolderService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("ldocr.server")

# ----------------------------------------------------------------------
# Socket.IO + Native WebSocket Broadcaster
# ----------------------------------------------------------------------
sio = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins="*")
_ws_clients: set[WebSocket] = set()
_main_loop: asyncio.AbstractEventLoop | None = None


async def _broadcast_async(event: str, payload: dict[str, Any]) -> None:
    await sio.emit(event, payload)
    msg = json.dumps({"event": event, "data": payload}, ensure_ascii=False)
    dead: list[WebSocket] = []
    for ws in list(_ws_clients):
        try:
            await ws.send_text(msg)
        except Exception:
            dead.append(ws)
    for ws in dead:
        _ws_clients.discard(ws)


def emit_event_sync(event: str, payload: dict[str, Any]) -> None:
    """Thread-safe event emitter callable from sync worker threads & watchdog."""
    if _main_loop and _main_loop.is_running():
        asyncio.run_coroutine_threadsafe(_broadcast_async(event, payload), _main_loop)


# ----------------------------------------------------------------------
# Watch Folder Callback
# ----------------------------------------------------------------------
def _on_watched_file(path: Path) -> None:
    log.info("Watch folder detected new file: %s", path)
    emit_event_sync("file_uploaded", {"filename": path.name, "source_method": "watch"})
    process_document_file(path, source_method="watch", emit=emit_event_sync)


watcher_service = WatchFolderService(on_file=_on_watched_file)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _main_loop
    _main_loop = asyncio.get_running_loop()
    dbm = get_db_manager()
    settings = dbm.get_settings()
    if settings.get("watch_enabled", "false").lower() == "true" and settings.get("watch_folder"):
        try:
            watcher_service.start(settings["watch_folder"])
        except Exception as exc:
            log.warning("Could not start watch folder: %s", exc)
    yield
    watcher_service.stop()


api = FastAPI(title="LegalDrafterOCR", version="1.0.0", lifespan=lifespan)
api.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@sio.event
async def connect(sid, environ):
    log.debug("Socket.IO client connected: %s", sid)


@api.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    _ws_clients.add(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        _ws_clients.discard(websocket)


# ----------------------------------------------------------------------
# Health & Dashboard
# ----------------------------------------------------------------------
@api.get("/api/health")
def health():
    return {
        "status": "ok",
        "tesseract": bool(find_tesseract()),
        "naps2": bool(find_naps2()),
        "onlyoffice": bool(find_onlyoffice()),
        "ollama_models": list_ollama_models(),
        "lan_ip": qr_service.get_local_lan_ip(),
        "watch_running": watcher_service.running,
    }


@api.get("/api/dashboard")
def dashboard():
    dbm = get_db_manager()
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    with dbm.session() as db:
        total_docs = db.query(DocumentRecord).count()
        todays_scans = db.query(DocumentRecord).filter(DocumentRecord.created_at >= today_start).count()
        failed_ocr = db.query(DocumentRecord).filter(DocumentRecord.status == "failed").count()
        pending_review = db.query(DocumentRecord).filter(DocumentRecord.status == "pending_review").count()
        total_cases = db.query(LegalCase).count()
        recent_docs = [r.to_dict() for r in db.query(DocumentRecord).order_by(DocumentRecord.created_at.desc()).limit(10).all()]
    return {
        "cards": {
            "todays_scans": todays_scans,
            "total_documents": total_docs,
            "failed_ocr": failed_ocr,
            "pending_review": pending_review,
            "total_cases": total_cases,
        },
        "recent_documents": recent_docs,
        "capabilities": {
            "tesseract": bool(find_tesseract()),
            "naps2": bool(find_naps2()),
            "onlyoffice": onlyoffice_service.status(),
            "ollama_models": list_ollama_models(),
            "lan_ip": qr_service.get_local_lan_ip(),
            "watch_running": watcher_service.running,
        },
    }


# ----------------------------------------------------------------------
# File Upload & Batch Processing
# ----------------------------------------------------------------------
async def _save_upload(upload: UploadFile) -> Path:
    suffix = Path(upload.filename or "doc.png").suffix.lower() or ".png"
    if suffix not in SUPPORTED_EXT:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {suffix}")
    ts = int(time.time() * 1000)
    safe = "".join(c if c.isalnum() or c in "._-" else "_" for c in (upload.filename or f"upload{suffix}"))
    dest = UPLOAD_DIR / f"{ts}_{safe}"
    content = await upload.read()
    dest.write_bytes(content)
    return dest


@api.post("/api/upload")
async def upload_file(file: UploadFile = File(...)):
    dest = await _save_upload(file)
    dbm = get_db_manager()
    dbm.log_action("upload", entity_type="document", details=f"Uploaded {file.filename}")
    await _broadcast_async("file_uploaded", {"filename": file.filename, "source_method": "upload"})
    doc = await run_in_threadpool(process_document_file, dest, source_method="upload", emit=emit_event_sync)
    return {"document": doc}


def _create_batch_attachment(path: Path, filename: str, draft_id: str, draft_type: str, draft_name: str) -> dict[str, Any]:
    dbm = get_db_manager()
    linked = {"draft_id": draft_id, "draft_type": draft_type, "draft_name": draft_name}
    with dbm.session() as db:
        row = DocumentRecord(
            document_type="attached_document",
            status="attached",
            name=filename,
            ocr_engine="not-run",
            source_method="batch",
            original_file_path=str(path),
            extracted_json=json.dumps({"linked_draft": linked}, ensure_ascii=False),
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        result = row.to_dict()
    dbm.log_action("attach", entity_type="document", entity_id=result["id"], details=f"Attached {filename} to {draft_type} draft {draft_id} without OCR")
    return result


@api.post("/api/batch/attach")
async def batch_attach(
    files: list[UploadFile] = File(...),
    draft_id: str = Form(...),
    draft_type: str = Form(...),
    draft_name: str = Form(""),
):
    if not files:
        raise HTTPException(status_code=400, detail="Choose at least one file")
    results = []
    for uploaded in files:
        path = await _save_upload(uploaded)
        results.append(_create_batch_attachment(path, uploaded.filename or path.name, draft_id, draft_type, draft_name))
    return {"attached": len(results), "documents": results}


@api.post("/api/batch/attach-folder")
def batch_attach_folder(request: BatchAttachFolderRequest):
    folder = Path(request.folder_path).expanduser()
    if not folder.exists() or not folder.is_dir():
        raise HTTPException(status_code=400, detail=f"Folder not found: {request.folder_path}")
    files = [path for path in folder.rglob("*") if path.is_file() and path.suffix.lower() in SUPPORTED_EXT]
    results = []
    for source in files:
        destination = UPLOAD_DIR / f"{time.time_ns()}_{source.name}"
        shutil.copy2(source, destination)
        results.append(_create_batch_attachment(destination, source.name, request.draft_id, request.draft_type, request.draft_name))
    return {"attached": len(results), "documents": results}


@api.post("/api/batch/upload")
async def batch_upload(files: list[UploadFile] = File(...)):
    saved: list[tuple[str, Path]] = []
    failed: list[dict[str, str]] = []
    for f in files:
        try:
            dest = await _save_upload(f)
            saved.append((f.filename or dest.name, dest))
        except Exception as exc:
            failed.append({"filename": f.filename or "unknown", "error": str(exc)})

    results: list[dict[str, Any]] = []
    total = len(saved)
    for idx, (orig_name, dest) in enumerate(saved, start=1):
        doc = await run_in_threadpool(process_document_file, dest, source_method="batch", emit=emit_event_sync)
        results.append(doc)
        if doc.get("status") == "failed":
            failed.append({"filename": orig_name, "error": doc.get("error_message") or "OCR failed"})
        await _broadcast_async("batch_progress", {"processed": idx, "total": total, "filename": orig_name})

    return {"processed": len(results), "total": len(files), "failed": failed, "documents": results}


@api.post("/api/batch/folder")
async def batch_folder(req: BatchFolderRequest):
    folder = Path(req.folder_path)
    if not folder.exists() or not folder.is_dir():
        raise HTTPException(status_code=400, detail=f"Folder not found: {req.folder_path}")

    files = [p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED_EXT]
    if not files:
        return {"processed": 0, "total": 0, "failed": [], "documents": []}

    results: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    total = len(files)
    for idx, p in enumerate(files, start=1):
        doc = await run_in_threadpool(process_document_file, p, source_method="batch", emit=emit_event_sync)
        results.append(doc)
        if doc.get("status") == "failed":
            failed.append({"filename": p.name, "error": doc.get("error_message") or "OCR failed"})
        await _broadcast_async("batch_progress", {"processed": idx, "total": total, "filename": p.name})

    return {"processed": len(results), "total": total, "failed": failed, "documents": results}


# ----------------------------------------------------------------------
# Mobile QR Scan Workflow
# ----------------------------------------------------------------------
@api.post("/api/mobile/session")
def create_mobile_session(purpose: str = Query("ocr")):
    dbm = get_db_manager()
    session_id = qr_service.generate_session_id()
    lan_ip = qr_service.get_local_lan_ip()
    url = qr_service.build_mobile_upload_url(session_id, port=SERVER_PORT, host_override=lan_ip)
    with dbm.session() as db:
        db.add(MobileSession(session_id=session_id, status="waiting", target_purpose=purpose))
        db.commit()
    dbm.log_action("scan", entity_type="mobile_session", entity_id=session_id, details=f"QR created: {url}")
    return {
        "session_id": session_id,
        "url": url,
        "lan_ip": lan_ip,
        "port": SERVER_PORT,
        "qr_svg": qr_service.generate_qr_svg(url),
        "qr_png": qr_service.generate_qr_png_base64(url),
    }


@api.get("/api/mobile/session/{session_id}")
def get_mobile_session(session_id: str):
    dbm = get_db_manager()
    with dbm.session() as db:
        ms = db.get(MobileSession, session_id)
        if not ms:
            raise HTTPException(status_code=404, detail="Session not found")
        doc = db.get(DocumentRecord, ms.document_id).to_dict() if ms.document_id else None
        return {"session_id": ms.session_id, "status": ms.status, "document": doc}


@api.post("/api/mobile/upload/{session_id}")
async def mobile_upload_file(session_id: str, file: UploadFile = File(...)):
    dbm = get_db_manager()
    with dbm.session() as db:
        ms = db.get(MobileSession, session_id)
        if not ms:
            ms = MobileSession(session_id=session_id, status="received")
            db.add(ms)
        else:
            ms.status = "received"
        db.commit()

    dest = await _save_upload(file)
    dbm.log_action("upload", entity_type="mobile_session", entity_id=session_id, details=f"Mobile received {file.filename}")
    await _broadcast_async("file_uploaded", {"session_id": session_id, "filename": file.filename, "source_method": "mobile"})
    await _broadcast_async("document_received", {"session_id": session_id, "filename": file.filename})

    doc = await run_in_threadpool(
        process_document_file,
        dest,
        source_method="mobile",
        emit=emit_event_sync,
        session_id=session_id,
    )
    with dbm.session() as db:
        ms = db.get(MobileSession, session_id)
        if ms:
            ms.status = "completed"
            ms.document_id = doc["id"]
            db.commit()
    return {"status": "completed", "session_id": session_id, "document": doc}


@api.get("/mobile-upload/{session_id}", response_class=HTMLResponse)
async def mobile_upload_page(session_id: str):
    dbm = get_db_manager()
    with dbm.session() as db:
        ms = db.get(MobileSession, session_id)
        if ms and ms.status == "waiting":
            ms.status = "connected"
            db.commit()
    await _broadcast_async("mobile_connected", {"session_id": session_id})
    mobile_html = STATIC_DIR / "mobile.html"
    if mobile_html.exists():
        return HTMLResponse(mobile_html.read_text(encoding="utf-8").replace("__SESSION_ID__", session_id))
    return HTMLResponse(f"<h2>Mobile Upload Session: {session_id}</h2>")


# ----------------------------------------------------------------------
# Hardware Scanner Integration (NAPS2 / WIA / TWAIN)
# ----------------------------------------------------------------------
@api.get("/api/scanners")
def get_scanners():
    return scanner_service.list_scanners()


@api.post("/api/scanner/scan")
async def trigger_scan(req: ScanRequest):
    dbm = get_db_manager()
    settings = dbm.get_settings()
    scanner_name = req.scanner_name or settings.get("selected_scanner", "")
    try:
        out_path = await run_in_threadpool(
            scanner_service.scan_document,
            scanner_name=scanner_name,
            dpi=req.dpi,
            use_ui=req.use_ui,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    dbm.log_action("scan", entity_type="document", details=f"Scanned via {scanner_name or 'default'} -> {out_path.name}")
    await _broadcast_async("file_uploaded", {"filename": out_path.name, "source_method": "scanner"})
    doc = await run_in_threadpool(process_document_file, out_path, source_method="scanner", emit=emit_event_sync)
    return {"document": doc}


# ----------------------------------------------------------------------
# Document CRUD, Search, Export, Audit
# ----------------------------------------------------------------------
@api.get("/api/documents")
def list_documents(limit: int = 200, document_type: str = "", status: str = ""):
    dbm = get_db_manager()
    with dbm.session() as db:
        q = db.query(DocumentRecord)
        if document_type:
            q = q.filter(DocumentRecord.document_type == document_type)
        if status:
            q = q.filter(DocumentRecord.status == status)
        rows = q.order_by(DocumentRecord.created_at.desc()).limit(limit).all()
        return {"documents": [r.to_dict() for r in rows]}


@api.get("/api/search")
def search_documents(q: str = "", document_type: str = "", limit: int = 200):
    dbm = get_db_manager()
    rows = dbm.search_documents(q=q, document_type=document_type, limit=limit)
    return {"documents": [r.to_dict() for r in rows]}


@api.get("/api/documents/{doc_id}")
def get_document(doc_id: int):
    dbm = get_db_manager()
    with dbm.session() as db:
        row = db.get(DocumentRecord, doc_id)
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")
        return {"document": row.to_dict()}


@api.post("/api/extract/text")
def extract_text_fields(payload: ExtractTextRequest):
    return {"fields": extract_id_fields(payload.raw_text)}


@api.post("/api/documents/{doc_id}/link-draft")
def link_document_to_draft(doc_id: int, payload: DocumentDraftLinkRequest):
    dbm = get_db_manager()
    with dbm.session() as db:
        row = db.get(DocumentRecord, doc_id)
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")
        try:
            extracted = json.loads(row.extracted_json or "{}")
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=500, detail="Stored document fields are invalid") from exc
        extracted["linked_draft"] = payload.model_dump()
        row.extracted_json = json.dumps(extracted, ensure_ascii=False)
        db.commit()
        db.refresh(row)
        document = row.to_dict()
    dbm.log_action("link", entity_type="document", entity_id=doc_id, details=f"Linked OCR document to {payload.draft_type} draft {payload.draft_id}")
    return {"document": document}


@api.post("/api/documents/{doc_id}/process")
async def process_attached_document(doc_id: int):
    dbm = get_db_manager()
    with dbm.session() as db:
        row = db.get(DocumentRecord, doc_id)
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")
        if row.status != "attached":
            return {"document": row.to_dict()}
        source_path = Path(row.original_file_path)
        if not source_path.exists():
            raise HTTPException(status_code=404, detail="Attached source file is no longer available")
        try:
            extracted = json.loads(row.extracted_json or "{}")
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=500, detail="Stored attachment metadata is invalid") from exc
        link = extracted.get("linked_draft")
    result = await run_in_threadpool(process_document_file, source_path, source_method="batch", emit=emit_event_sync)
    if link:
        with dbm.session() as db:
            processed = db.get(DocumentRecord, result["id"])
            if processed:
                current = json.loads(processed.extracted_json or "{}")
                current["linked_draft"] = link
                processed.extracted_json = json.dumps(current, ensure_ascii=False)
                original = db.get(DocumentRecord, doc_id)
                if original:
                    db.delete(original)
                db.commit()
                db.refresh(processed)
                result = processed.to_dict()
    return {"document": result}


@api.put("/api/documents/{doc_id}")
def update_document(doc_id: int, payload: DocumentUpdate):
    dbm = get_db_manager()
    with dbm.session() as db:
        row = db.get(DocumentRecord, doc_id)
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")
        updates = payload.model_dump(exclude_none=True)
        for k, v in updates.items():
            setattr(row, k, v)
        if "document_number" in updates:
            row.document_number_norm = normalise_doc_number(updates["document_number"])
        if "status" not in updates:
            row.status = "verified"
        try:
            existing_extracted = json.loads(row.extracted_json or "{}")
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=500, detail="Stored document fields are invalid") from exc
        extracted_fields = {
                "document_type": row.document_type,
                "name": row.name,
                "father_name": row.father_name,
                "mother_name": row.mother_name,
                "husband_name": row.husband_name,
                "dob": row.dob,
                "age": row.age,
                "gender": row.gender,
                "mobile_number": row.mobile_number,
                "address": row.address,
                "city": row.city,
                "district": row.district,
                "state": row.state,
                "pincode": row.pincode,
                "document_number": row.document_number,
                "aadhaar_number": row.aadhaar_number,
                "pan_number": row.pan_number,
                "dl_number": row.dl_number,
                "voter_number": row.voter_number,
                "passport_number": row.passport_number,
            }
        if "linked_draft" in existing_extracted:
            extracted_fields["linked_draft"] = existing_extracted["linked_draft"]
        row.extracted_json = json.dumps(extracted_fields, ensure_ascii=False)
        db.commit()
        db.refresh(row)
        out = row.to_dict()
    dbm.log_action("edit", entity_type="document", entity_id=doc_id, details=f"Updated fields: {', '.join(updates.keys())}")
    return {"document": out}


@api.delete("/api/documents/{doc_id}")
def delete_document(doc_id: int):
    dbm = get_db_manager()
    with dbm.session() as db:
        row = db.get(DocumentRecord, doc_id)
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")
        db.delete(row)
        db.commit()
    dbm.log_action("delete", entity_type="document", entity_id=doc_id, details="Deleted document")
    return {"deleted": True}


@api.get("/api/documents/{doc_id}/preview")
def preview_document_image(doc_id: int):
    dbm = get_db_manager()
    with dbm.session() as db:
        row = db.get(DocumentRecord, doc_id)
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")
        p = Path(row.preprocessed_image_path or "")
        if p.exists():
            return FileResponse(p)
        orig = Path(row.original_file_path or "")
        if orig.exists() and orig.suffix.lower() != ".pdf":
            return FileResponse(orig)
        raise HTTPException(status_code=404, detail="Preview not available")


@api.get("/api/export")
def export_data(fmt: str = Query("json"), q: str = Query("")):
    dbm = get_db_manager()
    rows = [r.to_dict() for r in dbm.search_documents(q=q, limit=5000)]
    try:
        data, media_type, ext = export_records(rows, fmt=fmt)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    dbm.log_action("export", entity_type="document", details=f"Exported {len(rows)} records as {ext}")
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="ocr_documents.{ext}"'},
    )


@api.get("/api/audit")
def get_audit_logs(limit: int = 100):
    dbm = get_db_manager()
    with dbm.session() as db:
        rows = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()
        return {"logs": [r.to_dict() for r in rows]}


# ----------------------------------------------------------------------
# Settings & Watch Folder
# ----------------------------------------------------------------------
@api.get("/api/settings")
def get_settings():
    dbm = get_db_manager()
    return {
        "settings": dbm.get_settings(),
        "ollama_models": list_ollama_models(),
        "scanners": scanner_service.list_scanners(),
        "onlyoffice": onlyoffice_service.status(),
        "watch_running": watcher_service.running,
    }


@api.put("/api/settings")
def update_settings(payload: SettingsUpdate):
    dbm = get_db_manager()
    updates = payload.model_dump(exclude_none=True)
    if "db_path" in updates and updates["db_path"] != str(dbm.db_path):
        dbm.reconfigure(updates["db_path"])
    saved = dbm.update_settings(updates)

    watch_enabled = saved.get("watch_enabled", "false").lower() == "true"
    watch_folder = saved.get("watch_folder", "")
    if watch_enabled and watch_folder:
        watcher_service.start(watch_folder)
    else:
        watcher_service.stop()

    dbm.log_action("settings", entity_type="settings", details=f"Updated: {', '.join(updates.keys())}")
    return {"settings": saved, "watch_running": watcher_service.running}


# ----------------------------------------------------------------------
# Legal Drafter Pro + Chhattisgarh High Court + ONLYOFFICE Integration
# ----------------------------------------------------------------------
@api.get("/api/legal/kinds")
def legal_kinds():
    return {"kinds": KINDS}


@api.post("/api/legal/cause-title/from-fields")
def legal_cause_title_from_fields(req: CauseTitleFieldsRequest):
    return {"cause_title": format_cause_title_from_id(req.fields, role=req.role)}


@api.post("/api/legal/cause-title")
def legal_cause_title(req: CauseTitleInsertRequest):
    dbm = get_db_manager()
    with dbm.session() as db:
        doc = db.get(DocumentRecord, req.document_id)
        if not doc:
            raise HTTPException(status_code=404, detail="ID Document not found")
        ct = format_cause_title_from_id(doc.to_dict(), role=req.role)
    return {"cause_title": ct}


@api.post("/api/legal/draft-from-order")
async def legal_draft_from_order(req: DraftFromOrderRequest):
    dbm = get_db_manager()
    settings = dbm.get_settings()
    order_text = req.raw_text or ""
    if req.document_id:
        with dbm.session() as db:
            doc = db.get(DocumentRecord, req.document_id)
            if not doc:
                raise HTTPException(status_code=404, detail="Order document not found")
            order_text = doc.raw_ocr_text or order_text

    id_card: dict[str, Any] | None = None
    if req.id_card_document_id:
        with dbm.session() as db:
            id_doc = db.get(DocumentRecord, req.id_card_document_id)
            if id_doc:
                id_card = id_doc.to_dict()

    draft = await run_in_threadpool(
        draft_from_order,
        order_text,
        kind=req.kind,
        id_card=id_card,
        counsel=req.counsel or settings.get("default_counsel", ""),
        place=req.place or settings.get("default_place", "BILASPUR"),
        use_ollama=req.use_ollama,
        ollama_model=settings.get("ollama_model", "qwen3:4b"),
    )
    dbm.log_action("draft", entity_type="legal_case", details=f"Auto-drafted {req.kind} from order")
    return {"draft": draft}


@api.post("/api/legal/upload-and-draft")
async def upload_and_draft(
    file: UploadFile = File(...),
    kind: str = Form("BAIL"),
    id_card_document_id: int | None = Form(None),
    counsel: str = Form(""),
    use_ollama: bool = Form(True),
):
    dest = await _save_upload(file)
    doc = await run_in_threadpool(process_document_file, dest, source_method="upload", emit=emit_event_sync)
    req = DraftFromOrderRequest(
        document_id=doc["id"],
        raw_text=doc.get("raw_ocr_text", ""),
        kind=kind,
        id_card_document_id=id_card_document_id,
        counsel=counsel,
        use_ollama=use_ollama,
    )
    res = await legal_draft_from_order(req)
    return {"document": doc, "draft": res["draft"]}


@api.post("/api/legal/check-rules")
def legal_check_rules(case_data: dict[str, Any]):
    return {"checks": check_chc_rules(case_data)}


@api.get("/api/legal/cases")
def list_legal_cases():
    dbm = get_db_manager()
    with dbm.session() as db:
        rows = db.query(LegalCase).order_by(LegalCase.updated_at.desc()).all()
        return {"cases": [r.to_dict() for r in rows]}


@api.post("/api/legal/cases")
def save_legal_case(req: LegalCaseSaveRequest):
    dbm = get_db_manager()
    with dbm.session() as db:
        if req.id:
            row = db.get(LegalCase, req.id)
            if not row:
                raise HTTPException(status_code=404, detail="Case not found")
        else:
            row = LegalCase()
            db.add(row)
        row.kind = req.kind.upper()
        row.title = req.title or f"{req.pname or 'Draft'} ({req.kind.upper()})"
        row.case_no = req.case_no
        row.year = req.year
        row.district = req.district
        row.counsel = req.counsel
        row.place = req.place
        row.draft_date = req.draft_date
        row.pname = req.pname
        row.ppart = req.ppart
        row.resp = req.resp
        row.source_document_id = req.source_document_id
        row.linked_id_card_id = req.linked_id_card_id
        row.fields_json = json.dumps(req.fields, ensure_ascii=False)
        db.commit()
        db.refresh(row)
        out = row.to_dict()
    dbm.log_action("draft", entity_type="legal_case", entity_id=out["id"], details=f"Saved {out['kind']} - {out['pname']}")
    return {"case": out}


@api.delete("/api/legal/cases/{case_id}")
def delete_legal_case(case_id: int):
    dbm = get_db_manager()
    with dbm.session() as db:
        row = db.get(LegalCase, case_id)
        if not row:
            raise HTTPException(status_code=404, detail="Case not found")
        db.delete(row)
        db.commit()
    return {"deleted": True}


@api.post("/api/legal/export-docx")
def export_legal_docx(req: DocxExportRequest):
    dbm = get_db_manager()
    data: dict[str, Any]
    if req.case_id:
        with dbm.session() as db:
            row = db.get(LegalCase, req.case_id)
            if not row:
                raise HTTPException(status_code=404, detail="Case not found")
            data = row.to_dict()
    elif req.case_data:
        data = req.case_data.model_dump()
    else:
        raise HTTPException(status_code=400, detail="Provide case_id or case_data")

    out_path = build_chc_docx(data)
    if req.case_id:
        with dbm.session() as db:
            row = db.get(LegalCase, req.case_id)
            if row:
                row.generated_docx_path = str(out_path)
                db.commit()

    oo_result = None
    if req.open_in_onlyoffice:
        oo_result = onlyoffice_service.open_docx_in_onlyoffice(out_path)
        dbm.log_action("onlyoffice", entity_type="legal_case", details=f"Opened {out_path.name} in ONLYOFFICE")

    return {
        "filename": out_path.name,
        "path": str(out_path),
        "download_url": f"/api/legal/download-docx/{out_path.name}",
        "onlyoffice": oo_result,
    }


@api.get("/api/legal/download-docx/{filename}")
def download_docx(filename: str):
    from backend.config import DOCX_DIR

    target = (DOCX_DIR / filename).resolve()
    if not target.exists() or target.parent != DOCX_DIR.resolve():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(
        target,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=target.name,
    )


# ----------------------------------------------------------------------
# ONLYOFFICE Plugin & DesktopEditors Control
# ----------------------------------------------------------------------
@api.get("/api/onlyoffice/status")
def onlyoffice_status():
    return onlyoffice_service.status()


@api.post("/api/onlyoffice/install-plugin")
def onlyoffice_install_plugin():
    dbm = get_db_manager()
    res = onlyoffice_service.install_lawyer_plugin()
    dbm.log_action("onlyoffice", entity_type="plugin", details=f"Installed plugin to {res['target']}")
    return res


@api.post("/api/onlyoffice/open")
def onlyoffice_open(path: str = Form(...)):
    return onlyoffice_service.open_docx_in_onlyoffice(path)


# ----------------------------------------------------------------------
# Serve Web Frontend (built static UI)
# ----------------------------------------------------------------------
if STATIC_DIR.exists():
    api.mount("/assets", StaticFiles(directory=str(STATIC_DIR / "assets")), name="assets") if (STATIC_DIR / "assets").exists() else None

    WORKSPACE_DIR = STATIC_DIR / "workspace"
    if WORKSPACE_DIR.exists():
        api.mount("/workspace", StaticFiles(directory=str(WORKSPACE_DIR), html=True), name="workspace")

    api.mount("/ocr", StaticFiles(directory=str(STATIC_DIR), html=True), name="ocr-tools")

    LEGAL_DRAFTER_DIR = BASE_DIR / "frontend" / "public" / "legal-drafter"
    if LEGAL_DRAFTER_DIR.exists():
        api.mount("/legal-drafter", StaticFiles(directory=str(LEGAL_DRAFTER_DIR), html=True), name="legal-drafter")

    @api.get("/dashboard")
    def dashboard_page():
        return RedirectResponse(url="/", status_code=307)

    @api.get("/", response_class=HTMLResponse)
    def serve_index():
        app_index = WORKSPACE_DIR / "index.html"
        if app_index.exists():
            return HTMLResponse(app_index.read_text(encoding="utf-8"))
        index = STATIC_DIR / "index.html"
        if index.exists():
            return HTMLResponse(index.read_text(encoding="utf-8"))
        return HTMLResponse("<h1>LegalDrafterOCR API Running</h1>")


# Wrap FastAPI with Socket.IO ASGI app
app = socketio.ASGIApp(sio, other_asgi_app=api)
