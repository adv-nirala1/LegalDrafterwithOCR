"""
Local Ollama integration (http://127.0.0.1:11434) for:
  1. Cleaning & normalizing OCR text into strict JSON for ID cards (qwen3, llama3, mistral)
  2. Drafting High Court Regular/Anticipatory Bail (M.Cr.C. u/s 483/482 BNSS) from lower court order
  3. Drafting Writ Petition (WP(S) / WP(C) under Art. 226) from impugned order
Everything runs 100% locally — no cloud APIs, no telemetry.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

import requests

from backend.config import OLLAMA_DEFAULT_MODEL, OLLAMA_TIMEOUT_SECS, OLLAMA_URL

log = logging.getLogger("ldocr.ollama")

ID_PROMPT = """Extract all identifiable fields from the OCR text of an Indian document and return VALID JSON ONLY (no markdown, no explanation). Clean obvious OCR errors and normalize dates to DD-MM-YYYY and gender to Male/Female/Transgender. Translate Hindi descriptions into English, transliterate proper names and place names into Latin script, and return every text value in English/Latin script.

Required JSON keys:
{{
  "document_type": "aadhaar|pan|driving_licence|voter_id|passport|ration_card|generic_id|custom",
  "name": "",
  "father_name": "",
  "mother_name": "",
  "husband_name": "",
  "dob": "",
  "age": "",
  "gender": "",
  "mobile_number": "",
  "address": "",
  "city": "",
  "district": "",
  "state": "",
  "pincode": "",
  "document_number": "",
  "aadhaar_number": "",
  "pan_number": "",
  "dl_number": "",
  "voter_number": "",
  "passport_number": ""
}}

OCR TEXT:
---
{ocr_text}
---
"""

BAIL_DRAFT_PROMPT = """You are a senior Chhattisgarh High Court advocate's drafting assistant.
Translate Hindi content into English, transliterate proper names and places into Latin script, and keep every returned field in English/Latin script.
Read the following lower court bail rejection order (which may be in Hindi or English) and extract structured details in VALID JSON ONLY to draft a High Court Regular Bail Application (M.Cr.C. under Section 483 B.N.S.S.) in the High Court of Chhattisgarh at Bilaspur.

Return VALID JSON ONLY with exactly these keys:
{{
  "pname": "Applicant full name",
  "ppart": "Name, S/o Father Name, Aged about __ years, R/o complete address with P.S. and District (C.G.)",
  "resp": "State of Chhattisgarh, through P.S. ____, District ____ (C.G.)",
  "district": "District name",
  "crimeNo": "Crime number e.g. 61/2026",
  "ps": "Police Station e.g. P.S. Birra",
  "offence": "Sections invoked e.g. 331(8), 109(1), 103(1), 61(2), 238 BNS & 25, 27 Arms Act",
  "baNo": "Lower court B.A. No., Court name and order date",
  "stNo": "Sessions Trial / Case No. if mentioned",
  "arrestDate": "Date of arrest (dd.mm.yyyy)",
  "firDate": "Date of FIR (dd.mm.yyyy)",
  "chargeSheetDate": "Final report / chargesheet date if mentioned",
  "coacc": "Co-accused bail status mentioned in order or 'No co-accused bail pending/decided'",
  "prev": "This is the First Application under Section 483 of BNSS before this Hon'ble Court...",
  "synopsis": "Concise 1-paragraph High Court synopsis summarizing FIR, role, custody, lower court rejection and change/grounds",
  "events": ["DD.MM.YYYY | Event description", "..."],
  "prosecution_story": ["Para 5.1 ...", "Para 5.2 ...", "Para 5.3 ..."],
  "grounds": ["Ground 1 ...", "Ground 2 ...", "Ground 3 ...", "Ground 4 ...", "Ground 5 ..."],
  "reliefs": ["Allow this application and grant regular bail to the applicant in connection with Crime No. ..."]
}}

