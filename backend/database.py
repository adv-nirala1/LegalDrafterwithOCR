"""
SQLAlchemy SQLite database layer for LegalDrafterOCR.
Stores scanned/uploaded documents, extracted JSON, legal draft cases,
mobile upload sessions, application settings, and full audit logs.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    Integer,
    String,
    Text,
    create_engine,
    or_,
)
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.config import DEFAULT_DB_PATH, DEFAULT_WATCH_DIR, OLLAMA_DEFAULT_MODEL


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class DocumentRecord(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    document_type = Column(String(64), default="unknown", index=True)
    status = Column(String(32), default="pending_review", index=True)  # pending_review | verified | failed
    name = Column(String(256), default="", index=True)
    father_name = Column(String(256), default="")
    mother_name = Column(String(256), default="")
    husband_name = Column(String(256), default="")
    dob = Column(String(64), default="")
    age = Column(String(16), default="")
    gender = Column(String(32), default="")
    mobile_number = Column(String(32), default="", index=True)
    address = Column(Text, default="")
    city = Column(String(128), default="")
    district = Column(String(128), default="", index=True)
    state = Column(String(128), default="")
    pincode = Column(String(16), default="", index=True)

    document_number = Column(String(128), default="", index=True)
    aadhaar_number = Column(String(64), default="", index=True)
    pan_number = Column(String(32), default="", index=True)
    dl_number = Column(String(64), default="", index=True)
    voter_number = Column(String(64), default="", index=True)
    passport_number = Column(String(64), default="", index=True)
    document_number_norm = Column(String(128), default="", index=True)

    ocr_engine = Column(String(32), default="easyocr")
    ocr_confidence = Column(Float, default=0.0)
    raw_ocr_text = Column(Text, default="")
    extracted_json = Column(Text, default="{}")
    source_method = Column(String(32), default="upload")  # upload | mobile | scanner | batch | watch
    original_file_path = Column(Text, default="")
    preprocessed_image_path = Column(Text, default="")
    file_hash = Column(String(64), default="", index=True)
    error_message = Column(Text, default="")

    created_at = Column(DateTime, default=utcnow, index=True)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    def to_dict(self) -> dict[str, Any]:
        try:
            extra = json.loads(self.extracted_json or "{}")
        except json.JSONDecodeError:
            extra = {}
        return {
            "id": self.id,
            "document_type": self.document_type,
            "status": self.status,
            "name": self.name,
            "father_name": self.father_name,
            "mother_name": self.mother_name,
            "husband_name": self.husband_name,
            "dob": self.dob,
            "age": self.age,
            "gender": self.gender,
            "mobile_number": self.mobile_number,
            "address": self.address,
            "city": self.city,
            "district": self.district,
            "state": self.state,
            "pincode": self.pincode,
            "document_number": self.document_number,
            "aadhaar_number": self.aadhaar_number,
            "pan_number": self.pan_number,
            "dl_number": self.dl_number,
            "voter_number": self.voter_number,
            "passport_number": self.passport_number,
            "ocr_engine": self.ocr_engine,
            "ocr_confidence": round(float(self.ocr_confidence or 0.0), 3),
            "raw_ocr_text": self.raw_ocr_text,
            "extracted_json": extra,
            "source_method": self.source_method,
            "original_file_path": self.original_file_path,
            "preprocessed_image_path": self.preprocessed_image_path,
            "file_hash": self.file_hash,
            "error_message": self.error_message,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class LegalCase(Base):
    """Stores Legal Drafter Pro cases (Bail, ABAIL, WPS, WPC, SA, CONT, CRR, CRMP)."""
    __tablename__ = "legal_cases"

    id = Column(Integer, primary_key=True, autoincrement=True)
    kind = Column(String(16), default="BAIL", index=True)  # BAIL | ABAIL | WPS | WPC | SA | CONT | CRR | CRMP
    title = Column(String(256), default="")
    case_no = Column(String(64), default="")
    year = Column(String(16), default="2026")
    district = Column(String(128), default="")
    counsel = Column(String(128), default="")
    place = Column(String(64), default="BILASPUR")
    draft_date = Column(String(32), default="")
    pname = Column(String(256), default="", index=True)
    ppart = Column(Text, default="")
    resp = Column(Text, default="")
    source_document_id = Column(Integer, nullable=True)
    linked_id_card_id = Column(Integer, nullable=True)
    fields_json = Column(Text, default="{}")
    generated_docx_path = Column(Text, default="")
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)

    def to_dict(self) -> dict[str, Any]:
        try:
            fields = json.loads(self.fields_json or "{}")
        except json.JSONDecodeError:
            fields = {}
        return {
            "id": self.id,
            "kind": self.kind,
            "title": self.title,
            "case_no": self.case_no,
            "year": self.year,
            "district": self.district,
            "counsel": self.counsel,
            "place": self.place,
            "draft_date": self.draft_date,
            "pname": self.pname,
            "ppart": self.ppart,
            "resp": self.resp,
            "source_document_id": self.source_document_id,
            "linked_id_card_id": self.linked_id_card_id,
            "fields": fields,
            "generated_docx_path": self.generated_docx_path,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class MobileSession(Base):
    __tablename__ = "mobile_sessions"

    session_id = Column(String(64), primary_key=True)
    status = Column(String(32), default="waiting")  # waiting | connected | received | completed
    target_purpose = Column(String(32), default="ocr")  # ocr | cause_title | bail_order | writ_order
    document_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=utcnow)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    action = Column(String(64), nullable=False, index=True)  # upload | scan | extraction | edit | export | draft | onlyoffice
    entity_type = Column(String(64), default="document")
    entity_id = Column(String(64), default="")
    details = Column(Text, default="")
    created_at = Column(DateTime, default=utcnow, index=True)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "action": self.action,
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "details": self.details,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class AppSetting(Base):
    __tablename__ = "app_settings"

    key = Column(String(128), primary_key=True)
    value = Column(Text, default="")
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow)


class DatabaseManager:
    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(
            f"sqlite:///{self.db_path}",
            connect_args={"check_same_thread": False},
            future=True,
        )
        self.SessionLocal = sessionmaker(bind=self.engine, autoflush=False, autocommit=False, future=True)
        Base.metadata.create_all(self.engine)
        self._seed_defaults()

    def reconfigure(self, new_db_path: str | Path) -> None:
        self.engine.dispose()
        self.__init__(new_db_path)

    def _seed_defaults(self) -> None:
        defaults = {
            "ocr_engine": "auto",  # auto | easyocr | tesseract
            "ollama_model": OLLAMA_DEFAULT_MODEL,
            "use_ollama": "true",
            "selected_scanner": "",
            "watch_folder": str(DEFAULT_WATCH_DIR),
            "watch_enabled": "false",
            "db_path": str(self.db_path),
            "default_counsel": "",
            "default_place": "BILASPUR",
        }
        with self.session() as db:
            for k, v in defaults.items():
                if db.get(AppSetting, k) is None:
                    db.add(AppSetting(key=k, value=v))
            db.commit()

    def session(self) -> Session:
        return self.SessionLocal()

    def get_settings(self) -> dict[str, str]:
        with self.session() as db:
            rows = db.query(AppSetting).all()
            return {r.key: r.value for r in rows}

    def update_settings(self, updates: dict[str, Any]) -> dict[str, str]:
        with self.session() as db:
            for k, v in updates.items():
                if v is None:
                    continue
                row = db.get(AppSetting, k)
                val = str(v).lower() if isinstance(v, bool) else str(v)
                if row:
                    row.value = val
                else:
                    db.add(AppSetting(key=k, value=val))
            db.commit()
        return self.get_settings()

    def log_action(self, action: str, entity_type: str = "document", entity_id: Any = "", details: str = "") -> None:
        with self.session() as db:
            db.add(
                AuditLog(
                    action=action,
                    entity_type=entity_type,
                    entity_id=str(entity_id),
                    details=details,
                )
            )
            db.commit()

    def search_documents(self, q: str = "", document_type: str = "", limit: int = 200) -> list[DocumentRecord]:
        with self.session() as db:
            query = db.query(DocumentRecord)
            if document_type:
                query = query.filter(DocumentRecord.document_type == document_type)
            if q.strip():
                like = f"%{q.strip()}%"
                query = query.filter(
                    or_(
                        DocumentRecord.name.ilike(like),
                        DocumentRecord.father_name.ilike(like),
                        DocumentRecord.document_number.ilike(like),
                        DocumentRecord.aadhaar_number.ilike(like),
                        DocumentRecord.pan_number.ilike(like),
                        DocumentRecord.dl_number.ilike(like),
                        DocumentRecord.voter_number.ilike(like),
                        DocumentRecord.passport_number.ilike(like),
                        DocumentRecord.mobile_number.ilike(like),
                        DocumentRecord.address.ilike(like),
                        DocumentRecord.district.ilike(like),
                        DocumentRecord.pincode.ilike(like),
                        DocumentRecord.raw_ocr_text.ilike(like),
                    )
                )
            return query.order_by(DocumentRecord.created_at.desc()).limit(limit).all()


_db_manager: DatabaseManager | None = None


def get_db_manager() -> DatabaseManager:
    global _db_manager
    if _db_manager is None:
        _db_manager = DatabaseManager()
    return _db_manager
