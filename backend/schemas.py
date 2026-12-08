"""Pydantic schemas for LegalDrafterOCR API endpoints."""
from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class DocumentUpdate(BaseModel):
    document_type: str | None = None
    status: str | None = None
    name: str | None = None
    father_name: str | None = None
    mother_name: str | None = None
    husband_name: str | None = None
    dob: str | None = None
    age: str | None = None
    gender: str | None = None
    mobile_number: str | None = None
    address: str | None = None
    city: str | None = None
    district: str | None = None
    state: str | None = None
    pincode: str | None = None
    document_number: str | None = None
    aadhaar_number: str | None = None
    pan_number: str | None = None
    dl_number: str | None = None
    voter_number: str | None = None
    passport_number: str | None = None


class SettingsUpdate(BaseModel):
    ocr_engine: str | None = None
    ollama_model: str | None = None
    use_ollama: bool | None = None
    selected_scanner: str | None = None
    watch_folder: str | None = None
    watch_enabled: bool | None = None
    db_path: str | None = None
    default_counsel: str | None = None
    default_place: str | None = None


class ScanRequest(BaseModel):
    scanner_name: str | None = None
    use_ui: bool = True
    dpi: int = 300
    purpose: str = "ocr"


class BatchFolderRequest(BaseModel):
    folder_path: str


class BatchAttachFolderRequest(BaseModel):
    folder_path: str
    draft_id: str = Field(min_length=1, max_length=128)
    draft_type: str = Field(min_length=1, max_length=64)
    draft_name: str = Field(default="", max_length=256)


class DocumentDraftLinkRequest(BaseModel):
    draft_id: str = Field(min_length=1, max_length=128)
    draft_type: str = Field(min_length=1, max_length=64)
    draft_name: str = Field(default="", max_length=256)


class CauseTitleInsertRequest(BaseModel):
    document_id: int
    role: str = "PETITIONER"  # PETITIONER | APPLICANT | APPELLANT


class CauseTitleFieldsRequest(BaseModel):
    fields: dict[str, Any]
    role: str = "PETITIONER"


class ExtractTextRequest(BaseModel):
    raw_text: str = Field(min_length=1, max_length=200000)


class DraftFromOrderRequest(BaseModel):
    document_id: int | None = None
    raw_text: str | None = None
    kind: str = "BAIL"  # BAIL | ABAIL | WPS | WPC | CONT | SA | CRR | CRMP
    id_card_document_id: int | None = None
    counsel: str = ""
    place: str = "BILASPUR"
    use_ollama: bool = True


class LegalCaseSaveRequest(BaseModel):
    id: int | None = None
    kind: str = "BAIL"
    title: str = ""
    case_no: str = ""
    year: str = "2026"
    district: str = ""
    counsel: str = ""
    place: str = "BILASPUR"
    draft_date: str = ""
    pname: str = ""
    ppart: str = ""
    resp: str = ""
    source_document_id: int | None = None
    linked_id_card_id: int | None = None
    fields: dict[str, Any] = Field(default_factory=dict)


class DocxExportRequest(BaseModel):
    case_id: int | None = None
    case_data: LegalCaseSaveRequest | None = None
    open_in_onlyoffice: bool = False