LOWER COURT ORDER TEXT:
---
{order_text}
---
"""

WRIT_DRAFT_PROMPT = """You are a senior Chhattisgarh High Court advocate's drafting assistant.
Translate Hindi content into English, transliterate proper names and places into Latin script, and keep every returned field in English/Latin script.
Read the following impugned administrative / departmental / quasi-judicial order (Hindi or English) and return VALID JSON ONLY to draft a Writ Petition under Article 226 of the Constitution of India in the High Court of Chhattisgarh at Bilaspur.
Note: Standard paras 1, 2, 4, 5, 6, 7 are fixed boilerplate in Chhattisgarh HC writs. Focus on Head 3 (order challenged), Subject Matter in Brief, Synopsis, Dates & Events, Para 8 (Facts), Para 9 (Grounds), and Para 10 (Reliefs).

Return VALID JSON ONLY with these keys:
{{
  "pname": "Petitioner full name",
  "ppart": "Name, S/o Father, Aged about __ years, Designation/Occupation, R/o complete address (C.G.)",
  "resp": "1. State of Chhattisgarh, Through Secretary, ...\\n2. Authority passing impugned order...",
  "district": "District name",
  "orderTxt": "Head 3: That the instant petition is preferred against the order dated ... passed by ... (Annexure P/1)...",
  "brief": "Subject Matter in Brief paragraph",
  "synopsis": "High Court Synopsis paragraph",
  "events": ["DD.MM.YYYY | Event", "..."],
  "facts": ["That, the petitioner is a citizen of India...", "Fact para 8.2...", "Fact para 8.3..."],
  "grounds": ["That, the impugned order is arbitrary, illegal and violative of Articles 14 and 21...", "Ground 9.2...", "Ground 9.3..."],
  "reliefs": ["That, this Hon'ble Court may kindly be pleased to quash/set-aside the impugned order dated ... (Annexure P/1).", "Any other relief deemed fit and proper."]
}}

IMPUGNED ORDER TEXT:
---
{order_text}
---
"""


def list_models() -> list[str]:
    try:
        resp = requests.get(f"{OLLAMA_URL}/api/tags", timeout=3)
        resp.raise_for_status()
        return [m.get("name", "") for m in resp.json().get("models", []) if m.get("name")]
    except requests.RequestException:
        return []


def is_available(model: str | None = None) -> bool:
    models = list_models()
    if not models:
        return False
    if not model:
        return True
    return any(model in m or m.startswith(model.split(":")[0]) for m in models)


def _call_ollama_json(prompt: str, model: str = OLLAMA_DEFAULT_MODEL) -> dict[str, Any] | None:
    try:
        resp = requests.post(
            f"{OLLAMA_URL}/api/generate",
            json={
                "model": model,
                "prompt": prompt,
                "stream": False,
                "format": "json",
                "options": {"temperature": 0.1},
            },
            timeout=OLLAMA_TIMEOUT_SECS,
        )
        resp.raise_for_status()
        raw = resp.json().get("response", "")
        cleaned = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
        # Strip <think>...</think> blocks if qwen3 outputs reasoning before JSON
        cleaned = re.sub(r"<think>[\s\S]*?</think>", "", cleaned).strip()
        data = json.loads(cleaned)
        return data if isinstance(data, dict) else None
    except Exception as exc:
        log.warning("Ollama JSON call skipped (%s)", exc)
        return None


def extract_id_with_ollama(ocr_text: str, model: str = OLLAMA_DEFAULT_MODEL) -> dict[str, Any] | None:
    if not ocr_text.strip():
        return None
    return _call_ollama_json(ID_PROMPT.format(ocr_text=ocr_text[:4500]), model=model)


def draft_bail_with_ollama(order_text: str, model: str = OLLAMA_DEFAULT_MODEL) -> dict[str, Any] | None:
    if not order_text.strip():
        return None
    return _call_ollama_json(BAIL_DRAFT_PROMPT.format(order_text=order_text[:8000]), model=model)


def draft_writ_with_ollama(order_text: str, model: str = OLLAMA_DEFAULT_MODEL) -> dict[str, Any] | None:
    if not order_text.strip():
        return None
    return _call_ollama_json(WRIT_DRAFT_PROMPT.format(order_text=order_text[:8000]), model=model)
